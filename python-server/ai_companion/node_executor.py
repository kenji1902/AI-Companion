"""
Node executor — runs a single node with its resolved inputs.

Each node type has its own execution logic:
  - inputNode:       returns its description/prompt as output
  - llmNode:         sends prompt to an LLM (placeholder for now)
  - transformNode:   executes Python code with inputs as local variables
  - outputNode:      passes through the first input value
"""

import sys
import io


def execute_node(body: dict) -> dict:
    """
    Execute a single node given its type, config, and resolved inputs.

    Request shape:
    {
        "node_id": "transformNode-123",
        "node_type": "transformNode",
        "node_label": "My Transform",
        "inputs": { "var1": "hello", "var2": "42" },
        "config": {
            "code": "result = var1 + var2",
            "inputs": { "var1": {"type": "any", "default": ""}, ... },
            "outputs": { "result": {"type": "any"} }
        }
    }

    Response shape:
    {
        "node_id": "transformNode-123",
        "node_type": "transformNode",
        "outputs": { "out-result": "hello42" },
        "execution_log": { "code": "...", "result": "hello42" },
        "error": null
    }
    """
    node_id = body.get("node_id", "unknown")
    node_type = body.get("node_type", "")
    node_label = body.get("node_label", node_type)
    inputs = body.get("inputs", {})
    config = body.get("config", {})

    outputs = {}
    execution_log = {}
    error = None

    try:
        if node_type == "inputNode":
            value = config.get("description", "") or f"[{node_label}]"
            outputs["output"] = value
            execution_log = {"value": value}

        elif node_type == "llmNode":
            input_values = list(inputs.values())
            prompt = input_values[0] if input_values else ""
            output_text = _run_llm(prompt)
            outputs["output"] = output_text
            execution_log = {"prompt": prompt, "response": output_text}

        elif node_type == "transformNode":
            result = _run_transform(config, inputs)
            outputs = result["outputs"]
            execution_log = result["log"]
            error = result.get("error")

        elif node_type == "outputNode":
            input_values = list(inputs.values())
            value = input_values[0] if input_values else None
            outputs["output"] = value
            execution_log = {"value": value}

        else:
            error = f"Unknown node type: {node_type}"
            outputs["output"] = f"[Error: {error}]"

    except Exception as e:
        error = str(e)
        outputs["output"] = f"[Error: {error}]"

    return {
        "node_id": node_id,
        "node_label": node_label,
        "node_type": node_type,
        "outputs": outputs,
        "execution_log": execution_log,
        "error": error,
    }


def _run_llm(prompt: str) -> str:
    """Run an LLM call. Placeholder for future integration."""
    return f"[LLM echo: {prompt[:200]}]"


def _run_transform(config: dict, inputs: dict) -> dict:
    """Execute transform node Python code with resolved inputs."""
    code = config.get("code", "")
    var_defs = config.get("inputs", {})
    output_defs = config.get("outputs", {})

    # Build local scope — resolved inputs + defaults for unconnected vars
    local_scope = dict(inputs)
    for varname, vardef in var_defs.items():
        if varname not in local_scope:
            local_scope[varname] = vardef.get("default", "")

    # Capture stdout (print statements, logs)
    old_stdout = sys.stdout
    captured_output = io.StringIO()
    sys.stdout = captured_output

    exec_globals = {"__builtins__": __builtins__}
    exec_locals = local_scope.copy()

    try:
        exec(code, exec_globals, exec_locals)
    except Exception as e:
        sys.stdout = old_stdout
        outputs = {}
        for out_name in output_defs:
            outputs[f"out-{out_name}"] = f"[Error: {str(e)}]"
        return {
            "outputs": outputs,
            "log": {"code": code, "stdout": captured_output.getvalue(), "error": str(e)},
            "error": str(e),
        }
    finally:
        sys.stdout = old_stdout

    stdout_text = captured_output.getvalue()

    # Collect outputs
    outputs = {}
    for out_name in output_defs:
        val = exec_locals.get(out_name, exec_locals.get("result", None))
        outputs[f"out-{out_name}"] = val

    if not output_defs:
        outputs["result"] = exec_locals.get("result", None)

    return {
        "outputs": outputs,
        "log": {"code": code, "stdout": stdout_text, "result": outputs},
    }

