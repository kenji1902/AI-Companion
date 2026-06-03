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
import { useDynamicHandleTop } from "./features/sectionMetrics";

export default function TransformNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const inputs = useVariableInputs(data);
  const outputs = useDynamicOutputs(data);
  const code = useCodeEditor(data);

  // Dynamically measure where the variable inputs section ends,
  // so output handles align with the output rows below it
  const { measureRef, handleTop } = useDynamicHandleTop({
    rowCount: outputs.outputs.length,
    dependency: inputs.variables.length,
  });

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
        <div ref={measureRef}>
          <VariableInputHandles {...inputs} />
        </div>
        <DynamicOutputHandles {...outputs} handleTop={handleTop} handleGap={31} />
        <CodeEditorPreview code={code.code} onOpen={code.openEditor} />
          </div>
    </div>
  );
}
