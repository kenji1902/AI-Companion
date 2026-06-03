import { useCallback } from "react";

/**
 * Hook for managing dynamic output handles on a node.
 * Handles the state + actions; pair with <DynamicOutputHandles /> for the UI.
 */
export function useDynamicOutputs(data) {
  const outputs = data.outputs || [];

  const addOutput = useCallback(() => {
    const newOut = { name: `out${outputs.length + 1}` };
    data.onUpdate?.({ ...data, outputs: [...outputs, newOut] });
  }, [outputs, data]);

  const removeOutput = useCallback(
    (index) => {
      const updated = outputs.filter((_, i) => i !== index);
      data.onUpdate?.({ ...data, outputs: updated });
    },
    [outputs, data]
  );

  const updateOutput = useCallback(
    (index, field, value) => {
      const updated = outputs.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      data.onUpdate?.({ ...data, outputs: updated });
    },
    [outputs, data]
  );

  return { outputs, addOutput, removeOutput, updateOutput };
}
