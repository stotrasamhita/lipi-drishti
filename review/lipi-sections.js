/* Sections of a book: named stretches (a stotra, a chapter), from one word to another. Used by index.html
   (review one at a time) and sections.html (edit them). Same rules as lipi/sections.py.

   The published sections.json is the draft; edits made on the site are rows laid over it, kept in the shared
   store under the book id + "~sections", so they never mix with decisions. Row key = section id, doc =
   {title, from, to, note} or {removed: true}; key "@skip" = {pages: [...]}. */
(function (root) {
  "use strict";
  const SCHEMA = "lipi-drishti/sections@1", SUFFIX = "~sections";
  const cmp = (a, b) => a[0] - b[0] || a[1] - b[1];
  const clean = s => { const o = { id: String(s.id), title: s.title || "", from: s.from, to: s.to }; if (s.note) o.note = s.note; return o; };

  function merge(base, rows, idx) {
    const by = new Map(((base && base.sections) || []).map(s => [String(s.id), clean(s)]));
    let skip = (base && base.skip) || [];
    for (const r of rows || []) {
      if (r.deleted) continue;
      if (r.key === "@skip") skip = r.doc.pages || [];
      else if (r.doc.removed) by.delete(r.key);
      else by.set(r.key, clean({ ...r.doc, id: r.key }));
    }
    const sections = [...by.values()];
    if (idx) sections.sort((a, b) => cmp(pos(idx, a.from), pos(idx, b.from)));
    return { schema: SCHEMA, book: base && base.book, skip: [...skip], sections };
  }
  // the rows that turn `base` + `rows` into `doc`
  function diff(before, after) {
    const out = {}, a = new Map(before.sections.map(s => [s.id, JSON.stringify(clean(s))])), b = new Map(after.sections.map(s => [s.id, clean(s)]));
    for (const [id, s] of b) if (a.get(id) !== JSON.stringify(s)) { const { id: _, ...doc } = s; out[id] = doc; }
    for (const id of a.keys()) if (!b.has(id)) out[id] = { removed: true };
    if (JSON.stringify(before.skip) !== JSON.stringify(after.skip)) out["@skip"] = { pages: after.skip };
    return out;
  }
  function pos(idx, id) { const e = idx.get(id); return e ? [e[0].n, e[1]] : [Infinity, 0]; }

  function resolve(doc, idx) {
    const skip = new Set(doc.skip || []), list = [], problems = new Map();
    let last = null;
    for (const s of doc.sections) {
      const a = pos(idx, s.from), b = pos(idx, s.to);
      if (!idx.has(s.from) || !idx.has(s.to)) { problems.set(s.id, "its first or last word is not in the book"); continue; }
      if (cmp(a, b) > 0) { problems.set(s.id, "ends before it starts"); continue; }
      if (last && cmp(a, last.b) <= 0) problems.set(s.id, `overlaps ${last.id}`);
      last = { ...s, a, b };
      list.push(last);
    }
    const has = (s, p) => !skip.has(p[0]) && cmp(s.a, p) <= 0 && cmp(p, s.b) <= 0;
    return { list, problems, skip, has, find: p => list.find(s => has(s, p)) || null };
  }
  const deva = s => String(s).replace(/\d/g, d => "०१२३४५६७८९"[d]);

  const api = { SCHEMA, SUFFIX, merge, diff, resolve, pos, cmp, clean, deva };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LipiSections = api;
})(typeof self !== "undefined" ? self : this);
