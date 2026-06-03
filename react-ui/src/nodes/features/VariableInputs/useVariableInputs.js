import { useCallback } from "react";

/**
 * Hook for managing dynamic variable input handles on a node.
 * Handles the state + actions; pair with <VariableInputHandles /> for the UI.
 */
export function useVariableInputs(data) {
  const variables = data.variables || [];

  const addVariable = useCallback(() => {
    const newVar = { name: `var${variables.length + 1}`, value: "" };
    data.onUpdate?.({ ...data, variables: [...variables, newVar] });
  }, [variables, data]);

  const removeVariable = useCallback(
    (index) => {
      const updated = variables.filter((_, i) => i !== index);
      data.onUpdate?.({ ...data, variables: updated });
    },
    [variables, data]
  );

  const updateVariable = useCallback(
    (index, field, value) => {
      const updated = variables.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      data.onUpdate?.({ ...data, variables: updated });
    },
    [variables, data]
  );

  return { variables, addVariable, removeVariable, updateVariable };
}
