"""
Real-time flow runner.

Usage:
    python run_flow.py compile <flow_id>         # Print compiled script
    python run_flow.py run <flow_id>              # Run flow with streaming output
    python run_flow.py run <flow_id> <node_id>    # Run from specific node

The compiled script's `compiled_flow()` function accepts callbacks:
    - on_node_start(nid): called when a node begins execution
    - on_node_result(result): called with the result dict when a node finishes
    - on_node_stdout(nid, line): called for each print() line in real-time

This script wires those callbacks to print output immediately as the flow runs,
rather than waiting for everything to finish.
"""

import sys
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ai_companion.compiler import PipelineCompiler
from ai_companion.utils.flow_store import load_flow


def compile_flow(flow_id):
    """Compile a saved flow and return the script."""
    flow = load_flow(flow_id)
    if flow is None:
        print(f"Error: Flow '{flow_id}' not found")
        sys.exit(1)
    
    start_node_id = flow.get("start_node_id")
    nodes = flow.get("nodes", [])
    edges = flow.get("edges", [])
    options = flow.get("options", {})
    
    compiler = PipelineCompiler()
    script = compiler.compile(start_node_id, nodes, edges, options)
    return script, start_node_id


def run_flow(flow_id, start_from=None):
    """Compile and run a flow with real-time streaming output."""
    script, default_start = compile_flow(flow_id)
    start_node = start_from or default_start

    if not start_node:
        print("Error: No start_node_id found in flow, and none provided")
        print("Usage: python run_flow.py run <flow_id> <start_node_id>")
        sys.exit(1)

    # Build color mapping for node IDs
    colors = [
        "\033[36m",  # cyan
        "\033[33m",  # yellow
        "\033[35m",  # magenta
        "\033[32m",  # green
        "\033[34m",  # blue
        "\033[31m",  # red
        "\033[37m",  # white
    ]
    reset = "\033[0m"
    bold = "\033[1m"

    ns = {}
    exec(script, ns)

    print(f"\n{bold}=== Running flow (from node: {start_node}) ==={reset}")
    print(f"{bold}Time format: seconds since epoch{reset}\n")

    def on_node_start(nid):
        ts = time.strftime("%H:%M:%S")
        print(f"\n{colors[0]}[{ts} START]{reset} {bold}{nid}{reset}")

    def on_node_result(result):
        nid = result.get("node_id", "?")
        outs = result.get("outputs", {})
        err = result.get("error")
        
        # Color cycle based on node id hash
        color = colors[hash(nid) % len(colors)]
        
        # Format outputs for display
        if isinstance(outs, dict):
            out_str = ", ".join(f"{k}={repr(v)[:80]}" for k, v in outs.items())
        else:
            out_str = repr(outs)[:200]
        
        status = f"{color}✓{reset}" if not err else f"{bold}\033[31m✗{reset}"
        print(f"  {status} {bold}{nid}{reset} outputs={{{out_str}}}", end="")
        if err:
            print(f" error={err}")
        else:
            print()

    def on_node_stdout(nid, line):
        color = colors[hash(nid) % len(colors)]
        stripped = line.strip()
        if stripped:
            print(f"  {color}├──{reset} {stripped}")

    try:
        results = ns["compiled_flow"](
            results=None,
            _callbacks={
                "on_node_start": on_node_start,
                "on_node_result": on_node_result,
                "on_node_stdout": on_node_stdout,
            },
        )

        print(f"\n{bold}=== Done ==={reset}")
        
        # Print final summary
        print(f"\n{bold}Final outputs:{reset}")
        for nid, r in sorted(results.items()):
            if r.get("_skipped"):
                continue
            outs = r.get("outputs", {})
            if isinstance(outs, dict) and outs:
                for k, v in outs.items():
                    print(f"  {nid}.{k} = {repr(v)[:100]}")

    except Exception as e:
        print(f"\n\033[31mError: {e}\033[0m")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1]
    flow_id = sys.argv[2]

    if command == "compile":
        script, _ = compile_flow(flow_id)
        print(script)
    elif command == "run":
        start_from = sys.argv[3] if len(sys.argv) > 3 else None
        run_flow(flow_id, start_from)
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)

