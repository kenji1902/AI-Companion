"""
Graph resolver — flow orchestration engine.

Handles:
- Topological sorting (upstream-first)
- Input resolution (wire values from upstream node outputs)
- Splitter parallel branch execution (via threads)
- Join node merging (waits for all upstream branches)

Design optimizations:
1. node_map provides O(1) node lookups with upstream/downstream edges pre-wired
2. branch_tree pre-computes the complete branch topology: splitter -> branches -> join
3. Thread coordination: branch threads are self-contained, eliminating the need
   for the main thread to traverse every node in a branch to check completion
4. Fire-and-forget branches (no join) run in their own threads with results
   stored directly in the shared results dict -- no extra traversal needed
5. No "safety net" loop -- the execution order only processes non-branch nodes

Orphaned branch fix:
- build_branch_tree: no longer stops traversal at joins; continues past them downstream.
  Join nodes are added to the branch's nodes set so the branch thread can execute them.
  Merge-point joins (referenced by multiple branches) are still coordinated via Events.
- execute_branch_nodes: no longer skips join/splitter nodes; executes them normally.
  Orphaned joins (only one branch feeds them) are handled entirely by the branch thread.
- build_execution_plan / _build_plan_from_order: builds an all_branch_nodes set from all
  branch entries. Nodes in this set are NOT added as separate plan steps.
- execute_parallel_branches: only sets up Event-based coordination for merge-point joins.
"""

from collections import defaultdict
import threading
import hashlib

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


def build_input_schemas(node_map):
    """
    Pre-compute input resolution schemas for every node.

    For each node, produce a list of (source_id, source_key, target_key, is_all_inputs_fallback)
    tuples. This eliminates iterating over edges and doing key lookups at runtime.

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

        # For join nodes, also add fallback entries for upstreams without specific matches
        if entry["node"].get("type") == "joinNode":
            for edge in entry["upstream_edges"]:
                source_id = edge["source"]
                already_has = any(s[0] == source_id and not s[3] for s in schemas)
                if not already_has:
                    schemas.append((source_id, None, f"branch_{source_id}", True))

        input_schemas[nid] = schemas

    return input_schemas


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
                        "nodes": set(),          # all nodes in this branch (incl. joins, excl. splitter)
                        "join_node_id": str|None,# the first join encountered in this branch path
                        "join_nodes_encountered": [str, ...], # all join IDs in this branch path
                    },
                    ...
                ]
            }
        node_to_branch: dict
            node_id -> branch_entry (the branch this node belongs to)
        splitter_nodes: set of splitter node IDs
        join_nodes: set of join node IDs

    Orphaned branch fix: traversal no longer stops at joins -- it continues past them
    downstream, so nodes like "transform After join" (downstream of an orphaned join
    with only one branch feeding it) are included in the branch's nodes set.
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
        # First pass: build basic branch nodes (stop at joins)
        for handle, edges in branches_by_handle.items():
            branch_nodes = set()
            join_node_id = None
            join_nodes_encountered = []
            queue = [edge["target"] for edge in edges]
            visited = set()

            while queue:
                curr = queue.pop(0)
                if curr in visited:
                    continue
                visited.add(curr)

                if curr in join_nodes:
                    join_nodes_encountered.append(curr)
                    if join_node_id is None:
                        join_node_id = curr
                    # Don't traverse past joins in first pass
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
                "join_nodes_encountered": join_nodes_encountered,
            }
            branch_entries.append(branch_entry)

            for bnid in branch_nodes:
                node_to_branch[bnid] = branch_entry

        # Second pass: for orphaned joins (referenced by only one branch in this splitter),
        # extend the branch to include the join and everything downstream of it.
        local_join_ref_counts = defaultdict(int)
        for be in branch_entries:
            jid = be["join_node_id"]
            if jid:
                local_join_ref_counts[jid] += 1

        for be in branch_entries:
            jid = be["join_node_id"]
            if jid and local_join_ref_counts.get(jid, 0) == 1:
                # Orphaned join: extend this branch to include the join and downstream
                be["nodes"].add(jid)
                # Traverse downstream from the join
                queue = []
                entry = node_map.get(jid)
                if entry:
                    for down_edge in entry["downstream_edges"]:
                        tgt = down_edge["target"]
                        if tgt not in be["nodes"]:
                            queue.append(tgt)
                visited = set(be["nodes"])
                while queue:
                    curr = queue.pop(0)
                    if curr in visited:
                        continue
                    visited.add(curr)
                    if curr in splitter_nodes or curr in join_nodes:
                        be["nodes"].add(curr)
                        sub_entry = node_map.get(curr)
                        if sub_entry:
                            for down_edge in sub_entry["downstream_edges"]:
                                tgt = down_edge["target"]
                                if tgt not in visited:
                                    queue.append(tgt)
                        continue
                    be["nodes"].add(curr)
                    entry = node_map.get(curr)
                    if entry:
                        for down_edge in entry["downstream_edges"]:
                            tgt = down_edge["target"]
                            if tgt not in visited:
                                queue.append(tgt)
                # Re-register nodes to branch mapping
                for bnid in be["nodes"]:
                    node_to_branch[bnid] = be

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


def resolve_inputs_fast(node_id, input_schemas, results):
    """
    Fast input resolution using pre-computed schemas.

    Instead of iterating edges and doing conditional key lookups at runtime,
    this uses the pre-computed list of (source_id, source_key, target_key, is_fallback).
    """
    schemas = input_schemas.get(node_id)
    if not schemas:
        return {}

    inputs = {}

    for source_id, source_key, target_key, is_fallback in schemas:
        source_result = results.get(source_id)
        if not source_result:
            continue

        source_outputs = source_result.get("outputs", {})
        if source_key is not None:
            # Try the specific key first
            value = source_outputs.get(source_key)
            # Fallback chain for specific keys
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


def build_execution_plan(start_node_id, nodes, edges, node_map=None, branch_tree=None,
                         node_to_branch=None, splitter_nodes=None, join_nodes=None,
                         input_schemas=None):
    """
    Build a complete execution plan from the flow definition.

    The execution plan is a flat list of "steps" that can be executed sequentially
    without any graph traversal at runtime. Each step is either:
      - {"type": "node", "node_id": str, ...}  -- execute a single node
      - {"type": "parallel_branches", "splitter_id": str, "branches": [...]}  -- fork/join

    This is the "cached plan" optimization: you can serialize and cache this plan
    so that repeated runs of the same flow skip topological_sort entirely.

    Returns:
        plan: list of step dicts
        plan_hash: a hash of the input state (useful for cache invalidation)
    """
    # Build structures if not provided
    if node_map is None:
        node_map = build_node_map(nodes)
        wire_edges(node_map, edges)

    if branch_tree is None or node_to_branch is None or splitter_nodes is None or join_nodes is None:
        branch_tree, node_to_branch, splitter_nodes, join_nodes = build_branch_tree(node_map)

    order = topological_sort(start_node_id, node_map)

    # Build a set of all nodes that belong to any branch (including orphaned join downstream nodes)
    all_branch_nodes = set()
    for tree in branch_tree.values():
        for branch_entry in tree["branches"]:
            all_branch_nodes.update(branch_entry["nodes"])

    # Build a flat plan
    plan = []

    for node_id in order:
        if node_id in splitter_nodes:
            # Schedule the splitter itself first
            plan.append({
                "type": "node",
                "node_id": node_id,
            })
            # Then schedule its parallel branches
            tree = branch_tree.get(node_id)
            if tree:
                branches_plan = []
                for branch_entry in tree["branches"]:
                    branches_plan.append({
                        "handle": branch_entry["handle"],
                        "nodes": list(branch_entry["nodes"]),
                        "join_node_id": branch_entry["join_node_id"],
                    })
                plan.append({
                    "type": "parallel_branches",
                    "splitter_id": node_id,
                    "branches": branches_plan,
                })
        elif node_id not in all_branch_nodes:
            plan.append({
                "type": "node",
                "node_id": node_id,
            })

    # Hash for caching
    plan_hash = hashlib.md5(
        str(sorted([n["id"] for n in nodes]) + sorted([f"{e['source']}->{e['target']}" for e in edges])).encode()
    ).hexdigest()

    return plan, plan_hash


def run_flow(start_node_id, nodes, edges, options=None, callbacks=None):
    """
    Run the flow starting from a terminal node.
    Walks upstream, executes nodes in order, handles parallel branches and joins.
    Synchronous; designed to run in a background thread.

    Optimizations:
    - Pre-built node_map, branch_tree, and input_schemas eliminate runtime traversals
    - threading.Event at join points enables true fire-and-forget branch execution
    - Execution plan can be cached externally for repeated runs

    Args:
        start_node_id: The ID of the terminal node to start from
        nodes: List of node dicts
        edges: List of edge dicts
        options: dict with 'cache', 'skip_map' keys,
                 'plan' -- optional pre-built execution plan (from build_execution_plan)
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
    input_schemas = build_input_schemas(node_map)
    branch_tree, node_to_branch, splitter_nodes, join_nodes = build_branch_tree(node_map)

    # Use cached plan if provided, otherwise build it
    plan = options.get("plan")
    if plan is None:
        plan, _ = build_execution_plan(
            start_node_id, nodes, edges,
            node_map=node_map,
            branch_tree=branch_tree,
            node_to_branch=node_to_branch,
            splitter_nodes=splitter_nodes,
            join_nodes=join_nodes,
            input_schemas=input_schemas,
        )

    results = {}
    results_lock = threading.Lock()

    # Event-based coordination at join points
    join_branch_counters = {}
    join_completed_events = {}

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
        Execute all nodes in a single parallel branch, then signal completion.

        Uses pre-computed input_schemas for O(1) input resolution.
        When the branch finishes and converges at a join, it decrements the
        join's branch counter. The LAST branch to finish sets the Event,
        which signals the main thread (or join executor) that all branches
        are complete.

        For fire-and-forget branches (no join), completion is implicit --
        results are in the shared dict, no event needed.

        Fix: Join and splitter nodes in the branch are now executed normally
        instead of being skipped. Previously, orphaned join downstream nodes
        wouldn't execute because the join itself was skipped.
        """
        stack = [edge["target"] for edge in branch_entry["edges"]]
        visited = set()
        join_id = branch_entry.get("join_node_id")
        join_nodes_encountered = branch_entry.get("join_nodes_encountered", [])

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

            if ntype == "joinNode":
                # Only execute this join if it's in the branch's nodes set
                # (orphaned joins -- only one branch feeds them).
                # Merge-point joins handled by main plan.
                if nid in branch_entry["nodes"] and nid not in results:
                    inputs = resolve_inputs_fast(nid, input_schemas, results)
                    execute_node(nid, node, inputs)

                # Still traverse downstream to handle orphaned branch nodes
                for down_edge in entry["downstream_edges"]:
                    tgt = down_edge["target"]
                    if tgt in branch_entry["nodes"] and tgt not in visited:
                        stack.append(tgt)
                continue

            if ntype == "splitterNode":
                # Execute the nested splitter normally
                inputs = resolve_inputs_fast(nid, input_schemas, results)
                execute_node(nid, node, inputs)
                for down_edge in entry["downstream_edges"]:
                    tgt = down_edge["target"]
                    if tgt in branch_entry["nodes"] and tgt not in visited:
                        stack.append(tgt)
                continue

            # Normal node execution with fast input resolution
            inputs = resolve_inputs_fast(nid, input_schemas, results)
            execute_node(nid, node, inputs)

            for down_edge in entry["downstream_edges"]:
                tgt = down_edge["target"]
                if tgt in branch_entry["nodes"] and tgt not in visited:
                    stack.append(tgt)

        # Signal completion at the join point if this branch converges at one
        if join_id:
            with results_lock:
                join_branch_counters[join_id] -= 1
                if join_branch_counters[join_id] <= 0:
                    join_completed_events[join_id].set()

    def execute_parallel_branches(splitter_node_id):
        """
        Execute all parallel branches of a splitter using Event-based coordination.

        Instead of waiting for all threads with thread.join() (which blocks
        the main thread), each branch decrements a shared counter when done.
        The LAST branch to finish sets a threading.Event.

        The main thread can either:
        - Wait on the Event (join-based branches)
        - Continue immediately (fire-and-forget branches with no downstream deps)

        Fix: Orphaned branches (where a join has only one branch feeding it)
        are handled entirely by the branch thread, including execution of the
        join node itself and any downstream nodes. The main plan only
        coordinates merge-point joins referenced by multiple branches.
        """
        tree = branch_tree.get(splitter_node_id)
        if not tree:
            return

        branch_entries = tree["branches"]
        threads = []
        has_join_branch = False

        # Determine which joins are merge points (referenced by multiple branch entries)
        # vs orphaned joins (referenced by only one branch)
        join_ref_counts = {}
        for tree_entry in branch_tree.values():
            for branch_entry in tree_entry["branches"]:
                join_id = branch_entry.get("join_node_id")
                if join_id:
                    join_ref_counts[join_id] = join_ref_counts.get(join_id, 0) + 1

        # Initialize counters for Event-based coordination
        for branch_entry in branch_entries:
            join_id = branch_entry.get("join_node_id")
            if join_id and join_ref_counts.get(join_id, 0) > 1:
                with results_lock:
                    if join_id not in join_branch_counters:
                        join_branch_counters[join_id] = 0
                        join_completed_events[join_id] = threading.Event()
                    join_branch_counters[join_id] += 1
                has_join_branch = True

        for branch_entry in branch_entries:
            t = threading.Thread(
                target=execute_branch_nodes,
                args=(branch_entry,),
                daemon=True,
            )
            t.start()
            threads.append(t)

        # Wait for completion
        if has_join_branch:
            for branch_entry in branch_entries:
                join_id = branch_entry.get("join_node_id")
                if join_id and join_ref_counts.get(join_id, 0) > 1:
                    join_completed_events[join_id].wait()
        else:
            for t in threads:
                t.join()

    # --- Execute the plan ---
    for step in plan:
        step_type = step["type"]

        if step_type == "node":
            node_id = step["node_id"]
            if node_id in results:
                continue

            entry = node_map.get(node_id)
            if not entry:
                continue
            node = entry["node"]

            if on_node_start:
                on_node_start(node_id)

            if node_id in join_nodes:
                event = join_completed_events.get(node_id)
                if event:
                    event.wait()

            inputs = resolve_inputs_fast(node_id, input_schemas, results)
            execute_node(node_id, node, inputs)

        elif step_type == "parallel_branches":
            execute_parallel_branches(step["splitter_id"])

    return results
