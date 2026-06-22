"""
Collector Node runtime helpers.
Provides thread-safe shared dict operations for the CollectorNode aggregation pattern.

Architecture:
  Source threads push() their latest result into the shared dict.
  A single collector timer thread snapshots the dict and runs the downstream DAG.
"""

import collections
import threading
import time


# ── Lazy imports for device libraries ──
try:
    import sounddevice as _sd
except ImportError:
    _sd = None

try:
    import cv2 as _cv2
except ImportError:
    _cv2 = None

try:
    import numpy as _np
except ImportError:
    _np = None

try:
    import mss as _mss
except ImportError:
    _mss = None


def _read_source(source_type: str):
    """
    Read data from a source device.

    Args:
        source_type: "mic", "camera", "screen", "websocket", or "tcp"

    Returns:
        The raw data from the source (bytes, ndarray, dict, etc.)
    """
    if source_type == "mic":
        return _read_mic({})
    elif source_type == "camera":
        return _read_camera({})
    elif source_type == "screen":
        return _read_screen({})
    else:
        return {"type": source_type, "data": None}


def _read_source_with_config(source_type: str, config: dict):
    """Read data with device config (device index, sample rate, etc.)."""
    if source_type == "mic":
        return _read_mic(config)
    elif source_type == "camera":
        return _read_camera(config)
    elif source_type == "screen":
        return _read_screen(config)
    else:
        return {"type": source_type, "data": None}


# ── Streaming microphone reader ──
# Uses sounddevice.InputStream for gap-free continuous audio capture.
# Cache keyed by (device, samplerate) so re-reads reuse the same stream.
_mic_streams = {}
_mic_streams_lock = threading.Lock()


def _mic_stream_key(config):
    device = config.get("device", "default")
    samplerate = int(config.get("sampleRate", 16000))
    return (device, samplerate)


class _MicStreamReader:
    """Continuously captures microphone audio via InputStream.

    Opens a single InputStream that feeds a thread-safe ring buffer.
    Each call to read() returns all audio accumulated since the last call.
    No gaps — the hardware runs continuously.
    """

    def __init__(self, device="default", samplerate=16000):
        self.samplerate = samplerate
        self.dev_idx = None if (device == "default" or not device) else int(device)
        self._buffer = collections.deque()
        self._lock = threading.Lock()
        self._stream = _sd.InputStream(
            samplerate=samplerate,
            channels=1,
            device=self.dev_idx,
            dtype='float32',
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status):
        """Called from sounddevice audio thread with fresh samples."""
        if status:
            pass  # avoid blocking in audio thread
        with self._lock:
            self._buffer.append(indata.copy())

    def read(self):
        """Consume all accumulated audio chunks into a single numpy array."""
        np_module = _np
        if np_module is None:
            try:
                import numpy as np_module
            except ImportError:
                return None
        chunks = []
        with self._lock:
            while self._buffer:
                chunks.append(self._buffer.popleft())
        if not chunks:
            return None
        return np_module.concatenate(chunks, axis=0)

    def close(self):
        """Stop and release the audio stream."""
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            pass

    def __del__(self):
        """Ensure stream is closed when the reader is garbage collected."""
        self.close()


def _cleanup_mic_streams():
    """Close all cached mic streams and clear the cache.
    
    Call this when the flow stops to release audio hardware.
    """
    global _mic_streams
    with _mic_streams_lock:
        for key, reader in list(_mic_streams.items()):
            try:
                reader.close()
            except Exception:
                pass
        _mic_streams.clear()


def _read_mic(config):
    """Read audio from a continuous streaming microphone (no gaps)."""
    if _sd is None:
        return {"type": "mic", "error": "sounddevice not installed", "data": None}
    if _np is None:
        return {"type": "mic", "error": "numpy not installed", "data": None}

    device = config.get("device", "default")
    samplerate = int(config.get("sampleRate", 16000))
    key = _mic_stream_key(config)

    with _mic_streams_lock:
        if key not in _mic_streams:
            _mic_streams[key] = _MicStreamReader(device, samplerate)
        reader = _mic_streams[key]

    try:
        data = reader.read()
        if data is None or len(data) == 0:
            return {"type": "mic", "data": b"", "shape": (0, 1), "dtype": "float32"}
        return {"type": "mic", "data": data.tobytes(), "shape": data.shape, "dtype": "float32"}
    except Exception as e:
        return {"type": "mic", "error": str(e), "data": None}


def _read_camera(config):
    """Capture a single frame from a camera."""
    if _cv2 is None:
        return {"type": "camera", "error": "opencv-python not installed", "data": None}

    device = config.get("device", "")
    if not device:
        return {"type": "camera", "error": "no device selected", "data": None}

    try:
        cap = _cv2.VideoCapture(int(device))
        if not cap.isOpened():
            cap.release()
            return {"type": "camera", "error": f"Camera {device} not available", "data": None}
        ret, frame = cap.read()
        cap.release()
        if ret:
            return {"type": "camera", "data": frame.tobytes(), "shape": frame.shape}
        return {"type": "camera", "error": "failed to read frame", "data": None}
    except Exception as e:
        return {"type": "camera", "error": str(e), "data": None}


def _read_screen(config):
    """Capture a screenshot of a monitor."""
    if _mss is None:
        return {"type": "screen", "error": "mss not installed", "data": None}

    monitor_name = config.get("device", "")
    try:
        with _mss.mss() as sct:
            if monitor_name:
                mon = None
                for m in sct.monitors:
                    if m.get("monitor") == monitor_name or m.get("device") == monitor_name:
                        mon = m
                        break
                if mon is None:
                    mon = sct.monitors[1]  # fallback to primary
            else:
                mon = sct.monitors[1]  # primary monitor

            sct_img = sct.grab(mon)
            img_bytes = _np.array(sct_img).tobytes() if _np is not None else bytes(sct_img.raw)
            return {"type": "screen", "data": img_bytes, "size": (mon["width"], mon["height"])}
    except Exception as e:
        return {"type": "screen", "error": str(e), "data": None}

def _collector_push(lock, data, source_id, value):
    """
    Thread-safe push of a source's latest value into the shared dict.
    """
    import sys as _sys
    _sys.stderr.write(f"[DEBUG _collector_push] source_id={source_id} value type={type(value).__name__} value={str(value)[:100]}\n")
    _sys.stderr.flush()
    with lock:
        data[source_id] = value
    _sys.stderr.write(f"[DEBUG _collector_push] done. data keys now: {list(data.keys())}\n")
    _sys.stderr.flush()


def _collector_snapshot(lock, data):
    """
    Thread-safe atomic snapshot of the shared dict.
    """
    import sys as _sys
    with lock:
        _snap = dict(data)
    _sys.stderr.write(f"[DEBUG _collector_snapshot] keys={list(_snap.keys())}\n")
    _sys.stderr.flush()
    return _snap


def _collector_worker(lock, data, downstream_func, tick_interval, running_flag, on_error=None):
    """
    Collector timer thread main loop.
    
    On each tick:
      1. Snapshots the shared dict atomically
      2. Calls downstream_func(bundle) — the compiled downstream DAG
      3. Sleeps for tick_interval
    
    If the previous DAG execution is still running and mode is "skip",
    the current tick's bundle is dropped.
    
    Args:
        lock: threading.Lock
        data: shared dict (source_id -> latest_value)
        downstream_func: callable(bundle) — runs the downstream DAG
        tick_interval: seconds between ticks
        running_flag: threading.Event or similar — checked each loop iteration
        on_error: optional callable(error) for error reporting
    """
    _running_ok = True
    _in_flight = False
    
    while _running_ok:
        # Check if we should stop
        if hasattr(running_flag, 'is_set') and not running_flag.is_set():
            break
        if isinstance(running_flag, bool) and not running_flag:
            break
        
        # Skip if previous DAG still running
        if _in_flight:
            time.sleep(tick_interval * 0.1)
            continue
        
        bundle = _collector_snapshot(lock, data)
        _in_flight = True
        
        try:
            downstream_func({"output": bundle})
        except Exception as e:
            if on_error:
                on_error(e)
        finally:
            _in_flight = False
        
        time.sleep(tick_interval)
