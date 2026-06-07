"""
Graph resolver -- flow orchestration engine.

Recursive parallel execution: topological sort walks upstream from a start node.
When it encounters a splitter, the splitter executes FIRST, then spawns threads
for each branch. Each branch thread gets a pre-computed forward list of nodes
(collected by walking downstream from the branch's start node, stopping at
merge joins and splitters). This ensures all nodes in a branch execute.

Join nodes are synchronization points: when multiple branches converge on a join,
only the LAST branch to reach it executes the join (via join_ref_counts).

This naturally handles:
- Merge joins (2+ branches -> same join): counter ensures single execution
- Orphaned branches (1 branch -> join -> downstream): collected forward past join
- Nested splitters: branch thread contains the splitter, which forks sub-branches
- Fire-and-forget branches (no join): independent thread, no coordination needed
"""

from collections import defaultdict
import threading

VAR_PREFIX = "var-"


def build_node_map(nodes):
    """Build a dict mapping node_id -> {node, upstream_edges, downstream_edges}."""
    node_map = {}
    for node in nodes:
        node_map[node["id"]] = {
            "node": node,
            "upstream_edges": [],
            "downstream_edges": [],
        }
    return node_map


def wire_edges(node_map, edges):
    """Populate upstream/downstream edges for each node."""
    for edge in edges:
        src = edge["source"]
        tgt = edge["target"]
        if src in node_map:
            node_map[src]["downstream_edges"].append(edge)
        if tgt in node_map:
            node_map[tgt]["upstream_edges"].append(edge)


def build_input_schemas(node_map):
    """
    Pre-compute input resolution schemas for every node.

    Returns:
        input_schemas: dict mapping node_id -> list of (source_id, source_key, target_key, is_all_inputs_fallback)
    """
    input_schemas = {}

    for nid, entry in node_map.items():
        schemas = []

        for edge in entry["upstream_edges"]:
            source_id = edge["source"]
            source_handle = edge.get("sourceHandle")

            target_handle = edge.get("targetHandle", "")
            if target_handle and target_handle.startswith(VAR_PREFIX):
                target_key = target_handle[len(VAR_PREFIX):]
            else:
                target_key = target_handle or "default-input"

            is_all_inputs_fallback = False
            schemas.append((source_id, source_handle, target_key, is_all_inputs_fallback))

        if entry["node"].get("type") == "joinNode":
            for edge in entry["upstream_edges"]:
                source_id = edge["source"]
                already_has = any(s[0] == source_id and not s[3] for s in schemas)
                if not already_has:
                    schemas.append((source_id, None, f"branch_{source_id}", True))

        input_schemas[nid] = schemas

    return input_schemas


def topological_sort_of_set(node_ids, node_map):
    """
    Topological sort an arbitrary set of node IDs using Kahn's algorithm.
    Returns them in dependency-first order.
    """
    from collections import deque

    node_ids_set = set(node_ids)

    in_degree = {}
    for nid in node_ids_set:
        in_degree[nid] = 0

    for nid in node_ids_set:
        entry = node_map.get(nid)
        if entry:
            for edge in entry["upstream_edges"]:
                if edge["source"] in node_ids_set:
                    in_degree[nid] = in_degree.get(nid, 0) + 1

    queue = deque(nid for nid, deg in in_degree.items() if deg == 0)
    order = []

    while queue:
        nid = queue.popleft()
        order.append(nid)

        entry = node_map.get(nid)
        if entry:
            for edge in entry["downstream_edges"]:
                tgt = edge["target"]
                if tgt in node_ids_set:
                    in_degree[tgt] -= 1
                    if in_degree[tgt] == 0:
                        queue.append(tgt)

    return order


def topological_sort_upstream(start_node_id, node_map, stop_at_nodes=None):
    """
    Topological sort walking upstream from start_node_id.
    Returns nodes in execution order (upstream first).

    If stop_at_nodes is provided, those nodes act as boundaries:
    - They ARE included in the returned order
    - Their upstream dependencies ARE still traversed (we need to find
      nodes before the splitter too)
    However, stop_at_nodes are processed immediately (without stack-based
    postpone) to maintain correct ordering.
    """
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
                if dep_id in visited:
                    continue
                if stop_at_nodes and dep_id in stop_at_nodes:
                    # Include the stop node but mark it processed immediately
                    # (without the stack postpone mechanic) so it appears
                    # before the current node in the order
                    if dep_id not in visited:
                        visited.add(dep_id)
                        order.append(dep_id)
                    # Still traverse the stop node's own upstream deps
                    # so nodes like 'a' (before splitter 'b') are found
                    sub_entry = node_map.get(dep_id)
                    if sub_entry:
                        for sub_edge in reversed(sub_entry["upstream_edges"]):
                            sub_dep = sub_edge["source"]
                            if sub_dep not in visited and not (stop_at_nodes and sub_dep in stop_at_nodes):
                                stack.append((sub_dep, False))
                    continue
                stack.append((dep_id, False))

    return order


def resolve_inputs_fast(node_id, input_schemas, results, results_lock):
    """
    Fast input resolution using pre-computed schemas.
    Thread-safe: reads results dict while holding the lock.
    """
    schemas = input_schemas.get(node_id)
    if not schemas:
        return {}

    inputs = {}

    with results_lock:
        for source_id, source_key, target_key, is_fallback in schemas:
            source_result = results.get(source_id)
            if not source_result:
                continue

            source_outputs = source_result.get("outputs", {})
            if source_key is not None:
                value = source_outputs.get(source_key)
                if value is None and not is_fallback:
                    value = (
                        source_outputs.get("output")
                        or source_outputs.get("result")
                    )
            else:
                value = source_outputs

            if value is not None:
                inputs[target_key] = value

    return inputs


def _identify_splitters_and_joins(node_map):
    """Return (splitter_nodes, join_nodes) sets."""
    splitter_nodes = set()
    join_nodes = set()
    for nid, entry in node_map.items():
        ntype = entry["node"].get("type")
        if ntype == "splitterNode":
            splitter_nodes.add(nid)
        elif ntype == "joinNode":
            join_nodes.add(nid)
    return splitter_nodes, join_nodes


def run_flow(start_node_id, nodes, edges, options=None, callbacks=None):
    """
    Run the flow starting from a terminal node.

    The parent plan walks upstream from the terminal. When it hits a splitter:
      1. Execute the splitter (so outputs are available to branches)
      2. Collect each branch's nodes via forward traversal
      3. Spawn a thread for each branch's node list

    Branch threads execute their pre-collected node lists forward.
    Joins are synchronized via counters + Events.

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

    # Build data structures
    node_map = build_node_map(nodes)
    wire_edges(node_map, edges)
    input_schemas = build_input_schemas(node_map)
    splitter_nodes, join_nodes = _identify_splitters_and_joins(node_map)

    # Pre-compute join reference counts (how many unique upstream sources feed each join)
    join_ref_counts = {}
    for nid, entry in node_map.items():
        if entry["node"].get("type") == "joinNode":
            upstream_sources = set()
            for edge in entry["upstream_edges"]:
                upstream_sources.add(edge["source"])
            join_ref_counts[nid] = len(upstream_sources)

    results = {}
    results_lock = threading.Lock()

    # Per-join synchronization
    join_done_events = {}
    join_current_counts = {}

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

    def collect_branch_nodes(start_id, exclude_splitters=None):
        """
        Walk forward from start_id, collecting all nodes in this branch.

        Rules:
        - Stop at merge joins (ref_count > 1) -- parent plan handles them.
        - Include orphaned joins (ref_count <= 1) and continue downstream.
        - Include splitters but do NOT traverse downstream of them --
          the branch thread's execution loop handles splitters by forking sub-branches.
        - Do NOT include any node in exclude_splitters.

        Returns:
            list of node IDs in topological (dependency-first) order
        """
        from collections import deque

        reachable = set()
        queue = deque([start_id])

        while queue:
            nid = queue.popleft()
            if nid in reachable:
                continue
            reachable.add(nid)

            entry = node_map.get(nid)
            if not entry:
                continue
            ntype = entry["node"].get("type")

            if ntype == "joinNode":
                # Include join nodes and continue downstream.
                # Merge joins use counter sync to ensure single execution.
                for edge in entry["downstream_edges"]:
                    tgt = edge["target"]
                    if tgt not in reachable:
                        queue.append(tgt)
                continue

            if ntype == "splitterNode":
                # Include the splitter but don't traverse downstream --
                # the branch thread will handle its sub-branches when it hits this node
                continue

            # Regular node: traverse downstream
            for edge in entry["downstream_edges"]:
                tgt = edge["target"]
                if tgt not in reachable:
                    queue.append(tgt)

        # Exclude splitters that we already handled upstream
        if exclude_splitters:
            reachable -= exclude_splitters

        return topological_sort_of_set(reachable, node_map)

    def run_branch(nodes_list, exclude_splitters=None):
        """
        Execute a pre-collected list of nodes in order (forward).
        Handles nested splitters recursively by collecting and spawning sub-branches.
        """
        if exclude_splitters is None:
            exclude_splitters = set()

        for nid in nodes_list:
            if nid in results:
                continue

            entry = node_map.get(nid)
            if not entry:
                continue
            node = entry["node"]
            ntype = node.get("type")

            if ntype == "splitterNode":
                # --- Execute splitter ---
                inputs = resolve_inputs_fast(nid, input_schemas, results, results_lock)
                execute_node(nid, node, inputs)

                # --- Collect and spawn sub-branches ---
                new_exclude = exclude_splitters | {nid}
                sub_threads = []
                for edge in entry["downstream_edges"]:
                    sub_nodes = collect_branch_nodes(edge["target"], new_exclude)
                    if sub_nodes:
                        t = threading.Thread(
                            target=run_branch,
                            args=(sub_nodes, new_exclude),
                            daemon=True,
                        )
                        t.start()
                        sub_threads.append(t)

                for t in sub_threads:
                    t.join()

            elif ntype == "joinNode":
                ref_count = join_ref_counts.get(nid, 0)

                if ref_count > 1:
                    # Merge join: coordinate via counter + Event
                    with results_lock:
                        if nid not in join_current_counts:
                            join_current_counts[nid] = 0
                            join_done_events[nid] = threading.Event()
                        join_current_counts[nid] += 1
                        if join_current_counts[nid] >= ref_count:
                            join_done_events[nid].set()

                    # Wait for all branches to reach this join
                    join_done_events[nid].wait()

                    # Only the last thread executes the join
                    with results_lock:
                        if join_current_counts.get(nid, 0) > ref_count:
                            continue
                        join_current_counts[nid] = ref_count + 1

                    inputs = resolve_inputs_fast(nid, input_schemas, results, results_lock)
                    execute_node(nid, node, inputs)

                else:
                    # Single-source join: execute normally
                    inputs = resolve_inputs_fast(nid, input_schemas, results, results_lock)
                    execute_node(nid, node, inputs)

            else:
                # Regular node
                inputs = resolve_inputs_fast(nid, input_schemas, results, results_lock)
                execute_node(nid, node, inputs)

        # --- Parent plan execution ---
    # Compute all branch-internal nodes (handled by branch threads).
    branch_nodes_set = set()
    for sid in splitter_nodes:
        entry = node_map.get(sid)
        if entry:
            for edge in entry["downstream_edges"]:
                branch_subnodes = collect_branch_nodes(edge["target"], {sid})
                branch_nodes_set.update(branch_subnodes)

    # Walk upstream without any exclusions, then filter out branch-internal nodes
    all_upstream = topological_sort_upstream(start_node_id, node_map)
    parent_order = [nid for nid in all_upstream if nid not in branch_nodes_set]

    for node_id in parent_order:
        if node_id in results:
            continue

        entry = node_map.get(node_id)
        if not entry:
            continue
        node = entry["node"]
        ntype = node.get("type")

        if ntype == "splitterNode":
            # --- Execute splitter ---
            inputs = resolve_inputs_fast(node_id, input_schemas, results, results_lock)
            execute_node(node_id, node, inputs)

            # --- Collect and spawn branches ---
            exclude = {node_id}
            branch_threads = []
            for edge in entry["downstream_edges"]:
                branch_nodes = collect_branch_nodes(edge["target"], exclude)
                if branch_nodes:
                    t = threading.Thread(
                        target=run_branch,
                        args=(branch_nodes, exclude),
                        daemon=True,
                    )
                    t.start()
                    branch_threads.append(t)

            for t in branch_threads:
                t.join()

        elif ntype == "joinNode":
            ref_count = join_ref_counts.get(node_id, 0)

            if ref_count > 1:
                with results_lock:
                    if node_id not in join_current_counts:
                        join_current_counts[node_id] = 0
                        join_done_events[node_id] = threading.Event()
                    join_current_counts[node_id] += 1
                    if join_current_counts[node_id] >= ref_count:
                        join_done_events[node_id].set()

                join_done_events[node_id].wait()

                with results_lock:
                    if join_current_counts.get(node_id, 0) > ref_count:
                        continue
                    join_current_counts[node_id] = ref_count + 1

                inputs = resolve_inputs_fast(node_id, input_schemas, results, results_lock)
                execute_node(node_id, node, inputs)

            else:
                inputs = resolve_inputs_fast(node_id, input_schemas, results, results_lock)
                execute_node(node_id, node, inputs)

        else:
            # Regular node
            inputs = resolve_inputs_fast(node_id, input_schemas, results, results_lock)
            execute_node(node_id, node, inputs)

    return results