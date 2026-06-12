import React from "react";
import { Handle, Position } from "reactflow";
import { GitMerge } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { useVariableInputs } from "./features/VariableInputs/useVariableInputs";
import { VariableInputHandles } from "./features/VariableInputs/VariableInputHandles";
import { useDynamicOutputs } from "./features/DynamicOutputs/useDynamicOutputs";
import { DynamicOutputHandles } from "./features/DynamicOutputs/DynamicOutputHandles";
import { useCodeEditor } from "./features/CodeEditor/useCodeEditor";
import { CodeEditorPreview } from "./features/CodeEditor/CodeEditorPreview";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { HeaderSection } from "./features/Header/HeaderSection";
import { executeNode } from "../services/api";

const DEFAULT_JOIN_CODE = `# Merge results from all parallel branches.
# Each branch's output is available as a variable:
#   branch_output_1, branch_output_2, ... (named by the input handle)

# Example: combine into a single dict
result = {
    "branch_1": branch_output_1,
    "branch_2": branch_output_2,
}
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
      code: data.code || "",
      includeInResults: data.includeInResults !== false,
    };
  },
  serializeConfig(node) {
    const data = node.data || {};
    return {
      inputs: (data.variables || []).reduce((acc, v) => {
        acc[v.name] = { type: "any", default: v.value || "" };
        return acc;
      }, {}),
      outputs: (data.outputs || []).reduce((acc, v) => {
        acc[v.name] = { type: "any" };
        return acc;
      }, {}),
      code: data.code || "",
      includeInResults: data.includeInResults !== false,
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
      outputs: Object.keys(outputs).map((name) => ({ name })),
      code: config.code || "",
      includeInResults: config.includeInResults !== false,
    };
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return executeNode(nodeId, nodeType, nodeLabel, inputs, config);
  },
};

export default function JoinNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);
  const inputs = useVariableInputs(data);
  const outputs = useDynamicOutputs(data);
  const code = useCodeEditor(data);

  return (
    <div className={`custom-node join-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <HeaderSection icon={GitMerge} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />
        <VariableInputHandles {...inputs} />
        <DynamicOutputHandles {...outputs} />
        <CodeEditorPreview code={code.code} onOpen={code.openEditor} />
      </div>
    </div>
  );
}
