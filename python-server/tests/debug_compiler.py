"""
Debug tool for PipelineCompiler.

Usage:
    # From python-server directory:
    python -m tests.debug_compiler <mode> [args]

Modes:
    compile <start_node>           - Compile saved flow and print key stats
    compile-to-file <start_node>   - Compile and save to generated_script.py
    run <start_node>               - Compile and execute the flow (with callbacks)
    inspect-script <file>          - Inspect a generated script for structure
    trace-flow <start_node>        - Compile + print the business logic (skip preamble)
    quick-test                     - Test compilation with a simple known flow

Examples:
    python -m tests.debug_compiler compile outputNode-1780768494165
    python -m tests.debug_compiler compile-to-file outputNode-1780768494165
    python -m tests.debug_compiler run outputNode-1780768494165
    python -m tests.debug_compiler inspect-script compiled_flow-main.py
    python -m tests.debug_compiler trace-flow outputNode-1780768494165
"""

import sys
import json
import sqlite3
import os
import re

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'companion.db')


def load_flow(flow_id='flow-main'):
    """Load flow data from the sqlite database."""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute('SELECT data FROM flows WHERE id=?', (flow_id,)).fetchone()
    conn.close()
    if not row:
        print(f"Flow '{flow_id}' not found")
        sys.exit(1)
    flow = json.loads(row[0])
    return flow.get('nodes', []), flow.get('edges', [])


def compile_flow(start_node_id=None, nodes=None, edges=None):
    """Compile a flow and return the script."""
    from ai_companion.compiler import PipelineCompiler
    
    if nodes is None or edges is None:
        nodes, edges = load_flow()
    
    if start_node_id is None:
        output_nodes = [n['id'] for n in nodes if n['type'] == 'outputNode']
        start_node_id = output_nodes[-1] if output_nodes else nodes[-1]['id']
    
    compiler = PipelineCompiler()
    script = compiler.compile(start_node_id, nodes, edges)
    return script, nodes, edges, start_node_id


def mode_compile(args):
    """Compile the saved flow and print stats."""
    start_node = args[0] if args else None
    script, nodes, edges, start_id = compile_flow(start_node)
    
    print(f"Compiled {len(nodes)} nodes, {len(edges)} edges")
    print(f"Start node: {start_id}")
    print(f"Script: {len(script)} chars, {len(script.splitlines())} lines")
    
    # Count key structures
    print(f"\nStructure:")
    print(f"  Branch functions: {script.count('def _run_branch_')}")
    print(f"  Thread spawns: {script.count('threading.Thread(')}")
    print(f"  Join sync calls: {script.count('_join_sync(')}")
    
    # Check for potential issues
    lines = script.split('\n')
    issues = []
    for i, line in enumerate(lines):
        if 'KeyError' in line:
            issues.append(f"  Line {i}: potential KeyError in {line.strip()[:80]}")
    if issues:
        print(f"\nPotential issues:")
        for issue in issues:
            print(issue)
    else:
        print(f"\nNo obvious issues detected")


def mode_compile_to_file(args):
    """Compile and save to file."""
    start_node = args[0] if args else None
    output_file = args[1] if len(args) > 1 else 'generated_script.py'
    
    script, nodes, edges, start_id = compile_flow(start_node)
    
    with open(output_file, 'w') as f:
        f.write(script)
    
    print(f"Script saved to {output_file}")
    print(f"Start node: {start_id}")
    print(f"{len(script.splitlines())} lines")


def mode_inspect_script(args):
    """Inspect a generated script for structure issues."""
    if not args:
        print("Usage: inspect-script <file>")
        return
    
    with open(args[0]) as f:
        script = f.read()
    
    lines = script.split('\n')
    
    print(f"Script: {len(lines)} lines")
    
    # Find all branch functions
    branch_funcs = []
    for i, line in enumerate(lines):
        m = re.match(r'def (_run_branch_\w+)\(', line)
        if m:
            branch_funcs.append((i, m.group(1)))
    
    print(f"\nBranch functions ({len(branch_funcs)}):")
    for line_no, name in branch_funcs:
        print(f"  Line {line_no}: {name}")
    
    # Within each branch, find what nodes it contains
    print(f"\nNode distribution per branch:")
    for idx, (start_line, name) in enumerate(branch_funcs):
        end_line = branch_funcs[idx+1][0] if idx + 1 < len(branch_funcs) else len(lines)
        body = '\n'.join(lines[start_line:end_line])
        
        # Find nodes that are defined in this branch (results['id'] = {'node_id':...})
        defined = re.findall(r"results\['([^']+)'\]\s*=\s*\{", body)
        
        print(f"  {name}:")
        if defined:
            print(f"    Nodes: {', '.join(defined)}")
        else:
            # Check for splitter spawning (if no node results, maybe spawns sub-branches)
            spawns = re.findall(r"target=_run_branch_(\w+)", body)
            if spawns:
                print(f"    Spawns threads: {', '.join(spawns)}")
            else:
                print(f"    (no node results or thread spawns)")
    
    # Check for join -> splitter sequences
    print(f"\nJoin -> Splitter sequences:")
    for i, line in enumerate(lines):
        if '_join_sync(' in line:
            join_name = re.search(r"_join_sync\('([^']+)'", line)
            if join_name:
                jid = join_name.group(1)
                for j in range(i, min(i+30, len(lines))):
                    if 'skip_map.get' in lines[j]:
                        skip_id = re.search(r"skip_map\.get\('([^']+)'", lines[j])
                        if skip_id:
                            skip_nid = skip_id.group(1)
                            nearby = '\n'.join(lines[j:min(j+10, len(lines))])
                            if 'splitterNode' in nearby:
                                print(f"  Line {i}: join '{jid}' -> line {j}: splitter '{skip_nid}'")


def mode_trace_flow(args):
    """Compile and print the business logic (skip preamble/infra)."""
    start_node = args[0] if args else None
    script, nodes, edges, start_id = compile_flow(start_node)
    
    lines = script.split('\n')
    
    # Find where branch functions start
    start_idx = 0
    for i, line in enumerate(lines):
        if line.startswith('def _run_branch_'):
            start_idx = i
            break
    
    print(f"# Compiled from start node: {start_id}")
    print(f"# {len(nodes)} nodes, {len(edges)} edges")
    print()
    for line in lines[start_idx:]:
        print(line)


def mode_run(args):
    """Compile and execute the flow with callback instrumentation."""
    start_node = args[0] if args else None
    script, nodes, edges, start_id = compile_flow(start_node)
    
    import time
    
    events = []
    
    def on_node_start(nid):
        events.append(f"[START] {nid}")
    
    def on_node_result(result):
        nid = result.get('node_id', '?')
        outs = result.get('outputs', {})
        err = result.get('error')
        status = f"OK outs={outs}" if not err else f"ERROR: {err}"
        events.append(f"[RESULT] {nid}: {status}")
    
    def on_node_stdout(nid, line):
        events.append(f"[STDOUT] {nid}: {line.strip()}")
    
    print(f"Running compiled flow from '{start_id}'...")
    print(f"  {len(nodes)} nodes, {len(edges)} edges")
    print()
    
    t0 = time.time()
    ns = {}
    try:
        exec(script, ns)
        results = ns["compiled_flow"](
            results=None,
            _callbacks={
                "on_node_start": on_node_start,
                "on_node_result": on_node_result,
                "on_node_stdout": on_node_stdout,
            }
        )
    except Exception as e:
        print(f"[ERROR] Execution failed: {e}")
        import traceback
        traceback.print_exc()
        return
    
    elapsed = time.time() - t0
    
    print(f"Execution completed in {elapsed:.3f}s")
    print()
    print("=== Event Stream ===")
    for event in events:
        print(f"  {event}")
    print()
    print("=== Final Results ===")
    for nid in sorted(results.keys()):
        result = results[nid]
        err = result.get('error')
        outs = result.get('outputs', {})
        skipped = result.get('_skipped', False)
        label = f"{'[SKIP]' if skipped else '[OK]'}"
        if err:
            print(f"  {label} {nid}: ERROR: {err}")
        else:
            print(f"  {label} {nid}: outputs={outs}")


def mode_quick_test(args):
    """Quick test with a known working flow to verify compilation."""
    test_nodes = [
        { "id": "input-1", "type": "inputNode", "data": {"label": "Input"}, 
          "config": {"fields": [{"name": "text", "type": "text", "default": "hello"}]} },
        { "id": "transform-1", "type": "transformNode", "data": {"label": "T1"}, 
          "config": {"inputs": {"text": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
                     "code": "result = text or ''"} },
        { "id": "join-1", "type": "joinNode", "data": {"label": "Join"}, 
          "config": {"inputs": {"v1": {"type": "text"}}, "outputs": {"out1": {"type": "text"}},
                     "code": "result = v1"} },
        { "id": "output-1", "type": "outputNode", "data": {"label": "Output"}, 
          "config": {"fields": [{"name": "result", "type": "text"}]} }
    ]
    test_edges = [
        {"source": "input-1", "sourceHandle": "output", "target": "transform-1", "targetHandle": "var-input_1"},
        {"source": "transform-1", "sourceHandle": "out1", "target": "join-1", "targetHandle": "var-v1"},
        {"source": "join-1", "sourceHandle": "out1", "target": "output-1", "targetHandle": "var-input_1"},
    ]
    
    from ai_companion.compiler import PipelineCompiler
    compiler = PipelineCompiler()
    
    try:
        script = compiler.compile("output-1", test_nodes, test_edges)
        print(f"[OK] Quick test compiled successfully ({len(script.splitlines())} lines)")
        return True
    except Exception as e:
        print(f"[FAIL] Quick test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    
    mode = sys.argv[1]
    args = sys.argv[2:]
    
    modes = {
        'compile': mode_compile,
        'compile-to-file': mode_compile_to_file,
        'run': mode_run,
        'inspect-script': mode_inspect_script,
        'trace-flow': mode_trace_flow,
        'quick-test': mode_quick_test,
    }
    
    if mode in modes:
        modes[mode](args)
    else:
        print(f"Unknown mode: {mode}")
        print(__doc__)
