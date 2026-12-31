// lipi-shared.js: the shared (Supabase) store behind the review page.
// The page talks only to the small API below, so tests can replace it (window.LIPI_SHARED_API).
(function (root) {
  "use strict";
  const SUPABASE_JS = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js";

  function loadScript(src) {
    return new Promise((ok, bad) => {
      const s = document.createElement("script");
      s.src = src; s.onload = ok; s.onerror = () => bad(new Error("could not load " + src));
      document.head.appendChild(s);
    });
  }

  const TOKEN_KEY = "lipi-drishti:relay-token";

  function decodeJWT(t) {
    try {
      const b = t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      return JSON.parse(decodeURIComponent(escape(atob(b + "===".slice((b.length + 3) % 4)))));
    } catch (e) { return null; }
  }

  // relay mode: the token the relay's GitHub sign-in put in the URL (#lipi_token=...), kept in this browser
  function relayToken() {
    const m = location.hash.match(/lipi_token=([^&]+)/);
    if (m) {
      try { localStorage.setItem(TOKEN_KEY, m[1]); } catch (e) {}
      history.replaceState(null, "", location.pathname + location.search);
    }
    let t = null;
    try { t = localStorage.getItem(TOKEN_KEY); } catch (e) {}
    const p = t && decodeJWT(t);
    if (!p || !p.exp || p.exp * 1000 < Date.now() + 60000) {
      try { localStorage.removeItem(TOKEN_KEY); } catch (e) {}
      return null;
    }
    return t;
  }

  async function create(cfg) {
    if (root.LIPI_SHARED_API) return root.LIPI_SHARED_API(cfg);   // tests
    if (!root.supabase) await loadScript(SUPABASE_JS);
    const relay = (cfg.relayUrl || "").replace(/\/+$/, "");
    const base = relay || cfg.supabaseUrl;
    let sb, token = null;
    if (relay) {
      token = relayToken();
      sb = root.supabase.createClient(base, cfg.supabaseAnonKey, { accessToken: async () => token });
      if (token) sb.realtime.setAuth(token);
    } else {
      sb = root.supabase.createClient(base, cfg.supabaseAnonKey, { auth: { persistSession: true, detectSessionInUrl: true } });
    }
    const storageBase = `${base}/storage/v1/object/public/books/`;
    const userOf = s => s && s.user ? (s.user.user_metadata.user_name || s.user.user_metadata.preferred_username || s.user.email) : null;
    const currentName = async () => {
      if (relay) { const p = token && decodeJWT(token); return p ? p.user_metadata.user_name : null; }
      const { data } = await sb.auth.getSession();
      return userOf(data.session);
    };

    async function all(query) {
      const out = [];
      for (let from = 0; ; from += 1000) {
        const { data, error } = await query().range(from, from + 999);
        if (error) throw new Error(error.message);
        out.push(...data);
        if (data.length < 1000) return out;
      }
    }

    return {
      bookBase: id => storageBase + encodeURIComponent(id) + "/",
      async books() {
        const { data, error } = await sb.from("books").select("id,title,created_at").order("created_at");
        if (error) throw new Error(error.message);
        return data.filter(b => !b.id.includes("~"));   // "ID~sections": edits to a book's sections
      },
      async user() {
        const name = await currentName();
        if (!name) return null;
        const { data: rows } = await sb.from("reviewers").select("github,role").ilike("github", name);
        return { name, role: rows && rows.length ? rows[0].role : null };
      },
      onAuth(cb) { if (!relay) sb.auth.onAuthStateChange(() => cb()); },
      signIn() {
        if (relay) { location.href = `${relay}/lipi/login?return=${encodeURIComponent(location.origin + location.pathname + location.search)}`; return; }
        return sb.auth.signInWithOAuth({ provider: "github", options: { redirectTo: location.href } });
      },
      async signOut() {
        if (relay) { token = null; try { localStorage.removeItem(TOKEN_KEY); } catch (e) {} location.reload(); return; }
        return sb.auth.signOut();
      },
      async load(book) {
        const rows = await all(() => sb.from("decisions").select("key,doc,deleted,updated_by,updated_at").eq("book", book).order("key"));
        const declined = await all(() => sb.from("declined").select("key").eq("book", book).order("key"));
        return { rows, declined: declined.map(r => r.key) };
      },
      async upsert(book, docs) {          // docs: {key: doc}
        const rows = Object.entries(docs).map(([key, doc]) => ({ book, key, doc, deleted: false }));
        for (let i = 0; i < rows.length; i += 500) {
          const { error } = await sb.from("decisions").upsert(rows.slice(i, i + 500));
          if (error) throw new Error(error.message);
        }
      },
      async remove(book, keys) {          // soft delete, so everyone sees the undo
        const rows = keys.map(key => ({ book, key, doc: {}, deleted: true }));
        for (let i = 0; i < rows.length; i += 500) {
          const { error } = await sb.from("decisions").upsert(rows.slice(i, i + 500));
          if (error) throw new Error(error.message);
        }
      },
      async decline(book, keys) {
        if (!keys.length) return;
        const { error } = await sb.from("declined").upsert(keys.map(key => ({ book, key })), { ignoreDuplicates: true });
        if (error) throw new Error(error.message);
      },
      subscribe(book, onRow) {
        sb.channel("decisions:" + book)
          .on("postgres_changes", { event: "*", schema: "public", table: "decisions", filter: `book=eq.${book}` },
              p => p.new && onRow(p.new))
          .subscribe();
      },
    };
  }

  root.LipiShared = { create, decodeJWT };
})(typeof self !== "undefined" ? self : this);
