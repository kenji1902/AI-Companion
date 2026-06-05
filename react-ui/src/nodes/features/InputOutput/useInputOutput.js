import { useCallback } from "react";

/**
 * Hook for managing paired input-output rows.
 * variables and outputs are always kept in sync — adding/removing affects both.
 *
 * @param {object} data - Node data (contains variables[] and outputs[])
 * @param {function} onUpdate - Callback to update node data
 * @returns {{ variables, outputs, addRow, removeRow, updateVariable, updateOutput }}
 */
export function useInputOutput(data, onUpdate = data?.onUpdate) {
  const variables = data?.variables || [];
  const outputs = data?.outputs || [];

  // Ensure outputs stay in sync with variables
  if (variables.length > outputs.length) {
    const needed = variables.length - outputs.length;
    for (let i = 0; i < needed; i++) {
      outputs.push({ name: `branch${outputs.length + 1}` });
    }
  }

  const addRow = useCallback(() => {
    const newVarName = `input${variables.length + 1}`;
    const newOutName = `branch${outputs.length + 1}`;
    onUpdate?.({
      variables: [...variables, { name: newVarName, value: "" }],
      outputs: [...outputs, { name: newOutName }],
    });
  }, [variables, outputs, onUpdate]);

  const removeRow = useCallback(
    (index) => {
      onUpdate?.({
        variables: variables.filter((_, i) => i !== index),
        outputs: outputs.filter((_, i) => i !== index),
      });
    },
    [variables, outputs, onUpdate]
  );

  const updateVariable = useCallback(
    (index, field, value) => {
      const updated = variables.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      onUpdate?.({ variables: updated });
    },
    [variables, onUpdate]
  );

  const updateOutput = useCallback(
    (index, field, value) => {
      const updated = outputs.map((o, i) =>
        i === index ? { ...o, [field]: value } : o
      );
      onUpdate?.({ outputs: updated });
    },
    [outputs, onUpdate]
  );

  return {
    variables,
    outputs,
    addRow,
    removeRow,
    updateVariable,
    updateOutput,
  };
}
