"""
Node executor ? dispatches execution to registered node plugins.
No type-checking switches. Each node type provides its own executor
registered in nodes/__init__.py.
"""

from .nodes import get_executor


def execute_node(body: dict) -> dict:
    """
    Execute a single node given its type, config, and resolved inputs.
    Delegates to the executor registered for the node type.
    """
    node_id = body.get("node_id", "unknown")
    node_type = body.get("node_type", "")
    node_label = body.get("node_label", node_type)
    inputs = body.get("inputs", {})
    config = body.get("config", {})

    executor = get_executor(node_type)

    if executor is None:
        return {
            "node_id": node_id,
            "node_label": node_label,
            "node_type": node_type,
            "outputs": {"output": f"[Error: Unknown node type: {node_type}]"},
            "execution_log": {},
            "error": f"Unknown node type: {node_type}",
        }

    try:
        result = executor.execute(inputs, config)
        return {
            "node_id": node_id,
            "node_label": node_label,
            "node_type": node_type,
            "outputs": result.get("outputs", {}),
            "execution_log": result.get("log", {}),
            "error": result.get("error"),
        }
    except Exception as e:
        return {
            "node_id": node_id,
            "node_label": node_label,
            "node_type": node_type,
            "outputs": {"output": f"[Error: {str(e)}]"},
            "execution_log": {},
            "error": str(e),
        }


def execute_node_stream(body: dict):
    """
    Execute a node with streaming stdout.
    Yields SSE-compatible dicts:
        {"type": "stdout", "line": str}
        {"type": "result", "data": {...final result...}}

    Delegates to the executor's execute_stream() method.
    Falls back to execute() if the executor doesn't support streaming.
    """
    node_id = body.get("node_id", "unknown")
    node_type = body.get("node_type", "")
    node_label = body.get("node_label", node_type)
    inputs = body.get("inputs", {})
    config = body.get("config", {})

    executor = get_executor(node_type)

    if executor is None:
        yield {
            "type": "result",
            "data": {
                "node_id": node_id,
                "node_label": node_label,
                "node_type": node_type,
                "outputs": {"output": f"[Error: Unknown node type: {node_type}]"},
                "execution_log": {},
                "error": f"Unknown node type: {node_type}",
            },
        }
        return

    try:
        for event in executor.execute_stream(inputs, config):
            # Only inject node_id/node_label/node_type into result events,
            # stdout events don't have a "data" key
            if event.get("type") == "result" and "data" in event:
                event["data"]["node_id"] = node_id
                event["data"]["node_label"] = node_label
                event["data"]["node_type"] = node_type
            yield event
    except Exception as e:
        yield {
            "type": "result",
            "data": {
                "node_id": node_id,
                "node_label": node_label,
                "node_type": node_type,
                "outputs": {"output": f"[Error: {str(e)}]"},
                "execution_log": {},
                "error": str(e),
            },
        }
