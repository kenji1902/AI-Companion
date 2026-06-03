import { useState, useCallback } from "react";
import { runFromNode } from "../services/graphResolver";
import { buildGraph, topologicalSort } from "../services/graphUtils";

/**
 * Hook that manages flow execution state: results, execution order,
 * currently executing node, and the play handler.
 */
export function useFlowExecution(nodesRef, edgesRef) {
  const [execResults, setExecResults] = useState(null);
  const [executionOrder, setExecutionOrder] = useState([]);
  const [currentlyExecutingId, setCurrentlyExecutingId] = useState(null);
  const [isExecuting, setIsExecuting] = useState(false);
  const [showResults, setShowResults] = useState(false);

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

      try {
        await runFromNode(nodeId, nodesRef.current, edgesRef.current, {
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
            setExecResults((prev) =>
              (prev || []).map((r) =>
                r.node_id === result.node_id
                  ? {
                      ...result,
                      _status: "done",
                      execution_log: {
                        ...result.execution_log,
                        stdout:
                          result.execution_log?.stdout ||
                          r.execution_log?.stdout ||
                          "",
                      },
                    }
                  : r
              )
            );
          },
          onNodeStdout: (nodeId, line) => {
            setExecResults((prev) =>
              (prev || []).map((r) =>
                r.node_id === nodeId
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

  return {
    execResults,
    executionOrder,
    currentlyExecutingId,
    isExecuting,
    showResults,
    setShowResults,
    handlePlay,
  };
}
