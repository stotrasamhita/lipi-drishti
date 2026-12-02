// Shared review (docs/COLLABORATE.md). Both values are public by design: the database's row-level
// security decides who may write. Leave them empty to use the page without a shared store.
window.LIPI_CONFIG = {
  supabaseUrl: "https://nvdltvkvwthyyaytaenn.supabase.co",
  supabaseAnonKey: "sb_publishable_VzSh4-TKwZYV43CpcqPiEw_YFTYGDx3",   // public by design
  relayUrl: "https://lipi-relay.stotrasamhita.workers.dev",   // *.supabase.co is blocked by some Indian ISPs
};
