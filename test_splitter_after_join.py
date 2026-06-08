"""
Test: Splitter node after a join node.

Flow:
  input1 -> transform1 -> splitter -> transform2 -> join
                                   \-> transform3 -> join
                                                    -> splitter -> transform4 -> output1
                                                               \-> transform5 -> output2

The splitter is AFTER the join - only the executing branch thread reaches it.
It must spawn sub-branch threads for transform4 and transform5.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'python-server'))

from ai_companion.compiler import PipelineCompiler

# Build nodes
nodes = [
    {"id": "input-1", "type": "inputNode", "data": {"label": "Input 1"}, "config": {"outputs": {"out-1": {"type": "string"}}, "fields": [{"name": "input-1", "type": "text", "default": "hello"}]}},
    {"id": "transform-1", "type": "transformNode", "data": {"label": "Transform 1"}, "config": {"code": "result = input_1 or ''", "inputs": {"input_1": {"type": "text"}}, "outputs": {"out-1": {"type": "text"}}}},
    {"id": "splitter-1", "type": "splitterNode", "data": {"label": "Splitter"}, "config": {"inputs": {"in-1": {"type": "text"}}, "outputs": {"out-a": {"type": "text"}, "out-b": {"type": "text"}}}},
    {"id": "transform-2", "type": "transformNode", "data": {"label": "Transform 2"}, "config": {"code": "result = (input_1 or '') + ' world'", "inputs": {"input_1": {"type": "text"}}, "outputs": {"out-1": {"type": "text"}}}},
    {"id": "transform-3", "type": "transformNode", "data": {"label": "Transform 3"}, "config": {"code": "result = (input_1 or '') + ' foo'", "inputs": {"input_1": {"type": "text"}}, "outputs": {"out-1": {"type": "text"}}}},
    {"id": "join-1", "type": "joinNode", "data": {"label": "Join"}, "config": {"code": "result = (input_1 or '') + ' merged'", "inputs": {"input_1": {"type": "text"}}, "outputs": {"out-1": {"type": "text"}}}},
    {"id": "splitter-2", "type": "splitterNode", "data": {"label": "Splitter After Join"}, "config": {"inputs": {"in-1": {"type": "text"}}, "outputs": {"out-a": {"type": "text"}, "out-b": {"type": "text"}}}},
    {"id": "transform-4", "type": "transformNode", "data": {"label": "Transform 4"}, "config": {"code": "result = (input_1 or '') + ' branchA'", "inputs": {"input_1": {"type": "text"}}, "outputs": {"out-1": {"type": "text"}}}},
    {"id": "transform-5", "type": "transformNode", "data": {"label": "Transform 5"}, "config": {"code": "result = (input_1 or '') + ' branchB'", "inputs": {"input_1": {"type": "text"}}, "outputs": {"out-1": {"type": "text"}}}},
    {"id": "output-1", "type": "outputNode", "data": {"label": "Output 1"}, "config": {"fields": [{"name": "result", "type": "text"}]}},
    {"id": "output-2", "type": "outputNode", "data": {"label": "Output 2"}, "config": {"fields": [{"name": "result", "type": "text"}]}},
]

edges = [
    {"source": "input-1", "target": "transform-1", "sourceHandle": "output", "targetHandle": "var-input-1"},
    {"source": "transform-1", "target": "splitter-1", "sourceHandle": "out-1", "targetHandle": "var-in-1"},
    {"source": "splitter-1", "target": "transform-2", "sourceHandle": "out-out-a", "targetHandle": "var-input-1"},
    {"source": "splitter-1", "target": "transform-3", "sourceHandle": "out-out-b", "targetHandle": "var-input-1"},
    {"source": "transform-2", "target": "join-1", "sourceHandle": "out-1", "targetHandle": "var-input-1"},
    {"source": "transform-3", "target": "join-1", "sourceHandle": "out-1", "targetHandle": "var-input-1"},
    {"source": "join-1", "target": "splitter-2", "sourceHandle": "out-1", "targetHandle": "var-in-1"},
    {"source": "splitter-2", "target": "transform-4", "sourceHandle": "out-out-a", "targetHandle": "var-input-1"},
    {"source": "splitter-2", "target": "transform-5", "sourceHandle": "out-out-b", "targetHandle": "var-input-1"},
    {"source": "transform-4", "target": "output-1", "sourceHandle": "out-1", "targetHandle": "var-input-1"},
    {"source": "transform-5", "target": "output-2", "sourceHandle": "out-1", "targetHandle": "var-input-1"},
]

compiler = PipelineCompiler()
script = compiler.compile("input-1", nodes, edges)

# Write the generated script for inspection
with open("test_gen_splitter_after_join.py", "w") as f:
    f.write(script)

print("Generated script written to test_gen_splitter_after_join.py")
print()
print("=" * 60)
print("Checking for issues...")
print("=" * 60)

# Check for key patterns
issues = []

if "_run_branch" in script:
    print("✓ Branch functions generated")
else:
    issues.append("No branch functions!")

if "splitter-2" in script or "splitterNode-1780" in script:
    if "def _run_branch" in script.split("splitter-2")[0].split("join-1")[-1] if "splitter-2" in script else False:
        pass  # check this properly
    print("✓ splitter-2 appears in script")
else:
    issues.append("splitter-2 missing from script!")

# Count Thread spawns
thread_count = script.count("threading.Thread")
print(f"✓ Thread spawns: {thread_count}")

# Check if splitter-2 is in a branch function or parent plan
if "splitter-2" in script:
    lines = script.split('\n')
    for i, line in enumerate(lines):
        if 'splitter-2' in line:
            # Check context
            context_before = '\n'.join(lines[max(0,i-5):i])
            print(f"  splitter-2 context (around line {i}):")
            print(f"  ...{context_before[-100:]}...")
            print(f"  > {line}")
            context_after = '\n'.join(lines[i+1:min(len(lines),i+6)])
            print(f"  {context_after[:200]}")

if issues:
    print("\n⚠ ISSUES FOUND:")
    for issue in issues:
        print(f"  - {issue}")
else:
    print("\n✓ No obvious issues detected")

print()
print("=" * 60)
print("Full script:")
print("=" * 60)
print(script)
