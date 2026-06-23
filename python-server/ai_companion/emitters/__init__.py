"""
Emitter registry for the Pipeline Compiler.
Each node type registers its emitter class here.
"""

from .input_emitter import InputEmitter
from .transform_emitter import TransformEmitter
from .llm_emitter import LlmEmitter
from .output_emitter import OutputEmitter
from .splitter_emitter import SplitterEmitter
from .join_emitter import JoinEmitter
from .scope_emitter import ScopeEmitter
from .collector_emitter import CollectorEmitter

# Registry: node_type -> emitter instance
_emitters = {}


def register(node_type, emitter):
    _emitters[node_type] = emitter


def get_emitter(node_type):
    """Get emitter for a node type. Returns None if unknown."""
    return _emitters.get(node_type)


def all_types():
    """Return all registered node types."""
    return list(_emitters.keys())


# Register all node types
register("inputNode", InputEmitter())
register("transformNode", TransformEmitter())
register("llmNode", LlmEmitter())
register("outputNode", OutputEmitter())
register("splitterNode", SplitterEmitter())
register("joinNode", JoinEmitter())
register("scopeNode", ScopeEmitter())
register("collectorNode", CollectorEmitter())
