"""Google Cloud Vision engine: DOCUMENT_TEXT_DETECTION on a PDF, page by page.

Uses the synchronous `files:annotate` call (at most 5 PDF pages per request), so no
Cloud Storage bucket is needed and nothing has to be cleaned up afterwards. The PDF is
cut into small chunks locally (pypdf); a page too large to send as PDF is rasterised
(pdftoppm) and sent through `images:annotate` instead. Each page's response is stored
exactly as returned, so a run can stop and resume at any point.

Credentials, in this order:
  LIPI_VISION_API_KEY        an API key restricted to the Vision API, or
  Application Default Credentials (google-auth): `gcloud auth application-default login`,
                             or GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
Billing/quota project: --project, else LIPI_GCP_PROJECT or GOOGLE_CLOUD_PROJECT.
"""

import base64
import io
import os
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "https://vision.googleapis.com/v1"
FEATURE = "DOCUMENT_TEXT_DETECTION"
MAX_PAGES_PER_REQUEST = 5
# Inline content is base64 in a JSON body; keep the raw chunk well under the request limit.
DEFAULT_MAX_CHUNK_BYTES = 7 * 1024 * 1024


class VisionError(RuntimeError):
    pass


class Client:
    """Minimal REST client. `session_factory` is for tests."""

    def __init__(self, project=None, api_key=None, session_factory=None, timeout=300):
        self.project = project or os.environ.get("LIPI_GCP_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.api_key = api_key if api_key is not None else os.environ.get("LIPI_VISION_API_KEY")
        self.timeout = timeout
        self._factory = session_factory
        self._local = threading.local()
        self._creds = None

    def describe(self):
        if self._factory:
            return "test session"
        if self.api_key:
            return "API key (LIPI_VISION_API_KEY)"
        return "Application Default Credentials" + (f", project {self.project}" if self.project else "")

    def _session(self):
        s = getattr(self._local, "session", None)
        if s is not None:
            return s
        if self._factory:
            s = self._factory()
        elif self.api_key:
            import requests

            s = requests.Session()
            s.headers["X-Goog-Api-Key"] = self.api_key
        else:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession

            if self._creds is None:
                creds, detected = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
                self.project = self.project or detected
                if self.project and hasattr(creds, "with_quota_project"):
                    creds = creds.with_quota_project(self.project)
                self._creds = creds
            s = AuthorizedSession(self._creds)
        self._local.session = s
        return s

    def _url(self, method):
        if self.project and not self.api_key:
            return f"{API}/projects/{self.project}/{method}"
        return f"{API}/{method}"

    def post(self, method, body, retries=5):
        delay = 2.0
        for attempt in range(retries + 1):
            try:
                r = self._session().post(self._url(method), json=body, timeout=self.timeout)
            except Exception as e:  # network trouble: retry
                if attempt == retries:
                    raise VisionError(f"{method}: {e}") from e
                time.sleep(delay)
                delay *= 2
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(delay)
                delay *= 2
                continue
            raise VisionError(f"{method}: HTTP {r.status_code}: {r.text[:500]}")
        raise VisionError(f"{method}: gave up")

    def annotate_pdf(self, pdf_bytes, pages, language_hints=()):
        """pages: 1-based page numbers *within pdf_bytes*. Returns one response per page."""
        req = {
            "inputConfig": {"content": base64.b64encode(pdf_bytes).decode("ascii"), "mimeType": "application/pdf"},
            "features": [{"type": FEATURE}],
            "pages": list(pages),
        }
        if language_hints:
            req["imageContext"] = {"languageHints": list(language_hints)}
        out = self.post("files:annotate", {"requests": [req]})
        file_resp = out["responses"][0]
        if "error" in file_resp and "responses" not in file_resp:
            raise VisionError(f"files:annotate: {file_resp['error']}")
        return file_resp.get("responses", [])

    def annotate_image(self, img_bytes, language_hints=()):
        req = {
            "image": {"content": base64.b64encode(img_bytes).decode("ascii")},
            "features": [{"type": FEATURE}],
        }
        if language_hints:
            req["imageContext"] = {"languageHints": list(language_hints)}
        out = self.post("images:annotate", {"requests": [req]})
        return out["responses"][0]


# ---------------------------------------------------------------- PDF chunks

def pdf_page_count(pdf_path):
    from pypdf import PdfReader

    return len(PdfReader(str(pdf_path)).pages)


def _subset_bytes(reader, pages):
    from pypdf import PdfWriter

    w = PdfWriter()
    for n in pages:
        w.add_page(reader.pages[n - 1])
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def plan_chunks(pdf_path, todo, max_bytes=DEFAULT_MAX_CHUNK_BYTES, per_request=MAX_PAGES_PER_REQUEST):
    """Yield (pages, kind, payload): kind 'pdf' with a small PDF of those pages, or
    'image' (one page) when even a single page is too large as PDF."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    todo = sorted(todo)
    i = 0
    while i < len(todo):
        # consecutive run, at most per_request pages
        run = [todo[i]]
        while len(run) < per_request and i + len(run) < len(todo) and todo[i + len(run)] == run[-1] + 1:
            run.append(todo[i + len(run)])
        while True:
            data = _subset_bytes(reader, run)
            if len(data) <= max_bytes or len(run) == 1:
                break
            run = run[: max(1, len(run) // 2)]
        if len(data) <= max_bytes:
            yield run, "pdf", data
        else:
            yield run, "image", None
        i += len(run)


def rasterise(pdf_path, page, dpi=300, quality=90, max_bytes=DEFAULT_MAX_CHUNK_BYTES):
    if not shutil.which("pdftoppm"):
        raise VisionError(f"page {page} is too large to send as PDF and pdftoppm (poppler) is not installed")
    with tempfile.TemporaryDirectory() as td:
        while True:
            base = os.path.join(td, "p")
            subprocess.run(
                ["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-jpeg",
                 "-jpegopt", f"quality={quality}", "-singlefile", str(pdf_path), base],
                check=True,
            )
            data = open(base + ".jpg", "rb").read()
            if len(data) <= max_bytes or dpi <= 150:
                return data, dpi
            dpi = int(dpi * 0.8)


# ---------------------------------------------------------------- run

def run(book, pdf_path, client, language_hints=(), pages=None, workers=4,
        max_bytes=DEFAULT_MAX_CHUNK_BYTES, retry_errors=True, log=print):
    """OCR the pages of pdf_path not yet in book's raw/vision. Returns {page: status}."""
    from .book import now, read_json, write_json

    total = pdf_page_count(pdf_path)
    wanted = sorted(pages) if pages else list(range(1, total + 1))
    have = book.raw_pages()
    todo = []
    for n in wanted:
        if n in have:
            if retry_errors and page_error(read_json(have[n])):
                todo.append(n)
            continue
        todo.append(n)
    if not todo:
        log("all pages already done")
        return {}

    m = book.manifest()
    lock = threading.Lock()
    status = {}

    def save(n, resp, via):
        write_json(book.raw_page_path(n), {"responses": [resp]}, indent=None)
        with lock:
            err = page_error({"responses": [resp]})
            m["pages"][str(n)] = {"via": via, "at": now(), **({"error": err} if err else {})}
            status[n] = "error" if err else "ok"

    def do(chunk):
        run_pages, kind, data = chunk
        if kind == "pdf":
            resps = client.annotate_pdf(data, range(1, len(run_pages) + 1), language_hints)
            by_rel = {}
            for k, r in enumerate(resps):
                rel = (r.get("context") or {}).get("pageNumber") or (k + 1)
                by_rel[int(rel)] = r
            for rel, n in enumerate(run_pages, 1):
                r = by_rel.get(rel, {"error": {"message": "no response for this page"}})
                r.setdefault("context", {})["pageNumber"] = n  # absolute PDF page
                save(n, r, f"pdf:{run_pages[0]}-{run_pages[-1]}")
        else:
            (n,) = run_pages
            img, dpi = rasterise(pdf_path, n, max_bytes=max_bytes)
            r = client.annotate_image(img, language_hints)
            r.setdefault("context", {})["pageNumber"] = n
            save(n, r, f"image:{dpi}dpi")
        return run_pages

    chunks = list(plan_chunks(pdf_path, todo, max_bytes=max_bytes))
    log(f"{len(todo)} page(s) in {len(chunks)} request(s), {workers} at a time ({client.describe()})")
    done = 0
    failures = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(do, c): c for c in chunks}
        for f in as_completed(futs):
            c = futs[f]
            try:
                f.result()
                done += len(c[0])
                log(f"  pages {c[0][0]}-{c[0][-1]} done ({done}/{len(todo)})")
            except Exception as e:
                failures.append((c[0], e))
                log(f"  pages {c[0][0]}-{c[0][-1]} FAILED: {e}")
            # keep the manifest current, so an interrupted run resumes cleanly
            with lock:
                book.save_manifest(m)
    for pages_, e in failures:
        for n in pages_:
            status[n] = f"failed: {e}"
    return status


def page_error(raw):
    """The error message in a stored raw page, or None."""
    for r in raw.get("responses", []):
        if r.get("error"):
            e = r["error"]
            return e.get("message") or str(e)
    return None
