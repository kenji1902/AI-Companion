import { useState, useCallback, useRef } from "react";
import { executeFlow } from "../services/api";
import { serializeFlow } from "../services/serializer";
import { buildGraph, topologicalSort } from "../services/graphUtils";

/**
 * Hook that manages flow execution state: results, cache, skip map,
 * execution order, currently executing node, and the play handler.
 *
 * Execution is delegated to the backend via POST /api/flow/run.
 * The backend handles graph resolution, parallel branches, and merging.
 * Results stream back via SSE in real-time.
 */
export function useFlowExecution(nodesRef, edgesRef) {
  const [execResults, setExecResults] = useState(null);
  const [executionOrder, setExecutionOrder] = useState([]);
  const [currentlyExecutingId, setCurrentlyExecutingId] = useState(null);
  const [isExecuting, setIsExecuting] = useState(false);
  const [showResults, setShowResults] = useState(false);

  // Cache: nodeId -> last successful result (across runs)
  const cacheRef = useRef({});

  // Skip map: nodeId -> boolean
  const [skipMap, setSkipMap] = useState({});

  const setNodeSkip = useCallback((nodeId, skip) => {
    setSkipMap((prev) => ({ ...prev, [nodeId]: skip }));
  }, []);

  const handlePlay = useCallback(
    async (nodeId) => {
      setIsExecuting(true);
      setCurrentlyExecutingId(nodeId);
      setExecResults(null);
      setExecutionOrder([]);
      setShowResults(true);

            // Show placeholder results immediately
      const graph = buildGraph(nodesRef.current, edgesRef.current);
      const order = topologicalSort(nodeId, graph);
      setExecutionOrder(order);

      // Build placeholder set indexed by node_id for easy lookup
      const placeholderMap = {};
      order.forEach((id) => {
        const node = nodesRef.current.find((n) => n.id === id);
        placeholderMap[id] = {
          node_id: id,
          node_type: node?.type || "unknown",
          node_label: node?.data?.label || id,
          outputs: {},
          execution_log: {},
          error: null,
          _status: "waiting",
        };
      });
      setExecResults(Object.values(placeholderMap));
      const resultsMapRef = { current: placeholderMap };

      // Snapshot current skip map
      const currentSkips = { ...skipMap };

      try {
        // Serialize flow and send to backend for execution
        const serializedFlow = serializeFlow(nodesRef.current, edgesRef.current);

        const stream = executeFlow(
          nodeId,
          serializedFlow.nodes,
          serializedFlow.edges,
          { cache: { ...cacheRef.current }, skipMap: currentSkips }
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
                  });
                  existingIds.add(id);
                }
              }
              return newEntries.length > 0 ? [...existing, ...newEntries] : existing;
            });
          });

          stream.onNodeStart((executingNodeId) => {
            setCurrentlyExecutingId(executingNodeId);
            // Mark the node as running in the results
            setExecResults((prev) =>
              (prev || []).map((r) =>
                r.node_id === executingNodeId ? { ...r, _status: "running" } : r
              )
            );
          });

          stream.onNodeResult((result) => {
            // Cache result for future runs
            if (result.node_id) {
              cacheRef.current[result.node_id] = result;
            }

            setExecResults((prev) =>
              (prev || []).map((r) => {
                if (r.node_id !== result.node_id) return r;
                const status = result._skipped ? "skipped" : "done";
                return {
                  ...result,
                  _status: status,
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
                      stdout: (r.execution_log?.stdout || "") + line + "\n",
                    },
                  }
                  : r
              )
            );
          });

          stream.onComplete(() => {
            resolve();
          });

          stream.onError((err) => {
            reject(err);
          });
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
    [nodesRef, edgesRef, skipMap]
  );

  // Read cached result by nodeId (for output value popup)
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
    skipMap,
    setNodeSkip,
    getCachedResult,
  };
}
