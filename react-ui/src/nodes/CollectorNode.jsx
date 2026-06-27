import React from "react";
import { Handle, Position } from "reactflow";
import { Database } from "lucide-react";
import { useNodeMeta } from "./shared/useNodeMeta";
import { useNodeSettings } from "./shared/useNodeSettings";
import { useVariableInputs } from "./features/VariableInputs/useVariableInputs";
import { VariableInputHandles } from "./features/VariableInputs/VariableInputHandles";
import { DescriptionSection } from "./features/Description/DescriptionSection";
import { HeaderSection } from "./features/Header/HeaderSection";

/**
 * CollectorNode — Shared-space aggregation hub.
 *
 * Sits between source threads (from InputNode) and the downstream DAG.
 * Each source pushes its latest value into a thread-safe shared dict.
 * A timer thread periodically snapshots the dict and fires downstream.
 *
 * Frontend config:
 *   - Dynamic input handles (one per source)
 *   - 1 output handle
 *   - tickInterval: ms (how often to snapshot and fire)
 *   - mode: "skip" | "queue" (what to do when DAG still running)
 */

export const executor = {
  buildConfig(node) {
    const data = node.data || {};
    const variables = data.variables || [];

    // Build inputs schema from variable inputs
    const inputs = {};
    for (const v of variables) {
      inputs[v.name] = { type: "any", default: v.value ?? null };
    }

    return {
      inputs,
      outputs: { output: { type: "any" } },
      tickInterval: data.tickInterval ?? 500,
      mode: data.mode ?? "skip",
      includeInResults: data.includeInResults !== false,
      autoRun: data.autoRun !== false,
    };
  },

  serializeConfig(node) {
    const data = node.data || {};
    const variables = data.variables || [];
    const inputs = {};
    for (const v of variables) {
      inputs[v.name] = { type: "any", default: v.value ?? null };
    }
    return {
      inputs,
      outputs: { output: { type: "any" } },
      tickInterval: data.tickInterval ?? 500,
      mode: data.mode ?? "skip",
      includeInResults: data.includeInResults !== false,
      autoRun: data.autoRun !== false,
    };
  },

  deserializeConfig(config) {
    if (!config) return {};
    const inputs = config.inputs || {};
    return {
      variables: Object.entries(inputs).map(([name, def]) => ({
        name,
        value: def?.default ?? "",
      })),
      tickInterval: config.tickInterval ?? 500,
      mode: config.mode ?? "skip",
      includeInResults: config.includeInResults !== false,
      autoRun: config.autoRun !== false,
    };
  },
};

export default function CollectorNode({ data, selected }) {
  const { label, description, executing, openLabelModal, openDescModal } = useNodeMeta(data);
  const { includeInResults, openSettings } = useNodeSettings(data, [
    {
      id: "autoRun",
      label: "Auto-Run Downstream",
      description: "Automatically re-run downstream nodes on each tick (disable for scope-managed loops)",
      value: data.autoRun !== false,
      onChange: (val) => data.onUpdate?.({ autoRun: val }),
    },
  ]);
  const inputs = useVariableInputs(data);

  const autoRun = data.autoRun !== false;
  const tickInterval = data.tickInterval ?? 500;
  const mode = data.mode ?? "skip";

  const update = (changes) => data.onUpdate?.({ ...data, ...changes });

  return (
    <div className={`custom-node collector-node ${selected ? "selected" : ""} ${executing ? "executing" : ""}`}>
      <HeaderSection icon={Database} label={label} data={data} openLabelModal={openLabelModal}
        openSettings={() => openSettings(label)} />

      <div className="node-body node-feature-body">
        <DescriptionSection description={description} onEdit={openDescModal} />

        {/* Dynamic input handles — one per source (VariableInputHandles renders "Inputs" section) */}
        <VariableInputHandles {...inputs} />

        {/* Output handle on the right */}
        <Handle type="source" position={Position.Right} id="output" />

        {/* Tick interval — only relevant when auto-run is on */}
        {autoRun && (
          <div className="node-feature-section">
            <div className="node-feature-section-header">
              <span>Tick Interval (ms)</span>
            </div>
            <input
              className="node-feature-var-input"
              type="number"
              min={50}
              max={60000}
              step={50}
              placeholder="500"
              value={tickInterval}
              onChange={(e) => update({ tickInterval: parseInt(e.target.value) || 500 })}
            />
          </div>
        )}

        {/* Overlap Mode — only relevant when auto-run is on */}
        {autoRun && (
          <div className="node-feature-section">
            <div className="node-feature-section-header">
              <span>Overlap Mode</span>
            </div>
            <select
              className="node-feature-var-input"
              value={mode}
              onChange={(e) => update({ mode: e.target.value })}
            >
              <option value="skip">Skip (drop bundle if DAG busy)</option>
              <option value="queue">Queue (process sequentially)</option>
            </select>
          </div>
        )}
      </div>
    </div>
  );
}
