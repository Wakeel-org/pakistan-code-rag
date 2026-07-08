#!/usr/bin/env python3
"""Run legal-ui in prototype mode with mock fixtures only."""
import os

os.environ.setdefault("PROTOTYPE_MODE", "true")

from app.main import app  # noqa: E402

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8500)
