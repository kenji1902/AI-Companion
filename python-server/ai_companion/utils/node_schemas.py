"""
Node config schema validation for the Pipeline Compiler.

Provides typed schemas for each node type's config, with validation
and default-value application. Catches typos and frontend/backend drift.

Usage:
    from ai_companion.utils.node_schemas import validate_config, SCHEMAS

    validated_config = validate_config(node["type"], node.get("config", {}))
    # Raises ConfigValidationError on invalid config, or returns validated dict
"""

from dataclasses import dataclass, field
from typing import Any, Optional, get_type_hints
from .exceptions import ConfigValidationError


@dataclass
class FieldSchema:
    """Schema for a single config field."""
    type_: type
    default: Any = None
    description: str = ""
    required: bool = False


@dataclass
class NodeSchema:
    """Schema for a node type's config."""
    node_type: str
    fields: dict  # field_name -> FieldSchema


# ── Define schemas for all node types ──

SCHEMAS: dict[str, NodeSchema] = {
    "inputNode": NodeSchema("inputNode", {
        "sources": FieldSchema(list, [], "List of source configurations"),
        "autoRun": FieldSchema(bool, True, "Whether to auto-run source threads"),
        "readInterval": FieldSchema(float, 0.5, "Seconds between source reads"),
    }),
    "transformNode": NodeSchema("transformNode", {
        "code": FieldSchema(str, "", "Python code to execute"),
        "inputs": FieldSchema(dict, {}, "Input variable definitions"),
        "outputs": FieldSchema(dict, {}, "Output variable definitions"),
        "asyncMode": FieldSchema(bool, False, "Run asynchronously in thread pool"),
        "showAllVars": FieldSchema(bool, False, "Show all local variables in output"),
        "retryCount": FieldSchema(int, 0, "Number of retries on failure"),
        "retryDelay": FieldSchema(int, 1000, "Delay between retries (ms)"),
    }),
    "llmNode": NodeSchema("llmNode", {
        "model": FieldSchema(str, "ollama", "LLM provider: ollama, deepseek, openai"),
        "ollamaModel": FieldSchema(str, "mistral", "Ollama model name"),
        "ollamaBaseUrl": FieldSchema(str, "", "Custom Ollama base URL"),
        "deepseekModel": FieldSchema(str, "deepseek-chat", "DeepSeek model name"),
        "systemPrompt": FieldSchema(str, "", "System prompt text"),
        "userMessage": FieldSchema(str, "", "User message text"),
        "asyncMode": FieldSchema(bool, False, "Run asynchronously"),
        "streamOutput": FieldSchema(bool, False, "Stream tokens via callback"),
        "outputFormat": FieldSchema(Optional[dict], None, "Structured output format"),
        "tools": FieldSchema(dict, {}, "Tool/function definitions"),
        "retryCount": FieldSchema(int, 0, "Number of retries on failure"),
        "retryDelay": FieldSchema(int, 1000, "Delay between retries (ms)"),
    }),
    "outputNode": NodeSchema("outputNode", {
        "format": FieldSchema(str, "text", "Output format: text, json, html"),
    }),
    "splitterNode": NodeSchema("splitterNode", {
        "mode": FieldSchema(str, "passthrough", "Splitter mode: passthrough, route"),
        "routing": FieldSchema(dict, {}, "Routing rules: {output_handle: condition}"),
    }),
    "joinNode": NodeSchema("joinNode", {
        "code": FieldSchema(str, "", "Join merge code"),
        "inputs": FieldSchema(dict, {}, "Input variable definitions"),
        "outputs": FieldSchema(dict, {}, "Output variable definitions"),
    }),
    "scopeNode": NodeSchema("scopeNode", {
        "scopeFlowId": FieldSchema(str, "", "ID of the scope inner flow document"),
        "inputs": FieldSchema(dict, {}, "Scope input variable definitions"),
        "outputs": FieldSchema(dict, {}, "Scope output variable definitions"),
        "persistState": FieldSchema(bool, False, "Persist state across loop iterations"),
    }),
    "collectorNode": NodeSchema("collectorNode", {
        "tickInterval": FieldSchema(float, 0.5, "Seconds between collector ticks"),
        "autoRun": FieldSchema(bool, True, "Auto-run flow on each tick"),
        "overlapMode": FieldSchema(str, "skip", "On DAG overlap: skip, queue, or parallel"),
    }),
}


def validate_config(node_type: str, config: dict) -> dict:
    """
    Validate a node config against its schema.
    
    Args:
        node_type: The node type string (e.g., 'transformNode')
        config: The raw config dict from the flow JSON
    
    Returns:
        The validated config dict with defaults applied for missing fields.
    
    Raises:
        ConfigValidationError on invalid config
    """
    schema = SCHEMAS.get(node_type)
    if not schema:
        # Unknown node type — return config as-is
        return config

    validated = {}
    for field_name, field_schema in schema.fields.items():
        if field_name in config:
            value = config[field_name]
            # Type check (skip Optional fields with None value)
            if value is not None and field_schema.type_ != Any:
                if not isinstance(value, field_schema.type_):
                    # Allow int -> float coercion
                    if field_schema.type_ == float and isinstance(value, (int, float)):
                        validated[field_name] = float(value)
                        continue
                    raise ConfigValidationError(
                        node_id="",
                        node_type=node_type,
                        message=f"Field '{field_name}' expected {field_schema.type_.__name__}, got {type(value).__name__}",
                    )
            validated[field_name] = value
        elif field_schema.required:
            raise ConfigValidationError(
                node_id="",
                node_type=node_type,
                message=f"Required field '{field_name}' is missing",
            )
        else:
            # Apply default
            validated[field_name] = field_schema.default

    # Warn about unknown keys (frontend/backend drift)
    known_keys = set(schema.fields.keys())
    for key in config:
        if key not in known_keys:
            import warnings
            warnings.warn(
                f"Unknown config key '{key}' in {node_type}. "
                f"Known keys: {sorted(known_keys)}. "
                "This may indicate frontend/backend schema drift."
            )

    return validated
