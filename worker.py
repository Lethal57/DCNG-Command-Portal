"""Cloudflare Python Worker entry point for the DCNG Flask portal."""

from contextvars import ContextVar
from http import HTTPStatus
from mimetypes import guess_type

import pg8000.dbapi
from flask import Flask
from pyodide.ffi import run_sync
from workers import wsgi

from app import create_app

_current_hyperdrive = ContextVar("current_hyperdrive", default=None)


def _connect_hyperdrive():
    """Create a PostgreSQL connection using the request's Hyperdrive binding."""
    hyperdrive = _current_hyperdrive.get()
    if hyperdrive is None:
        raise RuntimeError("Cloudflare Hyperdrive binding is unavailable.")
    return pg8000.dbapi.connect(
        host=hyperdrive.host,
        port=int(hyperdrive.port),
        user=hyperdrive.user,
        password=hyperdrive.password,
        database=hyperdrive.database,
        ssl_context=None,
        timeout=20,
    )


class CloudflareBindingsMiddleware:
    """Expose Hyperdrive to SQLAlchemy and serve CSS from the Workers Assets binding."""

    def __init__(self, application):
        self.application = application

    def __call__(self, environ, start_response):
        runtime_env = environ.get("workers.env")
        if runtime_env is None:
            start_response("500 Internal Server Error", [("Content-Type", "text/plain; charset=utf-8")])
            return [b"Cloudflare runtime bindings are unavailable."]

        # Keep the secret in Cloudflare's encrypted Worker secrets, not in GitHub.
        secret_key = getattr(runtime_env, "SECRET_KEY", None)
        if secret_key:
            flask_app.config["SECRET_KEY"] = str(secret_key)

        # Static files are served by Cloudflare's Assets binding, not a local disk.
        path = environ.get("PATH_INFO", "")
        if path.startswith("/static/"):
            asset_path = path[len("/static/"):]
            try:
                asset_response = run_sync(
                    runtime_env.ASSETS.fetch(f"https://assets.local/{asset_path}")
                )
                body = run_sync(asset_response.bytes())
                status = int(asset_response.status)
                content_type = guess_type(asset_path)[0] or "application/octet-stream"
                start_response(
                    f"{status} {HTTPStatus(status).phrase}",
                    [("Content-Type", content_type), ("Content-Length", str(len(body))),
                     ("Cache-Control", "public, max-age=3600")],
                )
                return [body]
            except Exception:
                start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
                return [b"Asset not found."]

        token = _current_hyperdrive.set(runtime_env.HYPERDRIVE)
        try:
            return self.application(environ, start_response)
        finally:
            _current_hyperdrive.reset(token)


flask_app = create_app({
    "SQLALCHEMY_DATABASE_URI": "postgresql+pg8000://",
    "SQLALCHEMY_ENGINE_OPTIONS": {
        "creator": _connect_hyperdrive,
        "pool_pre_ping": True,
        "pool_size": 1,
        "max_overflow": 0,
    },
})
flask_app.wsgi_app = CloudflareBindingsMiddleware(flask_app.wsgi_app)

# Cloudflare's supported WSGI adapter for Flask.
Default = wsgi.entrypoint(flask_app)
