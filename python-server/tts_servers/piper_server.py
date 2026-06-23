"""
Piper TTS HTTP Server — wraps Piper local TTS as a simple HTTP API.

Supports multiple models from the piper_model/ directory.
The VoiceNode's "Model" field selects which voice folder to use.

Usage:
    python tts_servers/piper_server.py --models-dir tts_servers/piper_model --port 5010

Then in VoiceNode config:
    TTS URL: http://localhost:5010/tts
    Model:   northern_english_male   (folder name inside piper_model/)
    Voice:   (leave empty)
    
If Model is left empty, the first found model is used.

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
import glob
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
import io

def discover_models(models_dir):
    """Scan models_dir for subfolders containing .onnx files.
    Returns a dict of {folder_name: onnx_path}."""
    models = {}
    if not os.path.isdir(models_dir):
        return models
    for entry in os.listdir(models_dir):
        sub = os.path.join(models_dir, entry)
        if os.path.isdir(sub):
            onnx_files = glob.glob(os.path.join(sub, "*.onnx"))
            if onnx_files:
                models[entry] = onnx_files[0]
    return models

class TTSHandler(BaseHTTPRequestHandler):
    piper_cmd = ["piper"]  # Command to run piper (e.g. ./piper, or python -m piper)
    models = {}  # {name: onnx_path} dict of discovered models
    default_model = ""  # First discovered model name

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
            model_name = data.get("model", "") or self.default_model
        except:
            self._respond(400, {"error": "Invalid JSON"})
            return
        
        if not text.strip():
            self._respond(400, {"error": "No input text"})
            return
        
        # Look up the model path by name
        onnx_path = self.models.get(model_name)
        if not onnx_path:
            available = list(self.models.keys())
            self._respond(400, {
                "error": f"Unknown model '{model_name}'. Available: {', '.join(available) if available else 'none'}"
            })
            return
        
        # Generate audio via Piper
        try:
            audio_data = self._generate_wav(text, onnx_path)
            self.send_response(200)
            self._set_cors_headers()
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(audio_data)))
            self.end_headers()
            self.wfile.write(audio_data)
        except Exception as e:
            self._respond(500, {"error": str(e)})
    
    def _generate_wav(self, text, onnx_path):
        """Run piper on text input and return WAV bytes."""
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
            output_path = tmp.name
        
        try:
            proc = subprocess.run(
                self.piper_cmd + ["--model", onnx_path, "--output-file", output_path],
                input=text.encode('utf-8'),
                capture_output=True,
                timeout=60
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
    parser.add_argument("--port", type=int, default=5010, help="Port to listen on (default: 5010)")
    parser.add_argument("--models-dir", required=True, help="Path to directory containing model subfolders (e.g. tts_servers/piper_model)")
    parser.add_argument("--piper-path", default="piper", help="Path to piper executable")
    args = parser.parse_args()
    
    TTSHandler.piper_cmd = [args.piper_path]
    TTSHandler.models = discover_models(args.models_dir)
    
    if not TTSHandler.models:
        print(f"Error: No .onnx models found in {args.models_dir}")
        print("Expected structure: models_dir/voice_name/*.onnx")
        exit(1)
    
    # Default to first model
    first_name = list(TTSHandler.models.keys())[0]
    TTSHandler.default_model = first_name
    
    server = HTTPServer(("0.0.0.0", args.port), TTSHandler)
    print(f"Piper TTS Server running on http://localhost:{args.port}/tts")
    print(f"  Models directory: {args.models_dir}")
    print(f"  Discovered models:")
    for name, path in TTSHandler.models.items():
        default_str = "  <- default" if name == first_name else ""
        print(f"    {name}: {path}{default_str}")
    print()
    print("VoiceNode config:")
    print(f"  TTS URL: http://localhost:{args.port}/tts")
    print(f"  Model:  {first_name}  (or any name from the list above)")
    print(f"  Voice:  (leave empty)")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")


if __name__ == "__main__":
    run_server()
