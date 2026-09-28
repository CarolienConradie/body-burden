"""Serve the explorer locally, without letting the browser cache it.

`python -m http.server` sends no cache headers at all, which lets browsers apply their own
heuristic freshness: edit index.html, reload, and you keep seeing the old page until you force a
refresh. That wasted real time while building this, so the dev server says no-store explicitly.

    python explorer/serve.py [port]
"""

from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:
        # One line per request is noise when the page fetches four parquet files on every load.
        if not str(args[0] if args else "").startswith("GET /data/"):
            super().log_message(format, *args)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    handler = partial(NoCacheHandler, directory=str(HERE))
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
        print(f"explorer on http://127.0.0.1:{port} (no-store, so reloads always get the new page)")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
