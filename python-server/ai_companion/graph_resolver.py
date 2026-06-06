"""
Graph resolver — flow orchestration engine.

Handles:
- Topological sorting (upstream-first)
- Input resolution (wire values from upstream node outputs)
- Splitter parallel branch execution (via threads)
- Join node merging (waits for all upstream branches)

This is the Python port of node-server/src/graphResolver.js
"""

from collections import defaultdict
import threading

VAR_PREFIX = "var-"


def build_graph(nodes, edges):
    """
    Build adjacency graph from nodes and edges.
    Returns a dict with node entries and precomputed set of branch node IDs.
    """
    graph = {}
    for node in nodes:
        graph[node["id"]] = {
            "node": node,
            "upstream": [],
            "downstream": [],
        }

    for edge in edges:
        src = edge["source"]
        tgt = edge["target"]
        if src in graph:
            graph[src]["downstream"].append(edge)
        if tgt in graph:
            graph[tgt]["upstream"].append(edge)

    # Pre-compute nodes that lie inside a parallel branch (downstream of splitter until join)
    branch_nodes = set()
    for node in nodes:
        if node.get("type") == "splitterNode":
            queue = [node["id"]]
            visited = set()
            while queue:
                curr = queue.pop(0)
                if curr in visited:
                    continue
                visited.add(curr)
                if curr != node["id"]:
                    branch_nodes.add(curr)
                entry = graph.get(curr)
                if not entry:
                    continue
                for down_edge in entry["downstream"]:
                    tgt_id = down_edge["target"]
                    tgt_node = graph.get(tgt_id, {}).get("node", {})
                    if tgt_node.get("type") == "joinNode":
                        continue  # stop at join node
                    if tgt_id not in visited:
                        queue.append(tgt_id)

    graph["_branch_nodes"] = branch_nodes
    return graph


def topological_sort(start_node_id, graph):
    """Return node IDs in execution order (upstream first) using iterative DFS."""
    visited = set()
    order = []
    stack = [(start_node_id, False)]  # (node, processed_flag)

    while stack:
        node_id, processed = stack.pop()
        if processed:
            order.append(node_id)
            continue
        if node_id in visited:
            continue
        visited.add(node_id)
        # Push the node again with processed=True after its upstreams
        stack.append((node_id, True))
        # Push upstream dependencies (they need to be processed first)
        entry = graph.get(node_id)
        if entry:
            # Push in reverse order to preserve original left-to-right order
            for edge in reversed(entry["upstream"]):
                dep_id = edge["source"]
                if dep_id not in visited:
                    stack.append((dep_id, False))
    return order


def is_part_of_branch(node_id, graph):
    """O(1) check if a node lies inside a parallel branch."""
    return node_id in graph.get("_branch_nodes", set())


def resolve_inputs(node_id, graph, results, all_inputs=False):
    """
    Resolve input values for a node from upstream execution results.
    If all_inputs is True (join node), include all source outputs even if not matched.
    """
    entry = graph.get(node_id)
    if not entry:
        return {}
    inputs = {}

    for edge in entry["upstream"]:
        source_result = results.get(edge["source"])
        if not source_result:
            continue

        source_outputs = source_result.get("outputs", {})
        # Try common keys
        source_value = (
            source_outputs.get(edge.get("sourceHandle"))
            or source_outputs.get("output")
            or source_outputs.get("result")
        )
        if all_inputs and source_value is None:
            source_value = source_outputs  # fallback for join

        target_handle = edge.get("targetHandle")
        if target_handle and target_handle.startswith(VAR_PREFIX):
            input_name = target_handle[len(VAR_PREFIX):]
        else:
            input_name = target_handle or (f"branch_{edge['source']}" if all_inputs else "default-input")

        inputs[input_name] = source_value

    return inputs


def run_flow(start_node_id, nodes, edges, options=None, callbacks=None):
    """
    Run the flow starting from a terminal node.
    Walks upstream, executes nodes in order, handles parallel branches and joins.
    This is a synchronous function designed to run in a background thread.

    Args:
        start_node_id: The ID of the terminal node to start from
        nodes: List of node dicts (must include 'config' key for executors)
        edges: List of edge dicts
        options: dict with 'cache', 'skip_map' keys
        callbacks: dict with 'on_node_start', 'on_node_result', 'on_node_stdout' callbacks

    Returns:
        dict of node_id -> result
    """
    from .nodes import get_executor

    if options is None:
        options = {}
    if callbacks is None:
        callbacks = {}

    on_node_start = callbacks.get("on_node_start")
    on_node_result = callbacks.get("on_node_result")
    on_node_stdout = callbacks.get("on_node_stdout")

    # Build quick lookup map and graph
    node_map = {n["id"]: n for n in nodes}
    graph = build_graph(nodes, edges)
    execution_order = topological_sort(start_node_id, graph)

    results = {}
    results_lock = threading.Lock()

    def execute_node(node_id, node, inputs):
        """Execute a single node and store result (thread-safe)."""
        node_type = node.get("type")
        node_label = node.get("data", {}).get("label", node_type)
        executor = get_executor(node_type)

        if executor is None:
            error_result = {
                "node_id": node_id,
                "node_type": node_type,
                "node_label": node_label,
                "outputs": {},
                "execution_log": {},
                "error": f"Unknown executor for type: {node_type}",
            }
            with results_lock:
                results[node_id] = error_result
            if on_node_result:
                on_node_result(error_result)
            return error_result

        if on_node_start:
            on_node_start(node_id)

        skip_map = options.get("skip_map", {})
        cache = options.get("cache", {})
        if skip_map.get(node_id) and node_id in cache:
            cached_result = {**cache[node_id], "_skipped": True}
            with results_lock:
                results[node_id] = cached_result
            if on_node_result:
                on_node_result(cached_result)
            return cached_result

        config = node.get("config", {})

        try:
            if hasattr(executor, "execute_stream") and on_node_stdout:
                for event in executor.execute_stream(inputs, config):
                    if event.get("type") == "stdout" and on_node_stdout:
                        on_node_stdout(node_id, event.get("line", ""))
                    elif event.get("type") == "result":
                        backend_result = event.get("data", {})
                        result = {
                            "node_id": node_id,
                            "node_type": node_type,
                            "node_label": node_label,
                            "outputs": backend_result.get("outputs", {}),
                            "execution_log": backend_result.get("log", {}),
                            "error": backend_result.get("error"),
                        }
                        with results_lock:
                            results[node_id] = result
                        if on_node_result:
                            on_node_result(result)
                        return result
            else:
                backend_result = executor.execute(inputs, config)
                result = {
                    "node_id": node_id,
                    "node_type": node_type,
                    "node_label": node_label,
                    "outputs": backend_result.get("outputs", {}),
                    "execution_log": backend_result.get("log", {}),
                    "error": backend_result.get("error"),
                }
                with results_lock:
                    results[node_id] = result
                if on_node_result:
                    on_node_result(result)
                return result
        except Exception as e:
            error_result = {
                "node_id": node_id,
                "node_type": node_type,
                "node_label": node_label,
                "outputs": {},
                "execution_log": {},
                "error": str(e),
            }
            with results_lock:
                results[node_id] = error_result
            if on_node_result:
                on_node_result(error_result)
            return error_result

    def execute_branch_path(start_edges):
        """
        Walk downstream from splitter output edges and execute all branch nodes.
        Uses a stack to avoid recursion and ignores splitter/join nodes.
        """
        visited = set()
        stack = [edge["target"] for edge in start_edges]
        while stack:
            nid = stack.pop()
            if nid in visited or nid in results:
                continue
            visited.add(nid)
            node = node_map.get(nid)
            if not node or node.get("type") in ("joinNode", "splitterNode"):
                continue
            inputs = resolve_inputs(nid, graph, results)
            execute_node(nid, node, inputs)
            entry = graph.get(nid)
            if entry:
                stack.extend(edge["target"] for edge in entry["downstream"])

    def execute_parallel_branches(splitter_node_id):
        splitter_entry = graph.get(splitter_node_id)
        if not splitter_entry:
            return

        # Group downstream edges by source handle
        branches_by_handle = defaultdict(list)
        for edge in splitter_entry["downstream"]:
            handle = edge.get("sourceHandle", "default")
            branches_by_handle[handle].append(edge)

        threads = []
        for edges in branches_by_handle.values():
            t = threading.Thread(target=execute_branch_path, args=(edges,), daemon=True)
            t.start()
            threads.append(t)

        for t in threads:
            t.join()

    # Main execution loop
    for node_id in execution_order:
        # Skip nodes already handled (e.g., inside a branch)
        if node_id in results:
            continue
        # Branch nodes are executed inside parallel branches later
        if is_part_of_branch(node_id, graph):
            continue

        node = node_map.get(node_id)
        if not node:
            continue

        if on_node_start:
            on_node_start(node_id)

        if node.get("type") == "joinNode":
            inputs = resolve_inputs(node_id, graph, results, all_inputs=True)
        else:
            inputs = resolve_inputs(node_id, graph, results)

        execute_node(node_id, node, inputs)

        if node.get("type") == "splitterNode":
            execute_parallel_branches(node_id)

    # Safety net: catch any remaining unexecuted nodes (shouldn't be needed now)
    for node_id in execution_order:
        if node_id in results:
            continue
        node = node_map.get(node_id)
        if not node:
            continue
        if on_node_start:
            on_node_start(node_id)
        inputs = resolve_inputs(node_id, graph, results, all_inputs=(node.get("type") == "joinNode"))
        execute_node(node_id, node, inputs)

    return results