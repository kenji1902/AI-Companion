"""
Node executor registry.
Each node type registers its executor class here.
"""

from .input_node import InputNodeExecutor
from .llm_node import LlmNodeExecutor
from .transform_node import TransformNodeExecutor
from .output_node import OutputNodeExecutor
from .splitter_node import SplitterNodeExecutor
from .join_node import JoinNodeExecutor

# Registry: node_type → executor instance
_executors = {}

def register(node_type, executor):
    _executors[node_type] = executor

def get_executor(node_type):
    """Get executor for a node type. Returns None if unknown."""
    return _executors.get(node_type)

def all_types():
    """Return all registered node types."""
    return list(_executors.keys())

# Register all node types
register("inputNode", InputNodeExecutor())
register("llmNode", LlmNodeExecutor())
register("transformNode", TransformNodeExecutor())
register("outputNode", OutputNodeExecutor())
register("splitterNode", SplitterNodeExecutor())
register("joinNode", JoinNodeExecutor())
