"""
Phase 2: Execution Planning.

Responsible for:
- Parent order vs branch order
- Collector/input/preprocessing detection
- Scope inner-node collection
- Branch function planning

Produces an ExecutionPlan dataclass used by CodeEmitter.
"""

from dataclasses import dataclass, field
from typing import Optional
from collections import deque
from .phase1_analyze import AnalysisResult, topological_sort_of_set, build_node_map, build_input_schemas
from ..utils.graph_utils import find_downstream_nodes
from ..utils.compiler_tracer import CompilerTracer


@dataclass(frozen=True)
class ExecutionPlan:
    """Immutable execution plan, passed to CodeEmitter."""
    analysis: AnalysisResult
    parent_order: list = field(default_factory=list)
    branch_nodes_set: set = field(default_factory=set)
    branch_groups: dict = field(default_factory=dict)  # splitter_id -> {branch_start_id: [node_ids]}
    collector_info: Optional[dict] = None
    join_info: dict = field(default_factory=dict)  # join_id -> {ref_count, downstream_ids}
    scope_inner_info: dict = field(default_factory=dict)  # scope_id -> {inner_code, scope_config}


def collect_branch_nodes(start_id, node_map, exclude_splitters=None, stop_at_join=True):
    """Walk forward from start_id collecting all nodes in this branch."""
    if exclude_splitters is None:
        exclude_splitters = set()
    reachable = set()
    queue = deque([start_id])
    while queue:
        nid = queue.popleft()
        if nid in reachable:
            continue
        entry = node_map.get(nid)
        if not entry:
            continue
        ntype = entry["node"].get("type")
        if ntype == "splitterNode":
            reachable.add(nid)
            continue
        if stop_at_join and ntype == "joinNode":
            reachable.add(nid)
            continue
        reachable.add(nid)
        for edge in entry["downstream_edges"]:
            tgt = edge["target"]
            if tgt not in reachable:
                queue.append(tgt)
    if exclude_splitters:
        reachable -= exclude_splitters
    return topological_sort_of_set(reachable, node_map)


class ExecutionPlanner:
    """
    Plans the execution order of nodes in the flow.

    Takes the AnalysisResult and produces an ExecutionPlan with:
    - Parent order (nodes that run in the main compiled_flow thread)
    - Branch groups (nodes that run in splitter branch threads)
    - Collector info (if a collector is present)
    - Join info (synchronization barriers)
    """

    def __init__(self, tracer: Optional[CompilerTracer] = None):
        self.tracer = tracer or CompilerTracer()

    def plan(self, analysis: AnalysisResult, options: dict = None) -> ExecutionPlan:
        """Create an execution plan from the analysis result."""
        if options is None:
            options = {}

        self.tracer.start_phase("plan")

        node_map = analysis.node_map
        splitter_nodes = analysis.splitter_nodes
        all_order = analysis.all_order

        # ── Split into parent plan and branch nodes ──
        branch_nodes_set = set()
        for sid in splitter_nodes:
            entry = node_map.get(sid)
            if entry:
                for edge in entry["downstream_edges"]:
                    branch_subnodes = collect_branch_nodes(
                        edge["target"], node_map, {sid}, stop_at_join=True
                    )
                    branch_nodes_set.update(branch_subnodes)

        # Also add nodes downstream of joins
        for nid, entry in node_map.items():
            if entry["node"].get("type") == "joinNode":
                down_set = find_downstream_nodes(nid, node_map)
                down_set.discard(nid)
                branch_nodes_set.update(down_set)

        parent_order = [nid for nid in all_order if nid not in branch_nodes_set]

        self.tracer.log("plan", f"Parent order: {len(parent_order)} nodes")
        self.tracer.log("plan", f"Branch nodes: {len(branch_nodes_set)} nodes")

        # ── Branch groups ──
        branch_groups = {}
        for sid in splitter_nodes:
            entry = node_map.get(sid)
            if entry:
                branch_groups[sid] = {}
                for edge in entry["downstream_edges"]:
                    branch_start = edge["target"]
                    branch_nodes = collect_branch_nodes(
                        branch_start, node_map, {sid}
                    )
                    branch_groups[sid][branch_start] = branch_nodes

        # ── Collector info ──
        collector_info = self._plan_collector(analysis, options, parent_order)

        # ── Join info ──
        # Counts TOTAL incoming edges, not unique source nodes.
        # This matters when a splitter sends multiple branches to the same join
        # (e.g. branch1 and branch2 both targeting the join) — ref_count must
        # reflect the number of concurrent branch threads that will arrive.
        join_info = {}
        for nid, entry in node_map.items():
            if entry["node"].get("type") == "joinNode":
                ref_count = len(entry["upstream_edges"])
                downstream = find_downstream_nodes(nid, node_map)
                downstream.discard(nid)
                join_info[nid] = {
                    "ref_count": ref_count,
                    "downstream_ids": topological_sort_of_set(downstream, node_map),
                }

        self.tracer.end_phase("plan")
        return ExecutionPlan(
            analysis=analysis,
            parent_order=parent_order,
            branch_nodes_set=branch_nodes_set,
            branch_groups=branch_groups,
            collector_info=collector_info,
            join_info=join_info,
        )

    def _plan_collector(self, analysis: AnalysisResult, options: dict,
                        parent_order: list) -> Optional[dict]:
        """Detect collector pattern and plan preprocessing."""
        node_map = analysis.node_map
        input_schemas = analysis.input_schemas
        function_handle_map = analysis.function_handle_map
        regular_schemas = analysis.regular_schemas
        async_output_map = analysis.async_output_map
        voice_config_map = analysis.voice_config_map
        function_only_nodes = analysis.function_only_nodes

        collector_node_id = None
        input_node_id = None
        preprocessing_node_ids = set()
        collector_config = {}

        for nid, entry in node_map.items():
            if entry["node"].get("type") == "collectorNode":
                collector_node_id = nid
                collector_config = entry["node"].get("config", {})
                break

        if not collector_node_id:
            return None

        # Find InputNode
        visited = set()
        queue = deque([collector_node_id])
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            entry = node_map.get(current)
            if not entry:
                continue
            if entry["node"].get("type") == "inputNode" and current not in function_only_nodes:
                input_node_id = current
                break
            for edge in entry["upstream_edges"]:
                src = edge["source"]
                if src not in visited:
                    queue.append(src)

        if not input_node_id:
            return {
                "collector_node_id": collector_node_id,
                "collector_config": collector_config,
            }

        # Find preprocessing nodes
        downstream_of_input = find_downstream_nodes(input_node_id, node_map)
        upstream_of_collector = set()
        q = deque([collector_node_id])
        while q:
            current = q.popleft()
            if current in upstream_of_collector:
                continue
            upstream_of_collector.add(current)
            entry = node_map.get(current)
            if entry:
                for edge in entry["upstream_edges"]:
                    if edge["source"] not in upstream_of_collector:
                        q.append(edge["source"])

        preprocessing_node_ids = (downstream_of_input & upstream_of_collector) - \
            {input_node_id, collector_node_id}
        preprocessing_node_ids -= function_only_nodes

        # Determine source branches
        input_entry = node_map.get(input_node_id)
        source_nodes = {}
        source_keys = set()
        if input_entry:
            for edge in input_entry["downstream_edges"]:
                source_handle = edge.get("sourceHandle", "output")
                target_id = edge["target"]
                if target_id in preprocessing_node_ids or target_id == collector_node_id:
                    source_key = source_handle.replace("output", "source").replace("-", "_") \
                        if source_handle != "output" else f"source_{len(source_keys)}"
                    if source_key not in source_nodes:
                        source_nodes[source_key] = set()
                        source_keys.add(source_key)
                    branch_queue = deque([target_id])
                    branch_visited = set()
                    while branch_queue:
                        bnid = branch_queue.popleft()
                        if bnid in branch_visited:
                            continue
                        branch_visited.add(bnid)
                        if bnid in preprocessing_node_ids:
                            source_nodes[source_key].add(bnid)
                        if bnid == collector_node_id:
                            continue
                        bentry = node_map.get(bnid)
                        if bentry:
                            for bedge in bentry["downstream_edges"]:
                                btgt = bedge["target"]
                                if btgt in preprocessing_node_ids or btgt == collector_node_id:
                                    branch_queue.append(btgt)

        # Compile preprocessing codes as strings
        preprocessing_codes = {}
        preprocessing_push_exprs = {}
        from ..emitters import get_emitter
        from ..utils.emitter_wrapper import wrap_node_execution
        import ast

        for source_key, preproc_ids in source_nodes.items():
            if not preproc_ids:
                continue
            preproc_order = topological_sort_of_set(list(preproc_ids), node_map)
            code_lines = []
            for pnid in preproc_order:
                pentry = node_map.get(pnid)
                if not pentry:
                    continue
                pnode = pentry["node"]
                ptype = pnode.get("type")
                pconfig = pnode.get("config", {})
                pschemas = input_schemas.get(pnid, [])
                pemitter = get_emitter(ptype)
                if not pemitter:
                    continue
                pfn_handles = function_handle_map.get(pnid, [])
                pvoice_cfg = voice_config_map.get(pnid)
                if pfn_handles:
                    pstmts = wrap_node_execution(
                        pnid, ptype, pnode, regular_schemas.get(pnid, []),
                        pconfig, pemitter,
                        function_handles=pfn_handles,
                        node_map=node_map,
                        fn_schemas_map=regular_schemas,
                        async_output_map=async_output_map,
                        function_handle_map=function_handle_map,
                        voice_config=pvoice_cfg,
                        skip_cache=True,
                    )
                elif pvoice_cfg:
                    pstmts = wrap_node_execution(
                        pnid, ptype, pnode, pschemas, pconfig, pemitter,
                        voice_config=pvoice_cfg,
                        skip_cache=True,
                    )
                else:
                    pstmts = wrap_node_execution(
                        pnid, ptype, pnode, pschemas, pconfig, pemitter,
                        node_map=node_map,
                        skip_cache=True,
                    )
                for stmt in pstmts:
                    ast.fix_missing_locations(stmt)
                    code_str = ast.unparse(stmt)
                    if code_str:
                        code_lines.append(code_str)
            if code_lines:
                preprocessing_codes[source_key] = "\n".join(code_lines)

            # Determine push expression
            last_preproc_id = preproc_order[-1] if preproc_order else None
            if last_preproc_id:
                last_entry = node_map.get(last_preproc_id)
                if last_entry:
                    for edge in last_entry["downstream_edges"]:
                        if edge["target"] == collector_node_id:
                            out_handle = edge.get("sourceHandle", "output")
                            preprocessing_push_exprs[source_key] = \
                                f"results['{last_preproc_id}']['outputs'].get('{out_handle}')"
                            break

        # Inject config into InputNode
        input_node_entry = node_map.get(input_node_id)
        input_config = {}
        if input_node_entry:
            input_node = input_node_entry["node"]
            input_config = input_node.get("config", {})
            existing_sources = input_config.get("sources", [])
            if existing_sources:
                for i, src in enumerate(existing_sources):
                    src_key = src.get("key", f"source_{i}")
                    src["key"] = src_key
            else:
                input_config["sources"] = []
            input_config["_preprocessing_codes"] = preprocessing_codes
            input_config["_preprocessing_push_exprs"] = preprocessing_push_exprs
            input_config["_collector_node_id"] = collector_node_id
            raw_interval = collector_config.get("tickInterval", 0.5)
            if isinstance(raw_interval, (int, float)) and raw_interval > 10:
                raw_interval = raw_interval / 1000.0
            input_config["_collector_tick_interval"] = raw_interval
            input_config["_collector_auto_run"] = collector_config.get("autoRun", True)

        # Compute clear_ids (nodes to clear on each tick)
        collector_downstream_set = find_downstream_nodes(collector_node_id, node_map)
        collector_downstream_ids = []
        for nid in parent_order:
            if nid not in collector_downstream_set:
                continue
            entry = node_map.get(nid)
            if entry and entry["node"].get("type") == "scopeNode":
                continue
            collector_downstream_ids.append(nid)
        input_config["_collector_downstream_ids"] = collector_downstream_ids

        # Remove collector and preprocessing nodes from parent_order
        nodes_to_remove = {collector_node_id} | preprocessing_node_ids
        parent_order_cleaned = [nid for nid in parent_order if nid not in nodes_to_remove]

        return {
            "collector_node_id": collector_node_id,
            "input_node_id": input_node_id,
            "preprocessing_node_ids": preprocessing_node_ids,
            "collector_config": collector_config,
            "input_config": input_config,
            "collector_downstream_ids": collector_downstream_ids,
            "parent_order": parent_order_cleaned,
        }
