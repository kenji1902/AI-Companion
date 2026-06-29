"""
Device enumeration utilities for the AI Companion.

Provides endpoints and helpers to list available audio input devices,
camera devices, and monitors on the server machine.
"""

import sys


def enumerate_audio_devices():
    """
    Enumerate available audio input (microphone) devices using sounddevice.

    Returns:
        list of dict: [{"index": int, "name": str, "channels": int, "default": bool}, ...]
    """
    try:
        import sounddevice as sd
        default_device = sd.query_devices(kind='input')
        default_index = default_device['index'] if default_device else None

        devices = []
        all_devices = sd.query_devices()
        for i, d in enumerate(all_devices):
            if d['max_input_channels'] > 0:
                devices.append({
                    "index": i,
                    "name": d['name'],
                    "channels": d['max_input_channels'],
                    "default": (i == default_index),
                    "hostapi": d['hostapi'],
                })
        return devices
    except Exception as e:
        return {"error": str(e)}


def enumerate_camera_devices(max_check=10):
    """
    Enumerate available camera devices using OpenCV.

    Tries indices from 0 to max_check-1 and reports which ones open successfully.

    Returns:
        list of dict: [{"index": int, "available": bool, "name": str}, ...]
    """
    try:
        import cv2
        devices = []
        for i in range(max_check):
            cap = cv2.VideoCapture(i)
            available = cap.isOpened()
            if available:
                # Try to read a frame to confirm
                ret, _ = cap.read()
                if ret:
                    # Get backend-specific name if possible
                    backend = cap.getBackendName()
                    devices.append({
                        "index": i,
                        "available": True,
                        "name": f"Camera {i} ({backend})",
                    })
                else:
                    devices.append({
                        "index": i,
                        "available": True,
                        "name": f"Camera {i}",
                    })
            cap.release()
        return devices
    except Exception as e:
        return {"error": str(e)}


def enumerate_monitors():
    """
    Enumerate available monitors/screens using screeninfo.

    Returns:
        list of dict: [{"name": str, "width": int, "height": int, "is_primary": bool}, ...]
    """
    try:
        import screeninfo
        monitors = screeninfo.get_monitors()
        return [
            {
                "name": m.name or f"Monitor {i}",
                "width": m.width,
                "height": m.height,
                "is_primary": m.is_primary,
            }
            for i, m in enumerate(monitors)
        ]
    except Exception as e:
        return {"error": str(e)}


def get_all_devices():
    """
    Get all devices in one call.
    """
    return {
        "audio": enumerate_audio_devices(),
        "cameras": enumerate_camera_devices(),
        "monitors": enumerate_monitors(),
    }
