import { useCallback } from "react";

/**
 * Hook for managing dynamic persistent local variables on a scope node.
 * These variables auto-init from _scope_state and auto-save back.
 * No handles needed — they're internal state, not connections.
 */
export function usePersistentVars(data) {
  const persistentVars = data.persistentVars || [];

  const addPersistentVar = useCallback(() => {
    const newVar = { name: `state${persistentVars.length + 1}`, default: "" };
    data.onUpdate?.({ persistentVars: [...persistentVars, newVar] });
  }, [persistentVars, data]);

  const removePersistentVar = useCallback(
    (index) => {
      const updated = persistentVars.filter((_, i) => i !== index);
      data.onUpdate?.({ persistentVars: updated });
    },
    [persistentVars, data]
  );

  const updatePersistentVar = useCallback(
    (index, field, value) => {
      const updated = persistentVars.map((v, i) =>
        i === index ? { ...v, [field]: value } : v
      );
      data.onUpdate?.({ persistentVars: updated });
    },
    [persistentVars, data]
  );

  return { persistentVars, addPersistentVar, removePersistentVar, updatePersistentVar };
}
