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
    """Build adjacency graph from nodes and edges."""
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
        

    
def topological_sort_recursion(start_node_id, graph):
    """Return node IDs in execution order (upstream first)."""
    visited = set()
    order = []

    def collect_upstream(node_id):
        if node_id in visited:
            return
        visited.add(node_id)
        entry = graph.get(node_id)
        if not entry:
            return
        for edge in entry["upstream"]:
            collect_upstream(edge["source"])
        order.append(node_id)

    collect_upstream(start_node_id)
    return order


def resolve_inputs(node_id, graph, results):
    """Resolve input values for a node from upstream execution results."""
    entry = graph.get(node_id)
    if not entry:
        return {}
    inputs = {}

    for edge in entry["upstream"]:
        source_result = results.get(edge["source"])
        if not source_result:
            continue

        source_outputs = source_result.get("outputs", {})
        source_value = (
            source_outputs.get(edge.get("sourceHandle"))
            or source_outputs.get("output")
            or source_outputs.get("result")
        )

        target_handle = edge.get("targetHandle")
        if target_handle and target_handle.startswith(VAR_PREFIX):
            input_name = target_handle[len(VAR_PREFIX):]
        else:
            input_name = target_handle or "default-input"

        inputs[input_name] = source_value

    return inputs


def resolve_all_inputs(node_id, graph, results):
    """Resolve ALL input values for a join node from upstream results."""
    entry = graph.get(node_id)
    if not entry:
        return {}
    inputs = {}

    upstream_edges = entry["upstream"]
    if not upstream_edges:
        return {}

    for edge in upstream_edges:
        source_result = results.get(edge["source"])
        if not source_result:
            return {}

        source_outputs = source_result.get("outputs", {})
        source_value = (
            source_outputs.get(edge.get("sourceHandle"))
            or source_outputs.get("output")
            or source_outputs.get("result")
            or source_outputs
        )

        target_handle = edge.get("targetHandle")
        if target_handle and target_handle.startswith(VAR_PREFIX):
            input_name = target_handle[len(VAR_PREFIX):]
        else:
            input_name = target_handle or f"branch_{edge['source']}"

        inputs[input_name] = source_value

    return inputs


def is_part_of_branch(node_id, graph):
    """Check if a node is part of a parallel branch (downstream of splitter)."""
    entry = graph.get(node_id)
    if not entry:
        return False

    node_type = entry["node"].get("type")
    if node_type in ("joinNode", "splitterNode"):
        return False

    visited = set()

    def walk_upstream(nid):
        if nid in visited:
            return False
        visited.add(nid)
        e = graph.get(nid)
        if not e:
            return False
        for edge in e["upstream"]:
            src_node = graph.get(edge["source"])
            if not src_node:
                continue
            src_type = src_node["node"].get("type")
            if src_type == "splitterNode":
                return True
            if src_type == "joinNode":
                return False
            if walk_upstream(edge["source"]):
                return True
        return False

    return walk_upstream(node_id)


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

    graph = build_graph(nodes, edges)
    execution_order = topological_sort(start_node_id, graph)
    results = {}
    results_lock = threading.Lock()

    def execute_node(node_id, node, inputs):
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
            results[node_id] = error_result
            if on_node_result:
                on_node_result(error_result)
            return error_result

    def execute_branch_path(start_edges):
        visited = set()

        def walk_and_execute(nid):
            if nid in visited:
                return
            visited.add(nid)
            node = next((n for n in nodes if n["id"] == nid), None)
            if not node:
                return
            node_type = node.get("type")
            if node_type in ("joinNode", "splitterNode"):
                return
            inputs = resolve_inputs(nid, graph, results)
            execute_node(nid, node, inputs)
            entry = graph.get(nid)
            if entry:
                for edge in entry["downstream"]:
                    walk_and_execute(edge["target"])

        for edge in start_edges:
            walk_and_execute(edge["target"])

    def execute_parallel_branches(splitter_node_id):
        splitter_entry = graph.get(splitter_node_id)
        if not splitter_entry:
            return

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

    # First pass: execute nodes in order (joins included when inputs are resolved)
    for node_id in execution_order:
        node = next((n for n in nodes if n["id"] == node_id), None)
        if not node:
            continue

        node_type = node.get("type")
        if is_part_of_branch(node_id, graph):
            continue

        if on_node_start:
            on_node_start(node_id)

        if node_type == "joinNode":
            inputs = resolve_all_inputs(node_id, graph, results)
        else:
            inputs = resolve_inputs(node_id, graph, results)

        execute_node(node_id, node, inputs)

        if node_type == "splitterNode":
            execute_parallel_branches(node_id)

    # Second pass: catch any remaining unexecuted nodes
    for node_id in execution_order:
        if node_id in results:
            continue
        node = next((n for n in nodes if n["id"] == node_id), None)
        if not node:
            continue
        if on_node_start:
            on_node_start(node_id)
        if node.get("type") == "joinNode":
            inputs = resolve_all_inputs(node_id, graph, results)
        else:
            inputs = resolve_inputs(node_id, graph, results)
        execute_node(node_id, node, inputs)

    return results
