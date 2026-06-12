import React from "react";
import { GitFork } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { useInputOutput } from "./features/InputOutput/useInputOutput";
import { InputOutputHandles } from "./features/InputOutput/InputOutputHandles";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { HeaderSection } from "./features/Header/HeaderSection";
import { executeNode } from "../services/api";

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
      includeInResults: config.includeInResults !== false,
    };
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return executeNode(nodeId, nodeType, nodeLabel, inputs, config);
  },
};

export default function SplitterNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);
  const io = useInputOutput(data);

  return (
    <div className={`custom-node splitter-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <HeaderSection icon={GitFork} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />
        <InputOutputHandles {...io} />
      </div>
    </div>
  );
}
