"""relay/worker.js (Cloudflare Worker): token signing and sign-in state, run under node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

WORKER = Path(__file__).resolve().parent.parent / "relay" / "worker.js"

JS = r"""
import * as w from %s;
import { createHmac } from "node:crypto";
const out = {};
const secret = "super-secret-jwt-key";
const jwt = await w.mintFor({ id: 12345, login: "karthikraman", avatar_url: "x" }, secret, 1700000000);
const [h, b, s] = jwt.split(".");
out.verifies = createHmac("sha256", secret).update(h + "." + b).digest("base64url") === s;
out.wrongSecret = createHmac("sha256", "other").update(h + "." + b).digest("base64url") === s;
out.payload = JSON.parse(Buffer.from(b, "base64url").toString());
out.uuid = await w.userUUID(12345);
out.uuidAgain = await w.userUUID(12345);
const st = await w.makeState("https://stotrasamhita.github.io/lipi-drishti/?book=x", secret, 1000);
out.stateBack = await w.readState(st, secret, 2000);
try { await w.readState(st.slice(0, -2) + "AA", secret, 2000); out.tampered = "accepted"; } catch (e) { out.tampered = e.message; }
try { await w.readState(st, secret, 1000 + 16 * 60 * 1000); out.late = "accepted"; } catch (e) { out.late = e.message; }
const env = { ALLOWED_ORIGINS: "https://stotrasamhita.github.io", GITHUB_CLIENT_ID: "cid", SUPABASE_JWT_SECRET: secret, SUPABASE_URL: "https://p.supabase.co" };
const bad = await w.default.fetch(new Request("https://relay.dev/lipi/login?return=https://evil.example/"), env);
out.evil = bad.status;
const good = await w.default.fetch(new Request("https://relay.dev/lipi/login?return=" + encodeURIComponent("https://stotrasamhita.github.io/lipi-drishti/?book=x")), env);
const loc = new URL(good.headers.get("location"));
out.redirect = [good.status, loc.host, loc.searchParams.get("redirect_uri"), loc.searchParams.get("client_id")];
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_worker_tokens_and_state(tmp_path):
    script = tmp_path / "t.mjs"
    script.write_text(JS % json.dumps(WORKER.as_uri()))
    out = json.loads(subprocess.run(["node", str(script)], capture_output=True, text=True, check=True).stdout)
    assert out["verifies"] and not out["wrongSecret"]
    p = out["payload"]
    assert p["role"] == "authenticated" and p["aud"] == "authenticated"
    assert p["user_metadata"]["user_name"] == "karthikraman" and p["exp"] - p["iat"] == 7 * 86400
    assert p["sub"] == out["uuid"] == out["uuidAgain"]
    assert len(out["uuid"]) == 36 and out["uuid"][14] == "5"
    assert out["stateBack"] == "https://stotrasamhita.github.io/lipi-drishti/?book=x"
    assert out["tampered"] == "bad state" and "too long" in out["late"]
    assert out["evil"] == 403
    assert out["redirect"] == [302, "github.com", "https://relay.dev/lipi/callback", "cid"]
