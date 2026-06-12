import React from "react";
import { Bot } from "lucide-react";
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
      tools: data.tools || {},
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
      tools: data.tools || {},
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
      tools: config.tools || {},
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
        // Fallback to regular execute
        reject(err);
      });
    });
  },
};

/** Tool row component — clickable name opens prompt editor */
function ToolRow({ name, config, onEdit, onToggle, onRemove }) {
  return (
    <div className="node-feature-variable-row tool-row">
      <span className="tool-row-indicator" />
      <span
        className="tool-row-name"
        onClick={() => onEdit(name)}
        title="Click to edit tool prompt"
      >
        {name}
      </span>
      <button
        className="tool-row-toggle"
        onClick={() => onToggle(name)}
        title={config.enabled !== false ? "Disable tool" : "Enable tool"}
      >
        {config.enabled !== false ? "ON" : "OFF"}
      </button>
      <button
        className="node-feature-remove-btn"
        onClick={() => onRemove(name)}
        title="Remove tool"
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
  const tools = data.tools || {};
  const inputs = useVariableInputs(data);
  const fnInputs = useFunctionInputs(data);
  const asyncMode = data.asyncMode || false;
  const streamOutput = data.streamOutput !== false; // default enabled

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

  const addTool = () => {
    const name = `tool${Object.keys(tools).length + 1}`;
    update({
      tools: {
        ...tools,
        [name]: { enabled: true, prompt: `When you need to perform this task, respond with: [${name.toUpperCase()}: <args>]` },
      },
    });
  };

  const removeTool = (name) => {
    const newTools = { ...tools };
    delete newTools[name];
    update({ tools: newTools });
  };

  const toggleTool = (name) => {
    update({
      tools: {
        ...tools,
        [name]: { ...tools[name], enabled: !(tools[name]?.enabled !== false) },
      },
    });
  };

  const editToolPrompt = (name) => {
    data.openModal?.({
      title: `Tool: ${name}`,
      value: tools[name]?.prompt || "",
      language: "markdown",
      onChange: (val) => {
        update({
          tools: {
            ...tools,
            [name]: { ...tools[name], prompt: val },
          },
        });
      },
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

  return (
    <div className={`custom-node llm-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <HeaderSection icon={Bot} label={label} data={data} openLabelModal={openLabelModal}
        asyncMode={asyncMode} onToggleAsync={toggleAsync} openSettings={openSettingsModal} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        {/* Variable inputs — same as transform node */}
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

        {/* System Prompt — clickable text + output handle */}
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

        {/* Voice Config — separate input from VoiceNode */}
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

        {/* User message — static text input, no handle */}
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

        {/* Tools section */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Tools</span>
            <button className="node-feature-add-btn" onClick={addTool} title="Add tool">
              +
            </button>
          </div>
          {Object.keys(tools).length === 0 && (
            <div className="node-feature-empty-hint">
              Add tools to give the LLM extra capabilities
            </div>
          )}
          {Object.entries(tools).map(([name, toolConfig]) => (
            <ToolRow
              key={name}
              name={name}
              config={toolConfig}
              onEdit={editToolPrompt}
              onToggle={toggleTool}
              onRemove={removeTool}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

