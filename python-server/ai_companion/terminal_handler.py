"""
WebSocket terminal handler for FastAPI.
Uses synchronous subprocess.Popen in a thread with a Queue to bridge
between the stdout reader thread and the async WebSocket.

This approach avoids Windows asyncio subprocess issues (NotImplementedError
with SelectorEventLoop in uvicorn workers).
"""
import sys
import subprocess
import threading
import queue
import asyncio
from fastapi import WebSocket


async def handle_terminal_ws(websocket: WebSocket):
    """
    Handle a WebSocket connection for a terminal session.
    Spawns a shell and relays messages:
      - WebSocket -> shell stdin (async)
      - shell stdout -> WebSocket (via thread + queue)
    """
    is_windows = sys.platform == "win32"

    if is_windows:
        shell_cmd = ["cmd.exe"]
    else:
        shell_cmd = ["bash", "--norc"]

    process = None
    stop_event = threading.Event()
    output_queue: queue.Queue = queue.Queue()

    def read_stdout():
        """Read shell stdout in a thread and push to queue."""
        try:
            while not stop_event.is_set():
                data = process.stdout.read(4096)
                if not data:
                    break
                output_queue.put(data)
        except Exception:
            pass
        finally:
            output_queue.put(None)  # Sentinel

    try:
        # Spawn shell process (synchronous, works everywhere)
        process = subprocess.Popen(
            shell_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
        )

        # Start stdout reader thread
        stdout_thread = threading.Thread(target=read_stdout, daemon=True)
        stdout_thread.start()

        # Async loop: alternate between checking WebSocket input and output queue
        while True:
            # Check for stdout data (non-blocking)
            try:
                out_data = output_queue.get_nowait()
                if out_data is None:
                    break  # EOF
                text = out_data.decode("utf-8", errors="replace")
                try:
                    await websocket.send_text(text)
                except Exception:
                    break
                # Don't continue — also check for WebSocket input
            except queue.Empty:
                pass

            # Check for WebSocket input with a short timeout
            try:
                message = await asyncio.wait_for(websocket.receive_text(), timeout=0.02)
            except asyncio.TimeoutError:
                continue
            except Exception:
                break

            if message is None:
                break

            # Handle resize messages
            if message.startswith("__RESIZE__"):
                continue

            # Write to shell stdin
            if process.stdin and not process.stdin.closed:
                process.stdin.write(message.encode("utf-8"))
                process.stdin.flush()

    except Exception:
        pass
    finally:
        stop_event.set()
        if process:
            try:
                process.terminate()
                process.wait(timeout=5)
            except Exception:
                try:
                    process.kill()
                    process.wait()
                except Exception:
                    pass

