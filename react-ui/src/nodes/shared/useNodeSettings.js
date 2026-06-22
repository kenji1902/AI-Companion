/**
 * Shared hook for node settings (includeInResults toggle).
 * 
 * Provides:
 *   - includeInResults: boolean (default enabled)
 *   - openSettings(): opens the settings modal with toggles
 *   - settingsConfig: { buildConfig, serializeConfig, deserializeConfig } helpers
 */

export function useNodeSettings(data, extraSettings = []) {
  const includeInResults = data?.includeInResults !== false;
  const persistentLocals = data?.persistentLocals === true;
  const hideAllVars = data?.hideAllVars === true;

  const openSettings = (label) => {
    data?.openModal?.({
      type: "settings",
      nodeId: data?.nodeId,
      title: `${label || "Node"} Settings`,
      settings: [
        {
          id: "includeInResults",
          label: "Include in Results",
          description: "Show this node's output in the execution results panel",
          value: includeInResults,
          onChange: (val) => data?.onUpdate?.({ includeInResults: val }),
        },
        ...extraSettings,
      ],
    });
  };

  return { includeInResults, persistentLocals, hideAllVars, openSettings };
}

/**
 * Default settings config fields to spread into buildConfig, serializeConfig, deserializeConfig.
 * Ensures every node persists the includeInResults flag.
 */
export const settingsConfigFields = {
  buildConfig: {
    includeInResults: (data) => data?.includeInResults !== false,
  },
  serializeConfig: {
    includeInResults: (data) => data?.includeInResults !== false,
  },
  deserializeConfig: {
    includeInResults: (config) => config?.includeInResults !== false,
  },
};
