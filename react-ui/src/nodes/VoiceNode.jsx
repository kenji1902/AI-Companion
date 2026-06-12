import React from "react";
import { Handle, Position } from "reactflow";
import { Volume2 } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { HeaderSection } from "./features/Header/HeaderSection";
import { DescriptionSection } from "./features/Description/DescriptionSection";

/**
 * VoiceNode — config-only node for Text-to-Speech.
 *
 * This node does NOT execute at runtime. It stores TTS configuration
 * (URL, API key, model, voice) and is referenced by the LLM node
 * when the compiler detects a connection from LLM's "voice-output"
 * handle to this node.
 *
 * The LLM emitter reads the connected VoiceNode's config and injects
 * a TTS API call after the LLM generates its output text.
 */
export const executor = {
  buildConfig(node) {
    const data = node.data || {};
    return {
      ttsUrl: data.ttsUrl || "",
      ttsApiKey: data.ttsApiKey || "",
      ttsModel: data.ttsModel || "",
      ttsVoice: data.ttsVoice || "",
      includeInResults: data.includeInResults !== false,
    };
  },
  serializeConfig(node) {
    const data = node.data || {};
    return {
      ttsUrl: data.ttsUrl || "",
      ttsApiKey: data.ttsApiKey || "",
      ttsModel: data.ttsModel || "",
      ttsVoice: data.ttsVoice || "",
      includeInResults: data.includeInResults !== false,
    };
  },
  deserializeConfig(config) {
    if (!config) return {};
    return {
      ttsUrl: config.ttsUrl || "",
      ttsApiKey: config.ttsApiKey || "",
      ttsModel: config.ttsModel || "",
      ttsVoice: config.ttsVoice || "",
      includeInResults: config.includeInResults !== false,
    };
  },
  // VoiceNode is config-only — no runtime execution needed.
  // TTS is injected by the LLM emitter when it detects a connection to this node.
  execute() {
    return {};
  },
};

export default function VoiceNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data);

  const ttsUrl = data.ttsUrl || "";
  const ttsApiKey = data.ttsApiKey || "";
  const ttsModel = data.ttsModel || "";
  const ttsVoice = data.ttsVoice || "";

  const update = (changes) => data.onUpdate?.({ ...data, ...changes });

  return (
    <div className={`custom-node voice-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      {/* Output handle — provides TTS config to the LLM node */}
      <Handle type="source" position={Position.Right} id="voice-config" className="voice-handle" />

      <HeaderSection icon={Volume2} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        {/* TTS URL */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>TTS URL</span>
          </div>
          <input
            className="node-feature-var-input"
            placeholder="http://localhost:5010/tts"
            value={ttsUrl}
            onChange={(e) => update({ ttsUrl: e.target.value })}
          />
        </div>

        {/* API Key */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>API Key</span>
          </div>
          <input
            className="node-feature-var-input"
            type="password"
            placeholder="Optional API key"
            value={ttsApiKey}
            onChange={(e) => update({ ttsApiKey: e.target.value })}
          />
        </div>

        {/* Model / Voice */}
        <div className="node-feature-section">
          <div className="node-feature-section-header">
            <span>Model / Voice</span>
          </div>
          <div className="llm-model-row">
            <input
              className="node-feature-var-input"
              placeholder="Model (e.g. suno/bark)"
              value={ttsModel}
              onChange={(e) => update({ ttsModel: e.target.value })}
            />
            <input
              className="node-feature-var-input"
              placeholder="Voice (e.g. default)"
              value={ttsVoice}
              onChange={(e) => update({ ttsVoice: e.target.value })}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
