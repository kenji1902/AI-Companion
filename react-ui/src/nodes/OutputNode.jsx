import React from "react";
import { Handle, Position } from "reactflow";
import { ArrowDownToDot } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { HeaderSection } from "./features/Header/HeaderSection";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { executeNode } from "../services/api";

export const executor = {
  buildConfig(node) {
    return {
      includeInResults: node.data?.includeInResults !== false,
    };
  },
  serializeConfig(node) {
    return {
      includeInResults: node.data?.includeInResults !== false,
    };
  },
  deserializeConfig(config) {
    if (!config) return {};
    return {
      includeInResults: config.includeInResults !== false,
    };
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return executeNode(nodeId, nodeType, nodeLabel, inputs, config);
  },
};

export default function OutputNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);

  return (
    <div className={`custom-node output-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <Handle type="target" position={Position.Left} />
      <HeaderSection icon={ArrowDownToDot} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />
      <div className="node-body">
        <DescriptionSection description={description} onEdit={openDescModal} />
      </div>
    </div>
  );
}