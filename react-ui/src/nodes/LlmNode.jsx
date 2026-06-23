import React from "react";
import { Bot, Braces } from "lucide-react";
import { Handle, Position } from "reactflow";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { HeaderSection } from "./features/Header/HeaderSection";
import { VariableInputHandles } from "./features/VariableInputs/VariableInputHandles";
import { useVariableInputs } from "./features/VariableInputs/useVariableInputs";
import { FunctionInputHandles } from "./features/FunctionInputs/FunctionInputHandles";
import { useFunctionInputs } from "./features/FunctionInputs/useFunctionInputs";
import { executeNodeStream } from "../services/api";

export const executor = {
  buildConfig(node) {
    const data = node.data || {};
    return {
      inputs: {
        system_prompt: { type: "any", default: "" },
        ...(data.variables || []).reduce((acc, v) => {
          acc[v.name] = { type: "any", default: "" };
          return acc;
        }, {}),
      },
      outputs: { output: { type: "any" } },
      model: data.model || "ollama",
      ollamaModel: data.ollamaModel || "mistral",
      deepseekModel: data.deepseekModel || "deepseek-chat",
      systemPrompt: data.systemPrompt || "",
      userMessage: data.userMessage || "",
      outputFormat: data.outputFormat || null,
      asyncMode: data.asyncMode || false,
      streamOutput: data.streamOutput !== false,
      includeInResults: data.includeInResults !== false,
    };
  },
  serializeConfig(node) {
    const data = node.data || {};
    return {
      inputs: {
        system_prompt: { type: "any", default: "" },
        ...(data.variables || []).reduce((acc, v) => {
          acc[v.name] = { type: "any", default: "" };
          return acc;
        }, {}),
      },
      outputs: { output: { type: "any" } },
      model: data.model || "ollama",
      ollamaModel: data.ollamaModel || "mistral",
      deepseekModel: data.deepseekModel || "deepseek-chat",
      systemPrompt: data.systemPrompt || "",
      userMessage: data.userMessage || "",
      outputFormat: data.outputFormat || null,
      asyncMode: data.asyncMode || false,
      streamOutput: data.streamOutput !== false,
      includeInResults: data.includeInResults !== false,
      functionInputs: data.functionInputs || [],
    };
  },
  deserializeConfig(config) {
    if (!config) return {};
    const inputs = config.inputs || {};
    const variables = Object.entries(inputs)
      .filter(([key]) => key !== "system_prompt")
      .map(([name, def]) => ({
        name,
        value: def?.default || "",
      }));
    return {
      model: config.model || "ollama",
      ollamaModel: config.ollamaModel || "mistral",
      deepseekModel: config.deepseekModel || "deepseek-chat",
      systemPrompt: config.systemPrompt || "",
      userMessage: config.userMessage || "",
      outputFormat: config.outputFormat || null,
      variables: variables.length > 0 ? variables : undefined,
      asyncMode: config.asyncMode || false,
      streamOutput: config.streamOutput !== false,
      includeInResults: config.includeInResults !== false,
      functionInputs: config.functionInputs || [],
    };
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return new Promise((resolve, reject) => {
      const stream = executeNodeStream(nodeId, nodeType, nodeLabel, inputs, config);

      stream.onStdout((line) => {
        onStdout?.(line);
      });

      stream.onResult((result) => {
        resolve(result);
      });

      stream.onError((err) => {
        reject(err);
      });
    });
  },
};

/** Structured output schema row component */
function OutputFormatRow({ format, onEdit, onRemove }) {
  const label = format.name || "Unnamed";
  const hasSchema = format.schema && Object.keys(format.schema).length > 0;
  return (
    <div className="node-feature-variable-row">
      <Braces size={14} className="node-feature-handle-icon" />
      <span
        className="tool-row-name"
        onClick={onEdit}
        title="Click to edit JSON schema"
      >
        {label}
      </span>
      {hasSchema && (
        <span className="node-feature-badge" title="Structured output enabled">
          JSON
        </span>
      )}
      <button
        className="node-feature-remove-btn"
        onClick={onRemove}
        title="Remove"
      >
        ×
      </button>
    </div>
  );
}

export default function LlmNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);

  const model = data.model || "ollama";
  const ollamaModel = data.ollamaModel || "mistral";
  const deepseekModel = data.deepseekModel || "deepseek-chat";
  const systemPrompt = data.systemPrompt || "";
  const userMessage = data.userMessage || "";
  const outputFormat = data.outputFormat || null;
  const inputs = useVariableInputs(data);
  const fnInputs = useFunctionInputs(data);
  const asyncMode = data.asyncMode || false;
  const streamOutput = data.streamOutput !== false;

  const update = (changes) => data.onUpdate?.({ ...data, ...changes });

  const toggleAsync = () => {
    update({ asyncMode: !asyncMode });
  };

  const openSettingsModal = () => {
    data.openModal?.({
      type: "settings",
      nodeId: data.nodeId,
      title: `${label} Settings`,
      settings: [
        {
          id: "streamOutput",
          label: "Streaming Output",
          description: "When enabled, tokens stream in real-time to the results panel",
          value: streamOutput,
          onChange: (val) => update({ streamOutput: val }),
        },
        {
          id: "includeInResults",
          label: "Include in Results",
          description: "Show this node's output in the execution results panel",
          value: includeInResults,
          onChange: (val) => update({ includeInResults: val }),
        },
      ],
    });
  };

  const openSystemPrompt = () => {
    data.openModal?.({
      title: "System Prompt",
      value: systemPrompt,
      language: "markdown",
      onChange: (val) => update({ systemPrompt: val }),
    });
  };

  const editOutputFormat = () => {
    data.openModal?.({
      title: "Structured Output Schema",
      value: outputFormat ? JSON.stringify(outputFormat, null, 2) : "",
      language: "json",
      placeholder: `{\n  "type": "object",\n  "properties": {\n    "result": { "type": "string" }\n  }\n}`,
      onChange: (val) => {
        try {
          const parsed = val.trim() ? JSON.parse(val) : null;
          update({ outputFormat: parsed });
        } catch {
          // Invalid JSON — don't update
        }
      },
    });
  };

  const addOutputFormat = () => {
    const defaultSchema = {
      name: "structured_output",
      schema: {
        type: "object",
        properties: {
          result: { type: "string" },
        },
      },
    };
    update({ outputFormat: defaultSchema });
  };

  const removeOutputFormat = () => {
    update({ outputFormat: null });
  };

  return (
    <div className={`custom-node llm-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <HeaderSection icon={Bot} label={label} data={data} openLabelModal={openLabelModal}
        asyncMode={asyncMode} onToggleAsync={toggleAsync} openSettings={openSettingsModal} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        {/* Variable inputs */}
        <VariableInputHandles {...inputs} />
        <FunctionInputHandles {...fnInputs} />

        {/* Model selector */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Model</span>
          </div>
          <div className="llm-model-row">
            <select
              className="node-feature-select"
              value={model}
              onChange={(e) => update({ model: e.target.value })}
            >
              <option value="ollama">Ollama (Local)</option>
              <option value="deepseek">DeepSeek</option>
            </select>
            {model === "ollama" ? (
              <input
                className="node-feature-var-input"
                placeholder="model name (e.g. mistral)"
                value={ollamaModel}
                onChange={(e) => update({ ollamaModel: e.target.value })}
              />
            ) : (
              <input
                className="node-feature-var-input"
                placeholder="model name (e.g. deepseek-chat)"
                value={deepseekModel}
                onChange={(e) => update({ deepseekModel: e.target.value })}
              />
            )}
          </div>
        </div>

        {/* System Prompt */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>System Prompt</span>
          </div>
          <div className="system-prompt-row node-feature-row-with-handle">
            <Handle
              type="target"
              position={Position.Left}
              id="var-system_prompt"
            />
            <span
              className="system-prompt-text"
              onClick={openSystemPrompt}
            >
              {systemPrompt
                ? systemPrompt.slice(0, 60) + (systemPrompt.length > 60 ? "..." : "")
                : "Click to edit..."}
            </span>
            <Handle
              type="source"
              position={Position.Right}
              id={asyncMode ? "output-async" : "output"}
              className={asyncMode ? "async-handle" : ""}
            />
          </div>
        </div>

        {/* Voice Config */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Voice Config</span>
          </div>
          <div className="system-prompt-row node-feature-row-with-handle">
            <Handle
              type="target"
              position={Position.Left}
              id="voice-config"
              className="voice-handle"
            />
            <span className="system-prompt-text" style={{ color: "var(--text-dim)" }}>
              Connect a VoiceNode here for TTS
            </span>
          </div>
        </div>

        {/* User message */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>User Message</span>
          </div>
          <textarea
            className="node-feature-textarea"
            rows={2}
            placeholder="Enter your message to the LLM..."
            value={userMessage}
            onChange={(e) => update({ userMessage: e.target.value })}
          />
        </div>

        {/* Structured Output section — replaces old Tools */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Structured Output</span>
            {!outputFormat && (
              <button className="node-feature-add-btn" onClick={addOutputFormat} title="Add structured output schema">
                +
              </button>
            )}
          </div>
          {!outputFormat ? (
            <div className="node-feature-empty-hint">
              Define a JSON schema to get structured output from the LLM
            </div>
          ) : (
            <OutputFormatRow
              format={outputFormat}
              onEdit={editOutputFormat}
              onRemove={removeOutputFormat}
            />
          )}
        </div>
      </div>
    </div>
  );
}

