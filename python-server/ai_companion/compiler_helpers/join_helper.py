"""
Join helper functions - embedded into compiled pipeline scripts.

Provides per-invocation synchronization for join nodes in parallel branches.
Each run of compiled_flow() creates fresh state via _reset_join_state(),
so multiple invocations don't leak state between each other.

Each join uses a shared Event and counter. The first N-1 threads wait;
the Nth thread signals all to proceed and returns True (executes join + downstream).
All others return False (return immediately).
"""

import threading as _threading

# Module-level state - reset per invocation
_join_state = {}        # join_id -> {"event": Event, "count": int}
_join_global_lock = _threading.Lock()   # protects _join_state and _join_locks
_join_locks = {}        # join_id -> Lock (protects individual join state)


def _reset_join_state(join_ids):
    """
    Reset synchronization state for the given join IDs.
    Must be called at the start of each compiled_flow() invocation.
    
    Args:
        join_ids: List of join node IDs to reset
    """
    for jid in join_ids:
        _join_state[jid] = {
            "event": _threading.Event(),
            "count": 0,
        }


def _get_join_lock(join_id):
    """Get or create a lock for the given join node (thread-safe)."""
    with _join_global_lock:
        if join_id not in _join_locks:
            _join_locks[join_id] = _threading.Lock()
        return _join_locks[join_id]


def _join_sync(join_id, ref_count, timeout=None):
    """
    Synchronization barrier for a join node.
    
    Called by each branch thread when it reaches a join node.
    The first N-1 threads wait; the Nth thread signals all to proceed.
    Only the Nth thread returns True (should execute the join AND continue
    downstream). All others return False (should return immediately).
    
    Args:
        join_id: The node ID of the join
        ref_count: How many upstream branches converge on this join
        timeout: Optional timeout in seconds for the wait
        
    Returns:
        bool: True if this thread should execute the join and continue downstream
        
    Raises:
        TimeoutError: If any thread times out waiting for the join barrier
    """
    lock = _get_join_lock(join_id)
    with lock:
        state = _join_state.get(join_id)
        if state is None:
            # Not reset - this shouldn't happen if compiled_flow() initializes properly
            # but handle defensively
            state = _join_state.setdefault(join_id, {
                "event": _threading.Event(),
                "count": 0,
            })
        state["count"] += 1
        if state["count"] >= ref_count:
            # This is the last branch - signal all others to return
            state["event"].set()
            return True
    # Not the last branch - wait for last one to arrive, then return False
    if not state["event"].wait(timeout=timeout):
        raise TimeoutError(f"Join sync timeout for {join_id}: only {state['count']}/{ref_count} threads reached the barrier")
    return False
