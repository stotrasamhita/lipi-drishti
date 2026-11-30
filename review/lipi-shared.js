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

  async function create(cfg) {
    if (root.LIPI_SHARED_API) return root.LIPI_SHARED_API(cfg);   // tests
    if (!root.supabase) await loadScript(SUPABASE_JS);
    const sb = root.supabase.createClient(cfg.supabaseUrl, cfg.supabaseAnonKey, {
      auth: { persistSession: true, detectSessionInUrl: true },
    });
    const storageBase = `${cfg.supabaseUrl}/storage/v1/object/public/books/`;
    const userOf = s => s && s.user ? (s.user.user_metadata.user_name || s.user.user_metadata.preferred_username || s.user.email) : null;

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
        return data;
      },
      async user() {
        const { data } = await sb.auth.getSession();
        const name = userOf(data.session);
        if (!name) return null;
        const { data: rows } = await sb.from("reviewers").select("github,role").ilike("github", name);
        return { name, role: rows && rows.length ? rows[0].role : null };
      },
      onAuth(cb) { sb.auth.onAuthStateChange(() => cb()); },
      signIn() { return sb.auth.signInWithOAuth({ provider: "github", options: { redirectTo: location.href } }); },
      signOut() { return sb.auth.signOut(); },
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

  root.LipiShared = { create };
})(typeof self !== "undefined" ? self : this);
