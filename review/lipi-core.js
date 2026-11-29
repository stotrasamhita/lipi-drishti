// lipi-core.js: the rules shared by the review page and the tests (no DOM).
// Must agree with lipi/apply.py: tests/test_pipeline.py::test_js_core_matches_python.
(function (root) {
  "use strict";

  function indexWords(ocr) {
    const idx = new Map();
    for (const p of ocr.pages) p.words.forEach((w, k) => idx.set(w.id, [p, k]));
    return idx;
  }

  function spanOld(page, ks) {
    let s = "";
    for (let j = 0; j < ks.length - 1; j++) s += page.words[ks[j]].t + page.words[ks[j]].brk;
    return s + page.words[ks[ks.length - 1]].t;
  }

  function order(idx, wid) {
    const e = idx.get(wid);
    return e ? [e[0].n, e[1]] : [1e9, 0];
  }

  // -> {valid: Map(firstId -> item), problems: [[id, message]]}
  function check(ocr, decisions, idx) {
    idx = idx || indexWords(ocr);
    const valid = new Map(), problems = [], covered = new Map();
    const keys = Object.keys((decisions && decisions.items) || {});
    keys.sort((a, b) => {
      const x = order(idx, a), y = order(idx, b);
      return x[0] - y[0] || x[1] - y[1] || (a < b ? -1 : a > b ? 1 : 0);
    });
    for (const key of keys) {
      const d = decisions.items[key];
      const ids = (d.words && d.words.length) ? d.words : [key];
      if (ids[0] !== key) { problems.push([key, "key is not the span's first word"]); continue; }
      if (ids.some(i => !idx.has(i))) { problems.push([key, "unknown word id"]); continue; }
      const page = idx.get(ids[0])[0], k0 = idx.get(ids[0])[1];
      const ks = ids.map(i => idx.get(i)[1]);
      if (ids.some(i => idx.get(i)[0] !== page) || ks.some((k, j) => k !== k0 + j)) {
        problems.push([key, "span is not consecutive words on one page"]); continue;
      }
      const old = spanOld(page, ks);
      if (d.old != null && d.old !== old) { problems.push([key, `stale: decision was made on ${JSON.stringify(d.old)}, OCR has ${JSON.stringify(old)}`]); continue; }
      if (!["fix", "keep", "doubt"].includes(d.status)) { problems.push([key, `unknown status ${d.status}`]); continue; }
      if (d.status === "fix" && d.new == null) { problems.push([key, "fix without new text"]); continue; }
      const clash = ids.find(i => covered.has(i));
      if (clash) { problems.push([key, `overlaps the decision at ${covered.get(clash)}`]); continue; }
      ids.forEach(i => covered.set(i, key));
      valid.set(key, d);
    }
    return { valid, problems };
  }

  function pageCleanText(page, valid, doubtMark) {
    doubtMark = doubtMark == null ? " [?]" : doubtMark;
    const ws = page.words;
    let out = "";
    for (let k = 0; k < ws.length;) {
      const w = ws[k], d = valid.get(w.id);
      if (d && (d.status === "fix" || d.status === "doubt")) {
        const n = d.words.length, last = ws[k + n - 1];
        if (d.status === "fix") {
          if (d.new !== "") out += d.new + last.brk;
        } else if (d.new != null) {
          out += d.new + doubtMark + last.brk;
        } else {
          for (let j = k; j < k + n - 1; j++) out += ws[j].t + ws[j].brk;
          out += last.t + doubtMark + last.brk;
        }
        k += n;
        continue;
      }
      out += w.t + w.brk;
      k++;
    }
    return out;
  }

  function pad(n, digits) { return String(n).padStart(digits, "0"); }

  function oldFormatPage(n, text, digits) {
    return `\n\n### ${pad(n, digits || 4)}.json\n${text ? text + "\n" : ""}\n###\n\n\n`;
  }

  function cleanText(ocr, decisions, opts) {
    opts = opts || {};
    const { valid, problems } = check(ocr, decisions);
    let text = "";
    for (const p of ocr.pages) {
      const t = pageCleanText(p, valid, opts.doubtMark);
      text += opts.markers === false ? (t ? t + "\n" : "") : oldFormatPage(p.n, t, opts.digits);
    }
    return { text, valid, problems };
  }

  // Read a File/Blob/Response body as JSON, gunzipping when it starts with the gzip magic.
  async function readJSONBlob(blob) {
    const head = new Uint8Array(await blob.slice(0, 2).arrayBuffer());
    if (head[0] === 0x1f && head[1] === 0x8b) {
      const ds = new DecompressionStream("gzip");
      const text = await new Response(blob.stream().pipeThrough(ds)).text();
      return JSON.parse(text);
    }
    return JSON.parse(await blob.text());
  }

  const api = { indexWords, spanOld, check, pageCleanText, cleanText, oldFormatPage, readJSONBlob };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LipiCore = api;
})(typeof self !== "undefined" ? self : this);
