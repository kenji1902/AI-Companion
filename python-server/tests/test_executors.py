"""Quick test of node executors."""
import json
from ai_companion.node_executor import execute_node, execute_node_stream

# Test 1: inputNode
result = execute_node({
    "node_id": "input-1",
    "node_type": "inputNode",
    "inputs": {},
    "config": {"description": "Hello world"},
})
print("InputNode:", result["outputs"])

# Test 2: transformNode (non-streaming)
result = execute_node({
    "node_id": "transform-1",
    "node_type": "transformNode",
    "inputs": {"a": "2", "b": "3"},
    "config": {
        "code": "result = int(a) + int(b)",
        "inputs": {"a": {"default": "0"}, "b": {"default": "0"}},
        "outputs": {"result": {}},
    },
})
print("TransformNode:", result["outputs"])

# Test 3: streaming transformNode
print("Stream:")
for event in execute_node_stream({
    "node_id": "transform-2",
    "node_type": "transformNode",
    "inputs": {"x": "10"},
    "config": {
        "code": "print(f'x is {x}')\nresult = x * 2",
        "inputs": {"x": {"default": "0"}},
        "outputs": {"result": {}},
    },
}):
    if event["type"] == "stdout":
        print(f"  stdout: {event['line']}")
    elif event["type"] == "result":
        print(f"  result: {event['data']['outputs']}")

# Test 4: unknown node type
result = execute_node({
    "node_id": "unknown-1",
    "node_type": "unknownNode",
    "inputs": {},
    "config": {},
})
print("Unknown:", result["error"])

# Test 5: streaming unknown node type
for event in execute_node_stream({
    "node_id": "unknown-2",
    "node_type": "unknownNode",
    "inputs": {},
    "config": {},
}):
    print(f"Stream unknown: {event['data']['error']}")

print("\nAll OK!")
