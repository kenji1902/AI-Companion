import React, { useState, useCallback, useRef, useMemo, useEffect } from "react";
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
import { Volume2 } from "lucide-react";
import "reactflow/dist/style.css";
import "./styles/App.css";
import "./styles/nodeStyles.css";
import "./styles/transformNode.css";
import "./styles/dataVisualizer.css";
import "./styles/terminal.css";
import "./styles/nodeSettingsModal.css";
import "./styles/flowsDashboard.css";
import Sidebar from "./components/Sidebar";
import ModalEditor from "./components/ModalEditor";
import NodeSettingsModal from "./components/NodeSettingsModal";
import DataVisualizer from "./components/DataVisualizer";
import TerminalPanel from "./components/TerminalPanel";
import TerminalToggle from "./components/TerminalToggle";
import FlowsDashboard from "./components/FlowsDashboard";
import { nodeTypes } from "./nodes";
import { serializeFlow } from "./services/serializer";
import { getEdgeStyle } from "./services/edgeStyles";
import { useFlowPersistence } from "./hooks/useFlowPersistence";
import { useFlowExecution } from "./hooks/useFlowExecution";
import { useTtsServerAudio } from "./hooks/useTtsServerAudio";
import { listFlows, saveFlow, deleteFlowById } from "./services/api";
import { buildGraph, findAllReachableNodes, topologicalSortSet, getExecutionOrder } from "./services/graphUtils";

/** Convert a flow name to a URL-safe slug */
function nameToSlug(name) {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    || "untitled";
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function Flow() {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [selectedNode, setSelectedNode] = useState(null);
  const [modal, setModal] = useState(null);
  const reactFlowInstance = useRef(null);
  const nodesRef = useRef(nodes);
  const edgesRef = useRef(edges);
  nodesRef.current = nodes;
  edgesRef.current = edges;

  // Determine flow ID from query param ?flow=xxx, default to "flow-main"
  function getInitialFlowId() {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      return params.get("flow") || "flow-main";
    }
    return "flow-main";
  }

  // --- Flows Dashboard state ---
  const [showFlowsDashboard, setShowFlowsDashboard] = useState(false);
  const [currentFlowId, setCurrentFlowId] = useState(getInitialFlowId());
  const currentFlowIdRef = useRef(getInitialFlowId());
  currentFlowIdRef.current = currentFlowId;

  // Sync the URL whenever currentFlowId changes
  useEffect(() => {
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      if (currentFlowId === "flow-main") {
        url.searchParams.delete("flow");
      } else {
        url.searchParams.set("flow", currentFlowId);
      }
      window.history.replaceState({}, "", url.toString());
    }
  }, [currentFlowId]);

  // --- Persistence (save/load/WS sync) ---
  const { loaded, flowName, setFlowName, saveStatus, saveImmediately, triggerSave, showDashboardOnLoad } =
    useFlowPersistence({ nodesRef, edgesRef }, setNodes, setEdges, { flowIdRef: currentFlowIdRef });

  // Show the dashboard on load if the ?flow=xxx didn't exist in DB
  useEffect(() => {
    if (loaded && showDashboardOnLoad) {
      setShowFlowsDashboard(true);
    }
  }, [loaded, showDashboardOnLoad]);

  // When the flow name changes, derive a new ID from it (name = identity)
  // Check uniqueness in the DB, warn the user if it's taken.
  const [nameError, setNameError] = useState(null);
  const handleSetFlowName = useCallback(async (newName) => {
    if (!newName || !newName.trim()) return;
    const slug = nameToSlug(newName);
    if (slug === currentFlowId) {
      setFlowName(newName);
      setTimeout(saveImmediately, 0);
      setNameError(null);
      return;
    }
    try {
      const flows = await listFlows();
      const isTaken = (flows || []).some((f) => f.id === slug);
      if (isTaken) {
        setNameError(`A flow named "${newName}" already exists`);
        return;
      }
      setNameError(null);
      // Migrate: save under new ID, delete old
      setFlowName(newName);
      const flow = serializeFlow(nodesRef.current, edgesRef.current, slug);
      flow.name = newName;
      await saveFlow(flow);
      try { await deleteFlowById(currentFlowId); } catch { }
      setCurrentFlowId(slug);
    } catch {
      // Fallback: just save with slugified name without migration
      setFlowName(newName);
      setTimeout(saveImmediately, 0);
      setNameError(null);
    }
  }, [setFlowName, currentFlowId, saveImmediately]);

  // Handle loading a flow from the dashboard
  const handleLoadFlow = useCallback(
    (newNodes, newEdges, newFlowName, newFlowId) => {
      setNodes(newNodes);
      setEdges(newEdges);
      setFlowName(newFlowName || "Main Flow");
      setCurrentFlowId(newFlowId || "flow-main");
    },
    [setNodes, setEdges, setFlowName]
  );

  // --- Execution (play button, results, visualizer) ---
  const {
    execResults,
    currentlyExecutingId,
    isExecuting,
    showResults,
    setShowResults,
    handlePlay,
    getCachedResult,
  } = useFlowExecution(nodesRef, edgesRef);

  // --- Terminal ---
  const [showTerminal, setShowTerminal] = useState(false);
  const [terminalHeight, setTerminalHeight] = useState(200);

  // --- TTS Audio ---
  const { isPlaying: ttsPlaying, queueLength: ttsQueue, stop: stopTts } = useTtsServerAudio();

  // --- Event handlers ---

  const onConnect = useCallback(
    (params) => {
      const src = nodesRef.current.find((n) => n.id === params.source);
      const tgt = nodesRef.current.find((n) => n.id === params.target);

      // Validate connection rules:
      // 1. async output (output-async or async-out-*) → can only connect to fn- handle
      // 2. regular output → cannot connect to fn- handle
      const sourceHandle = params.sourceHandle || "output";
      const targetHandle = params.targetHandle || "";

      const isAsyncSource = sourceHandle === "output-async" || sourceHandle.startsWith("async-out-");

      if (isAsyncSource && !targetHandle.startsWith("fn-")) {
        console.warn("Async output can only connect to a function input (fn- handle)");
        return;
      }

      if (!isAsyncSource && targetHandle.startsWith("fn-")) {
        console.warn("Regular output cannot connect to a function input; use an async output instead");
        return;
      }

      setEdges((eds) => addEdge({ ...params, style: getEdgeStyle(src), animated: true }, eds));
      setTimeout(saveImmediately, 0);
    },
    [setEdges, saveImmediately]
  );

  const onDragOver = useCallback((e) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (e) => {
      e.preventDefault();
      const type = e.dataTransfer.getData("application/reactflow");
      if (!type || !reactFlowInstance.current) return;
      const pos = reactFlowInstance.current.screenToFlowPosition({ x: e.clientX, y: e.clientY });
      setNodes((nds) => {
        // Default data based on node type
        let defaultData = { label: type.replace("Node", "") };

        if (type === "splitterNode") {
          defaultData = {
            ...defaultData,
            variables: [{ name: "input1", value: "" }],
            outputs: [{ name: "branch1" }],
          };
        } else if (type === "llmNode") {
          defaultData = {
            ...defaultData,
            variables: [{ name: "var1", value: "" }],
            model: "ollama",
            ollamaModel: "mistral",
            deepseekModel: "deepseek-chat",
            systemPrompt: "You are a helpful assistant.",
            userMessage: "",
          };
        } else if (type === "joinNode") {
          defaultData = {
            ...defaultData,
            variables: [{ name: "branch_output_1", value: "" }],
            outputs: [{ name: "result" }],
            code: `# Merge results from all parallel branches.\n# Each branch's output is available as a variable.\nresult = {\n    "branch_1": branch_output_1,\n}\n`,
          };
        }

        return nds.concat({
          id: `${type}-${Date.now()}`,
          type,
          position: pos,
          data: defaultData,
        });
      });
      setTimeout(saveImmediately, 0);
    },
    [setNodes, saveImmediately]
  );

  const onNodeClick = useCallback((_, n) => setSelectedNode(n), []);
  const onPaneClick = useCallback(() => setSelectedNode(null), []);

  const handleNodesChange = useCallback(
    (changes) => {
      onNodesChange(changes);
      triggerSave();
    },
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
      setNodes((nds) =>
        nds.map((n) => (n.id === id ? { ...n, data: { ...n.data, ...newData } } : n))
      );
    },
    [setNodes]
  );

  // --- Enrich nodes with injected props ---
  const enrichedNodes = nodes.map((n) => {
    const status = execResults?.find((r) => r.node_id === n.id)?._status;
    return {
      ...n,
      className: `${n.className || ""} ${status === "done" ? "node-done" : ""} ${status === "error" ? "node-error" : ""}`.trim(),
      data: {
        ...n.data,
        nodeId: n.id,
        onUpdate: (updatedData) => {
          updateNodeData(n.id, updatedData);
          triggerSave();
        },
        openModal: (m) => setModal(m),
        onPlay: handlePlay,
        running: isExecuting,
        executing: status === "running",
        nodeStatus: status,
        isExecuting,
        skip: n.data?.skip || false,
        onToggleSkip: (nodeId) => {
          setNodes((nds) =>
            nds.map((nd) =>
              nd.id === nodeId
                ? { ...nd, data: { ...nd.data, skip: !nd.data?.skip } }
                : nd
            )
          );
          setTimeout(saveImmediately, 0);
        },
        getCachedResult,
      },
    };
  });

  // --- Enrich edges with dynamic styles ---
  const enrichedEdges = useMemo(() => {
    // Build set of active node IDs (those that have started or finished)
    const activeNodeIds = new Set();
    if (execResults) {
      execResults.forEach((r) => {
        if (r._status && r._status !== "waiting") {
          activeNodeIds.add(r.node_id);
        }
      });
    }

    return edges.map((e) => {
      const srcNode = nodes.find((n) => n.id === e.source);
      const baseStyle = getEdgeStyle(srcNode);

      if (isExecuting) {
        const isActive = activeNodeIds.has(e.source) || activeNodeIds.has(e.target);
        return {
          ...e,
          style: isActive
            ? { ...baseStyle, stroke: cssVar("--accent-white"), strokeWidth: 3, opacity: 1 }
            : { ...baseStyle, opacity: 0.12 },
        };
      }

      return { ...e, style: baseStyle };
    });
  }, [edges, nodes, isExecuting, execResults]);

  const onInit = useCallback((rfi) => {
    reactFlowInstance.current = rfi;
  }, []);

  if (!loaded) {
    return (
      <div className="app">
        <div className="loading-screen">Loading flow...</div>
      </div>
    );
  }

  return (
    <div className="app">
      <Sidebar
        selectedNode={selectedNode}
        updateNodeData={(id, data) => {
          updateNodeData(id, data);
          triggerSave();
        }}
        flowName={flowName}
        setFlowName={handleSetFlowName}
        nameError={nameError}
        saveStatus={saveStatus}
        onSave={saveImmediately}
        onPlayAll={() => {
          const graph = buildGraph(nodesRef.current, edgesRef.current);
          const order = getExecutionOrder(nodesRef.current[0]?.id || "", graph);
          const terminal = order.length > 0 ? order[order.length - 1] : nodesRef.current[0]?.id;
          if (terminal) handlePlay(terminal, true);
        }}
        isExecuting={isExecuting}
        onOpenFlowsDashboard={() => setShowFlowsDashboard(true)}
      />
      <div className={`flow-area ${isExecuting ? "flow-executing" : ""}`}>
        {ttsPlaying && (
          <div className="tts-indicator">
            <Volume2 size={14} />
            <span>TTS{ttsQueue > 0 ? ` (${ttsQueue})` : ""}</span>
          </div>
        )}
        <ReactFlow
          nodes={enrichedNodes}
          edges={enrichedEdges}
          onNodesChange={handleNodesChange}
          onEdgesChange={handleEdgesChange}
          onConnect={onConnect}
          onDrop={onDrop}
          onDragOver={onDragOver}
          onNodeClick={onNodeClick}
          onPaneClick={onPaneClick}
          onInit={onInit}
          nodeTypes={nodeTypes}
          connectionLineStyle={{ stroke: cssVar("--edge-connecting") || "#5e5ce6", strokeWidth: 3 }}
          fitView
          fitViewOptions={{ minZoom: 0.1, maxZoom: 4 }}
          minZoom={0.05}
          maxZoom={2}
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
      <TerminalPanel
        show={showTerminal}
        height={terminalHeight}
        setHeight={setTerminalHeight}
      />
      <TerminalToggle
        show={showTerminal}
        onToggle={() => setShowTerminal(!showTerminal)}
      />
      <DataVisualizer
        results={execResults}
        show={showResults}
        onClose={() => setShowResults(false)}
        onOpen={() => setShowResults(true)}
        isExecuting={isExecuting}
        onViewOutput={({ node_id, node_label, key, value }) => {
          setModal({
            title: `Cached Output: ${node_label} / ${key}`,
            value: typeof value === "object" ? JSON.stringify(value, null, 2) : String(value),
            language: "json",
            readOnly: true,
            onChange: () => { },
          });
        }}
      />
      {modal &&
        createPortal(
          modal.type === "settings" ? (
            <NodeSettingsModal
              title={modal.title}
              settings={modal.settings}
              onClose={() => {
                saveImmediately();
                setModal(null);
              }}
            />
          ) : (
            <ModalEditor
              title={modal.title}
              value={modal.value}
              onChange={(val) => {
                modal.onChange(val);
                if (!modal.readOnly) triggerSave();
              }}
              onClose={() => {
                saveImmediately();
                setModal(null);
              }}
              language={modal.language}
              readOnly={modal.readOnly}
            />
          ),
          document.body
        )}

      <FlowsDashboard
        show={showFlowsDashboard}
        onClose={() => setShowFlowsDashboard(false)}
        onLoadFlow={handleLoadFlow}
        nodesRef={nodesRef}
        edgesRef={edgesRef}
        currentFlowId={currentFlowId}
      />
    </div>
  );
}

export default function App() {
  return (
    <ReactFlowProvider>
      <Flow />
    </ReactFlowProvider>
  );
}
