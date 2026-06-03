import React, { useCallback, useEffect, useRef, useState } from "react";
import Editor, { loader } from "@monaco-editor/react";
import "../styles/modalEditor.css";

// Configure Monaco to use a dark theme matching our UI
loader.init().then((monaco) => {
  monaco.editor.defineTheme("companion-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "6B6B72", fontStyle: "italic" },
      { token: "keyword", foreground: "BF5AF2" },
      { token: "string", foreground: "30D158" },
      { token: "number", foreground: "FF9F0A" },
      { token: "type", foreground: "5E5CE6" },
      { token: "function", foreground: "64D2FF" },
      { token: "variable", foreground: "F5F5F7" },
      { token: "operator", foreground: "FF9F0A" },
    ],
    colors: {
      "editor.background": "#19191B",
      "editor.foreground": "#F5F5F7",
      "editor.lineHighlightBackground": "#242428",
      "editor.selectionBackground": "#5E5CE644",
      "editor.inactiveSelectionBackground": "#3A3A3E44",
      "editorCursor.foreground": "#5E5CE6",
      "editorLineNumber.foreground": "#3A3A3E",
      "editorLineNumber.activeForeground": "#6B6B72",
      "editor.selectionHighlightBackground": "#5E5CE622",
      "editorIndentGuide.background": "#2C2C30",
      "editorIndentGuide.activeBackground": "#3A3A3E",
      "editorBracketMatch.background": "#5E5CE622",
      "editorBracketMatch.border": "#5E5CE6",
      "editorWidget.background": "#1E1E21",
      "editorWidget.border": "#2C2C30",
      "input.background": "#242428",
      "input.border": "#2C2C30",
      "input.foreground": "#F5F5F7",
      "focusBorder": "#5E5CE6",
    },
  });
});

// Map our language names to Monaco language IDs
const monacoLanguages = {
  python: "python",
  javascript: "javascript",
  json: "json",
  html: "html",
  css: "css",
};

export default function ModalEditor({
  title,
  value,
  onChange,
  onClose,
  language = "text",
  readOnly = false,
}) {
  const editorRef = useRef(null);
  const isCode = language !== "text" && !readOnly;

  // Local state for the editor value so keystrokes don't get reverted
  const [localValue, setLocalValue] = useState(value);

  // Sync from parent if value changes externally (rare, but safe)
  useEffect(() => {
    setLocalValue(value);
  }, [value]);

  const handleChange = useCallback((newValue) => {
    setLocalValue(newValue);
    onChange(newValue);
  }, [onChange]);

  const handleEditorDidMount = useCallback((editor) => {
    editorRef.current = editor;
    // Delayed focus to ensure DOM is ready
    requestAnimationFrame(() => {
      editor.focus();
    });
    // Select all text
    const model = editor.getModel();
    if (model) {
      const lineCount = model.getLineCount();
      const lastLine = model.getLineMaxColumn(lineCount);
      editor.setSelection({
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: lineCount,
        endColumn: lastLine,
      });
    }
  }, []);

  // Handle Escape on the modal content itself (not capture)
  const handleKeyDown = useCallback(
    (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    },
    [onClose]
  );

  useEffect(() => {
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);

  // Stop space key from reaching ReactFlow's document-level pan handler (capture phase)
  const handleSpaceCapture = useCallback(
    (e) => {
      if (e.code === "Space" || e.keyCode === 32) {
        e.stopPropagation();
      }
    },
    []
  );

  useEffect(() => {
    window.addEventListener("keydown", handleSpaceCapture, true);
    return () => window.removeEventListener("keydown", handleSpaceCapture, true);
  }, [handleSpaceCapture]);

  // Prevent overlay mousedown from stealing focus from Monaco
  const handleOverlayMouseDown = useCallback((e) => {
    if (e.target.classList.contains("modal-overlay")) {
      // Don't prevent default — just don't do anything special
      // The focus stays on Monaco
    }
  }, []);

  const handleOverlayClick = useCallback(
    (e) => {
      if (e.target.classList.contains("modal-overlay")) {
      onClose();
      }
    },
    [onClose]
  );

  const monacoLang = monacoLanguages[language] || language;

  return (
    <div
      className="modal-overlay"
      onMouseDown={handleOverlayMouseDown}
      onClick={handleOverlayClick}
    >
      <div
        className={`modal-content ${isCode ? "modal-content-code" : ""}`}
        onClick={(e) => e.stopPropagation()}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <span className="modal-title">{title}</span>
          <div className="modal-header-actions">
            <span className="modal-language-badge">{language}</span>
            <button
              className="modal-close-btn"
              onClick={(e) => {
                e.stopPropagation();
                onClose();
              }}
              title="Close (Esc)"
            >
              ×
            </button>
          </div>
        </div>

        {isCode ? (
          <div className="modal-editor-wrapper">
            <Editor
              height="55vh"
              language={monacoLang}
              value={localValue}
              onChange={handleChange}
              theme="companion-dark"
              onMount={handleEditorDidMount}
              options={{
                minimap: { enabled: false },
                fontSize: 13,
                fontFamily: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace",
                lineNumbers: "on",
                renderLineHighlight: "line",
                scrollBeyondLastLine: false,
                automaticLayout: true,
                tabSize: 2,
                insertSpaces: true,
                wordWrap: "on",
                padding: { top: 16, bottom: 16 },
                bracketPairColorization: { enabled: true },
                                matchBrackets: "always",
                autoClosingBrackets: "always",
                autoClosingQuotes: "always",
                formatOnPaste: true,
                smoothScrolling: true,
                cursorBlinking: "smooth",
                cursorSmoothCaretAnimation: "on",
                guides: { indentation: true, bracketPairs: true },
                readOnly: readOnly,
                domReadOnly: readOnly,
              }}
            />
          </div>
        ) : (
          <textarea
            className="modal-textarea"
            value={localValue}
            onChange={(e) => handleChange(e.target.value)}
            spellCheck={false}
            autoFocus
          />
        )}
      </div>
    </div>
  );
}
