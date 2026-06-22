import React from "react";
import { Handle, Position } from "reactflow";
import { ArrowLeftRight } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { useVariableInputs } from "./features/VariableInputs/useVariableInputs";
import { VariableInputHandles } from "./features/VariableInputs/VariableInputHandles";
import { useFunctionInputs } from "./features/FunctionInputs/useFunctionInputs";
import { FunctionInputHandles } from "./features/FunctionInputs/FunctionInputHandles";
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
    const functionInputs = data.functionInputs || [];

    const inputs = {};
    for (const v of variables) {
      inputs[v.name] = { type: "any", default: v.value || "" };
    }

    const outputMap = {};
    for (const o of outputs) {
      outputMap[o.name] = { type: "any", skip_if_none: o.skip_if_none === true };
    }

    return {
      inputs,
      outputs: outputMap,
      code: data.code || "",
      asyncMode: data.asyncMode || false,
      includeInResults: data.includeInResults !== false,
      persistentLocals: data.persistentLocals === true,
      showAllVars: data.showAllVars === true,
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
        acc[v.name] = { type: "any", skip_if_none: v.skip_if_none === true };
        return acc;
      }, {}),
      code: data.code || "",
      asyncMode: data.asyncMode || false,
      functionInputs: data.functionInputs || [],
      includeInResults: data.includeInResults !== false,
      persistentLocals: data.persistentLocals === true,
      showAllVars: data.showAllVars === true,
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
        skip_if_none: outputs[name]?.skip_if_none === true,
      })),
      code: config.code || "",
      asyncMode: config.asyncMode || false,
      functionInputs: config.functionInputs || [],
      includeInResults: config.includeInResults !== false,
      persistentLocals: config.persistentLocals === true,
      showAllVars: config.showAllVars === true,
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
  const { includeInResults, persistentLocals, hideAllVars, openSettings } = useNodeSettings(data, [
    {
      id: "persistentLocals",
      label: "Persistent Locals",
      description: "Keep local variables alive across invocations (use _scope_state to persist data)",
      value: data.persistentLocals === true,
      onChange: (val) => data.onUpdate?.({ persistentLocals: val }),
    },
    {
      id: "showAllVars",
      label: "Show All Vars",
      description: "Show _all_vars output in execution results (hidden by default)",
      value: data.showAllVars === true,
      onChange: (val) => data.onUpdate?.({ showAllVars: val }),
    },
  ]);
  const inputs = useVariableInputs(data);
  const fnInputs = useFunctionInputs(data);
  const outputs = useDynamicOutputs(data);
  const code = useCodeEditor(data);

  const asyncMode = data.asyncMode || false;

  const toggleAsync = () => {
    data.onUpdate?.({ asyncMode: !asyncMode });
  };

  return (
    <div key={`async-${asyncMode}`} className={`custom-node transform-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      {/* Default input handle */}
      <Handle
        key="default-input"
        type="target"
        position={Position.Left}
        id="default-input"
        style={{ top: 25 }}
      />

      <HeaderSection icon={ArrowLeftRight} label={label} data={data} openLabelModal={openLabelModal}
        asyncMode={asyncMode} onToggleAsync={toggleAsync} openSettings={() => openSettings(label)} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        <VariableInputHandles {...inputs} />
        <FunctionInputHandles {...fnInputs} />
        <DynamicOutputHandles {...outputs} asyncMode={asyncMode} />

        <CodeEditorPreview code={code.code} onOpen={code.openEditor} />
      </div>
    </div>
  );
}
