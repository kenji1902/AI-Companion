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
import Sidebar from "./components/Sidebar";
import ModalEditor from "./components/ModalEditor";
import { saveFlow, loadFlow, connectFlowWS } from "./services/api";
import { serializeFlow, deserializeFlow } from "./services/serializer";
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
    let wsCleanup = null;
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
      .finally(() => {
        setLoaded(true);
        wsCleanup = connectFlowWS(handleRemoteFlow);
      });
    return () => wsCleanup?.close();
  }, [setNodes, setEdges, handleRemoteFlow]);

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
  const onPaneClick = useCallback(() => setSelectedNode(null), []);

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

  const enrichedNodes = nodes.map((n) => ({
    ...n,
    data: {
      ...n.data,
      onUpdate: (updatedData) => { updateNodeData(n.id, updatedData); triggerSave(); },
      openModal: (m) => setModal(m),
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
        >
          <Controls />
          <MiniMap />
          <Background variant="dots" gap={24} size={3} color={cssVar("--dot-color")} />
        </ReactFlow>
      </div>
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
