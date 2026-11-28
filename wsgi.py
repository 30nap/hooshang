"""PythonAnywhere WSGI entrypoint exposing `application`."""

from __future__ import annotations

from app.web import create_app

application = create_app()
