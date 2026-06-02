import React, { useState, useCallback, useRef, useEffect } from "react";
import ReactFlow, {
  addEdge,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
  ReactFlowProvider,
} from "reactflow";
import { createPortal } from "react-dom";
import "reactflow/dist/style.css";
import "./styles/App.css";
import "./styles/nodeStyles.css";
import "./styles/transformNode.css";
import "./styles/dataVisualizer.css";
import Sidebar from "./components/Sidebar";
import ModalEditor from "./components/ModalEditor";
import DataVisualizer from "./components/DataVisualizer";
import { saveFlow, loadFlow, connectFlowWS } from "./services/api";
import { serializeFlow, deserializeFlow } from "./services/serializer";
import { runFromNode } from "./services/graphResolver";
import { nodeTypes } from "./nodes";

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

const EDGE_COLORS = {
  inputNode: null,
  llmNode: null,
  outputNode: null,
  transformNode: null,
};
function refreshEdgeColors() {
  EDGE_COLORS.inputNode = cssVar("--accent-green");
  EDGE_COLORS.llmNode = cssVar("--accent-indigo");
  EDGE_COLORS.outputNode = cssVar("--accent-amber");
  EDGE_COLORS.transformNode = cssVar("--accent-purple");
}
refreshEdgeColors();

function getEdgeStyle(sourceNode) {
  const color = EDGE_COLORS[sourceNode?.type] || cssVar("--border-muted");
  return { stroke: color, strokeWidth: 3 };
}

function useDebounce() {
  const timerRef = useRef(null);
  const cancel = useCallback(() => {
    clearTimeout(timerRef.current);
    timerRef.current = null;
  }, []);
  const debounce = useCallback((fn, ms) => {
    cancel();
    timerRef.current = setTimeout(fn, ms);
  }, [cancel]);
  return { debounce, cancel };
}

const EMPTY_FLOW = { nodes: [], edges: [] };

function Flow() {
  const [nodes, setNodes, onNodesChange] = useNodesState(EMPTY_FLOW.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(EMPTY_FLOW.edges);
  const [selectedNode, setSelectedNode] = useState(null);
  const [modal, setModal] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [flowName, setFlowName] = useState("Main Flow");
  const [saveStatus, setSaveStatus] = useState("saved");
  const [execResults, setExecResults] = useState(null);
  const [executionOrder, setExecutionOrder] = useState([]);
  const [currentlyExecutingId, setCurrentlyExecutingId] = useState(null);
  const [isExecuting, setIsExecuting] = useState(false);
  const [showResults, setShowResults] = useState(false);
  const reactFlowInstance = useRef(null);
  const nodesRef = useRef(nodes);
  const edgesRef = useRef(edges);
  const flowNameRef = useRef(flowName);
  const localEditRef = useRef(false);
  nodesRef.current = nodes;
  edgesRef.current = edges;
  flowNameRef.current = flowName;

  const { debounce: debounceSave, cancel: cancelSave } = useDebounce();

  const doSave = useCallback(() => {
    const flow = serializeFlow(nodesRef.current, edgesRef.current);
    flow.name = flowNameRef.current;
    setSaveStatus("saving");
    localEditRef.current = true;
    saveFlow(flow)
      .then(() => setSaveStatus("saved"))
      .catch(() => setSaveStatus("error"))
      .finally(() => {
        localEditRef.current = false;
      });
  }, []);

  const saveImmediately = useCallback(() => {
    cancelSave();
    doSave();
  }, [cancelSave, doSave]);

  const triggerSave = useCallback(() => {
    setSaveStatus("unsaved");
    localEditRef.current = true;
    debounceSave(doSave, 500);
    setTimeout(() => { localEditRef.current = false; }, 1000);
  }, [debounceSave, doSave]);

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

  useEffect(() => {
    if (!loaded) return;
    const ws = connectFlowWS(handleRemoteFlow);
    return () => ws.close();
  }, [loaded, handleRemoteFlow]);

  const onInit = useCallback((rfi) => { reactFlowInstance.current = rfi; }, []);

  const onConnect = useCallback(
    (params) => {
      const src = nodesRef.current.find((n) => n.id === params.source);
      setEdges((eds) => addEdge({ ...params, style: getEdgeStyle(src), animated: true }, eds));
      setTimeout(saveImmediately, 0);
    },
    [setEdges, saveImmediately]
  );

  const onDragOver = useCallback((e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; }, []);

  const onDrop = useCallback(
    (e) => {
      e.preventDefault();
      const type = e.dataTransfer.getData("application/reactflow");
      if (!type || !reactFlowInstance.current) return;
      const pos = reactFlowInstance.current.screenToFlowPosition({ x: e.clientX, y: e.clientY });
      setNodes((nds) => nds.concat({
        id: `${type}-${Date.now()}`,
        type,
        position: pos,
        data: { label: type.replace("Node", "") },
      }));
      setTimeout(saveImmediately, 0);
    },
    [setNodes, saveImmediately]
  );

  const onNodeClick = useCallback((_, n) => setSelectedNode(n), []);
  const onPaneClick = useCallback(() => { setSelectedNode(null); }, []);

  const handleNodesChange = useCallback(
    (changes) => { onNodesChange(changes); triggerSave(); },
    [onNodesChange, triggerSave]
  );

  const handleEdgesChange = useCallback(
    (changes) => {
      onEdgesChange(changes);
      if (changes.some((c) => c.type === "remove")) setTimeout(saveImmediately, 0);
      else triggerSave();
    },
    [onEdgesChange, triggerSave, saveImmediately]
  );

  const updateNodeData = useCallback(
    (id, newData) => {
      setNodes((nds) => nds.map((n) => (n.id === id ? { ...n, data: { ...n.data, ...newData } } : n)));
    },
    [setNodes]
  );

  // ─── Play / Execute from a node ───

  const handlePlay = useCallback(
    async (nodeId) => {
      setIsExecuting(true);
      setCurrentlyExecutingId(nodeId);
      setExecResults(null);
      setExecutionOrder([]);
      setShowResults(true);

      // Build placeholder results from execution order
      const graph = buildGraphLocal(nodesRef.current, edgesRef.current);
      const order = topologicalSortLocal(nodeId, graph);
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

      // Build a map for quick lookups
      let resultMap = {};
      order.forEach((id) => { resultMap[id] = true; });

      try {
        await runFromNode(nodeId, nodesRef.current, edgesRef.current, {
          onNodeStart: (executingNodeId) => {
            setCurrentlyExecutingId(executingNodeId);
            if (executingNodeId) {
              setExecResults((prev) =>
                (prev || []).map((r) =>
                  r.node_id === executingNodeId
                    ? { ...r, _status: "running" }
                    : r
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
                      // Preserve live stdout from streaming (backend result won't have it)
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
            // Append each new line to stdout in real-time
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
    []
  );

  // ─── Compute which edge colors to show during execution ───

  const [confirmingEdge, setConfirmingEdge] = useState(null);

  const enrichedNodes = nodes.map((n) => ({
    ...n,
    data: {
      ...n.data,
      nodeId: n.id,
      onUpdate: (updatedData) => { updateNodeData(n.id, updatedData); triggerSave(); },
      openModal: (m) => setModal(m),
      onPlay: handlePlay,
      running: isExecuting,
      executing: currentlyExecutingId === n.id,
      isExecuting: isExecuting,
    },
  }));

  if (!loaded) {
    return <div className="app"><div className="loading-screen">Loading flow...</div></div>;
  }

  return (
    <div className="app">
      <Sidebar
        selectedNode={selectedNode}
        updateNodeData={(id, data) => { updateNodeData(id, data); triggerSave(); }}
        flowName={flowName}
        setFlowName={setFlowName}
        saveStatus={saveStatus}
        onSave={saveImmediately}
      />
      <div className="flow-area">
        <ReactFlow
          nodes={enrichedNodes}
          edges={edges}
          onNodesChange={handleNodesChange}
          onEdgesChange={handleEdgesChange}
          onConnect={onConnect}
          onDrop={onDrop}
          onDragOver={onDragOver}
          onNodeClick={onNodeClick}
          onPaneClick={onPaneClick}
          onInit={onInit}
          nodeTypes={nodeTypes}
          connectionLineStyle={{ stroke: cssVar("--edge-connecting"), strokeWidth: 3 }}
          fitView
          panOnDrag={!modal}
          zoomOnScroll={!modal}
          panOnScroll={false}
          selectionOnDrag={false}
        >
          <Controls />
          <MiniMap />
          <Background variant="dots" gap={24} size={3} color={cssVar("--dot-color")} />
        </ReactFlow>
      </div>
      {/* Data visualizer panel — always rendered, slides via CSS */}
      <DataVisualizer
        results={execResults}
        show={showResults}
        onClose={() => setShowResults(false)}
        onOpen={() => setShowResults(true)}
        isExecuting={isExecuting}
      />
      {modal && createPortal(
        <ModalEditor
          title={modal.title}
          value={modal.value}
          onChange={(val) => { modal.onChange(val); triggerSave(); }}
          onClose={() => { saveImmediately(); setModal(null); }}
          language={modal.language}
        />,
        document.body
      )}
    </div>
  );
}

export default function App() {
  return <ReactFlowProvider><Flow /></ReactFlowProvider>;
}

// Inline local graph utilities to avoid import circularities
function buildGraphLocal(nodes, edges) {
  const graph = {};
  for (const node of nodes) {
    graph[node.id] = { node, upstream: [], downstream: [] };
  }
  for (const edge of edges) {
    if (graph[edge.source]) graph[edge.source].downstream.push(edge);
    if (graph[edge.target]) graph[edge.target].upstream.push(edge);
  }
  return graph;
}

function topologicalSortLocal(startNodeId, graph) {
  const visited = new Set();
  const order = [];
  function collectUpstream(nodeId) {
    if (visited.has(nodeId)) return;
    visited.add(nodeId);
    const entry = graph[nodeId];
    if (!entry) return;
    for (const edge of entry.upstream) collectUpstream(edge.source);
    order.push(nodeId);
  }
  collectUpstream(startNodeId);
  return order;
}
