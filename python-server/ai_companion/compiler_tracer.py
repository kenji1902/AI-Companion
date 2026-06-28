"""
CompilerTracer — comprehensive logging and observability for the compiler.

Records decisions during compilation (topological order, branch detection,
collector config, etc.) and execution timing for debugging.

Usage:
    tracer = CompilerTracer(verbose=True)
    tracer.log("Topological order: %s", order)
    tracer.log("Fn-only nodes: %s", function_only_nodes)
    ...
    trace_output = tracer.get_trace()  # Returns formatted string
"""

import time
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class TraceEntry:
    """A single trace entry."""
    category: str
    message: str
    timestamp: float = field(default_factory=time.time)
    duration_ms: Optional[float] = None


class CompilerTracer:
    """Records compiler decisions and execution timing."""

    def __init__(self, verbose: bool = False):
        self._entries: list[TraceEntry] = []
        self._verbose = verbose
        self._phase_timers: dict[str, float] = {}

    def log(self, category: str, message: str, *args) -> None:
        """Record a trace entry. Supports %-formatting like logger."""
        if args:
            message = message % args
        self._entries.append(TraceEntry(category=category, message=message))

    def verbose_log(self, category: str, message: str, *args) -> None:
        """Record a trace entry only if verbose mode is enabled."""
        if self._verbose:
            self.log(category, message, *args)

    def start_phase(self, phase_name: str) -> None:
        """Start timing a compilation phase."""
        self._phase_timers[phase_name] = time.time()
        self.log("phase", f"Starting phase: {phase_name}")

    def end_phase(self, phase_name: str) -> float:
        """End timing a compilation phase and record duration."""
        start = self._phase_timers.pop(phase_name, None)
        if start is None:
            return 0.0
        duration_ms = round((time.time() - start) * 1000, 2)
        self._entries.append(TraceEntry(
            category="phase",
            message=f"Completed phase: {phase_name} ({duration_ms}ms)",
            duration_ms=duration_ms,
        ))
        return duration_ms

    def node_event(self, node_id: str, event: str, details: str = "") -> None:
        """Record a node-level event during compilation."""
        msg = f"Node {node_id}: {event}"
        if details:
            msg += f" — {details}"
        self.log("node", msg)

    def get_trace(self, include_timestamps: bool = False) -> str:
        """Get the full trace as a formatted string."""
        lines = ["=== Compiler Trace ==="]
        for entry in self._entries:
            prefix = f"[{entry.category}]"
            ts = ""
            if include_timestamps:
                ts = f" @{entry.timestamp:.3f}"
            dur = ""
            if entry.duration_ms is not None:
                dur = f" ({entry.duration_ms}ms)"
            lines.append(f"  {prefix}{ts}: {entry.message}{dur}")
        lines.append(f"  --- Total entries: {len(self._entries)} ---")
        return "\n".join(lines)

    def get_entries_by_category(self, category: str) -> list[TraceEntry]:
        """Get all entries in a specific category."""
        return [e for e in self._entries if e.category == category]
