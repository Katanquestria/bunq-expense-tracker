"""Entry point for Vercel, which looks for an `app` in a root-level app.py.
The real app lives in api/main.py; locally run `uvicorn api.main:app`."""

from api.main import app

__all__ = ["app"]
