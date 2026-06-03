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
 */
export function useFlowPersistence(refs, setNodes, setEdges) {
  const { nodesRef, edgesRef } = refs;
  const [loaded, setLoaded] = useState(false);
  const [flowName, setFlowName] = useState("Main Flow");
  const [saveStatus, setSaveStatus] = useState("saved");
  const localEditRef = useRef(false);

  const { debounce: debounceSave, cancel: cancelSave } = useDebounce();

  const doSave = useCallback(() => {
    const flow = serializeFlow(nodesRef.current, edgesRef.current);
    flow.name = flowName;
    setSaveStatus("saving");
    localEditRef.current = true;
    saveFlow(flow)
      .then(() => setSaveStatus("saved"))
      .catch(() => setSaveStatus("error"))
      .finally(() => {
        localEditRef.current = false;
      });
  }, [nodesRef, edgesRef, flowName]);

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

  // Load flow on mount
  useEffect(() => {
    loadFlow()
      .then((flow) => {
        if (flow && flow.nodes && flow.nodes.length > 0) {
          const { nodes: ln, edges: le } = deserializeFlow(flow);
          setNodes(ln);
          setEdges(le);
          setFlowName(flow.name || "Main Flow");
        }
      })
      .catch(() => {})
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
    flowName,
    setFlowName,
    saveStatus,
    saveImmediately,
    triggerSave,
  };
}
