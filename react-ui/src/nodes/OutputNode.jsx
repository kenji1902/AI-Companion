import React from "react";
import { Handle, Position } from "reactflow";
import { ArrowDownToDot } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { HeaderSection } from "./features/Header/HeaderSection";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { executeNode } from "../services/api";

export const executor = {
  buildConfig(node) {
    return {};
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return executeNode(nodeId, nodeType, nodeLabel, inputs, config);
  },
};

export default function OutputNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);

  return (
    <div className={`custom-node output-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <Handle type="target" position={Position.Left} />
      <HeaderSection icon={ArrowDownToDot} label={label} data={data} openLabelModal={openLabelModal} />
      <div className="node-body">
        <DescriptionSection description={description} onEdit={openDescModal} />
      </div>
    </div>
  );
}