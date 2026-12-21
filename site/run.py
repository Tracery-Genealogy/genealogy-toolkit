#!/usr/bin/env python3
"""Start the family browser. Run it with the venv's Python (Python 3.12 or newer)."""
import os

from app import app

if __name__ == "__main__":
    # HOST defaults to localhost-only. Set HOST=0.0.0.0 to reach the app from
    # other devices on a network you trust. Debug mode (its in-browser console
    # runs code) stays on only while the server is reachable from this computer alone.
    host = os.environ.get("HOST", "127.0.0.1")
    app.run(
        debug=host in ("127.0.0.1", "localhost", "::1"),
        host=host,
        port=int(os.environ.get("PORT", 5050)),
        # GENEALOGY_RELOAD=1 restarts the app when its code changes.
        use_reloader=os.environ.get("GENEALOGY_RELOAD") == "1",
    )
