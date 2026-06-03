import React from "react";
import { Handle, Position } from "reactflow";
import { ArrowLeftRight } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useVariableInputs } from "./features/VariableInputs/useVariableInputs";
import { VariableInputHandles } from "./features/VariableInputs/VariableInputHandles";
import { useDynamicOutputs } from "./features/DynamicOutputs/useDynamicOutputs";
import { DynamicOutputHandles } from "./features/DynamicOutputs/DynamicOutputHandles";
import { useCodeEditor } from "./features/CodeEditor/useCodeEditor";
import { CodeEditorPreview } from "./features/CodeEditor/CodeEditorPreview";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { HeaderSection } from "./features/Header/HeaderSection";
import { executeNodeStream } from "../services/api";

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

export default function TransformNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const inputs = useVariableInputs(data);
  const outputs = useDynamicOutputs(data);
  const code = useCodeEditor(data);

  return (
    <div className={`custom-node transform-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      {/* Default input handle */}
      <Handle
        key="default-input"
        type="target"
        position={Position.Left}
        id="default-input"
        style={{ top: 25 }}
      />

      <HeaderSection icon={ArrowLeftRight} label={label} data={data} openLabelModal={openLabelModal} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />
        <VariableInputHandles {...inputs} />
        <DynamicOutputHandles {...outputs} />
        <CodeEditorPreview code={code.code} onOpen={code.openEditor} />
          </div>
    </div>
  );
}
