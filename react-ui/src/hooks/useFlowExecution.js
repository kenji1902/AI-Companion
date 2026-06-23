import { useState, useCallback, useRef } from "react";
import { executeFlow } from "../services/api";
import { serializeFlow } from "../services/serializer";
import { buildGraph, topologicalSort, getExecutionOrder } from "../services/graphUtils";

const CACHE_STORAGE_KEY = "ai-companion-execution-cache";

/**
 * Load cache from localStorage.
 */
function loadCache() {
  try {
    const raw = localStorage.getItem(CACHE_STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

/**
 * Save cache to localStorage.
 */
function saveCache(cache) {
  try {
    localStorage.setItem(CACHE_STORAGE_KEY, JSON.stringify(cache));
  } catch {
    // localStorage might be full or unavailable — silently ignore
  }
}

/**
 * Hook that manages flow execution state: results, cache, skip map,
 * execution order, currently executing node, and the play handler.
 *
 * Execution is delegated to the backend via POST /api/flow/run.
 * The backend handles graph resolution, parallel branches, merging,
 * and auto-skip for specific-node runs.
 * Results stream back via SSE in real-time.
 */
export function useFlowExecution(nodesRef, edgesRef) {
  const [execResults, setExecResults] = useState(null);
  const [executionOrder, setExecutionOrder] = useState([]);
  const [currentlyExecutingId, setCurrentlyExecutingId] = useState(null);
  const [isExecuting, setIsExecuting] = useState(false);
  const [showResults, setShowResults] = useState(false);

  // Cache: nodeId -> last successful result (persisted in localStorage)
  const cacheRef = useRef(loadCache());

  const handlePlay = useCallback(
    async (nodeId, runAll = false) => {
      setIsExecuting(true);
      setCurrentlyExecutingId(nodeId);
      setExecResults(null);
      setExecutionOrder([]);
      setShowResults(true);

      const graph = buildGraph(nodesRef.current, edgesRef.current);

      // Build placeholders from execution order
      const order = runAll
        ? getExecutionOrder(nodeId, graph)
        : topologicalSort(nodeId, graph);

      setExecutionOrder(order);

      // Mark upstream nodes as "waiting", everything else as "skipped"
      const requiredSet = new Set(order);
      const placeholderMap = {};
      for (const n of nodesRef.current) {
        const hideFromResults = n.data?.includeInResults === false;
        if (requiredSet.has(n.id)) {
          placeholderMap[n.id] = {
            node_id: n.id,
            node_type: n.type || "unknown",
            node_label: n.data?.label || n.id,
            outputs: {},
            execution_log: {},
            error: null,
            _status: "waiting",
            _hide: hideFromResults,
          };
        } else {
          placeholderMap[n.id] = {
            node_id: n.id,
            node_type: n.type || "unknown",
            node_label: n.data?.label || n.id,
            outputs: {},
            execution_log: {},
            error: null,
            _status: "skipped",
            _hide: hideFromResults,
          };
        }
      }
      setExecResults(Object.values(placeholderMap));
      console.log("[exec] Placeholders:", Object.values(placeholderMap).map(r => ({ id: r.node_id, status: r._status })));

      try {
        // Build skip map from node data (persisted in flow save)
        const skipMap = {};
        for (const n of nodesRef.current) {
          if (n.data?.skip) {
            skipMap[n.id] = true;
          }
        }

        // Serialize flow and send to backend for execution
        const serializedFlow = serializeFlow(nodesRef.current, edgesRef.current);
        // Debug: check what sources the InputNode has
        const inputNode = serializedFlow.nodes.find(n => n.type === 'inputNode');
        console.log("[exec] InputNode config sources:", inputNode?.config?.sources);
        console.log("[exec] Raw node data sources:", nodesRef.current.find(n => n.type === 'inputNode')?.data?.sources);

        const stream = executeFlow(
          nodeId,
          serializedFlow.nodes,
          serializedFlow.edges,
          {
            // Only send cached results for nodes the user explicitly chose to skip
            cache: Object.fromEntries(
              Object.entries(cacheRef.current).filter(([id]) => skipMap[id])
            ),
            skipMap,
            run_all: runAll,
          }
        );

        await new Promise((resolve, reject) => {
          stream.onOrder((orderList) => {
            setExecutionOrder(orderList);
            // Add any new nodes from backend order that aren't in results yet
            setExecResults((prev) => {
              const existing = prev || [];
              const existingIds = new Set(existing.map((r) => r.node_id));
              const newEntries = [];
              for (const id of orderList) {
                if (!existingIds.has(id)) {
                  const node = nodesRef.current.find((n) => n.id === id);
                  newEntries.push({
                    node_id: id,
                    node_type: node?.type || "unknown",
                    node_label: node?.data?.label || id,
                    outputs: {},
                    execution_log: {},
                    error: null,
                    _status: "waiting",
                    _hide: node?.data?.includeInResults === false,
                  });
                  existingIds.add(id);
                }
              }
              return newEntries.length > 0 ? [...existing, ...newEntries] : existing;
            });
          });

          stream.onNodeStart((executingNodeId) => {
            console.log(`[onNodeStart] ${executingNodeId}`);
            setCurrentlyExecutingId(executingNodeId);
            setExecResults((prev) =>
              (prev || []).map((r) =>
                r.node_id === executingNodeId ? { ...r, _status: "running", _hide: r._hide } : r
              )
            );
          });

          stream.onNodeResult((result) => {
            console.log(`[onNodeResult] id=${result.node_id} status=${result._status} outputs=`, result.outputs);
            if (result.node_id) {
              cacheRef.current[result.node_id] = result;
              saveCache(cacheRef.current);
            }
            setExecResults((prev) =>
              (prev || []).map((r) => {
                if (r.node_id !== result.node_id) return r;
                // Three mutually exclusive states:
                //   "_skipped": true  → unrelated branch, don't show in UI
                //   "_cached": true   → from cache, show with cached marker
                //   neither           → freshly executed this run
                let status;
                if (result._skipped) {
                  status = "skipped";
                } else if (result._cached) {
                  status = "cached";
                } else {
                  status = "done";
                }
                return {
                  ...result,
                  _status: status,
                  _hide: r._hide,
                  execution_log: {
                    ...result.execution_log,
                    stdout: result.execution_log?.stdout || r.execution_log?.stdout || "",
                  },
                };
              })
            );
          });

          stream.onStdout((nid, line) => {
            setExecResults((prev) =>
              (prev || []).map((r) =>
                r.node_id === nid
                  ? {
                    ...r,
                    execution_log: {
                      ...(r.execution_log || {}),
                      stdout: (r.execution_log?.stdout || "") + line,
                    },
                  }
                  : r
              )
            );
          });

          stream.onTts((nid, token, model, voice) => {
            // TTS tokens are dispatched via a dedicated event channel.
            // Forward to a custom event that audio service can pick up.
            window.dispatchEvent(
              new CustomEvent("ai-tts", { detail: { nodeId: nid, token, model, voice } })
            );
          });

          // Signal TTS to flush any remaining buffered text, then resolve
          stream.onComplete(() => {
            window.dispatchEvent(new CustomEvent("ai-tts-end"));
            resolve();
          });

          stream.onError((err) => reject(err));
        });
      } catch (err) {
        setExecResults((prev) =>
          (prev || []).map((r) =>
            r._status === "running"
              ? { ...r, error: err.message, _status: "error" }
              : r
          )
        );
      } finally {
        setIsExecuting(false);
        setCurrentlyExecutingId(null);
      }
    },
    [nodesRef, edgesRef]
  );

  const getCachedResult = useCallback((nodeId) => {
    return cacheRef.current[nodeId] || null;
  }, []);

  return {
    execResults,
    executionOrder,
    currentlyExecutingId,
    isExecuting,
    showResults,
    setShowResults,
    handlePlay,
    getCachedResult,
  };
}
