import { useState, useCallback, useRef } from "react";
import { runFromNode } from "../services/graphResolver";
import { buildGraph, topologicalSort } from "../services/graphUtils";
import { reactiveExecute } from "../services/api";

/**
 * Hook that manages flow execution state: results, cache, skip map,
 * execution order, currently executing node, and the play handler.
 */
export function useFlowExecution(nodesRef, edgesRef) {
  const [execResults, setExecResults] = useState(null);
  const [executionOrder, setExecutionOrder] = useState([]);
  const [currentlyExecutingId, setCurrentlyExecutingId] = useState(null);
  const [isExecuting, setIsExecuting] = useState(false);
  const [showResults, setShowResults] = useState(false);

  // Cache: nodeId -> last successful result (across runs)
  const cacheRef = useRef({});

  // Track reactive controller for abort
  const reactiveControllerRef = useRef(null);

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

      const graph = buildGraph(nodesRef.current, edgesRef.current);
      const order = topologicalSort(nodeId, graph);
      setExecutionOrder(order);

      // Create placeholder results — all in "waiting" state
      const placeholders = order.map((id) => {
        const node = nodesRef.current.find((n) => n.id === id);
        return {
          node_id: id,
          node_type: node?.type || "unknown",
          node_label: node?.data?.label || id,
          outputs: {},
          execution_log: {},
          error: null,
          _status: "waiting",
        };
      });
      setExecResults(placeholders);

      // Snapshot current skip map for the resolver
      const currentSkips = { ...skipMap };

      try {
        await runFromNode(
          nodeId,
          nodesRef.current,
          edgesRef.current,
          { cache: cacheRef.current, skipMap: currentSkips },
          {
            onNodeStart: (executingNodeId) => {
              setCurrentlyExecutingId(executingNodeId);
              if (executingNodeId) {
                setExecResults((prev) =>
                  (prev || []).map((r) =>
                    r.node_id === executingNodeId ? { ...r, _status: "running" } : r
                  )
                );
              }
            },
            onNodeResult: (result) => {
              // Cache the result (skipped or not) for future runs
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
                      stdout:
                        result.execution_log?.stdout ||
                        r.execution_log?.stdout ||
                        "",
                    },
                  };
                })
              );
            },
            onNodeStdout: (nid, line) => {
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
            },
          }
        );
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

  /**
   * Reactive play — uses the backend reactive cascade endpoint.
   * The server handles dependency resolution, execution, and
   * reactive downstream cascading. Results stream via SSE.
   */
  const handleReactivePlay = useCallback(
    (nodeId) => {
      // Cancel any previous reactive execution
      if (reactiveControllerRef.current) {
        reactiveControllerRef.current.close();
      }

      setIsExecuting(true);
      setCurrentlyExecutingId(nodeId);
      setExecResults([]);
      setExecutionOrder([]);
      setShowResults(true);

      // Keep a ref to the current executing ID that updates with each result
      const currentIdRef = { current: nodeId };

      // Listen for results via SSE
      const stream = reactiveExecute(nodeId);
      reactiveControllerRef.current = stream;

      stream.onResult((result) => {
        if (result.node_id) {
          cacheRef.current[result.node_id] = result;
        }

        // Update the currently executing ID to the latest result
        currentIdRef.current = result.node_id;
        setCurrentlyExecutingId(result.node_id);

        setExecResults((prev) => {
          const existing = prev || [];
          const existingIdx = existing.findIndex((r) => r.node_id === result.node_id);
          
          // Preserve any stdout that was accumulated via onStdout calls
          const existingStdout = existingIdx >= 0 ? (existing[existingIdx].execution_log?.stdout || "") : "";
          const resultStdout = result.execution_log?.stdout || "";
          const mergedStdout = existingStdout + (resultStdout && resultStdout !== existingStdout ? resultStdout : "");
          
          const entry = {
            ...result,
            _status: result.error ? "error" : "done",
            execution_log: {
              ...(result.execution_log || {}),
              stdout: mergedStdout,
            },
          };

          if (existingIdx >= 0) {
            const updated = [...existing];
            updated[existingIdx] = entry;
            return updated;
          } else {
            return [...existing, entry];
          }
        });
      });

      stream.onStdout((line, nodeId) => {
        const targetId = nodeId || currentIdRef.current;
        setExecResults((prev) => {
          const current = prev || [];
          const existingIdx = current.findIndex((r) => r.node_id === targetId);
          if (existingIdx >= 0) {
            // Append to existing entry
            const updated = [...current];
            updated[existingIdx] = {
              ...updated[existingIdx],
              execution_log: {
                ...(updated[existingIdx].execution_log || {}),
                stdout: (updated[existingIdx].execution_log?.stdout || "") + line + "\n",
              },
            };
            return updated;
          } else {
            // Look up the actual node label from the flow
            const node = nodesRef.current?.find((n) => n.id === targetId);
            return [...current, {
              node_id: targetId,
              node_type: node?.type || "",
              node_label: node?.data?.label || node?.type || targetId,
              outputs: {},
              execution_log: { stdout: line + "\n" },
              error: null,
              _status: "running",
            }];
          }
        });
      });

      stream.onError((err) => {
        console.error("Reactive execution error:", err);
        setIsExecuting(false);
        setCurrentlyExecutingId(null);
      });

      stream.onDone(() => {
        setIsExecuting(false);
        setCurrentlyExecutingId(null);
      });
    },
    [nodesRef]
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
    handleReactivePlay,
    skipMap,
    setNodeSkip,
    getCachedResult,
  };
}
