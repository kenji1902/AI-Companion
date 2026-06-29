"""
Phase 1: Graph Analysis.

Responsible for:
- Topological sorting
- Splitter/join detection
- Fn-handle separation
- Voice config resolution
- Reachability analysis

Produces a frozen AnalysisResult dataclass used by subsequent phases.
"""

from dataclasses import dataclass, field
from typing import Optional
from collections import deque
from ..utils.graph_utils import find_all_reachable_nodes, find_downstream_nodes
from ..utils.compiler_tracer import CompilerTracer


# ── Constants ──
VAR_PREFIX = "var-"
FN_PREFIX = "fn-"
ASYNC_OUTPUT_HANDLE = "output-async"
VOICE_CONFIG_HANDLE = "voice-config"


@dataclass(frozen=True)
class AnalysisResult:
    """Immutable result of graph analysis, passed to ExecutionPlanner."""
    start_node_id: str
    node_map: dict
    input_schemas: dict
    splitter_nodes: set
    function_handle_map: dict
    function_only_nodes: set
    regular_schemas: dict
    async_output_map: dict
    voice_config_map: dict
    all_reachable: set
    all_order: list
    collector_config: dict = field(default_factory=dict)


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
    Returns dict mapping node_id -> list of (source_id, source_key, target_key, is_fallback)
    """
    input_schemas = {}
    for nid, entry in node_map.items():
        schemas = []
        seen_target_keys = {}
        for edge in entry["upstream_edges"]:
            target_handle = edge.get("targetHandle", "")
            if target_handle == VOICE_CONFIG_HANDLE:
                continue
            source_id = edge["source"]
            source_handle = edge.get("sourceHandle")
            if target_handle and target_handle.startswith(VAR_PREFIX):
                target_key = target_handle[len(VAR_PREFIX):]
            else:
                target_key = target_handle or "default-input"
            if target_key in seen_target_keys:
                seen_target_keys[target_key] += 1
                target_key = f"{target_key}_from_{source_id.replace('-', '_')}"
            else:
                seen_target_keys[target_key] = 1
            schemas.append((source_id, source_handle or "output", target_key, False))
        if entry["node"].get("type") == "joinNode":
            for edge in entry["upstream_edges"]:
                source_id = edge["source"]
                already_has = any(s[0] == source_id and not s[3] for s in schemas)
                if not already_has:
                    schemas.append((source_id, None, f"branch_{source_id}", True))
        input_schemas[nid] = schemas
    return input_schemas


def topological_sort_of_set(node_ids, node_map):
    """Topological sort using Kahn's algorithm."""
    node_ids_set = set(node_ids)
    in_degree = {}
    for nid in node_ids_set:
        in_degree[nid] = 0
    for nid in node_ids_set:
        entry = node_map.get(nid)
        if entry:
            for edge in entry["upstream_edges"]:
                if edge["source"] in node_ids_set:
                    in_degree[nid] += 1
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


def _identify_splitters(node_map):
    """Return set of splitter node IDs."""
    return {nid for nid, entry in node_map.items()
            if entry["node"].get("type") == "splitterNode"}


def separate_function_handles(input_schemas, node_map):
    """Separate fn-handles from regular schemas. Returns tuple of maps."""
    function_handle_map = {}
    regular_schemas = {}
    async_output_map = {}
    for nid, entry in node_map.items():
        for edge in entry["downstream_edges"]:
            source_handle = edge.get("sourceHandle", "output")
            if source_handle == ASYNC_OUTPUT_HANDLE or source_handle.startswith("async-out-"):
                async_output_map[nid] = True
    for nid, schemas in input_schemas.items():
        regular = []
        for schema in schemas:
            target_key = schema[2]
            if target_key and target_key.startswith(FN_PREFIX):
                fn_name = target_key[len(FN_PREFIX):]
                source_id = schema[0]
                is_async = async_output_map.get(source_id, False)
                if nid not in function_handle_map:
                    function_handle_map[nid] = []
                function_handle_map[nid].append((source_id, fn_name, is_async))
            elif target_key == VOICE_CONFIG_HANDLE:
                continue
            else:
                regular.append(schema)
        regular_schemas[nid] = regular
    all_non_fn_nodes = set()
    for nid, schemas in regular_schemas.items():
        for schema in schemas:
            all_non_fn_nodes.add(schema[0])
            all_non_fn_nodes.add(nid)
    function_only_nodes = set()
    for nid, entry in node_map.items():
        if nid not in all_non_fn_nodes:
            for target_id, fn_handles in function_handle_map.items():
                for source_id, fn_name, is_async in fn_handles:
                    if source_id == nid:
                        function_only_nodes.add(nid)
                        break
                if nid in function_only_nodes:
                    break
    return function_handle_map, function_only_nodes, regular_schemas, async_output_map


class GraphAnalyzer:
    """
    Analyzes the flow graph and produces an AnalysisResult.

    This phase is pure analysis — no code generation.
    """

    def __init__(self, tracer: Optional[CompilerTracer] = None):
        self.tracer = tracer or CompilerTracer()

    def analyze(self, start_node_id: str, nodes: list, edges: list,
                options: dict = None) -> AnalysisResult:
        """Analyze the flow graph and return an immutable result."""
        if options is None:
            options = {}

        self.tracer.start_phase("analyze")
        self.tracer.log("analyze", f"Analyzing flow from start node: {start_node_id}")

        # Build graph structure
        node_map = build_node_map(nodes)
        wire_edges(node_map, edges)
        input_schemas = build_input_schemas(node_map)
        splitter_nodes = _identify_splitters(node_map)

        # Separate function handles
        function_handle_map, function_only_nodes, regular_schemas, async_output_map = \
            separate_function_handles(input_schemas, node_map)

        # Voice config detection
        voice_config_map = {}
        for nid, entry in node_map.items():
            for edge in entry["upstream_edges"]:
                target_handle = edge.get("targetHandle", "")
                if target_handle == VOICE_CONFIG_HANDLE:
                    source_id = edge["source"]
                    source_entry = node_map.get(source_id, {})
                    source_node = source_entry.get("node", {})
                    source_config = source_node.get("config", {})
                    voice_config_map[nid] = {
                        "ttsUrl": source_config.get("ttsUrl", ""),
                        "ttsApiKey": source_config.get("ttsApiKey", ""),
                        "ttsModel": source_config.get("ttsModel", "suno/bark"),
                        "ttsVoice": source_config.get("ttsVoice", "default"),
                    }
                    function_only_nodes.add(source_id)
                    break

        # Reachability
        all_reachable = find_all_reachable_nodes(start_node_id, node_map)
        all_reachable -= function_only_nodes
        all_order = topological_sort_of_set(all_reachable, node_map)

        # Collector config detection
        collector_config = {}
        for nid, entry in node_map.items():
            if entry["node"].get("type") == "collectorNode":
                collector_config = entry["node"].get("config", {})
                break

        self.tracer.log("analyze", f"Reachable nodes: {len(all_reachable)}")
        self.tracer.log("analyze", f"Splitter nodes: {splitter_nodes}")
        self.tracer.log("analyze", f"Function-only nodes: {function_only_nodes}")
        self.tracer.end_phase("analyze")

        return AnalysisResult(
            start_node_id=start_node_id,
            node_map=node_map,
            input_schemas=input_schemas,
            splitter_nodes=splitter_nodes,
            function_handle_map=function_handle_map,
            function_only_nodes=function_only_nodes,
            regular_schemas=regular_schemas,
            async_output_map=async_output_map,
            voice_config_map=voice_config_map,
            all_reachable=all_reachable,
            all_order=all_order,
            collector_config=collector_config,
        )
