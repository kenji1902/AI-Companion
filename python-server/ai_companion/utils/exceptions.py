"""
Compiler exception classes.
"""


class CompilerError(Exception):
    """Base exception for compiler errors."""
    pass


class CircularDependencyError(CompilerError):
    """Raised when a circular dependency is detected (e.g., fn-handle cycles)."""
    pass


class ConfigValidationError(CompilerError):
    """Raised when a node config fails schema validation."""
    def __init__(self, node_id: str, node_type: str, message: str):
        self.node_id = node_id
        self.node_type = node_type
        self.message = message
        super().__init__(f"[{node_type}]({node_id}): {message}")


class CompilationError(CompilerError):
    """Raised when compilation fails for a specific node."""
    def __init__(self, node_id: str, message: str):
        self.node_id = node_id
        super().__init__(f"Node {node_id}: {message}")
