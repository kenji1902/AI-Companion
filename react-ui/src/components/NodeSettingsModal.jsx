/**
 * A custom modal for node settings (e.g., streaming toggle, include in results).
 *
 * Rendered alongside ModalEditor when node settings are requested.
 * Provides toggle controls for node-level configuration options.
 * Uses local state so toggles respond immediately without re-rendering the parent.
 */
import React, { useState } from "react";
import "../styles/nodeSettingsModal.css";

export default function NodeSettingsModal({
  title,
  settings,
  onClose,
}) {
  // Initialize local toggle states from props, so changes are immediate
  const [toggleValues, setToggleValues] = useState(() => {
    if (!settings) return {};
    const initial = {};
    for (const s of settings) {
      initial[s.id] = s.value;
    }
    return initial;
  });

  if (!settings || settings.length === 0) return null;

  const handleToggle = (id, checked) => {
    // Update local state immediately for visual feedback
    setToggleValues((prev) => ({ ...prev, [id]: checked }));
    // Also fire the parent's onChange to persist the change
    const setting = settings.find((s) => s.id === id);
    setting?.onChange(checked);
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="node-settings-modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <span className="modal-title">{title || "Node Settings"}</span>
          <button className="modal-close-btn" onClick={onClose}>
            ×
          </button>
        </div>
        <div className="node-settings-body">
          {settings.map((setting) => (
            <div key={setting.id} className="node-settings-row">
              <label className="node-settings-toggle-label">
                <input
                  type="checkbox"
                  checked={toggleValues[setting.id] ?? setting.value}
                  onChange={(e) => handleToggle(setting.id, e.target.checked)}
                  className="settings-toggle-checkbox"
                />
                <span className="settings-toggle-slider" />
              </label>
              <div className="node-settings-info">
                <span className="node-settings-label">{setting.label}</span>
                {setting.description && (
                  <span className="node-settings-desc">{setting.description}</span>
                )}
              </div>
            </div>
          ))}
        </div>
        <div className="node-settings-footer">
          <button className="node-settings-close-btn" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
