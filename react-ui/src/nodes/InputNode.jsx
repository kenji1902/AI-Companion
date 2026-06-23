import React, { useState, useEffect } from "react";
import { Handle, Position } from "reactflow";
import { ArrowUpFromDot, Trash2, Mic, Camera, Monitor, Webhook, Cable } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { HeaderSection } from "./features/Header/HeaderSection";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { executeNode, fetchDevices } from "../services/api";

const SOURCE_TYPES = [
  { value: "mic", label: "Microphone", icon: Mic },
  { value: "camera", label: "Camera", icon: Camera },
  { value: "screen", label: "Screen", icon: Monitor },
  { value: "websocket", label: "WebSocket", icon: Webhook },
  { value: "tcp", label: "TCP/UDP", icon: Cable },
];

const SOURCE_CONFIG_FIELDS = {
  mic: [
    { key: "device", label: "Device", type: "mic-device" },
    { key: "sampleRate", label: "Sample Rate", placeholder: "16000", type: "number" },
  ],
  camera: [
    { key: "device", label: "Device", type: "camera-device" },
    { key: "resolution", label: "Resolution", placeholder: "640x480", type: "text" },
    { key: "fps", label: "FPS", placeholder: "30", type: "number" },
  ],
  screen: [
    { key: "device", label: "Monitor", type: "monitor-device" },
    { key: "interval", label: "Capture Interval (s)", placeholder: "0.5", type: "number" },
  ],
  websocket: [
    { key: "url", label: "URL", placeholder: "ws://localhost:8080", type: "text" },
    { key: "protocol", label: "Protocol", placeholder: "json", type: "text" },
  ],
  tcp: [
    { key: "host", label: "Host", placeholder: "0.0.0.0", type: "text" },
    { key: "port", label: "Port", placeholder: "9000", type: "number" },
    { key: "protocol", label: "Protocol", placeholder: "tcp", type: "text" },
  ],
};

export const executor = {
  buildConfig(node) {
    const data = node.data || {};
    return {
      description: data.description || "",
      sources: data.sources || [],
      includeInResults: data.includeInResults !== false,
    };
  },
  serializeConfig(node) {
    const data = node.data || {};
    return {
      description: data.description || "",
      sources: data.sources || [],
      includeInResults: data.includeInResults !== false,
    };
  },
  deserializeConfig(config) {
    if (!config) return {};
    return {
      description: config.description || "",
      sources: config.sources || [],
      includeInResults: config.includeInResults !== false,
    };
  },
  execute(nodeId, nodeType, nodeLabel, inputs, config, onStdout) {
    return executeNode(nodeId, nodeType, nodeLabel, inputs, config);
  },
};

export default function InputNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);
  const [devices, setDevices] = useState(null);

  const sources = data.sources || [];

  // Fetch available devices on mount
  useEffect(() => {
    let cancelled = false;
    fetchDevices()
      .then((d) => { if (!cancelled) setDevices(d); })
      .catch(() => { if (!cancelled) setDevices(null); });
    return () => { cancelled = true; };
  }, []);

  const update = (changes) => data.onUpdate?.({ ...data, ...changes });

  const addSource = (type) => {
    const newSource = {
      key: `${type}_${sources.length + 1}`,
      type,
      interval: 0.05,
      ...getDefaultConfig(type, devices),
    };
    update({ sources: [...sources, newSource] });
  };

  const removeSource = (index) => {
    const updated = sources.filter((_, i) => i !== index);
    update({ sources: updated });
  };

  const updateSource = (index, field, value) => {
    const updated = sources.map((s, i) =>
      i === index ? { ...s, [field]: value } : s
    );
    update({ sources: updated });
  };

  // Render a config field for a source — dropdown for device-type fields, text/number otherwise
  const renderConfigField = (field, src, i) => {
    if (field.type === "mic-device") {
      return (
        <div key={field.key} className="node-feature-row">
          <label className="node-feature-label">{field.label}</label>
          <select
            className="node-feature-select"
            value={src.device ?? ""}
            onChange={(e) => updateSource(i, "device", e.target.value)}
          >
            <option value="default">Default device</option>
            {(devices?.audio || []).map((d) => (
              <option key={d.index} value={String(d.index)}>
                {d.name} ({d.channels}ch)
              </option>
            ))}
          </select>
        </div>
      );
    }
    if (field.type === "camera-device") {
      return (
        <div key={field.key} className="node-feature-row">
          <label className="node-feature-label">{field.label}</label>
          <select
            className="node-feature-select"
            value={src.device ?? ""}
            onChange={(e) => updateSource(i, "device", e.target.value)}
          >
            <option value="">No camera</option>
            {(devices?.cameras || []).map((d) => (
              <option key={d.index} value={String(d.index)}>
                {d.name}
              </option>
            ))}
          </select>
        </div>
      );
    }
    if (field.type === "monitor-device") {
      return (
        <div key={field.key} className="node-feature-row">
          <label className="node-feature-label">{field.label}</label>
          <select
            className="node-feature-select"
            value={src.device ?? ""}
            onChange={(e) => updateSource(i, "device", e.target.value)}
          >
            <option value="">No monitor</option>
            {(devices?.monitors || []).map((m, mi) => (
              <option key={mi} value={m.name || String(mi)}>
                {m.name} — {m.width}x{m.height}{m.is_primary ? " (primary)" : ""}
              </option>
            ))}
          </select>
        </div>
      );
    }
    // Regular text/number fields
    return (
      <div key={field.key} className="node-feature-row">
        <label className="node-feature-label">{field.label}</label>
        <input
          className="node-feature-var-input"
          type={field.type}
          placeholder={field.placeholder || ""}
          value={src[field.key] ?? ""}
          onChange={(e) =>
            updateSource(i, field.key, field.type === "number" ? parseFloat(e.target.value) || 0 : e.target.value)
          }
        />
      </div>
    );
  };

  return (
    <div className={`custom-node input-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <HeaderSection icon={ArrowUpFromDot} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        {/* Add source dropdown — after description */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Add Source</span>
          </div>
          <div className="input-source-add-row">
            <SourceTypeDropdown onSelect={addSource} />
          </div>
        </div>

        {/* Per-source output handles and config */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Sources ({sources.length})</span>
          </div>

          {sources.length === 0 && (
            <div className="node-feature-hint">No sources yet. Add one above.</div>
          )}

          {sources.map((src, i) => (
            <div key={i} className="input-source-item">
              {/* Output handle for this source — positioned inside the source card */}
              <Handle
                type="source"
                position={Position.Right}
                id={src.key || `source_${i + 1}`}
                className="input-source-handle"
                style={{ top: "50%", right: -50 }}
              />

              <div className="input-source-header">
                <span className="input-source-type-badge">{SOURCE_TYPES.find(t => t.value === src.type)?.label || src.type}</span>
                <button
                  className="input-source-remove-btn"
                  onClick={() => removeSource(i)}
                  title="Remove source"
                >
                  <Trash2 size={12} />
                </button>
              </div>
              <div className="input-source-key-row">
                <input
                  className="node-feature-var-input input-source-key-input"
                  placeholder="source key (used as handle ID)"
                  value={src.key || ""}
                  onChange={(e) => updateSource(i, "key", e.target.value)}
                />
              </div>
              {getConfigFields(src.type).map((field) => renderConfigField(field, src, i))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function getDefaultConfig(type, devices) {
  switch (type) {
    case "mic": {
      const firstMic = devices?.audio?.[0];
      return { device: firstMic ? String(firstMic.index) : "default", sampleRate: 16000 };
    }
    case "camera": {
      const firstCam = devices?.cameras?.[0];
      return { device: firstCam ? String(firstCam.index) : "", resolution: "640x480", fps: 30 };
    }
    case "screen": {
      const firstMon = devices?.monitors?.[0];
      return { device: firstMon?.name || "", interval: 0.5 };
    }
    case "websocket": return { url: "", protocol: "json" };
    case "tcp": return { host: "0.0.0.0", port: 9000, protocol: "tcp" };
    default: return {};
  }
}

function getConfigFields(type) {
  return SOURCE_CONFIG_FIELDS[type] || [];
}

/** Custom dropdown with lucide icons (can't use icons inside <select> options). */
function SourceTypeDropdown({ onSelect }) {
  const [open, setOpen] = useState(false);
  const ref = React.useRef(null);

  // Close on click outside
  useEffect(() => {
    if (!open) return;
    const handler = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  return (
    <div ref={ref} style={{ position: "relative", width: "100%" }}>
      <button
        className="source-type-dropdown-trigger"
        onClick={() => setOpen(!open)}
      >
        {open ? "Select source type…" : "Select source type…"}
      </button>
      {open && (
        <div className="source-type-dropdown-menu">
          {SOURCE_TYPES.map((st) => {
            const Icon = st.icon;
            return (
              <button
                key={st.value}
                className="source-type-dropdown-item"
                onClick={() => { onSelect(st.value); setOpen(false); }}
              >
                <Icon size={14} strokeWidth={2} />
                {st.label}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
