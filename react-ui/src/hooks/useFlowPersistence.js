import { useState, useCallback, useEffect, useRef } from "react";
import { saveFlow, loadFlow, connectFlowWS } from "../services/api";
import { serializeFlow, deserializeFlow } from "../services/serializer";
import { useDebounce } from "./useDebounce";

/**
 * Hook that manages flow save/load, auto-save debouncing, WebSocket sync, and save status.
 *
 * @param {object} refs - { nodesRef, edgesRef } — mutable refs to latest nodes/edges
 * @param {function} setNodes - ReactFlow state setter for nodes
 * @param {function} setEdges - ReactFlow state setter for edges
 * @param {object} [options] - { flowIdRef?: ref<string> } — optional ref to current flow ID
 */
export function useFlowPersistence(refs, setNodes, setEdges, options = {}) {
  const { nodesRef, edgesRef } = refs;
  // Determine initial flow ID from query param ?flow=xxx
  const getInitialFlowId = () => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const flowParam = params.get("flow");
      if (flowParam) return flowParam;
    }
    return "flow-main";
  };

  const [loaded, setLoaded] = useState(false);
  const [showDashboardOnLoad, setShowDashboardOnLoad] = useState(false);
  const [flowName, setFlowName] = useState("Main Flow");
  const [saveStatus, setSaveStatus] = useState("saved");
  const localEditRef = useRef(false);
  const flowIdRef = options.flowIdRef || useRef(getInitialFlowId());

  // Sync the ref with the query param on mount
  useEffect(() => {
    const id = getInitialFlowId();
    flowIdRef.current = id;
  }, [flowIdRef]);

  const { debounce: debounceSave, cancel: cancelSave } = useDebounce();

  const doSave = useCallback(() => {
    const flow = serializeFlow(nodesRef.current, edgesRef.current, flowIdRef.current);
    flow.name = flowName;
    setSaveStatus("saving");
    localEditRef.current = true;
    saveFlow(flow)
      .then(() => setSaveStatus("saved"))
      .catch(() => setSaveStatus("error"))
      .finally(() => {
        localEditRef.current = false;
      });
  }, [nodesRef, edgesRef, flowName, flowIdRef]);

  const saveImmediately = useCallback(() => {
    cancelSave();
    doSave();
  }, [cancelSave, doSave]);

  const triggerSave = useCallback(() => {
    setSaveStatus("unsaved");
    localEditRef.current = true;
    debounceSave(doSave, 500);
    setTimeout(() => {
      localEditRef.current = false;
    }, 1000);
  }, [debounceSave, doSave]);

  // Load flow on mount — use query param flow ID if available
  // If the flow doesn't exist (or no query param), show the dashboard
  useEffect(() => {
    const flowId = getInitialFlowId();
    const hasQueryParam = typeof window !== "undefined" && new URLSearchParams(window.location.search).has("flow");
    loadFlow(flowId)
      .then((flow) => {
        if (flow && flow.nodes && flow.nodes.length > 0) {
          const { nodes: ln, edges: le } = deserializeFlow(flow);
          setNodes(ln);
          setEdges(le);
          setFlowName(flow.name || "Main Flow");
        }
        // If flow is empty or doesn't exist, just stay on the flow editor
        // with empty nodes/edges — no redirect to dashboard.
      })
      .catch(() => {
        // On error (e.g. network), stay on the flow editor page
        // with whatever state we have.
      })
      .finally(() => setLoaded(true));
  }, [setNodes, setEdges]);

  // WebSocket sync
  const handleRemoteFlow = useCallback(
    (flow) => {
      if (localEditRef.current) return;
      const { nodes: remoteNodes, edges: remoteEdges } = deserializeFlow(flow);
      setNodes(remoteNodes);
      setEdges(remoteEdges);
      setFlowName(flow.name || "Main Flow");
    },
    [setNodes, setEdges]
  );

  useEffect(() => {
    if (!loaded) return;
    const ws = connectFlowWS(handleRemoteFlow);
    return () => ws.close();
  }, [loaded, handleRemoteFlow]);

  return {
    loaded,
    showDashboardOnLoad,
    flowName,
    setFlowName,
    saveStatus,
    saveImmediately,
    triggerSave,
  };
}
