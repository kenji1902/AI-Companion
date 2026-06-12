"""
Edge TTS HTTP Server — wraps Microsoft Edge's free TTS as an HTTP API.

Benefits:
    - Completely free, no API key needed
    - No GPU required
    - Dozens of natural-sounding voices
    - Works on Windows, Mac, Linux

Install:
    pip install edge-tts

Usage:
    python tts_servers/edge_tts_server.py --port 5010

Then in VoiceNode config:
    TTS URL: http://localhost:5010/tts
    Model:   en-US-JennyNeural   (or any Microsoft Edge voice)
    Voice:   (leave empty, or use for pitch/rate modifiers)

List available voices:
    python tts_servers/edge_tts_server.py --list-voices
"""

import argparse
import json
import asyncio
import edge_tts
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
import io

# In-memory cache for recent TTS results
CACHE = {}
MAX_CACHE_SIZE = 50


class TTSHandler(BaseHTTPRequestHandler):
    default_voice = "en-US-JennyNeural"
    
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
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        
        try:
            data = json.loads(body)
            text = data.get("input", "")
            voice = data.get("model", self.default_voice)  # "model" field = voice name
            voice_opt = data.get("voice", "")
        except:
            self._respond(400, {"error": "Invalid JSON"})
            return
        
        if not text.strip():
            self._respond(400, {"error": "No input text"})
            return
        
        # Cache check (keyed by text + voice)
        cache_key = f"{text}::{voice}"
        if cache_key in CACHE:
            audio_data = CACHE[cache_key]
            self._respond_audio(audio_data)
            return
        
        try:
            # Run async TTS in a new event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            audio_data = loop.run_until_complete(self._generate_speech(text, voice))
            loop.close()
            
            # Cache
            if len(CACHE) < MAX_CACHE_SIZE:
                CACHE[cache_key] = audio_data
            
            self._respond_audio(audio_data)
        except Exception as e:
            self._respond(500, {"error": str(e)})
    
    async def _generate_speech(self, text, voice):
        """Use edge-tts to generate speech, return MP3 bytes."""
        communicate = edge_tts.Communicate(text, voice)
        audio_bytes = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_bytes.write(chunk["data"])
        return audio_bytes.getvalue()
    
    def _respond_audio(self, audio_data):
        self.send_response(200)
        self._set_cors_headers()
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio_data)))
        self.end_headers()
        self.wfile.write(audio_data)
    
    def _respond(self, code, data):
        self.send_response(code)
        self._set_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def log_message(self, format, *args):
        try:
            print(f"[EdgeTTS] {args[0]} {args[1]} {args[2]}")
        except IndexError:
            print(f"[EdgeTTS] {format % args if args else format}")


def list_voices():
    """Print all available Edge TTS voices."""
    async def _list():
        voices = await edge_tts.list_voices()
        print("\nAvailable Edge TTS voices:")
        print("-" * 80)
        for v in sorted(voices, key=lambda x: x.get('ShortName', '')):
            name = v.get('ShortName', v.get('Name', 'unknown'))
            locale = v.get('Locale', '')
            gender = v.get('Gender', '')
            desc = v.get('FriendlyName', name)
            print(f"  {name:40s} | {locale:10s} | {gender:8s} | {desc}")
        print()
    
    asyncio.run(_list())


def run_server():
    parser = argparse.ArgumentParser(description="Edge TTS HTTP Server")
    parser.add_argument("--port", type=int, default=5010, help="Port to listen on (default: 5010, Python API uses 5000)")
    parser.add_argument("--voice", default="en-US-JennyNeural", 
                        help="Default voice (e.g. en-US-JennyNeural, en-GB-SoniaNeural)")
    parser.add_argument("--list-voices", action="store_true", help="List available voices")
    args = parser.parse_args()
    
    if args.list_voices:
        list_voices()
        return
    
    TTSHandler.default_voice = args.voice
    
    server = HTTPServer(("0.0.0.0", args.port), TTSHandler)
    print(f"Edge TTS Server running on http://localhost:{args.port}/tts")
    print(f"  Default voice: {args.voice}")
    print()
    print("VoiceNode config:")
    print(f"  TTS URL: http://localhost:{args.port}/tts")
    print(f"  Model: {args.voice} (or any from --list-voices)")
    print(f"  Voice: (leave empty)")
    print()
    print("To test:")
    print(f"  curl -X POST http://localhost:{args.port}/tts -H 'Content-Type: application/json' -d '{{\"input\":\"Hello world\",\"model\":\"{args.voice}\"}}' --output test.mp3")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")


if __name__ == "__main__":
    run_server()
