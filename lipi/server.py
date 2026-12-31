"""`lipi review BOOK`: serve the review page for one book on localhost.

GET  /                    review/index.html (+ its .js/.css)
GET  /api/book            {"manifest", "files": {...}, "pdf": bool, "images": [...]} for the page to load
GET  /book/<path>         a file of the book directory (ocr.json.gz, suspects.json, suggestions/..., pages/...)
GET  /pdf                 the PDF given with --pdf
POST /api/decisions       save decisions.json (the page sends the whole document)
"""

import json
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .sections import SECTIONS_SCHEMA
from .book import write_json

REVIEW = Path(__file__).resolve().parent.parent / "review"


def make_handler(book, pdf=None):
    lock = threading.Lock()
    root = book.root.resolve()

    class H(SimpleHTTPRequestHandler):
        def log_message(self, fmt, *a):
            pass

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _file(self, path):
            path = Path(path)
            if not path.is_file():
                return self._send(404, {"error": "not found"})
            ctype = {
                ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
                ".gz": "application/gzip", ".pdf": "application/pdf", ".jpg": "image/jpeg",
                ".png": "image/png", ".txt": "text/plain; charset=utf-8",
            }.get(path.suffix, "application/octet-stream")
            self._send(200, path.read_bytes(), ctype)

        def do_GET(self):
            u = urlparse(self.path)
            p = unquote(u.path)
            if p in ("/", "/index.html"):
                return self._file(REVIEW / "index.html")
            if p == "/api/book":
                files = {}
                for name in ("ocr.json.gz", "suspects.json", "decisions.json", "pages.json", "sections.json"):
                    if (root / name).exists():
                        files[name] = f"/book/{name}"
                sugg = sorted(str(x.relative_to(root)) for x in (root / "suggestions").glob("*.json")) if (root / "suggestions").exists() else []
                images = sorted(x.name for x in (root / "pages").glob("*.jpg")) if (root / "pages").exists() else []
                return self._send(200, {
                    "mode": "local",
                    "manifest": book.manifest(),
                    "files": files,
                    "suggestions": [f"/book/{s}" for s in sugg],
                    "pdf": "/pdf" if pdf else None,
                    "images": images,
                })
            if p == "/pdf" and pdf:
                return self._file(pdf)
            if p.startswith("/book/"):
                target = (root / p[len("/book/"):]).resolve()
                if root not in target.parents:
                    return self._send(403, {"error": "outside the book"})
                return self._file(target)
            target = (REVIEW / p.lstrip("/")).resolve()
            if REVIEW.resolve() in target.parents:
                return self._file(target)
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ("/api/decisions", "/api/sections"):
                return self._send(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length") or 0)
            try:
                doc = json.loads(self.rfile.read(n).decode("utf-8"))
                if path == "/api/sections":
                    assert doc.get("schema") == SECTIONS_SCHEMA and isinstance(doc.get("sections"), list)
                    with lock:
                        write_json(book.sections_path, doc)
                    return self._send(200, {"saved": len(doc["sections"])})
                assert doc.get("schema", "").startswith("lipi-drishti/decisions@")
                assert isinstance(doc.get("items"), dict)
            except Exception as e:
                return self._send(400, {"error": f"bad document: {e}"})
            with lock:
                write_json(book.decisions_path, doc)
            return self._send(200, {"saved": len(doc["items"])})

    return H


def serve(book, pdf=None, port=8765, host="127.0.0.1", open_browser=True):
    srv = ThreadingHTTPServer((host, port), make_handler(book, pdf))
    url = f"http://{host}:{srv.server_address[1]}/"
    print(f"Reviewing {book.root} at {url}  (Ctrl-C to stop; decisions save to {book.decisions_path})")
    if open_browser and not os.environ.get("LIPI_NO_BROWSER"):
        try:
            import webbrowser

            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
