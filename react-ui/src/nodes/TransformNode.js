import React, { useCallback } from "react";
import { Handle, Position } from "reactflow";
import PlayButton from "../components/PlayButton";
import { ArrowLeftRight } from "lucide-react";

const VAR_PREFIX = "var-";
const OUT_PREFIX = "out-";

const INPUT_HANDLE_TOP = 166;
const INPUT_HANDLE_GAP = 31;
const OUTPUT_HANDLE_TOP = 337;
const OUTPUT_HANDLE_GAP = 31;

const DEFAULT_CODE = `# Variables are available as local variables
# Use them directly in your code

result = None
`;

export default function TransformNode({ data, selected }) {
  const label = data.label || "Transform";
  const variables = data.variables || [];
  const outputs = data.outputs || [];
  const code = data.code || DEFAULT_CODE;
  const description = data.description || "";
  const executing = data.executing || false;

  const updateLabel = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, label: value });
    },
    [data]
  );

  // ─── Input variables ───

  const addVariable = useCallback(() => {
    const newVar = { name: `var${variables.length + 1}`, value: "" };
    data.onUpdate?.({ ...data, variables: [...variables, newVar] });
  }, [variables, data]);

  const removeVariable = useCallback(
    (index) => {
      const updated = variables.filter((_, i) => i !== index);
      data.onUpdate?.({ ...data, variables: updated });
    },
    [variables, data]
  );

  const updateVariable = useCallback(
    (index, field, value) => {
      const updated = variables.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      data.onUpdate?.({ ...data, variables: updated });
    },
    [variables, data]
  );

  // ─── Output variables ───

  const addOutput = useCallback(() => {
    const newOut = { name: `out${outputs.length + 1}` };
    data.onUpdate?.({ ...data, outputs: [...outputs, newOut] });
  }, [outputs, data]);

  const removeOutput = useCallback(
    (index) => {
      const updated = outputs.filter((_, i) => i !== index);
      data.onUpdate?.({ ...data, outputs: updated });
    },
    [outputs, data]
  );

  const updateOutput = useCallback(
    (index, field, value) => {
      const updated = outputs.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      data.onUpdate?.({ ...data, outputs: updated });
    },
    [outputs, data]
  );

  // ─── Description ───

  const updateDescription = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, description: value });
    },
    [data]
  );

  // ─── Code ───

  const updateCode = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, code: value });
    },
    [data]
  );

  const openDescriptionModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Description`,
      value: description,
      onChange: updateDescription,
      language: "text",
    });
  }, [data, description, updateDescription]);

  const openLabelModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Edit Label`,
      value: label,
      onChange: updateLabel,
    });
  }, [data, label, updateLabel]);

  const openCodeModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Python Code`,
      value: code,
      onChange: updateCode,
      language: "python",
    });
  }, [data, code, updateCode]);

  return (
    <div className={`custom-node transform-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      {/* ─── Input handles (left side) ─── */}
      <Handle
          key={'default-input'}
          type="target"
          position={Position.Left}
          id={`default-input`}
          style={{ top: 25 }}
        />
      {variables.map((v, i) => (
        <Handle
          key={v.name}
          type="target"
          position={Position.Left}
          id={`${VAR_PREFIX}${v.name}`}
          style={{ top: INPUT_HANDLE_TOP + i * INPUT_HANDLE_GAP }}
        />
      ))}

      {/* ─── Output handles (right side) ─── */}
      {outputs.map((v, i) => (
        <Handle
          key={v.name}
          type="source"
          position={Position.Right}
          id={`${OUT_PREFIX}${v.name}`}
          style={{ top: OUTPUT_HANDLE_TOP + i * OUTPUT_HANDLE_GAP }}
        />
      ))}

      <div className="node-header">
        <div className="node-header-icon">
          <ArrowLeftRight size={18} strokeWidth={3} />
        </div>
        <span className="node-header-title" onClick={openLabelModal} title="Click to edit label">
          {label}
        </span>
        {data.onPlay && (
          <PlayButton
            onPlay={() => data.onPlay(data.nodeId)}
            running={data.running}
          />
        )}
      </div>

      <div className="node-body transform-body">
        {/* ─── Description ─── */}
        <div className="transform-section">
          <div className="transform-section-header">
            <span>Description</span>
            <button
              className="transform-expand-btn"
              onClick={openDescriptionModal}
              title="Edit description"
            >
              ⌗
            </button>
          </div>
          <div
            className="transform-description"
            onClick={openDescriptionModal}
          >
            {description || "Click to add description..."}
          </div>
        </div>

        {/* ─── Input Variables ─── */}
        <div className="transform-section">
          <div className="transform-section-header">
            <span>Inputs</span>
            <button
              className="transform-add-btn"
              onClick={addVariable}
              title="Add input variable"
            >
              +
            </button>
          </div>
          {variables.length === 0 && (
            <div className="transform-empty-hint">No input variables</div>
          )}
          {variables.map((v, i) => (
            <div key={i} className="transform-variable-row">
              <input
                className="transform-var-input"
                placeholder="name"
                value={v.name}
                onChange={(e) => updateVariable(i, "name", e.target.value)}
              />
              <input
                className="transform-var-input"
                placeholder="value"
                value={v.value}
                onChange={(e) => updateVariable(i, "value", e.target.value)}
              />
              <button
                className="transform-remove-btn"
                onClick={() => removeVariable(i)}
                title="Remove variable"
              >
                ×
              </button>
            </div>
          ))}
        </div>

        {/* ─── Output Variables ─── */}
        <div className="transform-section">
          <div className="transform-section-header">
            <span>Outputs</span>
            <button
              className="transform-add-btn"
              onClick={addOutput}
              title="Add output variable"
            >
              +
            </button>
          </div>
          {outputs.length === 0 && (
            <div className="transform-empty-hint">No output variables</div>
          )}
          {outputs.map((v, i) => (
            <div key={i} className="transform-variable-row">
              <input
                className="transform-var-input"
                placeholder="name"
                value={v.name}
                onChange={(e) => updateOutput(i, "name", e.target.value)}
              />
              <div className="transform-output-tag">output</div>
              <button
                className="transform-remove-btn"
                onClick={() => removeOutput(i)}
                title="Remove output"
              >
                ×
              </button>
            </div>
          ))}
        </div>

        {/* ─── Code Editor ─── */}
        <div className="transform-section">
          <div className="transform-section-header">
            <span>Python code</span>
            <button
              className="transform-expand-btn"
              onClick={openCodeModal}
              title="Open code editor"
            >
              ⌗
            </button>
          </div>
          <pre className="transform-code-preview" onClick={openCodeModal}>
            {code.split("\n").slice(0, 4).join("\n")}
            {code.split("\n").length > 4 ? "\n..." : ""}
          </pre>
        </div>
      </div>
    </div>
  );
}

export { VAR_PREFIX, OUT_PREFIX };