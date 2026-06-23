import React, { useState, useCallback, useRef, useMemo, useEffect } from "react";
import ReactFlow, {
  Background,
  MiniMap,
  useNodesState,
  useEdgesState,
  ReactFlowProvider,
} from "reactflow";
import FlowControls from "./components/FlowControls";
import { createPortal } from "react-dom";
import { Volume2 } from "lucide-react";
import "reactflow/dist/style.css";
import "./styles/App.css";
import "./styles/nodeStyles.css";
import "./styles/transformNode.css";
import "./styles/dataVisualizer.css";
import "./styles/terminal.css";
import "./styles/nodeSettingsModal.css";
import "./styles/flowDashboardPage.css";
import Sidebar from "./components/Sidebar";
import ModalEditor from "./components/ModalEditor";
import NodeSettingsModal from "./components/NodeSettingsModal";

import DataVisualizer from "./components/DataVisualizer";
import TerminalPanel from "./components/TerminalPanel";
import TerminalToggle from "./components/TerminalToggle";
import FlowDashboardPage from "./components/FlowDashboardPage";
import { nodeTypes } from "./nodes";
import { serializeFlow } from "./services/serializer";
import { getEdgeStyle } from "./services/edgeStyles";
import { useFlowPersistence } from "./hooks/useFlowPersistence";
import { useFlowExecution } from "./hooks/useFlowExecution";
import { useTtsServerAudio } from "./hooks/useTtsServerAudio";
import { buildGraph, findAllReachableNodes, topologicalSortSet, getExecutionOrder } from "./services/graphUtils";

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function genId() {
  // Generate a short unique ID like "a1b2c3d4" using crypto
  const arr = new Uint8Array(4);
  crypto.getRandomValues(arr);
  return Array.from(arr, (b) => b.toString(16).padStart(2, "0")).join("");
}

function Flow() {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [selectedNode, setSelectedNode] = useState(null);
  const [modal, setModal] = useState(null);
  const [tool, setTool] = useState("pointer"); // "pointer" or "hand"
  const [spaceHeld, setSpaceHeld] = useState(false);
  const reactFlowInstance = useRef(null);
  const nodesRef = useRef(nodes);
  const edgesRef = useRef(edges);
  nodesRef.current = nodes;
  edgesRef.current = edges;

  // Spacebar toggles hand tool while held
  useEffect(() => {
    const down = (e) => { if (e.code === "Space" && !e.repeat && !modal) { e.preventDefault(); setSpaceHeld(true); } };
    const up = (e) => { if (e.code === "Space") { e.preventDefault(); setSpaceHeld(false); } };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
  }, [modal]);

  // ─── Copy / Paste ───
  const clipboardRef = useRef(null);

  useEffect(() => {
    const handler = (e) => {
      if (modal) return;
      const rf = reactFlowInstance.current;
      if (!rf) return;

      if ((e.ctrlKey || e.metaKey) && e.key === "c") {
        // Copy: save selected nodes + their internal edges
        const selectedNodes = rf.getNodes().filter((n) => n.selected);
        if (selectedNodes.length === 0) return;
        const selectedIds = new Set(selectedNodes.map((n) => n.id));
        const selectedEdges = rf.getEdges().filter((e) => selectedIds.has(e.source) && selectedIds.has(e.target));
        clipboardRef.current = { nodes: selectedNodes, edges: selectedEdges };
        e.preventDefault();
      }

      if ((e.ctrlKey || e.metaKey) && e.key === "v") {
        // Paste: clone clipboard nodes with offset + new IDs
        if (!clipboardRef.current) return;
        const { nodes: srcNodes, edges: srcEdges } = clipboardRef.current;
        const offset = 40;
        const idMap = {};
        const newNodes = srcNodes.map((n) => {
          // Generate a completely fresh unique ID — no trace of the original ID
          const newId = `${n.type || "node"}-${genId()}`;
          idMap[n.id] = newId;
          return {
            ...n,
            id: newId,
            position: { x: n.position.x + offset, y: n.position.y + offset },
            selected: true,
            data: { ...n.data },
          };
        });
        // Deselect old nodes
        setNodes((nds) =>
          nds.map((n) => ({ ...n, selected: false })).concat(newNodes)
        );
        // Clone edges with mapped IDs
        const newEdges = srcEdges.map((ed) => ({
          ...ed,
          id: `reactflow__edge-${idMap[ed.source] || ed.source}-${ed.sourceHandle || "output"}-${idMap[ed.target] || ed.target}-${ed.targetHandle || "input"}`,
          source: idMap[ed.source] || ed.source,
          target: idMap[ed.target] || ed.target,
        }));
        setEdges((eds) => [...eds, ...newEdges]);
        e.preventDefault();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [modal, setNodes, setEdges]);

  const isPanMode = tool === "hand" || spaceHeld;

  // Determine flow ID from query param ?flow=xxx, default to "flow-main"
  function getInitialFlowId() {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      return params.get("flow") || "flow-main";
    }
    return "flow-main";
  }

  // Determine if we should show the full-page dashboard (?view=dashboard)
  function getInitialView() {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      return params.get("view") === "dashboard";
    }
    return false;
  }

  // --- Flows Dashboard state ---
  const [viewDashboard, setViewDashboard] = useState(getInitialView());
  const [currentFlowId, setCurrentFlowId] = useState(getInitialFlowId());
  const currentFlowIdRef = useRef(getInitialFlowId());
  currentFlowIdRef.current = currentFlowId;

  // Sync the URL whenever currentFlowId changes (preserve parent/nodeparent/scopemode)
  useEffect(() => {
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      if (currentFlowId === "flow-main") {
        url.searchParams.delete("flow");
      } else {
        url.searchParams.set("flow", currentFlowId);
      }
      // Remove view param when navigating to a flow
      url.searchParams.delete("view");
      window.history.replaceState({}, "", url.toString());
    }
  }, [currentFlowId]);

  // Navigate to a flow from the dashboard
  const handleNavigateToFlow = useCallback((flowId) => {
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      if (flowId === "flow-main") {
        url.searchParams.delete("flow");
      } else {
        url.searchParams.set("flow", flowId);
      }
      url.searchParams.delete("view");
      window.location.href = url.toString();
    }
  }, []);

  // Close dashboard and go back to the flow editor
  const handleCloseDashboard = useCallback(() => {
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.delete("view");
      window.location.href = url.toString();
    }
  }, []);

  // --- Persistence (save/load/WS sync) ---
  const { loaded, flowName, setFlowName, saveStatus, saveImmediately, triggerSave, showDashboardOnLoad } =
    useFlowPersistence({ nodesRef, edgesRef }, setNodes, setEdges, { flowIdRef: currentFlowIdRef });

  // Show the dashboard on load if the ?flow=xxx didn't exist in DB
  useEffect(() => {
    if (loaded && showDashboardOnLoad && !viewDashboard) {
      // Navigate to the dashboard page instead of showing a popup
      if (typeof window !== "undefined") {
        const url = new URL(window.location.href);
        url.searchParams.set("view", "dashboard");
        window.location.href = url.toString();
      }
    }
  }, [loaded, showDashboardOnLoad, viewDashboard]);

  // Handle assignFlow result from ScopeNode's dashboard selection
  // ?assignFlow=flowId&assignFlowName=name&returnNode=nodeId
  useEffect(() => {
    if (!loaded || viewDashboard) return;
    if (typeof window === "undefined") return;

    const params = new URLSearchParams(window.location.search);
    const assignFlow = params.get("assignFlow");
    const assignFlowName = params.get("assignFlowName");
    const returnNode = params.get("returnNode");

    if (!assignFlow || !returnNode) return;

    // Update the scope node with the selected flow
    setNodes((nds) =>
      nds.map((n) => {
        if (n.id === returnNode) {
          return {
            ...n,
            data: {
              ...n.data,
              scopeFlowId: assignFlow,
              scopeFlowName: assignFlowName || assignFlow,
            },
          };
        }
        return n;
      })
    );

    // Clean up the URL params to avoid re-applying on re-render
    const url = new URL(window.location.href);
    url.searchParams.delete("assignFlow");
    url.searchParams.delete("assignFlowName");
    url.searchParams.delete("returnNode");
    window.history.replaceState({}, "", url.toString());

    // Use triggerSave (debounced) instead of saveImmediately —
    // gives React time to re-render so nodesRef.current is up to date
    triggerSave();
  }, [loaded, viewDashboard, setNodes, triggerSave]);

  // When the flow name changes, derive a new ID from it (name = identity)
  // Check uniqueness in the DB, warn the user if it's taken.
  const [nameError, setNameError] = useState(null);
  const handleSetFlowName = useCallback(async (newName) => {
    if (!newName || !newName.trim()) return;
    setNameError(null);
    setFlowName(newName);
    setTimeout(saveImmediately, 0);
  }, [setFlowName, saveImmediately]);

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

      // Build edge directly instead of using addEdge() to bypass
      // React Flow's internal handle validation (error #008).
      // addEdge() checks if source/target handles exist in its internal
      // registry, which can fail after variable renames before React
      // has flushed all pending effects.
      const edgeId = `reactflow__edge-${params.source}${params.sourceHandle || "output"}-${params.target}${params.targetHandle || "input"}`;
      const newEdge = {
        id: edgeId,
        source: params.source,
        sourceHandle: params.sourceHandle,
        target: params.target,
        targetHandle: params.targetHandle,
        style: getEdgeStyle(src),
        animated: true,
      };

      setEdges((eds) => {
        // Check if this edge already exists to avoid duplicates
        if (eds.find((e) => e.id === edgeId)) return eds;
        return [...eds, newEdge];
      });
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
        } else if (type === "scopeNode") {
          defaultData = {
            ...defaultData,
            variables: [{ name: "input1", value: "" }],
            outputs: [{ name: "result" }],
            code: `# {{Node_Blocks}} will be replaced with the inner subgraph's code.\n# Input variables are available directly.\n# Assign to output variables to send downstream.\n\nfor item in input1:\n    {{Node_Blocks}}`,
          };
        }

        return nds.concat({
          id: `${type}-${genId()}`,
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

  // When nodes are deleted (Delete/Backspace key), also remove their edges
  const onNodesDelete = useCallback(
    (deleted) => {
      const deletedIds = new Set(deleted.map((n) => n.id));
      setEdges((eds) => eds.filter((e) => !deletedIds.has(e.source) && !deletedIds.has(e.target)));
    },
    [setEdges]
  );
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
        flowId: currentFlowId,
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

  // ─── Full-page Dashboard ───
  if (viewDashboard) {
    return (
      <FlowDashboardPage
        onNavigateToFlow={handleNavigateToFlow}
        onClose={handleCloseDashboard}
      />
    );
  }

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
          onNodesDelete={onNodesDelete}
          onPaneClick={onPaneClick}
          onInit={onInit}
          nodeTypes={nodeTypes}
          connectionLineStyle={{ stroke: cssVar("--edge-connecting") || "#5e5ce6", strokeWidth: 3 }}
          fitView
          fitViewOptions={{ minZoom: 0.1, maxZoom: 4 }}
          minZoom={0.05}
          maxZoom={2}
          panOnDrag={isPanMode}
          zoomOnScroll={!modal}
          panOnScroll={false}
          selectionOnDrag={!isPanMode}
          nodesDraggable={!isPanMode}
        >
          <FlowControls tool={tool} setTool={setTool} />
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
