from flask import Flask
from flask_cors import CORS
from flask_sock import Sock
from dotenv import load_dotenv
import os

load_dotenv()

sock = Sock()


def create_app():
    app = Flask(__name__)
    CORS(app, origins=os.getenv("CORS_ORIGINS", "*"))

    sock.init_app(app)

    from ai_companion.routes import ai_bp, register_ws
    app.register_blueprint(ai_bp, url_prefix="/api")
    register_ws(sock)

    @app.route("/health")
    def health():
        return {"status": "ok", "service": "ai-companion"}

    return app
