#!/usr/bin/env python3
"""
Standalone flow runner — test and execute pipeline nodes without the UI.

Use cases:
  1. Quick-test a transform node's Python code
  2. Run a single node with ad-hoc inputs
  3. Run a full flow definition (JSON file with nodes + edges)

Usage:
  # Quick-test a code snippet
  python run_flow.py test --code "result = int(a) + int(b)" --input-file test-data/simple_transform.json

  # Quick-test with inline inputs
  python run_flow.py test --code "result = 'Hello ' + name" --inputs "{'name': 'World'}"

  # Run a single transform node using an input file
  python run_flow.py single --type transform --code "result = int(x) * int(y)" --input-file test-data/simple_transform.json

  # Run a full flow from a saved JSON file
  python run_flow.py flow test-data/sample_flow.json --start transform-1

  # Run a flow and let the script auto-detect the start node
  python run_flow.py flow test-data/sample_flow.json

See docs/FLOW_RUNNER.md for detailed documentation.
"""

import argparse
import json
import sys
import os

# Add the python-server directory to the path so we can import the executor
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "python-server"))

from ai_companion.node_executor import execute_node


# ──────────────────────────────────────────────
#  Helpers
# ──────────────────────────────────────────────


def load_flow_from_file(path: str) -> dict:
    """Load a serialized flow JSON file (same format as save/load)."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # Support both top-level format and nested data format
    if "nodes" in data:
        return data
    if "data" in data and isinstance(data["data"], str):
        return json.loads(data["data"])
    if "data" in data and isinstance(data["data"], dict):
        return data["data"]
    return data


def resolve_inputs(node_id: str, graph: dict, results: dict) -> dict:
    """Resolve input values for a node from upstream execution results."""
    entry = graph.get(node_id)
    if not entry:
        return {}

    inputs = {}
    for edge in entry.get("upstream", []):
        source_result = results.get(edge["source"])
        if not source_result:
            continue
        source_outputs = source_result.get("outputs", {})
        source_value = (
            source_outputs.get(edge.get("sourceHandle"))
            or source_outputs.get("output")
            or source_outputs.get("result")
        )
        target_handle = edge.get("targetHandle", "")
        var_prefix = "var-"
        input_name = target_handle[len(var_prefix):] if target_handle.startswith(var_prefix) else target_handle
        inputs[input_name] = source_value

    return inputs


def build_graph(nodes: list, edges: list) -> dict:
    """Build a graph adjacency from nodes and edges."""
    graph = {}
    for node in nodes:
        graph[node["id"]] = {"node": node, "upstream": [], "downstream": []}
    for edge in edges:
        src = edge.get("source")
        tgt = edge.get("target")
        if src in graph:
            graph[src]["downstream"].append(edge)
        if tgt in graph:
            graph[tgt]["upstream"].append(edge)
    return graph


def topological_sort(start_node_id: str, graph: dict) -> list:
    """Get execution order: upstream nodes first, then the start node."""
    visited = set()
    order = []

    def collect_upstream(node_id):
        if node_id in visited:
            return
        visited.add(node_id)
        entry = graph.get(node_id)
        if not entry:
            return
        for edge in entry.get("upstream", []):
            collect_upstream(edge["source"])
        order.append(node_id)

    collect_upstream(start_node_id)
    return order


def build_config(node: dict) -> dict:
    """Build a config object from a flow node dict (same as graphResolver)."""
    data = node.get("data", {})
    config = {}

    if node.get("type") == "transformNode":
        variables = data.get("variables", [])
        inputs = {}
        for v in variables:
            inputs[v["name"]] = {"type": "any", "default": v.get("value", "")}
        config["inputs"] = inputs

        outputs = data.get("outputs", [])
        output_map = {}
        for o in outputs:
            output_map[o["name"]] = {"type": "any"}
        config["outputs"] = output_map

        config["code"] = data.get("code", "")

    if node.get("type") == "inputNode":
        config["description"] = data.get("description", "")

    return config


def pprint_result(result: dict, indent: int = 2) -> None:
    """Pretty-print an execution result."""
    node_id = result.get("node_id", "?")
    node_type = result.get("node_type", "?")
    outputs = result.get("outputs", {})
    error = result.get("error")
    log = result.get("execution_log", {})

    print(f"  Node:      {node_id}")
    print(f"  Type:      {node_type}")

    if error:
        print(f"  [ERROR]   {error}")

    if outputs:
        print(f"  Outputs:")
        for k, v in outputs.items():
            display = json.dumps(v) if not isinstance(v, str) else v
            print(f"    {k}: {display}")

    stdout = log.get("stdout", "")
    if stdout and stdout.strip():
        print(f"  Stdout:")
        for line in stdout.strip().split("\n"):
            print(f"    | {line}")

    print()


# ──────────────────────────────────────────────
#  Commands
# ──────────────────────────────────────────────


def cmd_single(args):
    """Run a single node with inline parameters."""
    # Load inputs from file or inline JSON
    if args.input_file:
        with open(args.input_file, "r") as f:
            inputs_data = json.load(f)
    else:
        inputs_data = json.loads(args.inputs) if args.inputs else {}

    body = {
        "node_id": args.id or f"{args.type}-test",
        "node_type": f"{args.type}Node",
        "node_label": args.label or args.type,
        "inputs": inputs_data,
        "config": {},
    }

    if args.type == "transform":
        body["config"] = {
            "code": args.code,
            "inputs": {},
            "outputs": {"result": {"type": "any"}},
        }
        if args.outputs:
            output_map = {}
            for o in args.outputs.split(","):
                output_map[o.strip()] = {"type": "any"}
            body["config"]["outputs"] = output_map

    elif args.type == "input":
        body["config"] = {"description": args.text or ""}

    result = execute_node(body)
    pprint_result(result)


def cmd_test(args):
    """Quick-test a transform code snippet with sample inputs."""
    # Load inputs from file or inline JSON
    if args.input_file:
        with open(args.input_file, "r") as f:
            inputs = json.load(f)
    else:
        inputs = json.loads(args.inputs) if args.inputs else {}

    body = {
        "node_id": "test-node",
        "node_type": "transformNode",
        "node_label": "Test",
        "inputs": inputs,
        "config": {
            "code": args.code,
            "inputs": {},
            "outputs": {"result": {"type": "any"}},
        },
    }
    if args.outputs:
        output_map = {}
        for o in args.outputs.split(","):
            output_map[o.strip()] = {"type": "any"}
        body["config"]["outputs"] = output_map

    result = execute_node(body)
    pprint_result(result)


def cmd_flow(args):
    """Run a full flow from a JSON file, starting from the specified node."""
    flow = load_flow_from_file(args.path)
    nodes = flow.get("nodes", [])
    edges = flow.get("edges", [])
    start_node_id = args.start

    if not nodes:
        print("[ERROR] No nodes found in flow file")
        sys.exit(1)

    if not start_node_id:
        # Default to the first node that has no incoming edges (likely an input node)
        upstream_ids = {e.get("target") for e in edges}
        for n in nodes:
            if n["id"] not in upstream_ids:
                start_node_id = n["id"]
                break
        if not start_node_id:
            start_node_id = nodes[0]["id"]
        print(f"[auto] No --start specified, defaulting to: {start_node_id}")

    if not any(n["id"] == start_node_id for n in nodes):
        print(f"[ERROR] Start node '{start_node_id}' not found in flow")
        available = [n["id"] for n in nodes]
        print(f"  Available nodes: {available}")
        sys.exit(1)

    graph = build_graph(nodes, edges)
    execution_order = topological_sort(start_node_id, graph)

    print(f"Flow: {flow.get('name', 'Unnamed')}")
    print(f"Start: {start_node_id}")
    print(f"Execution order: {execution_order}")
    print(f"{'=' * 50}")

    results = {}

    for node_id in execution_order:
        node = next((n for n in nodes if n["id"] == node_id), None)
        if not node:
            print(f"  [SKIP] {node_id} — not found in nodes list")
            continue

        print(f"  >> Executing: {node.get('data', {}).get('label', node_id)} ({node_id})")

        resolved_inputs = resolve_inputs(node_id, graph, results)
        if resolved_inputs:
            print(f"    Inputs: {json.dumps(resolved_inputs, default=str)}")

        config = build_config(node)
        body = {
            "node_id": node_id,
            "node_type": node.get("type"),
            "node_label": node.get("data", {}).get("label", node_id),
            "inputs": resolved_inputs,
            "config": config,
        }

        result = execute_node(body)
        results[node_id] = result
        pprint_result(result)

    print(f"{'=' * 50}")
    print("Done.")


# ──────────────────────────────────────────────
#  CLI
# ──────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Standalone flow runner — test pipeline nodes without the UI.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ── single ──
    single = subparsers.add_parser("single", help="Run a single node with inline params")
    single.add_argument("--type", required=True, choices=["input", "llm", "transform", "output"],
                        help="Node type")
    single.add_argument("--id", help="Node ID (defaults to autogenerated)")
    single.add_argument("--label", help="Node label")
    single.add_argument("--inputs", default="{}", help="JSON string of input values (use \\\" for quotes in shell)")
    single.add_argument("--input-file", help="JSON file with input values (alternative to --inputs)")
    single.add_argument("--code", help="Python code for transform node")
    single.add_argument("--outputs", help="Comma-separated output variable names for transform node")
    single.add_argument("--text", help="Description text for input node")

    # ── test ──
    test = subparsers.add_parser("test", help="Quick-test a transform code snippet")
    test.add_argument("--code", required=True, help="Python code to execute")
    test.add_argument("--inputs", default="{}", help="JSON string of input values (use \\\" for quotes in shell)")
    test.add_argument("--input-file", help="JSON file with input values (alternative to --inputs)")
    test.add_argument("--outputs", help="Comma-separated output variable names")

    # ── flow ──
    flow = subparsers.add_parser("flow", help="Run a full flow from a JSON file")
    flow.add_argument("path", help="Path to the flow JSON file")
    flow.add_argument("--start", help="Node ID to start execution from (default: first input node)")

    args = parser.parse_args()

    if args.command == "single":
        cmd_single(args)
    elif args.command == "test":
        cmd_test(args)
    elif args.command == "flow":
        cmd_flow(args)


if __name__ == "__main__":
    main()
