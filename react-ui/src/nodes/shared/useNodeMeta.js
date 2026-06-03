import { useCallback } from "react";

/**
 * Shared hook for node label + description + modal editing.
 * Every node type has these, so this is extracted once.
 */
export function useNodeMeta(data) {
  const label = data.label || "Node";
  const description = data.description || "";
  const executing = data.executing || false;

  const updateLabel = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, label: value });
    },
    [data]
  );

  const updateDescription = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, description: value });
    },
    [data]
  );

  const openLabelModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Edit Label`,
      value: label,
      onChange: updateLabel,
    });
  }, [data, label, updateLabel]);

  const openDescModal = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Description`,
      value: description,
      onChange: updateDescription,
      language: "text",
    });
  }, [data, description, updateDescription]);

  return { label, description, executing, openLabelModal, openDescModal };
}
