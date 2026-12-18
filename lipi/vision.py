"""Google Cloud Vision engine: DOCUMENT_TEXT_DETECTION on a PDF, page by page.

Uses the synchronous `files:annotate` call (at most 5 PDF pages per request), so no
Cloud Storage bucket is needed and nothing has to be cleaned up afterwards. The PDF is
cut into small chunks locally (pypdf); a page too large to send as PDF, or whose scan Vision
cannot decode inside a PDF ("Bad image data"), is rasterised (pdftocairo, at the scan's own
resolution; see rasterise) and sent through `images:annotate` instead. Each page's response
is stored exactly as returned, so a run can stop and resume at any point.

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


def page_scan(pdf_path, page):
    """(ppi, bits per component, colour) of the largest image on a page, from `pdfimages -list`,
    or None. A scanned book is one image per page; its ppi is the scan's own resolution."""
    if not shutil.which("pdfimages"):
        return None
    out = subprocess.run(["pdfimages", "-list", "-f", str(page), "-l", str(page), str(pdf_path)],
                         capture_output=True, text=True).stdout
    best = None
    for line in out.splitlines()[2:]:
        f = line.split()
        # page num type width height color comp bpc enc interp object ID x-ppi y-ppi size ratio
        if len(f) < 14 or f[2] != "image":
            continue
        try:
            area, bpc, ppi = int(f[3]) * int(f[4]), int(f[7]), float(f[12])
        except ValueError:
            continue
        if best is None or area > best[0]:
            best = (area, ppi, bpc, f[5])
    return best[1:] if best else None


def rasterise(pdf_path, page, dpi=300, quality=90, max_bytes=DEFAULT_MAX_CHUNK_BYTES):
    """Render one page for images:annotate. Returns (bytes, label).

    Never finer than the scan itself: some PDFs declare 1 pixel = 1 point (72 ppi on a page
    of thousands of points), where 300 dpi would blow each page up 17-fold. A black-and-white
    scan (1 bit) goes as a lossless grayscale PNG, which stays small; anything else as JPEG."""
    tool = "pdftocairo" if shutil.which("pdftocairo") else "pdftoppm"
    if not shutil.which(tool):
        raise VisionError(f"page {page} has to be sent as an image and poppler (pdftocairo) is not installed")
    scan = page_scan(pdf_path, page)
    bilevel = False
    if scan:
        ppi, bpc, _colour = scan
        if ppi >= 1:
            dpi = min(dpi, round(ppi))
        bilevel = bpc == 1
    fmt = ["-png", "-gray"] if bilevel else ["-jpeg", "-jpegopt", f"quality={quality}"]
    ext = "png" if bilevel else "jpg"
    with tempfile.TemporaryDirectory() as td:
        while True:
            base = os.path.join(td, "p")
            subprocess.run(
                [tool, "-f", str(page), "-l", str(page), "-r", str(dpi), *fmt,
                 "-singlefile", str(pdf_path), base],
                check=True,
            )
            data = open(f"{base}.{ext}", "rb").read()
            if len(data) <= max_bytes or dpi <= 50:
                return data, f"{dpi}dpi{'-png' if bilevel else ''}"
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

    # Some PDFs hold images that Vision cannot decode inside a PDF ("Bad image data", e.g.
    # JBIG2 or JPEG 2000 scans). Such pages are rendered with pdftoppm and sent as images; once
    # one page needs that, the rest of the run goes the same way.
    use_images = threading.Event()

    def image_page(n):
        img, how = rasterise(pdf_path, n, max_bytes=max_bytes)
        r = client.annotate_image(img, language_hints)
        r.setdefault("context", {})["pageNumber"] = n
        save(n, r, f"image:{how}")

    def do(chunk):
        run_pages, kind, data = chunk
        if kind == "pdf" and not use_images.is_set():
            resps = client.annotate_pdf(data, range(1, len(run_pages) + 1), language_hints)
            by_rel = {}
            for k, r in enumerate(resps):
                rel = (r.get("context") or {}).get("pageNumber") or (k + 1)
                by_rel[int(rel)] = r
            undecodable = []
            for rel, n in enumerate(run_pages, 1):
                r = by_rel.get(rel, {"error": {"message": "no response for this page"}})
                if bad_image_data(r):
                    undecodable.append(n)
                    continue
                r.setdefault("context", {})["pageNumber"] = n  # absolute PDF page
                save(n, r, f"pdf:{run_pages[0]}-{run_pages[-1]}")
            if undecodable:
                if not use_images.is_set():
                    use_images.set()
                    log("  Vision cannot read the images inside this PDF (Bad image data):"
                        " sending pages as rendered images instead")
                for n in undecodable:
                    image_page(n)
        else:
            for n in run_pages:
                image_page(n)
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


def bad_image_data(resp):
    """True when Vision could not decode the page's image inside the PDF."""
    return "bad image data" in ((resp.get("error") or {}).get("message") or "").lower()


def page_error(raw):
    """The error message in a stored raw page, or None."""
    for r in raw.get("responses", []):
        if r.get("error"):
            e = r["error"]
            return e.get("message") or str(e)
    return None
