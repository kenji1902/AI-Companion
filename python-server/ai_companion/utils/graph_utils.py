"""
Graph utility functions for downstream flow execution.

Separate from graph_resolver.py to keep concerns clean:
- graph_resolver.py: topological sort (upstream-first), execution engine, branch management
- graph_utils.py: reachability analysis (find all nodes that should run from a start point)
"""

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

def find_upstream_nodes(start_node_id, node_map):
    """
    Walk upstream from a node to find all its dependencies.

    Args:
        start_node_id: The node to start from
        node_map: dict from build_node_map()

    Returns:
        set of node IDs that are upstream of (dependencies of) the start node
    """
    upstream = set()
    stack = [start_node_id]
    while stack:
        nid = stack.pop()
        if nid in upstream:
            continue
        upstream.add(nid)
        entry = node_map.get(nid)
        if entry:
            for edge in entry["upstream_edges"]:
                if edge["source"] not in upstream:
                    stack.append(edge["source"])
    return upstream


def find_downstream_nodes(start_node_id, node_map):
    """
    Walk downstream from a node to find all nodes it feeds into.

    Args:
        start_node_id: The node to start from
        node_map: dict from build_node_map()

    Returns:
        set of node IDs that are downstream of the start node
    """
    reachable = set()
    stack = [start_node_id]

    while stack:
        nid = stack.pop()
        if nid in reachable:
            continue
        reachable.add(nid)
        entry = node_map.get(nid)
        if entry:
            for edge in entry["downstream_edges"]:
                tgt = edge["target"]
                if tgt not in reachable:
                    stack.append(tgt)
    return reachable


def find_all_reachable_nodes(start_node_id, node_map, exclude_start=False):
    """
    Find ALL nodes that should execute when running from start_node_id.

    Strategy:
    1. Walk upstream from start node to find all dependencies
    2. Find the roots (earliest upstream nodes with no upstream of their own)
    3. From each root, walk downstream to discover everything reachable

    If exclude_start=True, the start_node_id itself is excluded from results.

    This captures orphaned branches that split off but don't reconnect
    to the main path downstream of the start node.

    Example:
        start → transform1 → splitter → transform2 → output1
                                    └──→ transform3 → output2
        If you click splitter:
        - Upstream finds: start, transform1
        - Roots: start
        - Downstream from start: start → transform1 → splitter → transform2 → output1
                                                              └──→ transform3 → output2
        Both output1 and output2 run, even though output2 branches off.

    Args:
        start_node_id: The node clicked by the user
        node_map: dict from build_node_map()
        exclude_start: If True, exclude start_node_id from the result

    Returns:
        set of node IDs that should be executed when running from start_node_id
    """
    # Step 1: Walk upstream from start to find all dependencies
    upstream = find_upstream_nodes(start_node_id, node_map)

    # Step 2: Find roots (nodes with no upstream edges)
    roots = {nid for nid in upstream
             if not node_map.get(nid, {}).get("upstream_edges", [])}

    # Step 3: From each root, walk downstream to discover everything
    all_nodes = set()
    stack = list(roots)
    while stack:
        nid = stack.pop()
        if nid in all_nodes:
            continue
        all_nodes.add(nid)
        entry = node_map.get(nid)
        if entry:
            for edge in entry["downstream_edges"]:
                tgt = edge["target"]
                if tgt not in all_nodes:
                    stack.append(tgt)

    if exclude_start:
        all_nodes.discard(start_node_id)

    return all_nodes


def get_execution_order(start_node_id, node_map):
    """
    Full execution order for running a pipeline from a start node.

    Finds all reachable nodes (upstream deps + everything downstream of roots),
    then returns a topological sort of that set.

    Args:
        start_node_id: The node clicked by the user
        node_map: dict from build_node_map()

    Returns:
        list of node IDs in execution order (upstream first)
    """
    all_nodes = find_all_reachable_nodes(start_node_id, node_map)
    return _topological_sort_of_set(all_nodes, node_map)


def _topological_sort_of_set(node_ids, node_map):
    """
    Topological sort an arbitrary set of node IDs using Kahn's algorithm.
    Returns them in upstream-first (dependency-first) order.

    This works for any set of nodes — including orphaned branches —
    because it walks ALL nodes in the set, not just upstream of a single start node.
    """
    node_ids_set = set(node_ids)

    # Count in-degree (how many upstream dependencies within the set)
    in_degree = {}
    for nid in node_ids_set:
        in_degree[nid] = 0

    for nid in node_ids_set:
        entry = node_map.get(nid)
        if entry:
            for edge in entry["upstream_edges"]:
                if edge["source"] in node_ids_set:
                    in_degree[nid] = in_degree.get(nid, 0) + 1

    # Kahn's algorithm: start with nodes that have no upstream dependencies
    queue = [nid for nid, deg in in_degree.items() if deg == 0]
    order = []

    while queue:
        nid = queue.pop(0)
        order.append(nid)

        # For each downstream of this node that's in our set
        entry = node_map.get(nid)
        if entry:
            for edge in entry["downstream_edges"]:
                tgt = edge["target"]
                if tgt in node_ids_set:
                    in_degree[tgt] -= 1
                    if in_degree[tgt] == 0:
                        queue.append(tgt)

    return order

