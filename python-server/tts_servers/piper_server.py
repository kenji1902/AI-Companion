"""
Piper TTS HTTP Server — wraps Piper local TTS as a simple HTTP API.

Usage:
    python tts_servers/piper_server.py --model path/to/model.onnx --port 5010

Then in VoiceNode config:
    TTS URL: http://localhost:5010/tts
    Model:   (leave empty)
    Voice:   (leave empty)

Install Piper:
    # Windows: download from https://github.com/rhasspy/piper/releases
    # Or: pip install piper-tts

    # On Linux/Mac:
    # pip install piper-tts
    # wget https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
    # wget https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json
"""

import argparse
import json
import subprocess
import tempfile
import wave
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
import io

class TTSHandler(BaseHTTPRequestHandler):
    piper_path = "piper"  # Path to piper executable
    piper_model = ""  # Path to .onnx model file
    piper_voice = "default"

    def _set_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self.send_response(204)
        self._set_cors_headers()
        self.end_headers()
    
    def do_POST(self):
        parsed = urlparse(self.path)
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        
        try:
            data = json.loads(body)
            text = data.get("input", "")
            model = data.get("model", self.piper_voice)
            # voice param is ignored for Piper (uses the model file directly)
        except:
            self._respond(400, {"error": "Invalid JSON"})
            return
        
        if not text.strip():
            self._respond(400, {"error": "No input text"})
            return
        
        # Generate audio via Piper
        try:
            audio_data = self._generate_wav(text)
            self.send_response(200)
            self._set_cors_headers()
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(audio_data)))
            self.end_headers()
            self.wfile.write(audio_data)
        except Exception as e:
            self._respond(500, {"error": str(e)})
    
    def _generate_wav(self, text):
        """Run piper on text input and return WAV bytes."""
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
            output_path = tmp.name
        
        try:
            # Piper reads from stdin, writes to file
            proc = subprocess.run(
                [self.piper_path, "--model", self.piper_model, "--output-file", output_path],
                input=text.encode('utf-8'),
                capture_output=True,
                timeout=30
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Piper failed: {proc.stderr.decode()}")
            
            with open(output_path, 'rb') as f:
                return f.read()
        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)
    
    def _respond(self, code, data):
        self.send_response(code)
        self._set_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def log_message(self, format, *args):
        print(f"[PiperTTS] {args[0]} {args[1]} {args[2]}")


def run_server():
    parser = argparse.ArgumentParser(description="Piper TTS HTTP Server")
    parser.add_argument("--port", type=int, default=5010, help="Port to listen on (default: 5010, Python API uses 5000)")
    parser.add_argument("--model", required=True, help="Path to Piper .onnx model file")
    parser.add_argument("--piper-path", default="piper", help="Path to piper executable")
    args = parser.parse_args()
    
    TTSHandler.piper_path = args.piper_path
    TTSHandler.piper_model = args.model
    
    server = HTTPServer(("0.0.0.0", args.port), TTSHandler)
    print(f"Piper TTS Server running on http://localhost:{args.port}/tts")
    print(f"  Model: {args.model}")
    print()
    print("VoiceNode config:")
    print(f"  TTS URL: http://localhost:{args.port}/tts")
    print(f"  Model: (leave empty)")
    print(f"  Voice: (leave empty)")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")


if __name__ == "__main__":
    run_server()
