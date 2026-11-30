// Shared review (docs/COLLABORATE.md). Both values are public by design: the database's row-level
// security decides who may write. Leave them empty to use the page without a shared store.
window.LIPI_CONFIG = {
  supabaseUrl: "",       // e.g. "https://abcdefghijkl.supabase.co"
  supabaseAnonKey: "",   // the project's anon (public) key
  relayUrl: "",          // if *.supabase.co is blocked: the lipi-relay worker, e.g. "https://lipi-relay.NAME.workers.dev"
};
