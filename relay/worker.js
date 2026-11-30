// lipi-relay: a Cloudflare Worker in front of the Supabase project, for networks that block
// *.supabase.co (several Indian ISPs, 2025-). docs/COLLABORATE.md, "If supabase.co is blocked".
//
// - Every request is forwarded to the project: database (/rest/v1), storage (/storage/v1),
//   live updates (/realtime/v1, WebSocket) and the rest.
// - GitHub sign-in runs here, because Supabase's own sign-in sends the browser to supabase.co:
//     /lipi/login?return=URL   -> github.com (callback: this worker's /lipi/callback)
//     /lipi/callback           -> exchanges the code, reads the GitHub username and returns to URL with
//                                 #lipi_token=<JWT>, signed with the project's JWT secret, which the
//                                 database accepts: role "authenticated", user_metadata.user_name = the
//                                 GitHub username (what supabase/schema.sql's rules check).
//
// Settings (wrangler.toml [vars]): SUPABASE_URL, ALLOWED_ORIGINS (comma-separated origins the sign-in
// may return to). Secrets (`npx wrangler secret put NAME`): GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET,
// SUPABASE_JWT_SECRET (Project Settings -> JWT Keys -> legacy JWT secret).

const TOKEN_DAYS = 7;
const enc = new TextEncoder();

function b64url(bytes) {
  let s = "";
  for (const b of new Uint8Array(bytes)) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function b64urlJSON(obj) { return b64url(enc.encode(JSON.stringify(obj))); }
function unb64url(s) {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  return Uint8Array.from(atob(s), c => c.charCodeAt(0));
}

async function hmac(secret, data) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(data)));
}

export async function signJWT(payload, secret) {
  const head = b64urlJSON({ alg: "HS256", typ: "JWT" });
  const body = b64urlJSON(payload);
  return `${head}.${body}.${b64url(await hmac(secret, `${head}.${body}`))}`;
}

// a stable UUID for a GitHub account (the database's auth.uid() expects a UUID)
export async function userUUID(githubId) {
  const h = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(`lipi-github:${githubId}`)));
  h[6] = (h[6] & 0x0f) | 0x50; h[8] = (h[8] & 0x3f) | 0x80;
  const x = [...h.slice(0, 16)].map(b => b.toString(16).padStart(2, "0")).join("");
  return `${x.slice(0, 8)}-${x.slice(8, 12)}-${x.slice(12, 16)}-${x.slice(16, 20)}-${x.slice(20, 32)}`;
}

// state = base64url({r: return URL, t: time, n: nonce}).signature : nothing can forge a return address
export async function makeState(ret, secret, now = Date.now()) {
  const body = b64urlJSON({ r: ret, t: now, n: b64url(crypto.getRandomValues(new Uint8Array(12))) });
  return `${body}.${b64url(await hmac(secret, "state:" + body))}`;
}
export async function readState(state, secret, now = Date.now()) {
  const [body, sig] = String(state || "").split(".");
  if (!body || !sig || b64url(await hmac(secret, "state:" + body)) !== sig) throw new Error("bad state");
  const s = JSON.parse(new TextDecoder().decode(unb64url(body)));
  if (now - s.t > 15 * 60 * 1000) throw new Error("sign-in took too long; try again");
  return s.r;
}

function allowed(ret, env) {
  try {
    const origin = new URL(ret).origin;
    return (env.ALLOWED_ORIGINS || "").split(",").map(s => s.trim()).filter(Boolean).includes(origin);
  } catch (e) { return false; }
}

function page(msg, status = 400) {
  return new Response(`<!doctype html><meta charset="utf-8"><title>lipi sign-in</title><p style="font:16px sans-serif;margin:2em">${msg}</p>`,
    { status, headers: { "content-type": "text/html; charset=utf-8" } });
}

async function login(url, env) {
  const ret = url.searchParams.get("return") || "";
  if (!allowed(ret, env)) return page("This page may not use this sign-in (not in ALLOWED_ORIGINS).", 403);
  const gh = new URL("https://github.com/login/oauth/authorize");
  gh.searchParams.set("client_id", env.GITHUB_CLIENT_ID);
  gh.searchParams.set("redirect_uri", `${url.origin}/lipi/callback`);
  gh.searchParams.set("scope", "read:user");
  gh.searchParams.set("state", await makeState(ret, env.SUPABASE_JWT_SECRET));
  gh.searchParams.set("allow_signup", "true");
  return Response.redirect(gh.toString(), 302);
}

export async function mintFor(user, secret, now = Math.floor(Date.now() / 1000)) {
  return signJWT({
    aud: "authenticated", role: "authenticated", iss: "lipi-relay",
    sub: await userUUID(user.id), iat: now, exp: now + TOKEN_DAYS * 86400,
    app_metadata: { provider: "github", via: "lipi-relay" },
    user_metadata: { user_name: user.login, github_id: user.id, avatar_url: user.avatar_url },
  }, secret);
}

async function callback(url, env) {
  let ret;
  try { ret = await readState(url.searchParams.get("state"), env.SUPABASE_JWT_SECRET); }
  catch (e) { return page(`Sign-in failed: ${e.message}.`); }
  if (!allowed(ret, env)) return page("Not an allowed return address.", 403);
  const code = url.searchParams.get("code");
  if (!code) return page("GitHub did not sign you in (no code).");
  const tok = await fetch("https://github.com/login/oauth/access_token", {
    method: "POST",
    headers: { accept: "application/json", "content-type": "application/json" },
    body: JSON.stringify({ client_id: env.GITHUB_CLIENT_ID, client_secret: env.GITHUB_CLIENT_SECRET, code,
                           redirect_uri: `${url.origin}/lipi/callback` }),
  }).then(r => r.json());
  if (!tok.access_token) return page(`GitHub sign-in failed: ${tok.error_description || tok.error || "no token"}.`);
  const user = await fetch("https://api.github.com/user", {
    headers: { authorization: `Bearer ${tok.access_token}`, accept: "application/vnd.github+json", "user-agent": "lipi-relay" },
  }).then(r => r.json());
  if (!user.login) return page("Could not read your GitHub username.");
  const jwt = await mintFor(user, env.SUPABASE_JWT_SECRET);
  const back = new URL(ret);
  back.hash = `lipi_token=${jwt}`;
  return Response.redirect(back.toString(), 302);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/lipi/login") return login(url, env);
    if (url.pathname === "/lipi/callback") return callback(url, env);
    if (url.pathname === "/lipi/ping") return new Response("lipi-relay ok", { headers: { "access-control-allow-origin": "*" } });
    // everything else: to the Supabase project, unchanged (WebSocket upgrades included)
    const target = new URL(env.SUPABASE_URL);
    url.protocol = target.protocol; url.hostname = target.hostname; url.port = target.port;
    return fetch(new Request(url.toString(), req));
  },
};
