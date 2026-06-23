import React, { useCallback } from "react";
import { Handle, Position } from "reactflow";
import { Box, ExternalLink, Pen, FolderOpen } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { useVariableInputs } from "./features/VariableInputs/useVariableInputs";
import { VariableInputHandles } from "./features/VariableInputs/VariableInputHandles";
import { useDynamicOutputs } from "./features/DynamicOutputs/useDynamicOutputs";
import { DynamicOutputHandles } from "./features/DynamicOutputs/DynamicOutputHandles";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { HeaderSection } from "./features/Header/HeaderSection";
import { PersistentVarsSection } from "./features/PersistentVars/PersistentVarsSection";
import { usePersistentVars } from "./features/PersistentVars/usePersistentVars";
import { executeNodeStream } from "../services/api";

const DEFAULT_SCOPE_CODE = `# {{Node_Blocks}} will be replaced with the inner subgraph's code.
# Input variables from upstream connections are available directly.
# Assign values to output variable names to send them downstream.

# Example: iterate over an array input
for item in input1:
    {{Node_Blocks}}
`;

export const executor = {
  buildConfig(node) {
    const data = node.data || {};
    const variables = data.variables || [];
    const outputs = data.outputs || [];

    const inputs = {};
    for (const v of variables) {
      inputs[v.name] = { type: "any", default: v.value || "" };
    }

    const outputMap = {};
    for (const o of outputs) {
      outputMap[o.name] = { type: "any" };
    }

    return {
      inputs,
      outputs: outputMap,
      code: data.code || DEFAULT_SCOPE_CODE,
      scopeFlowId: data.scopeFlowId || "",
      scopeFlowName: data.scopeFlowName || "",
      includeInResults: data.includeInResults !== false,
      persistentLocals: data.persistentLocals === true,
      persistentVars: (data.persistentVars || []).map((v) => ({
        name: v.name,
        default: v.default || "",
      })),
    };
  },
  serializeConfig(node) {
    const data = node.data || {};
    return {
      inputs: {
        ...(data.variables || []).reduce((acc, v) => {
          acc[v.name] = { type: "any", default: v.value || "" };
          return acc;
        }, {}),
      },
      outputs: (data.outputs || []).reduce((acc, v) => {
        acc[v.name] = { type: "any" };
        return acc;
      }, {}),
      code: data.code || DEFAULT_SCOPE_CODE,
      scopeFlowId: data.scopeFlowId || "",
      scopeFlowName: data.scopeFlowName || "",
      includeInResults: data.includeInResults !== false,
      persistentLocals: data.persistentLocals === true,
      persistentVars: (data.persistentVars || []).map((v) => ({
        name: v.name,
        default: v.default || "",
      })),
    };
  },
  deserializeConfig(config) {
    if (!config) return {};
    const inputs = config.inputs || {};
    const outputs = config.outputs || {};
    return {
      variables: Object.entries(inputs).map(([name, def]) => ({
        name,
        value: def?.default || "",
      })),
      outputs: Object.keys(outputs).map((name) => ({
        name,
      })),
      code: config.code || DEFAULT_SCOPE_CODE,
      scopeFlowId: config.scopeFlowId || "",
      scopeFlowName: config.scopeFlowName || "",
      includeInResults: config.includeInResults !== false,
      persistentLocals: config.persistentLocals === true,
      persistentVars: (config.persistentVars || []).map((v) => ({
        name: v.name,
        default: v.default || "",
      })),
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

export default function ScopeNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, persistentLocals, openSettings } = useNodeSettings(data, [
    {
      id: "persistentLocals",
      label: "Persistent State",
      description: "Keep local variables alive across invocations",
      value: data.persistentLocals === true,
      onChange: (val) => data.onUpdate?.({ persistentLocals: val }),
    },
  ]);
  const inputs = useVariableInputs(data);
  const outputs = useDynamicOutputs(data);
  const persistentState = usePersistentVars(data);

  const scopeCode = data.code || DEFAULT_SCOPE_CODE;
  const scopeFlowId = data.scopeFlowId || "";
  const scopeFlowName = data.scopeFlowName || "";
  const hasScopeFlow = !!scopeFlowId;
  const parentFlowId = data.flowId || "flow-main";
  const nodeId = data.nodeId;

  const updateCode = (value) => {
    data.onUpdate?.({ ...data, code: value });
  };

  const openScopeEditor = () => {
    data.openModal?.({
      title: `${label} — Scope Code`,
      value: scopeCode,
      onChange: updateCode,
      language: "python",
    });
  };

  // Navigate to the dashboard in selectFlow mode
  const openFlowSelector = useCallback(() => {
    const url = new URL(window.location.href);
    url.searchParams.set("view", "dashboard");
    url.searchParams.set("selectFlow", "1");
    url.searchParams.set("returnFlow", parentFlowId);
    url.searchParams.set("returnNode", nodeId);
    if (scopeFlowId) {
      url.searchParams.set("selectedFlow", scopeFlowId);
    }
    window.location.href = url.toString();
  }, [parentFlowId, nodeId, scopeFlowId]);

  const openFlowEditor = useCallback(() => {
    if (!scopeFlowId) return;
    window.open(
      `/?flow=${scopeFlowId}&parent=${parentFlowId}&nodeparent=${nodeId}&scopemode=1`,
      "_blank"
    );
  }, [scopeFlowId, parentFlowId, nodeId]);

  const hasPlaceholder = scopeCode.includes("{{Node_Blocks}}");

  return (
    <div
      className={`custom-node scope-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}
      style={{ resize: "both", overflow: "clip", overflowClipMargin: 30, minWidth: 260, minHeight: 220 }}
    >
      <HeaderSection
        icon={Box}
        label={label}
        data={data}
        openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)}
      />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        <VariableInputHandles {...inputs} accentColor="blue" />
        <DynamicOutputHandles {...outputs} accentColor="blue" />

        {persistentLocals && (
          <PersistentVarsSection {...persistentState} />
        )}

        {/* Inner Flow selector */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Inner Flow</span>
            {hasScopeFlow && (
              <button
                className="node-feature-add-btn"
                onClick={openFlowEditor}
                title="Open linked flow in new tab"
              >
                <ExternalLink size={12} strokeWidth={2.5} />
              </button>
            )}
          </div>
          <div className="scope-flow-selector-row">
            <button
              className="scope-flow-select-btn"
              onClick={openFlowSelector}
              title="Select an inner flow from the dashboard"
            >
              <FolderOpen size={13} strokeWidth={2.5} />
              {hasScopeFlow ? "Change Flow" : "Select Flow"}
            </button>
          </div>
          {hasScopeFlow && (
            <div className="scope-flow-summary" onClick={openFlowSelector} title="Click to change flow">
              <span className="scope-flow-name">{scopeFlowName || scopeFlowId}</span>
              <span className="scope-flow-id-label">{scopeFlowId}</span>
            </div>
          )}
        </div>

        {/* Scope code */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Code</span>
            <button className="node-feature-add-btn" onClick={openScopeEditor} title="Edit scope code">
              <Pen size={12} strokeWidth={2.5} />
            </button>
          </div>
          <div className="scope-code-preview" onClick={openScopeEditor}>
            <pre className="scope-code-pre">{scopeCode}</pre>
          </div>
          <div className="scope-ph-hint" style={{ marginTop: 4, fontSize: 10, fontWeight: 600, color: hasPlaceholder ? "#34d399" : "var(--accent-amber)" }}>
            {hasPlaceholder ? "✔ {{Node_Blocks}} found" : "⚠ no {{Node_Blocks}}"}
          </div>
        </div>
      </div>
    </div>
  );
}
