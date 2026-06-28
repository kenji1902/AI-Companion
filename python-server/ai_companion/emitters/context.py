"""
EmitContext — consolidated parameter object for emitter.emit().

Replaces the 11-parameter god signature with a single dataclass.
Adding a new parameter only requires adding a field here, not
updating all 8+ emitter subclasses.

Usage:
    from .context import EmitContext

    ctx = EmitContext(
        node_id="node-123",
        node=node_dict,
        inputs_schema=[...],
        config=config_dict,
        node_map=node_map,
        function_handles=[...],
        ...
    )
    stmts = emitter.emit(ctx)
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EmitContext:
    """Consolidated parameter object for emitter.emit() and wrap_node_execution()."""

    # ── Required fields ──
    node_id: str
    node: dict
    inputs_schema: list
    config: dict

    # ── Optional: graph context ──
    node_map: Optional[dict] = None

    # ── Optional: function handle resolution ──
    function_handles: Optional[list] = None
    fn_schemas_map: Optional[dict] = None
    async_output_map: Optional[dict] = None
    function_handle_map: Optional[dict] = None
    regular_schemas_map: Optional[dict] = None

    # ── Optional: TTS / voice ──
    voice_config: Optional[dict] = None

    # ── Optional: execution flags ──
    skip_cache: bool = False
    retry_count: int = 0
    retry_delay: int = 1000

    # ── Optional: collector configuration ──
    collector_config: Optional[dict] = None

    # ── Optional: branch tracking ──
    branch_errors: Optional[list] = None
    stop_event: Optional[object] = None

    # ── Optional: tracing ──
    tracer: Optional[object] = None

    # ── Optional: emitter overrides ──
    emitter: Optional[object] = None

    def __post_init__(self):
        """Initialize mutable defaults."""
        if self.function_handles is None:
            self.function_handles = []
        if self.inputs_schema is None:
            self.inputs_schema = []
        if self.config is None:
            self.config = {}

    @property
    def node_type(self) -> str:
        """Get the node type from the node dict."""
        return self.node.get("type", "unknown")

    @property
    def node_label(self) -> str:
        """Get the display label from the node dict."""
        return self.node.get("data", {}).get("label", self.node_type)

    @property
    def safe_id(self) -> str:
        """Get a safe (no hyphens) version of node_id for variable names."""
        return self.node_id.replace("-", "_")
