import { useCallback } from "react";

const DEFAULT_CODE = `# Variables are available as local variables
# Use them directly in your code

result = None
`;

/**
 * Hook for managing inline Python code on a node.
 * Handles the state + modal; pair with <CodeEditorPreview /> for the UI.
 */
export function useCodeEditor(data) {
  const code = data.code || DEFAULT_CODE;

  const updateCode = useCallback(
    (value) => {
      data.onUpdate?.({ ...data, code: value });
    },
    [data]
  );

  const openEditor = useCallback(() => {
    data.openModal?.({
      title: `${data.label} — Python Code`,
      value: code,
      onChange: updateCode,
      language: "python",
    });
  }, [data, code, updateCode]);

  return { code, updateCode, openEditor };
}
