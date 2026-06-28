"""
Compiler Phases Package.

Splits the monolithic PipelineCompiler.compile() into three independent phases:
1. GraphAnalyzer — topological sort, reachability, splitter/join detection,
   fn-handle separation, voice config resolution
2. ExecutionPlanner — parent order vs branch order, collector/input/preprocessing
   detection, scope inner-node collection
3. CodeEmitter — assembles module-level AST (imports, helpers, collector infra,
   branch functions, main compiled_flow)

Usage:
    from .phase1_analyze import GraphAnalyzer
    from .phase2_plan import ExecutionPlanner
    from .phase3_emit import CodeEmitter

    analysis = GraphAnalyzer().analyze(nodes, edges, start_node_id)
    plan = ExecutionPlanner(analysis).plan()
    script = CodeEmitter(analysis, plan).emit()

Or via the PipelineCompiler wrapper:
    from .compiler import PipelineCompiler
    script = PipelineCompiler().compile(start_node_id, nodes, edges)
"""
