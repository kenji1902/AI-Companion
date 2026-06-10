import { useCallback } from "react";

/**
 * Hook for managing function input handles on a node.
 * Function inputs (fn-handles) represent inline upstream nodes that
 * execute on-demand when this node runs, with their output passed
 * as a named parameter.
 *
 * Each function input has: { name: string }
 * The fn-handle connection uses target handle "fn-{name}".
 */
export function useFunctionInputs(data) {
  const functionInputs = data.functionInputs || [];

  const addFunctionInput = useCallback(() => {
    const newFn = { name: `fn${functionInputs.length + 1}` };
    data.onUpdate?.({ functionInputs: [...functionInputs, newFn] });
  }, [functionInputs, data]);

  const removeFunctionInput = useCallback(
    (index) => {
      const updated = functionInputs.filter((_, i) => i !== index);
      data.onUpdate?.({ functionInputs: updated });
    },
    [functionInputs, data]
  );

  const updateFunctionInput = useCallback(
    (index, field, value) => {
      const updated = functionInputs.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      data.onUpdate?.({ functionInputs: updated });
    },
    [functionInputs, data]
  );

  return { functionInputs, addFunctionInput, removeFunctionInput, updateFunctionInput };
}
