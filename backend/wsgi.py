"""WSGI entry point, e.g. ``flask --app backend.wsgi run`` or a production WSGI server."""

from backend.app import create_app

app = create_app()
