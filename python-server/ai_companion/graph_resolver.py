"""
Graph resolver — flow orchestration engine.

Handles:
- Topological sorting (upstream-first)
- Input resolution (wire values from upstream node outputs)
- Splitter parallel branch execution (via threads)
- Join node merging (waits for all upstream branches)

Design optimizations:
1. node_map provides O(1) node lookups with upstream/downstream edges pre-wired
2. branch_tree pre-computes the complete branch topology: splitter → branches → join
3. Thread coordination: branch threads are self-contained, eliminating the need
   for the main thread to traverse every node in a branch to check completion
4. Fire-and-forget branches (no join) run in their own threads with results
   stored directly in the shared results dict — no extra traversal needed
5. No "safety net" loop — the execution order only processes non-branch nodes
"""

from collections import defaultdict
import threading

VAR_PREFIX = "var-"


def build_node_map(nodes):
    """
    Build a dict mapping node_id -> {node, upstream_edges, downstream_edges}.
    O(n) build time, O(1) lookups.
    """
    node_map = {}
    for node in nodes:
        node_map[node["id"]] = {
            "node": node,
            "upstream_edges": [],
            "downstream_edges": [],
        }
    return node_map


def wire_edges(node_map, edges):
    """Populate upstream/downstream edges for each node. O(e) time."""
    for edge in edges:
        src = edge["source"]
        tgt = edge["target"]
        if src in node_map:
            node_map[src]["downstream_edges"].append(edge)
        if tgt in node_map:
            node_map[tgt]["upstream_edges"].append(edge)


def build_branch_tree(node_map):
    """
    Pre-compute the full branch topology of the flow.

    Returns:
        branch_tree: dict
            splitter_node_id -> {
                "branches": [
                    {
                        "handle": str,          # sourceHandle from splitter
                        "edges": [edge, ...],    # direct splitter output edges
                        "nodes": set(),          # all nodes in this branch (excl. splitter & join)
                        "join_node_id": str|None,# the join node at the end, if any
                    },
                    ...
                ]
            }
        node_to_branch: dict
            node_id -> branch_entry (the branch this node belongs to)
        splitter_nodes: set of splitter node IDs
        join_nodes: set of join node IDs

    This replaces the old flat _branch_nodes set with structured data
    that allows O(1) lookups and direct thread coordination at join points.
    """
    branch_tree = {}
    node_to_branch = {}
    splitter_nodes = set()
    join_nodes = set()

    # Identify splitters and joins
    for nid, entry in node_map.items():
        ntype = entry["node"].get("type")
        if ntype == "splitterNode":
            splitter_nodes.add(nid)
        elif ntype == "joinNode":
            join_nodes.add(nid)

    for splitter_id in splitter_nodes:
        splitter_entry = node_map[splitter_id]

        # Group downstream edges by sourceHandle
        branches_by_handle = defaultdict(list)
        for edge in splitter_entry["downstream_edges"]:
            handle = edge.get("sourceHandle", "default")
            branches_by_handle[handle].append(edge)

        branch_entries = []
        for handle, edges in branches_by_handle.items():
            branch_nodes = set()
            join_node_id = None
            queue = [edge["target"] for edge in edges]
            visited = set()

            while queue:
                curr = queue.pop(0)
                if curr in visited:
                    continue
                visited.add(curr)

                if curr in join_nodes:
                    join_node_id = curr
                    continue

                if curr in splitter_nodes:
                    branch_nodes.add(curr)
                    sub_entry = node_map.get(curr)
                    if sub_entry:
                        for sub_edge in sub_entry["downstream_edges"]:
                            if sub_edge["target"] not in visited:
                                queue.append(sub_edge["target"])
                    continue

                branch_nodes.add(curr)
                entry = node_map.get(curr)
                if entry:
                    for down_edge in entry["downstream_edges"]:
                        tgt = down_edge["target"]
                        if tgt not in visited:
                            queue.append(tgt)

            branch_entry = {
                "handle": handle,
                "edges": edges,
                "nodes": branch_nodes,
                "join_node_id": join_node_id,
            }
            branch_entries.append(branch_entry)

            for bnid in branch_nodes:
                node_to_branch[bnid] = branch_entry

        branch_tree[splitter_id] = {
            "branches": branch_entries,
        }

    return branch_tree, node_to_branch, splitter_nodes, join_nodes


def topological_sort(start_node_id, node_map):
    """Return node IDs in execution order (upstream first). Iterative DFS. O(n) time."""
    visited = set()
    order = []
    stack = [(start_node_id, False)]

    while stack:
        node_id, processed = stack.pop()
        if processed:
            order.append(node_id)
            continue
        if node_id in visited:
            continue
        visited.add(node_id)
        stack.append((node_id, True))
        entry = node_map.get(node_id)
        if entry:
            for edge in reversed(entry["upstream_edges"]):
                dep_id = edge["source"]
                if dep_id not in visited:
                    stack.append((dep_id, False))
    return order


def resolve_inputs(node_id, node_map, results, all_inputs=False):
    """
    Resolve input values for a node from upstream execution results.
    If all_inputs is True (join node), include all source outputs.
    """
    entry = node_map.get(node_id)
    if not entry:
        return {}
    inputs = {}

    for edge in entry["upstream_edges"]:
        source_result = results.get(edge["source"])
        if not source_result:
            continue

        source_outputs = source_result.get("outputs", {})
        source_value = (
            source_outputs.get(edge.get("sourceHandle"))
            or source_outputs.get("output")
            or source_outputs.get("result")
        )
        if all_inputs and source_value is None:
            source_value = source_outputs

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
    Synchronous; designed to run in a background thread.

    Key optimization: parallel branches run in their own threads and store results
    directly in the shared results dict. When all branch threads complete
    (via thread.join()), the join node (if any) can read its inputs from results
    without any additional traversal of branch nodes.

    For fire-and-forget branches (no join), results are similarly stored in the
    shared dict — the main thread never needs to visit those nodes.

    Args:
        start_node_id: The ID of the terminal node to start from
        nodes: List of node dicts
        edges: List of edge dicts
        options: dict with 'cache', 'skip_map' keys
        callbacks: dict with 'on_node_start', 'on_node_result', 'on_node_stdout'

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

    # --- Build the optimized data structures once ---
    node_map = build_node_map(nodes)
    wire_edges(node_map, edges)
    branch_tree, node_to_branch, splitter_nodes, join_nodes = build_branch_tree(node_map)
    execution_order = topological_sort(start_node_id, node_map)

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

    def execute_branch_nodes(branch_entry):
        """
        Execute all nodes in a single parallel branch, then return.

        This is the core of the optimization: each branch is a self-contained
        unit of work that runs in its own thread. It walks the branch's nodes
        (using the pre-computed branch_entry from the branch_tree), executes
        them, and stores results in the shared dict.

        The key insight: since results are stored in a shared dict with a lock,
        the main thread (or a join node executor) can read any branch node's
        result by its ID without needing to traverse the branch. The
        thread.join() in execute_parallel_branches ensures all branch results
        are available when the main thread continues.

        For fire-and-forget branches with no join_node_id, the results are
        still available in the shared dict — the system never needs to walk
        branch nodes from the main thread.
        """
        # We use the pre-computed node set from the branch entry
        # to know exactly which nodes belong to this branch
        stack = [edge["target"] for edge in branch_entry["edges"]]
        visited = set()

        while stack:
            nid = stack.pop()
            if nid in visited or nid in results:
                continue
            visited.add(nid)

            entry = node_map.get(nid)
            if not entry:
                continue
            node = entry["node"]
            ntype = node.get("type")

            # Skip boundary nodes — they're handled by the main thread
            if ntype in ("joinNode", "splitterNode"):
                continue

            inputs = resolve_inputs(nid, node_map, results)
            execute_node(nid, node, inputs)

            # Add downstream nodes to stack if they belong to this branch
            for down_edge in entry["downstream_edges"]:
                tgt = down_edge["target"]
                if tgt in branch_entry["nodes"] and tgt not in visited:
                    stack.append(tgt)

    def execute_parallel_branches(splitter_node_id):
        """
        Execute all parallel branches of a splitter.
        Each branch runs in its own thread. The main thread waits for all
        branches to complete via thread.join(), then continues.

        After the threads complete, all branch node results are available
        in the shared results dict. No additional traversal is needed.

        For fire-and-forget branches (no join), the threads still run to
        completion and results are stored. The main thread never needs
        to visit those nodes individually.
        """
        tree = branch_tree.get(splitter_node_id)
        if not tree:
            return

        branch_entries = tree["branches"]
        threads = []

        for branch_entry in branch_entries:
            t = threading.Thread(
                target=execute_branch_nodes,
                args=(branch_entry,),
                daemon=True,
            )
            t.start()
            threads.append(t)

        for t in threads:
            t.join()

    # --- Main execution loop ---
    # Only processes non-branch nodes. Branch nodes are handled by
    # execute_branch_nodes (via execute_parallel_branches).
    # No "safety net" pass needed because all nodes are accounted for.

    for node_id in execution_order:
        if node_id in results:
            continue

        # Skip branch nodes — they run in their own threads
        if node_id in node_to_branch:
            continue

        entry = node_map.get(node_id)
        if not entry:
            continue

        node = entry["node"]
        if not node:
            continue

        if on_node_start:
            on_node_start(node_id)

        if node_id in join_nodes:
            inputs = resolve_inputs(node_id, node_map, results, all_inputs=True)
        else:
            inputs = resolve_inputs(node_id, node_map, results)

        execute_node(node_id, node, inputs)

        if node_id in splitter_nodes:
            execute_parallel_branches(node_id)

    return results