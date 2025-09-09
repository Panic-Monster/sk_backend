# run.py
import os
from app import create_app as _create_app

def create_app():
    return _create_app()

def create_app_for_gunicorn():
    return _create_app()

if __name__ == "__main__":
    app = _create_app()
    host = os.getenv("FLASK_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("APP_ENV", "1") not in ("0", "false", "False")
    app.run(host=host, port=port, debug=debug)
