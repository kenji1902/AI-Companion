"""
Pipeline Compiler — translates a graph JSON into an executable Python script.

Uses Python's ast module to build a structured program tree,
then ast.unparse() to produce valid Python code — no raw string hacking.

Each node type has a corresponding emitter that produces ast.stmt nodes.
The compiler assembles them into a complete module, including:
- Shared preamble (imports, helper functions)
- Branch runner functions (for splitters)
- Main compiled_flow() function
- Execution entry point

Function/Async Handle Support:
- "fn-" prefixed target handles: function dependencies executed on-demand
  by the owning node (transform/LLM) before its own execution
- "output-async" source handles: output is a promise (Future) instead of a value
- Nodes connected ONLY via fn- or async handles are excluded from main
  topological sort; they are executed inline by the owning node
"""

import ast
import os
from collections import deque
from .emitters import get_emitter
from .emitter_wrapper import wrap_node_execution
from .graph_utils import find_all_reachable_nodes, find_downstream_nodes


VAR_PREFIX = "var-"
FN_PREFIX = "fn-"
ASYNC_OUTPUT_HANDLE = "output-async"
VOICE_CONFIG_HANDLE = "voice-config"

# Path to compiler helper .py files
_HELPERS_DIR = os.path.join(os.path.dirname(__file__), "compiler_helpers")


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
    
    For join nodes: if multiple upstream edges map to the same target_key,
    they are renamed to unique keys (source_id-based suffix) so no data is lost.
    """
    input_schemas = {}
    for nid, entry in node_map.items():
        schemas = []
        seen_target_keys = {}
        for edge in entry["upstream_edges"]:
            target_handle = edge.get("targetHandle", "")
            # Skip voice-config handles — they are resolved at compile time,
            # not as regular input connections.
            if target_handle == VOICE_CONFIG_HANDLE:
                continue
            source_id = edge["source"]
            source_handle = edge.get("sourceHandle")
            if target_handle and target_handle.startswith(VAR_PREFIX):
                target_key = target_handle[len(VAR_PREFIX):]
            else:
                target_key = target_handle or "default-input"
            
            # Deduplicate target keys (when multiple branches connect to same join input)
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
    """Topological sort a set of node IDs using Kahn's algorithm. Returns dependency-first order."""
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


def collect_branch_nodes(start_id, node_map, exclude_splitters=None, stop_at_join=True):
    """
    Walk forward from start_id, collecting all nodes in this branch.
    If stop_at_join is True (default), join nodes are included but their
    downstream is NOT traversed (since only one branch thread continues
    past the join).
    
    For nested splitters: the splitter node itself is included (so its code
    can be emitted to spawn sub-branch threads), but its downstream is not
    traversed (handled by separate sub-branch functions).
    """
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
            # Include splitter node so its code gets emitted,
            # but don't traverse downstream (handled by sub-branch functions)
            reachable.add(nid)
            continue
        if stop_at_join and ntype == "joinNode":
            # Include join node but don't traverse downstream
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


def separate_function_handles(input_schemas, node_map):
    """
    Identify function handle connections and function-only nodes.
    
    Function handles are "fn-" prefixed target handles.
    Async output handles are "output-async" source handles.
    
    Nodes connected ONLY via these handle types are "function-only nodes" 
    and should be excluded from the main topological sort.
    
    Returns:
        function_handle_map: dict of target_node_id -> [(source_id, fn_name, is_async), ...]
        function_only_nodes: set of node IDs that are ONLY connected via fn-/async handles
        regular_schemas: input_schemas with fn-handle entries removed
        async_output_map: dict of source_node_id -> True (if node has output-async handle)
    """
    function_handle_map = {}
    regular_schemas = {}
    async_output_map = {}
    
    # First pass: detect async output handles
    # Async outputs can be "output-async" (LLM node) or "async-out-*" (transform dynamic outputs)
    for nid, entry in node_map.items():
        for edge in entry["downstream_edges"]:
            source_handle = edge.get("sourceHandle", "output")
            if source_handle == ASYNC_OUTPUT_HANDLE or source_handle.startswith("async-out-"):
                async_output_map[nid] = True
    
    # Separate fn-handles from regular schemas
    for nid, schemas in input_schemas.items():
        regular = []
        for schema in schemas:
            target_key = schema[2]  # (source_id, source_key, target_key, is_fallback)
            if target_key and target_key.startswith(FN_PREFIX):
                fn_name = target_key[len(FN_PREFIX):]
                source_id = schema[0]
                is_async = async_output_map.get(source_id, False)
                if nid not in function_handle_map:
                    function_handle_map[nid] = []
                function_handle_map[nid].append((source_id, fn_name, is_async))
            elif target_key == "voice-config":
                # voice-config handles are resolved at compile time, not runtime
                continue
            else:
                regular.append(schema)
        regular_schemas[nid] = regular
    
    # Find function-only nodes: nodes whose ONLY graph connections are via
    # fn-handles (as source) or async output handles (as source)
    all_non_fn_nodes = set()
    for nid, schemas in regular_schemas.items():
        for schema in schemas:
            all_non_fn_nodes.add(schema[0])  # source
            all_non_fn_nodes.add(nid)        # target
    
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


class PipelineCompiler:
    """
    Compiles a graph JSON into an executable Python script using Python's ast module.

    Usage:
        compiler = PipelineCompiler()
        script = compiler.compile(start_node_id, nodes, edges)
        exec(script)
    """

    def compile(self, start_node_id: str, nodes: list, edges: list,
                options: dict = None) -> str:
        """
        Compile the graph into a Python script.

        Args:
            start_node_id: The terminal node to start from
            nodes: List of node dicts
            edges: List of edge dicts
            options: dict with optional keys

        Returns:
            str: A complete Python script that, when executed, runs the flow
        """
        if options is None:
            options = {}

        node_map = build_node_map(nodes)
        wire_edges(node_map, edges)
        input_schemas = build_input_schemas(node_map)
        splitter_nodes = _identify_splitters(node_map)

                # Separate function handles from regular handles
        function_handle_map, function_only_nodes, regular_schemas, async_output_map = \
            separate_function_handles(input_schemas, node_map)

        # --- Voice Config Detection ---
        # Detect "voice-config" target handles on LLM nodes and resolve
        # the connected VoiceNode's TTS configuration.
        # VoiceNodes connected via voice-config are excluded from runtime execution
        # (their config is read at compile time and injected into the LLM emitter).
        voice_config_map = {}
        for nid, entry in node_map.items():
            for edge in entry["upstream_edges"]:
                target_handle = edge.get("targetHandle", "")
                if target_handle == VOICE_CONFIG_HANDLE:
                    source_id = edge["source"]
                    source_entry = node_map.get(source_id, {})
                    source_node = source_entry.get("node", {})
                    # Read the voice config from the VoiceNode's config
                    source_config = source_node.get("config", {})
                    voice_config_map[nid] = {
                        "ttsUrl": source_config.get("ttsUrl", ""),
                        "ttsApiKey": source_config.get("ttsApiKey", ""),
                        "ttsModel": source_config.get("ttsModel", "suno/bark"),
                        "ttsVoice": source_config.get("ttsVoice", "default"),
                    }
                    # Mark the source VoiceNode as function-only so it's excluded
                    # from the main topological execution order
                    function_only_nodes.add(source_id)
                    break

        # Compute reachable nodes, EXCLUDING function-only nodes
        # (they execute on-demand by the node that has the fn-handle)
        all_reachable = find_all_reachable_nodes(start_node_id, node_map)
        all_reachable -= function_only_nodes
        all_order = topological_sort_of_set(all_reachable, node_map)

        # Split into parent plan (nodes before splitters or not in any branch)
        # and branch nodes (everything downstream of a splitter, up to and including joins).
        #
        # IMPORTANT: Nodes downstream of joins are NOT collected by collect_branch_nodes
        # (stop_at_join=True), but they must still be excluded from the parent plan
        # because the single branch thread that executes the join also continues
        # downstream. So we explicitly add all nodes reachable from each join.
        branch_nodes_set = set()
        for sid in splitter_nodes:
            entry = node_map.get(sid)
            if entry:
                for edge in entry["downstream_edges"]:
                    branch_subnodes = collect_branch_nodes(edge["target"], node_map, {sid}, stop_at_join=True)
                    branch_nodes_set.update(branch_subnodes)

        # Also add nodes downstream of joins (they're handled by the executing branch thread)
        for nid, entry in node_map.items():
            if entry["node"].get("type") == "joinNode":
                down_set = find_downstream_nodes(nid, node_map)
                down_set.discard(nid)  # exclude the join itself
                branch_nodes_set.update(down_set)

        parent_order = [nid for nid in all_order if nid not in branch_nodes_set]

        # --- CollectorNode + InputNode detection ---
        # When a collectorNode exists in the graph, the InputNode emits source threads
        # and preprocessing nodes between InputNode and CollectorNode run inside those threads.
        # The CollectorNode itself generates module-level shared-dict infrastructure.
        collector_node_id = None
        input_node_id = None
        preprocessing_node_ids = set()
        collector_config = {}
        has_collector = False
        
        for nid, entry in node_map.items():
            if entry["node"].get("type") == "collectorNode":
                has_collector = True
                collector_node_id = nid
                collector_config = entry["node"].get("config", {})
                break
        
        if has_collector and collector_node_id:
            # Find the InputNode — it's upstream of the collectorNode somewhere
            # Walk backwards from collectorNode to find the inputNode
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
            
            if input_node_id:
                # Find all preprocessing nodes between InputNode and CollectorNode
                # These are nodes reachable from InputNode that eventually reach CollectorNode,
                # excluding fn-only nodes and the InputNode/CollectorNode themselves.
                downstream_of_input = find_downstream_nodes(input_node_id, node_map)
                
                # Nodes that are upstream of collector (or collector itself)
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
                
                # Preprocessing nodes = downstream of input ∩ upstream of collector
                # minus inputNode and collectorNode themselves
                preprocessing_node_ids = (downstream_of_input & upstream_of_collector) - {input_node_id, collector_node_id}
                # Remove fn-only nodes from preprocessing (they're handled inline)
                preprocessing_node_ids -= function_only_nodes
                
                # Determine source branches: group preprocessing nodes by which
                # output handle they connect from on the InputNode
                input_entry = node_map.get(input_node_id)
                source_keys = set()
                source_nodes = {}  # source_key -> list of preprocessing node IDs
                if input_entry:
                    for edge in input_entry["downstream_edges"]:
                        source_handle = edge.get("sourceHandle", "output")
                        target_id = edge["target"]
                        if target_id in preprocessing_node_ids or target_id == collector_node_id:
                            # Determine the source key (maps to collector input handle name)
                            # The source handle tells us which output of InputNode this is
                            source_key = source_handle.replace("output", "source").replace("-", "_") if source_handle != "output" else f"source_{len(source_keys)}"
                            if source_key not in source_nodes:
                                source_nodes[source_key] = set()
                                source_keys.add(source_key)
                            # Walk downstream from InputNode along this branch to find all preprocessing nodes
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
                
                # Compile preprocessing code for each source branch as a string
                preprocessing_codes = {}
                for source_key, preproc_ids in source_nodes.items():
                    if not preproc_ids:
                        continue
                    # Topological sort of these nodes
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
                        
                        # Emit the node using wrap_node_execution with skip_cache=True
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
                
                # Determine the push value expression for each source branch.
                # When preprocessing nodes exist, push the last preprocessing node's
                # output (connected to collector) instead of raw _source_data.
                preprocessing_push_exprs = {}
                for source_key, preproc_ids in source_nodes.items():
                    if not preproc_ids:
                        continue
                    preproc_order = topological_sort_of_set(list(preproc_ids), node_map)
                    last_preproc_id = preproc_order[-1] if preproc_order else None
                    if last_preproc_id:
                        # Find which output handle of this node connects to the collector
                        last_entry = node_map.get(last_preproc_id)
                        push_expr = None
                        if last_entry:
                            for edge in last_entry["downstream_edges"]:
                                if edge["target"] == collector_node_id:
                                    out_handle = edge.get("sourceHandle", "output")
                                    # Build: results['lastNodeId']['outputs']['outHandle']
                                    push_expr = f"results['{last_preproc_id}']['outputs'].get('{out_handle}')"
                                    break
                        if push_expr:
                            preprocessing_push_exprs[source_key] = push_expr
                
                # Inject preprocessing codes and source config into InputNode config
                input_node_entry = node_map.get(input_node_id)
                if input_node_entry:
                    input_node = input_node_entry["node"]
                    input_config = input_node.get("config", {})
                    # Sources are already in config from serialized flow (frontend's serializeConfig)
                    # Just ensure each source has a valid key
                    existing_sources = input_config.get("sources", [])
                    if existing_sources:
                        for i, src in enumerate(existing_sources):
                            src_key = src.get("key", f"source_{i}")
                            src["key"] = src_key
                    else:
                        input_config["sources"] = []
                        input_config["sources"] = existing_sources
                    
                    input_config["_preprocessing_codes"] = preprocessing_codes
                    input_config["_preprocessing_push_exprs"] = preprocessing_push_exprs
                    input_config["_collector_node_id"] = collector_node_id
                    raw_interval = collector_config.get("tickInterval", 0.5)
                    # Frontend sends milliseconds, time.sleep() expects seconds
                    if isinstance(raw_interval, (int, float)) and raw_interval > 10:
                        raw_interval = raw_interval / 1000.0
                    input_config["_collector_tick_interval"] = raw_interval
                    input_config["_collector_auto_run"] = collector_config.get("autoRun", True)
                
                # Remove collectorNode and preprocessing nodes from parent_order
                nodes_to_remove = {collector_node_id} | preprocessing_node_ids
                parent_order = [nid for nid in parent_order if nid not in nodes_to_remove]
                
                # Downstream nodes (reachable from collector) should re-execute on every tick.
                # Pass their IDs so the collector worker clears them from results before
                # each compiled_flow call, forcing fresh execution.
                # NOTE: Scope nodes are EXCLUDED from clear_ids because they use
                # dynamic_inputs to re-read data from results on each loop iteration
                # and their while True loop means they should not be re-executed.
                collector_downstream_set = find_downstream_nodes(collector_node_id, node_map)
                collector_downstream_ids = []
                for nid in parent_order:
                    if nid not in collector_downstream_set:
                        continue
                    entry = node_map.get(nid)
                    if entry and entry["node"].get("type") == "scopeNode":
                        continue  # scope nodes re-read via dynamic_inputs
                    collector_downstream_ids.append(nid)
                input_config["_collector_downstream_ids"] = collector_downstream_ids
                
                # Ensure threading import is present
                if not splitter_nodes:
                    # We need threading now even without splitters
                    pass  # Will add import below

        # Build the AST module
        module = ast.Module(body=[], type_ignores=[])

        # Add docstring and module-level imports
        module.body.append(
            ast.Expr(value=ast.Constant("Compiled pipeline - auto-generated by PipelineCompiler."))
        )
        module.body.append(ast.Expr(value=ast.Constant("Do not edit directly.")))

        # Module-level imports
        module.body.append(ast.Import(names=[ast.alias(name="json", asname=None)]))
        if splitter_nodes or has_collector:
            module.body.append(ast.Import(names=[ast.alias(name="threading", asname=None)]))
        if has_collector:
            module.body.append(ast.Import(names=[ast.alias(name="time", asname=None)]))

        # --- Preamble: helper functions ---
        # We add these as raw source via exec() compilation trick.
        # Actually, the cleanest approach: parse the helper source strings
        # into AST and add them to the module.
        self._add_helper_functions(module)

        # --- CollectorNode module-level setup ---
        # Emit shared dict, push functions, and collector start function at module level
        if has_collector and collector_node_id:
            collector_node_entry = node_map.get(collector_node_id)
            if collector_node_entry:
                collector_node = collector_node_entry["node"]
                collector_emitter = get_emitter("collectorNode")
                if collector_emitter:
                    collector_schemas = input_schemas.get(collector_node_id, [])
                    collector_cfg = collector_node.get("config", {})
                    collector_stmts = collector_emitter.emit(
                        collector_node_id, collector_node,
                        collector_schemas, collector_cfg,
                        node_map=node_map,
                    )
                    for stmt in collector_stmts:
                        ast.fix_missing_locations(stmt)
                        module.body.append(stmt)

        # --- Build the main compiled_flow function ---
        main_func_stmts = []

        # results and callbacks defaults
        main_func_stmts.append(
            ast.If(
                test=ast.Compare(
                    left=ast.Name(id="results", ctx=ast.Load()),
                    ops=[ast.Is()],
                    comparators=[ast.Constant(None)],
                ),
                body=[
                    ast.Assign(
                        targets=[ast.Name(id="results", ctx=ast.Store())],
                        value=ast.Dict(keys=[], values=[]),
                    )
                ],
                orelse=[],
            )
        )
        main_func_stmts.append(
            ast.If(
                test=ast.Compare(
                    left=ast.Name(id="_callbacks", ctx=ast.Load()),
                    ops=[ast.Is()],
                    comparators=[ast.Constant(None)],
                ),
                body=[
                    ast.Assign(
                        targets=[ast.Name(id="_callbacks", ctx=ast.Store())],
                        value=ast.Dict(keys=[], values=[]),
                    )
                ],
                orelse=[],
            )
        )

        # skip_map and cache from options, or passed as function args
        # (compiled_flow accepts skip_map and cache as optional params,
        #  so they can be passed from the outside instead of hardcoded)
        main_func_stmts.append(
            ast.If(
                test=ast.Compare(
                    left=ast.Name(id="skip_map", ctx=ast.Load()),
                    ops=[ast.Is()],
                    comparators=[ast.Constant(None)],
                ),
                body=[
                    ast.Assign(
                        targets=[ast.Name(id="skip_map", ctx=ast.Store())],
                        value=ast.Constant(options.get("skip_map", {})),
                    )
                ],
                orelse=[],
            )
        )
        main_func_stmts.append(
            ast.If(
                test=ast.Compare(
                    left=ast.Name(id="cache", ctx=ast.Load()),
                    ops=[ast.Is()],
                    comparators=[ast.Constant(None)],
                ),
                body=[
                    ast.Assign(
                        targets=[ast.Name(id="cache", ctx=ast.Store())],
                        value=ast.Constant(options.get("cache", {})),
                    )
                ],
                orelse=[],
            )
        )

        # Reset join synchronization state for this invocation
        # This ensures multiple calls to compiled_flow() don't leak state between runs
        join_ids = [nid for nid in all_order if node_map.get(nid, {}).get("node", {}).get("type") == "joinNode"]
        if join_ids:
            main_func_stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="_reset_join_state", ctx=ast.Load()),
                        args=[ast.List(elts=[ast.Constant(jid) for jid in join_ids], ctx=ast.Load())],
                        keywords=[],
                    ),
                )
            )

        # Track all spawned branch threads
        if splitter_nodes:
            main_func_stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_all_branch_threads", ctx=ast.Store())],
                    value=ast.List(elts=[], ctx=ast.Load()),
                )
            )

        # Pre-populate from cache
        main_func_stmts.append(
            ast.For(
                target=ast.Tuple(
                    elts=[ast.Name(id="_cid", ctx=ast.Store()), ast.Name(id="_cached", ctx=ast.Store())],
                    ctx=ast.Store(),
                ),
                iter=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="cache", ctx=ast.Load()),
                        attr="items",
                        ctx=ast.Load(),
                    ),
                    args=[],
                    keywords=[],
                ),
                body=[
                    ast.If(
                        test=ast.Compare(
                            left=ast.Name(id="_cid", ctx=ast.Load()),
                            ops=[ast.NotIn()],
                            comparators=[ast.Name(id="results", ctx=ast.Load())],
                        ),
                        body=[
                            ast.Assign(
                                targets=[
                                    ast.Subscript(
                                        value=ast.Name(id="results", ctx=ast.Store()),
                                        slice=ast.Name(id="_cid", ctx=ast.Load()),
                                        ctx=ast.Store(),
                                    )
                                ],
                                value=ast.Call(
                                    func=ast.Name(id="dict", ctx=ast.Load()),
                                    args=[ast.Name(id="_cached", ctx=ast.Load())],
                                    keywords=[ast.keyword(arg=None, value=ast.Dict(
                                        keys=[ast.Constant("_cached")],
                                        values=[ast.Constant(True)],
                                    ))],
                                ),
                            )
                        ],
                        orelse=[],
                    )
                ],
                orelse=[],
            )
        )

                # Emit parent order nodes
        for nid in parent_order:
            entry = node_map.get(nid)
            if not entry:
                continue
            node = entry["node"]
            ntype = node.get("type")

            config = node.get("config", {})
            schemas = input_schemas.get(nid, [])
            node_label = node.get("data", {}).get("label", ntype)

            if ntype == "splitterNode":
                # Splitter uses _build_splitter_body which wraps emitter + adds thread spawning
                node_stmts = self._build_splitter_body(
                    nid, entry, node, input_schemas, node_map, splitter_nodes
                )
            elif ntype == "scopeNode":
                # ScopeNode: collect inner nodes from config.innerFlow, emit their code
                inner_nodes, internal_edges = self._collect_scope_inner_nodes(nid, node, config)
                # Get scope input variable names to bridge to inner nodes
                scope_input_names = list(config.get("inputs", {}).keys()) if isinstance(config.get("inputs"), dict) else []
                inner_code = self._emit_scope_inner_code(
                    nid, inner_nodes, internal_edges,
                    node_map, input_schemas, function_handle_map,
                    regular_schemas, async_output_map, voice_config_map,
                    scope_input_names=scope_input_names,
                )
                # Inject inner code into config for the ScopeEmitter to use
                scope_config = dict(config)
                scope_config["_inner_code"] = inner_code

                # Inject dynamic_inputs so scope inputs from the collector
                # re-read from results on every variable access instead of
                # being frozen at scope start. This is needed for BOTH
                # autoRun=True (where compiled_flow runs in its own thread
                # so the collector keeps ticking) and autoRun=False (where
                # the scope blocks compiled_flow).
                if has_collector and collector_node_id:
                    _upstream_dynamic = {}
                    for _src_id, _src_key, _tgt_key, _is_fb in schemas:
                        if _src_id == collector_node_id:
                            _upstream_dynamic[_tgt_key] = (_src_id, _src_key)
                    if _upstream_dynamic:
                        scope_config["_dynamic_inputs"] = _upstream_dynamic

                # Wrap with skip check like other nodes
                skip_body = [
                    ast.Assign(
                        targets=[
                            ast.Subscript(
                                value=ast.Name(id="results", ctx=ast.Store()),
                                slice=ast.Constant(nid),
                                ctx=ast.Store(),
                            )
                        ],
                        value=ast.Dict(
                            keys=[
                                ast.Constant("node_id"), ast.Constant("node_type"),
                                ast.Constant("node_label"), ast.Constant("outputs"),
                                ast.Constant("execution_log"), ast.Constant("error"),
                                ast.Constant("_skipped"),
                            ],
                            values=[
                                ast.Constant(nid), ast.Constant(ntype),
                                ast.Constant(node_label),
                                ast.Dict(keys=[], values=[]),
                                ast.Dict(keys=[], values=[]),
                                ast.Constant(None), ast.Constant(True),
                            ],
                        ),
                    ),
                ]

                emitter = get_emitter(ntype)
                exec_stmts = wrap_node_execution(
                    nid, ntype, node, schemas, scope_config, emitter,
                    node_map=node_map,
                )
                node_stmts = [
                    ast.If(
                        test=ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="skip_map", ctx=ast.Load()),
                                attr="get",
                                ctx=ast.Load(),
                            ),
                            args=[ast.Constant(nid)],
                            keywords=[],
                        ),
                        body=skip_body,
                        orelse=exec_stmts,
                    )
                ]
            else:
                # Add skip check (no return/continue - just skip the execution block)
                skip_body = [
                    ast.Assign(
                        targets=[
                            ast.Subscript(
                                value=ast.Name(id="results", ctx=ast.Store()),
                                slice=ast.Constant(nid),
                                ctx=ast.Store(),
                            )
                        ],
                        value=ast.Dict(
                            keys=[
                                ast.Constant("node_id"), ast.Constant("node_type"),
                                ast.Constant("node_label"), ast.Constant("outputs"),
                                ast.Constant("execution_log"), ast.Constant("error"),
                                ast.Constant("_skipped"),
                            ],
                            values=[
                                ast.Constant(nid), ast.Constant(ntype),
                                ast.Constant(node_label),
                                ast.Dict(keys=[], values=[]),
                                ast.Dict(keys=[], values=[]),
                                ast.Constant(None), ast.Constant(True),
                            ],
                        ),
                    ),
                ]
                                # Use the unified wrapper for skip/cache/callback/emitter
                # Pass function_handles if this node has them
                # Pass voice_config if this node has a connected VoiceNode
                emitter = get_emitter(ntype)
                fn_handles = function_handle_map.get(nid, [])
                voice_cfg = voice_config_map.get(nid)
                
                if fn_handles and emitter:
                    exec_stmts = wrap_node_execution(
                        nid, ntype, node, regular_schemas.get(nid, []),
                        config, emitter,
                        function_handles=fn_handles,
                        node_map=node_map,
                        fn_schemas_map=regular_schemas,
                        async_output_map=async_output_map,
                        function_handle_map=function_handle_map,
                        voice_config=voice_cfg,
                    )
                elif voice_cfg and emitter:
                    exec_stmts = wrap_node_execution(
                        nid, ntype, node, schemas, config, emitter,
                        voice_config=voice_cfg,
                    )
                else:
                    # Always pass node_map so emitters can access graph info
                    # (needed by TransformEmitter for skip_if_none/decider checks)
                    exec_stmts = wrap_node_execution(
                        nid, ntype, node, schemas, config, emitter,
                        node_map=node_map,
                    )
                # Combine: if skip_map.get(id): skip else: exec...
                node_stmts = [
                    ast.If(
                        test=ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="skip_map", ctx=ast.Load()),
                                attr="get",
                                ctx=ast.Load(),
                            ),
                            args=[ast.Constant(nid)],
                            keywords=[],
                        ),
                        body=skip_body,
                        orelse=exec_stmts,
                    )
                ]

            main_func_stmts.extend(node_stmts)

        # Build branch runner functions (added to module, not inside compiled_flow)
        self._add_branch_functions(
            module, splitter_nodes, node_map, input_schemas,
            function_handle_map, regular_schemas, async_output_map,
            voice_config_map
        )

        # Wait for all branch threads to complete before returning
        # This ensures the final results dict contains all node outputs
        # before compiled_flow() returns to its caller.
        if splitter_nodes:
            # thread.join() all tracked threads
            main_func_stmts.append(
                ast.For(
                    target=ast.Name(id="_t", ctx=ast.Store()),
                    iter=ast.Name(id="_all_branch_threads", ctx=ast.Load()),
                    body=[
                        ast.Expr(
                            value=ast.Call(
                                func=ast.Attribute(
                                    value=ast.Name(id="_t", ctx=ast.Load()),
                                    attr="join",
                                    ctx=ast.Load(),
                                ),
                                args=[],
                                keywords=[],
                            ),
                        )
                    ],
                    orelse=[],
                )
            )

        # Return results
        main_func_stmts.append(
            ast.Return(value=ast.Name(id="results", ctx=ast.Load()))
        )

        # Create the compiled_flow function definition
        compiled_flow_func = ast.FunctionDef(
            name="compiled_flow",
            args=ast.arguments(
                posonlyargs=[],
                args=[
                    ast.arg(arg="results", annotation=None),
                    ast.arg(arg="_callbacks", annotation=None),
                    ast.arg(arg="skip_map", annotation=None),
                    ast.arg(arg="cache", annotation=None),
                ],
                vararg=None,
                kwonlyargs=[],
                kw_defaults=[],
                kwarg=None,
                defaults=[ast.Constant(None), ast.Constant(None), ast.Constant(None), ast.Constant(None)],
            ),
            body=main_func_stmts,
            decorator_list=[],
            returns=None,
        )
        module.body.append(compiled_flow_func)

        # Add execution entry point
        if_stmt = ast.If(
            test=ast.Compare(
                left=ast.Name(id="__name__", ctx=ast.Load()),
                ops=[ast.Eq()],
                comparators=[ast.Constant("__main__")],
            ),
            body=[
                ast.Assign(
                    targets=[ast.Name(id="_results", ctx=ast.Store())],
                    value=ast.Call(
                        func=ast.Name(id="compiled_flow", ctx=ast.Load()),
                        args=[],
                        keywords=[],
                    ),
                ),
                ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="print", ctx=ast.Load()),
                        args=[
                            ast.Call(
                                func=ast.Attribute(
                                    value=ast.Name(id="json", ctx=ast.Load()),
                                    attr="dumps",
                                    ctx=ast.Load(),
                                ),
                                args=[
                                    ast.Name(id="_results", ctx=ast.Load()),
                                ],
                                keywords=[
                                    ast.keyword(arg="indent", value=ast.Constant(2)),
                                    ast.keyword(arg="default", value=ast.Name(id="str", ctx=ast.Load())),
                                ],
                            )
                        ],
                        keywords=[],
                    )
                ),
            ],
            orelse=[],
        )
        module.body.append(if_stmt)

        # Fix missing line number / column offset info on all AST nodes
        ast.fix_missing_locations(module)

        # Unparse to string
        return ast.unparse(module)

    def _add_helper_functions(self, module):
        """Read helper .py files and inject their AST into the module body."""
        helper_files = [
            "transform_helper.py",
            "llm_helper.py",
            "join_helper.py",
            "scope_helper.py",
            "collector_helper.py",
        ]
        for filename in helper_files:
            filepath = os.path.join(_HELPERS_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                source = f.read()
            helper_ast = ast.parse(source, filename=filepath)
            module.body.extend(helper_ast.body)

    def _build_splitter_thread_spawn(self, nid, entry, thread_tracker_name):
        """Build only the thread-spawning AST statements for a splitter.
        
        Does NOT include the splitter emitter code (assumes that's already handled
        by wrap_node_execution or _build_splitter_body).
        
        Returns list[ast.stmt] for thread creation, start, and tracking.
        """
        stmts = []
        safe_nid = nid.replace("-", "_")

        for edge in entry["downstream_edges"]:
            branch_start = edge["target"]
            safe_branch = branch_start.replace("-", "_")
            func_name = f"_run_branch_{safe_nid}_{safe_branch}"

            stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_t", ctx=ast.Store())],
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="threading", ctx=ast.Load()),
                            attr="Thread",
                            ctx=ast.Load(),
                        ),
                        args=[],
                        keywords=[
                            ast.keyword(arg="target", value=ast.Name(id=func_name, ctx=ast.Load())),
                            ast.keyword(arg="args", value=ast.Tuple(
                                elts=[
                                    ast.Name(id="results", ctx=ast.Load()),
                                    ast.Name(id="_callbacks", ctx=ast.Load()),
                                    ast.Name(id="skip_map", ctx=ast.Load()),
                                    ast.Name(id="cache", ctx=ast.Load()),
                                ],
                                ctx=ast.Load(),
                            )),
                            ast.keyword(arg="daemon", value=ast.Constant(True)),
                        ],
                    ),
                )
            )
            stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="_t", ctx=ast.Load()),
                            attr="start",
                            ctx=ast.Load(),
                        ),
                        args=[],
                        keywords=[],
                    ),
                )
            )
            stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id=thread_tracker_name, ctx=ast.Load()),
                            attr="append",
                            ctx=ast.Load(),
                        ),
                        args=[ast.Name(id="_t", ctx=ast.Load())],
                        keywords=[],
                    ),
                )
            )

        return stmts

    def _collect_scope_inner_nodes(self, scope_id, node, scope_config):
        """Collect inner nodes of a ScopeNode from the scope flow document.

        The scope's inner flow is stored as a separate flow document whose ID
        is saved in config.scopeFlowId (e.g. "scope-flow-main-scopeNode-xxx").
        The user edits this flow document in a separate browser tab via ?flow=... query param.

        Returns a list of inner node dicts and scope-internal edges.
        """
        scope_flow_id = scope_config.get("scopeFlowId", "")
        if not scope_flow_id:
            return [], []

        # Load the scope flow document from the database
        from .flow_store import load_flow
        scope_flow = load_flow(scope_flow_id)
        if not scope_flow:
            return [], []

        inner_nodes = scope_flow.get("nodes", []) if isinstance(scope_flow, dict) else []
        inner_edges = scope_flow.get("edges", []) if isinstance(scope_flow, dict) else []

        # Filter edges to only scope-internal edges
        inner_node_ids = {n["id"] for n in inner_nodes}
        internal_edges = [
            e for e in inner_edges
            if e.get("source") in inner_node_ids and e.get("target") in inner_node_ids
        ]

        return inner_nodes, internal_edges

    def _emit_scope_inner_code(self, scope_id, inner_nodes, internal_edges,
                                node_map, input_schemas, function_handle_map,
                                regular_schemas, async_output_map,
                                voice_config_map, scope_input_names=None):
        """Emit the inner nodes of a scope as a string of Python code.

        Each inner node is emitted using its own emitter, with its inputs
        resolved from other inner nodes' results. The emitted code is
        unparsed to a string and concatenated.

        Before inner nodes, injects a setup block that bridges scope input
        variables into the results dict so inner nodes can access them.

        Args:
            scope_input_names: list of scope input variable names to bridge

        Returns a string of Python code that gets substituted into {{Node_Blocks}}.
        """
        if not inner_nodes:
            return ""

        # Build setup block: inject scope inputs into results dict so inner nodes
        # can reference them as if they came from upstream nodes.
        # The pattern: results["__scope_in__<name>"] = {"outputs": {"output": <value>}}
        # Inner nodes can then wire their input handles to __scope_in__<name>.
        setup_lines = []
        if scope_input_names:
            setup_lines.append("# Auto: scope inputs available to inner nodes")
            for inp_name in scope_input_names:
                safe_name = inp_name.replace("-", "_").replace(" ", "_")
                setup_lines.append(
                    f'results["__scope_in__{safe_name}"] = {{"outputs": {{"output": _scope_inputs.get("{inp_name}")}}}}'
                )
            setup_lines.append("")

        # Build scoped node_map from inner nodes + internal edges
        scoped_node_map = build_node_map(inner_nodes)
        # Wire internal edges
        for edge in internal_edges:
            src = edge["source"]
            tgt = edge["target"]
            if src in scoped_node_map:
                scoped_node_map[src]["downstream_edges"].append(edge)
            if tgt in scoped_node_map:
                scoped_node_map[tgt]["upstream_edges"].append(edge)

        # Build input schemas for inner nodes
        scoped_input_schemas = build_input_schemas(scoped_node_map)

        # Build voice config map for inner nodes (voice nodes connected via voice-config)
        scoped_voice_config_map = {}
        for inner_nid, entry in scoped_node_map.items():
            for edge in entry["upstream_edges"]:
                target_handle = edge.get("targetHandle", "")
                if target_handle == VOICE_CONFIG_HANDLE:
                    source_id = edge["source"]
                    source_entry = scoped_node_map.get(source_id, {})
                    source_node = source_entry.get("node", {})
                    source_config = source_node.get("config", {})
                    scoped_voice_config_map[inner_nid] = {
                        "ttsUrl": source_config.get("ttsUrl", ""),
                        "ttsApiKey": source_config.get("ttsApiKey", ""),
                        "ttsModel": source_config.get("ttsModel", "suno/bark"),
                        "ttsVoice": source_config.get("ttsVoice", "default"),
                    }
                    break

        # Find the start node(s) — nodes with no upstream edges within the scope
        start_nodes = []
        for nid, entry in scoped_node_map.items():
            if not entry["upstream_edges"]:
                start_nodes.append(nid)

        # Topological sort of inner nodes
        all_inner_ids = list(scoped_node_map.keys())
        inner_order = topological_sort_of_set(all_inner_ids, scoped_node_map)

        # Emit each inner node and collect the code as strings
        emitted_lines = []
        for nid in inner_order:
            entry = scoped_node_map.get(nid)
            if not entry:
                continue
            node = entry["node"]
            ntype = node.get("type")
            config = node.get("config", {})
            schemas = scoped_input_schemas.get(nid, [])

            emitter = get_emitter(ntype)
            if not emitter:
                continue

            fn_handles = function_handle_map.get(nid, [])
            voice_cfg = scoped_voice_config_map.get(nid) or voice_config_map.get(nid)

            # Use the same wrapping logic as the main compile loop,
            # but skip the cache check so inner nodes re-execute each loop iteration
            if fn_handles:
                exec_stmts = wrap_node_execution(
                    nid, ntype, node, regular_schemas.get(nid, []),
                    config, emitter,
                    function_handles=fn_handles,
                    node_map=node_map,
                    fn_schemas_map=regular_schemas,
                    async_output_map=async_output_map,
                    function_handle_map=function_handle_map,
                    voice_config=voice_cfg,
                    skip_cache=True,
                )
            elif voice_cfg:
                exec_stmts = wrap_node_execution(
                    nid, ntype, node, schemas, config, emitter,
                    voice_config=voice_cfg,
                    skip_cache=True,
                )
            else:
                exec_stmts = wrap_node_execution(
                    nid, ntype, node, schemas, config, emitter,
                    node_map=node_map,
                    skip_cache=True,
                )

            # Convert AST statements to string
            for stmt in exec_stmts:
                ast.fix_missing_locations(stmt)
                code_str = ast.unparse(stmt)
                if code_str:
                    emitted_lines.append(code_str)

        # Prepend setup lines (scope input bridge) before inner node code
        full_lines = setup_lines + emitted_lines
        return "\n".join(full_lines)

    def _build_splitter_body(self, nid, entry, node, input_schemas, node_map, splitter_nodes,
                            thread_tracker_name="_all_branch_threads"):
        """Build AST statements for a splitter node: execute splitter then spawn branch threads.
        
        Branches are spawned as daemon threads and run independently. The parent plan
        continues immediately without waiting for branch threads to finish.
        Join nodes within branches handle synchronization via _join_sync barrier.
        
        Args:
            thread_tracker_name: Name of the list variable to track spawned threads.
                                 Defaults to "_all_branch_threads" (top-level compiled_flow).
                                 Can be set to a different name for nested splitters.
        """
        stmts = []

        config = node.get("config", {})
        schemas = input_schemas.get(nid, [])
        emitter = get_emitter("splitterNode")

        if emitter:
            emitted = emitter.emit(nid, node, schemas, config)
            stmts.extend(emitted)
        else:
            stmts.append(
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Name(id="results", ctx=ast.Store()),
                            slice=ast.Constant(nid),
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Dict(
                        keys=[ast.Constant("error")],
                        values=[ast.Constant("No emitter for splitterNode")],
                    ),
                )
            )
            return stmts

        # Add thread spawning
        stmts.extend(self._build_splitter_thread_spawn(nid, entry, thread_tracker_name))

        return stmts

    def _add_branch_functions(self, module, splitter_nodes, node_map, input_schemas,
                               function_handle_map=None, regular_schemas=None,
                               async_output_map=None,
                               voice_config_map=None):
        """Add branch runner functions to the module as module-level FunctionDefs.
        
        Each branch function is a fully independent thread that executes nodes
        downstream of a splitter. Join nodes within branches use a synchronized
        barrier: all upstream branches must arrive at the join before it executes,
        and only the last branch to arrive actually runs the join code.
        
        For join nodes with ref_count > 1, non-executing threads return immediately.
        Only the executing thread continues with nodes downstream of the join.
        
        Uses wrap_node_execution for non-join/non-splitter nodes, reducing duplication.
        """
        if function_handle_map is None:
            function_handle_map = {}
        if regular_schemas is None:
            regular_schemas = {}
        if async_output_map is None:
            async_output_map = {}
        
        from .emitter_wrapper import build_skip_return_block
        
        # Pre-compute join ref counts (number of upstream sources for each join)
        # and the downstream nodes after each join
        join_ref_counts = {}
        join_downstream_nodes = {}  # join_id -> list of downstream node IDs
        for nid, entry in node_map.items():
            if entry["node"].get("type") == "joinNode":
                upstream_sources = set()
                for edge in entry["upstream_edges"]:
                    upstream_sources.add(edge["source"])
                join_ref_counts[nid] = len(upstream_sources)
                # Get nodes downstream of this join (excluding the join itself)
                downstream = find_downstream_nodes(nid, node_map)
                downstream.discard(nid)
                # Topologically sort so they execute in correct dependency order
                join_downstream_nodes[nid] = topological_sort_of_set(downstream, node_map)

        for sid in splitter_nodes:
            entry = node_map.get(sid)
            if not entry:
                continue

            for edge in entry["downstream_edges"]:
                branch_start = edge["target"]
                branch_nodes = collect_branch_nodes(branch_start, node_map, {sid})
                safe_sid = sid.replace("-", "_")
                safe_branch = branch_start.replace("-", "_")
                func_name = f"_run_branch_{safe_sid}_{safe_branch}"

                func_body = []

                # Create a local thread tracker for nested splitters within this branch
                func_body.append(
                    ast.Assign(
                        targets=[ast.Name(id="_all_branch_threads", ctx=ast.Store())],
                        value=ast.List(elts=[], ctx=ast.Load()),
                    )
                )

                # Collect node execution statements into a try block.
                # The finally block joins sub-branch threads to prevent deadlocks:
                # if any node raises an exception, the thread still joins all nested
                # threads before exiting, so _join_sync barriers don't hang.
                try_body = []

                for bnid in branch_nodes:
                    node_entry = node_map.get(bnid)
                    if not node_entry:
                        continue
                    bnode = node_entry["node"]
                    bntype = bnode.get("type")

                    if bntype == "joinNode":
                        ref_count = join_ref_counts.get(bnid, 0)
                        
                        if ref_count > 1:
                            # Skip check before _join_sync: if join is skipped, return immediately
                            skip_block = build_skip_return_block(bnid, bntype, bnode)
                            try_body.append(
                                ast.If(
                                    test=ast.Call(
                                        func=ast.Attribute(
                                            value=ast.Name(id="skip_map", ctx=ast.Load()),
                                            attr="get",
                                            ctx=ast.Load(),
                                        ),
                                        args=[ast.Constant(bnid)],
                                        keywords=[],
                                    ),
                                    body=skip_block,
                                    orelse=[],
                                )
                            )

                            # Build the join execution block (without sync - sync added separately)
                            join_exec_body = self._build_join_execution_stmts(
                                bnid, bnode, input_schemas.get(bnid, []),
                                bnode.get("config", {})
                            )

                            # Add downstream nodes after join (only for executing thread)
                            down_ids = join_downstream_nodes.get(bnid, [])
                            
                            # Identify nodes downstream of splitters within the join's
                            # downstream region - handled by sub-branch threads
                            splitter_downstream_set = set()
                            for dnid in down_ids:
                                dn_entry_check = node_map.get(dnid)
                                if dn_entry_check and dn_entry_check["node"].get("type") == "splitterNode":
                                    sd_set = find_downstream_nodes(dnid, node_map)
                                    sd_set.discard(dnid)
                                    splitter_downstream_set.update(sd_set)
                            
                            for dnid in down_ids:
                                if dnid in branch_nodes:
                                    continue
                                if dnid in splitter_downstream_set:
                                    continue
                                dn_entry = node_map.get(dnid)
                                if not dn_entry:
                                    continue
                                dn_node = dn_entry["node"]
                                dn_type = dn_node.get("type")
                                dn_config = dn_node.get("config", {})
                                dn_schemas = input_schemas.get(dnid, [])
                                dn_voice_cfg = voice_config_map.get(dnid) if voice_config_map else None
                                
                                if dn_type == "splitterNode":
                                    # Splitter inside join's downstream: wrap_node_execution handles
                                    # skip/cache/callback/emitter, then add thread spawning
                                    dn_emitter = get_emitter(dn_type)
                                    join_exec_body.extend(
                                        wrap_node_execution(dnid, dn_type, dn_node, dn_schemas, dn_config, dn_emitter)
                                    )
                                    join_exec_body.extend(
                                        self._build_splitter_thread_spawn(dnid, dn_entry, "_all_branch_threads")
                                    )
                                else:
                                    # Check if downstream node has function handles
                                    dn_emitter = get_emitter(dn_type)
                                    dn_fn_handles = function_handle_map.get(dnid, [])
                                    if dn_fn_handles and dn_emitter:
                                        join_exec_body.extend(
                                            wrap_node_execution(
                                                dnid, dn_type, dn_node,
                                                regular_schemas.get(dnid, []),
                                                dn_config, dn_emitter,
                                                function_handles=dn_fn_handles,
                                                node_map=node_map,
                                                fn_schemas_map=regular_schemas,
                                                async_output_map=async_output_map,
                                                function_handle_map=function_handle_map,
                                                voice_config=dn_voice_cfg,
                                            )
                                        )
                                    elif dn_voice_cfg and dn_emitter:
                                        join_exec_body.extend(
                                            wrap_node_execution(
                                                dnid, dn_type, dn_node,
                                                dn_schemas, dn_config, dn_emitter,
                                                voice_config=dn_voice_cfg,
                                            )
                                        )
                                    else:
                                        # Use unified wrapper for downstream nodes
                                        join_exec_body.extend(
                                            wrap_node_execution(dnid, dn_type, dn_node, dn_schemas, dn_config, dn_emitter)
                                        )

                            # Wrap join sync + execution in a nested try/finally so that
                            # _join_sync is ALWAYS called via the finally, even if
                            # the join execution or downstream nodes raise an exception.
                            # This prevents other waiting threads from hanging.
                            # Use a flag to ensure sync is only called once.
                            join_wrapper_body = [
                                ast.Assign(
                                    targets=[ast.Name(id="_sync_called", ctx=ast.Store())],
                                    value=ast.Constant(False),
                                ),
                                ast.Try(
                                    body=[
                                        # Multi-source join: use sync barrier.
                                        # Only the last thread executes join + downstream.
                                        ast.Assign(
                                            targets=[ast.Name(id="_should_execute", ctx=ast.Store())],
                                            value=ast.Call(
                                                func=ast.Name(id="_join_sync", ctx=ast.Load()),
                                                args=[
                                                    ast.Constant(bnid),
                                                    ast.Constant(ref_count),
                                                ],
                                                keywords=[ast.keyword(arg="timeout", value=ast.Constant(300))],
                                            ),
                                        ),
                                        ast.Assign(
                                            targets=[ast.Name(id="_sync_called", ctx=ast.Store())],
                                            value=ast.Constant(True),
                                        ),
                                        # If block: executing thread runs join + downstream
                                        ast.If(
                                            test=ast.Name(id="_should_execute", ctx=ast.Load()),
                                            body=join_exec_body,
                                            orelse=[ast.Return(value=ast.Constant(None))],
                                        ),
                                    ],
                                    handlers=[],
                                    orelse=[],
                                    finalbody=[
                                        # If _join_sync was not called (e.g. exception before it),
                                        # call it in finally to unblock other threads.
                                        # The call's return value doesn't matter since this thread
                                        # is about to die from the original exception.
                                        ast.If(
                                            test=ast.UnaryOp(
                                                op=ast.Not(),
                                                operand=ast.Name(id="_sync_called", ctx=ast.Load()),
                                            ),
                                            body=[
                                                ast.Expr(
                                                    value=ast.Call(
                                                        func=ast.Name(id="_join_sync", ctx=ast.Load()),
                                                        args=[
                                                            ast.Constant(bnid),
                                                            ast.Constant(ref_count),
                                                        ],
                                                        keywords=[ast.keyword(arg="timeout", value=ast.Constant(30))],
                                                    ),
                                                ),
                                            ],
                                            orelse=[],
                                        ),
                                    ],
                                ),
                            ]
                            try_body.extend(join_wrapper_body)
                        else:
                            # Single-source join: no sync needed
                            config = bnode.get("config", {})
                            schemas = input_schemas.get(bnid, [])
                            emitter = get_emitter(bntype)
                            if emitter:
                                try_body.extend(emitter.emit(bnid, bnode, schemas, config))
                    else:
                        # Non-join node: use unified wrapper
                        config = bnode.get("config", {})
                        schemas = input_schemas.get(bnid, [])
                        emitter = get_emitter(bntype)
                        fn_handles = function_handle_map.get(bnid, [])
                        voice_cfg = voice_config_map.get(bnid) if voice_config_map else None
                        if fn_handles and emitter:
                            try_body.extend(
                                wrap_node_execution(
                                    bnid, bntype, bnode,
                                    regular_schemas.get(bnid, []),
                                    config, emitter,
                                    function_handles=fn_handles,
                                    node_map=node_map,
                                    fn_schemas_map=regular_schemas,
                                    async_output_map=async_output_map,
                                    function_handle_map=function_handle_map,
                                    voice_config=voice_cfg,
                                )
                            )
                        elif voice_cfg and emitter:
                            try_body.extend(
                                wrap_node_execution(
                                    bnid, bntype, bnode,
                                    schemas, config, emitter,
                                    voice_config=voice_cfg,
                                )
                            )
                        else:
                            try_body.extend(
                                wrap_node_execution(bnid, bntype, bnode,
                                                     schemas, config, emitter)
                            )

                        # If this is a nested splitter, add thread spawning after the node execution
                        if bntype == "splitterNode":
                            try_body.extend(
                                self._build_splitter_thread_spawn(bnid, node_entry, "_all_branch_threads")
                            )

                # Wrap the execution body in try/finally to protect against deadlocks.
                # The finally block joins any nested sub-branch threads so that even
                # if a node raises an exception, the thread doesn't exit without
                # waiting for its children, which would hang _join_sync barriers.
                finally_body = [
                    ast.For(
                        target=ast.Name(id="_t", ctx=ast.Store()),
                        iter=ast.Name(id="_all_branch_threads", ctx=ast.Load()),
                        body=[
                            ast.Expr(
                                value=ast.Call(
                                    func=ast.Attribute(
                                        value=ast.Name(id="_t", ctx=ast.Load()),
                                        attr="join",
                                        ctx=ast.Load(),
                                    ),
                                    args=[],
                                    keywords=[],
                                ),
                            )
                        ],
                        orelse=[],
                    )
                ]
                func_body.append(
                    ast.Try(
                        body=try_body,
                        handlers=[],
                        orelse=[],
                        finalbody=finally_body,
                    )
                )

                # Create the function definition
                func_def = ast.FunctionDef(
                    name=func_name,
                    args=ast.arguments(
                        posonlyargs=[],
                        args=[
                            ast.arg(arg="results", annotation=None),
                            ast.arg(arg="_callbacks", annotation=None),
                            ast.arg(arg="skip_map", annotation=None),
                            ast.arg(arg="cache", annotation=None),
                        ],
                        vararg=None,
                        kwonlyargs=[],
                        kw_defaults=[],
                        kwarg=None,
                        defaults=[],
                    ),
                    body=func_body,
                    decorator_list=[],
                    returns=None,
                )
                module.body.append(func_def)

    def _build_join_execution_stmts(self, bnid, bnode, schemas, config):
        """
        Build AST statements for executing a join node.
        Used in branch functions where the join emitter code runs.
        Includes the on_node_start callback inside the execution block
        so it only fires for the thread that actually executes the join.
        Returns a list of ast.stmt.
        """
        emitter = get_emitter("joinNode")
        stmts = []
        # Emit on_node_start inside the execution block
        stmts.append(
            ast.If(
                test=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_callbacks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[ast.Constant("on_node_start")],
                    keywords=[],
                ),
                body=[
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Subscript(
                                value=ast.Name(id="_callbacks", ctx=ast.Load()),
                                slice=ast.Constant("on_node_start"),
                                ctx=ast.Load(),
                            ),
                            args=[ast.Constant(bnid)],
                            keywords=[],
                        )
                    )
                ],
                orelse=[],
            )
        )
        if emitter:
            stmts.extend(emitter.emit(bnid, bnode, schemas, config))
        else:
            stmts.append(
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Name(id="results", ctx=ast.Store()),
                            slice=ast.Constant(bnid),
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Dict(
                        keys=[ast.Constant("error")],
                        values=[ast.Constant(f"No emitter for joinNode")],
                    ),
                )
            )
        return stmts
