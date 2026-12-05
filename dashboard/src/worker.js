// Brand Chapter One Studio dashboard: Cloudflare Worker + D1 (free plan).
// Owner logs in with a password -> HMAC-signed cookie. GitHub Actions syncs
// state and pulls owner commands with SYNC_TOKEN. Files (thumbnails, previews)
// are proxied from the private GitHub repo with a read token.
import PAGE from "./index.html";
import ICON from "./icon.js";

const enc = new TextEncoder();
async function hmac(secret, msg) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(msg));
  return [...new Uint8Array(sig)].map(b => b.toString(16).padStart(2, "0")).join("");
}
function json(o, status = 200) { return new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json; charset=utf-8" } }); }
function cookie(req, name) { const m = (req.headers.get("cookie") || "").match(new RegExp(name + "=([^;]+)")); return m && m[1]; }
async function isOwner(req, env) {
  const c = cookie(req, "bco"); if (!c) return false;
  const [exp, sig] = c.split("."); if (+exp < Date.now()) return false;
  return sig === await hmac(env.OWNER_PASSWORD, "owner:" + exp);
}
// Machine token: SYNC_TOKEN if set, otherwise derived from OWNER_PASSWORD so the owner only manages one secret.
async function syncToken(env) { return env.SYNC_TOKEN || (env.OWNER_PASSWORD ? await hmac(env.OWNER_PASSWORD, "bco-sync") : null); }
async function isSync(req, env) { const t = await syncToken(env); return !!t && req.headers.get("authorization") === "Bearer " + t; }
const LOGIN = `<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><body style="font-family:system-ui;background:#F6F3EC;display:grid;place-items:center;height:100vh;margin:0"><form method=post style="background:#fff;border:1.5px solid #121212;padding:24px;border-radius:4px;width:280px"><h3 style="margin-top:0">Brand Chapter One Studio</h3><p style="margin:0 0 10px;color:#666;font-size:14px">ใส่ครั้งเดียวต่อเครื่อง ระบบจะจำไว้ 1 ปี</p><input name=p type=password autocomplete=current-password placeholder="รหัสผ่าน" style="width:100%;padding:12px;font-size:16px"><button style="margin-top:12px;width:100%;padding:12px;background:#FF5100;color:#fff;border:0;font-size:16px">เข้าสู่ระบบ</button></form>`;

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const p = url.pathname;
    if (!env.OWNER_PASSWORD && !p.startsWith("/api/sync")) return new Response("<meta name=viewport content='width=device-width'><p style='font-family:system-ui;padding:24px'>ออฟฟิศพร้อมแล้ว แต่ยังไม่ได้ตั้ง OWNER_PASSWORD ใน GitHub Secrets</p>", { status: 503, headers: { "content-type": "text/html; charset=utf-8" } });
    if (p === "/login") {
      if (req.method === "POST") {
        const f = await req.formData();
        if (f.get("p") !== env.OWNER_PASSWORD) return new Response(LOGIN, { status: 401, headers: { "content-type": "text/html; charset=utf-8" } });
        const exp = Date.now() + 365 * 864e5;
        return new Response(null, { status: 302, headers: { location: "/", "set-cookie": `bco=${exp}.${await hmac(env.OWNER_PASSWORD, "owner:" + exp)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=31536000` } });
      }
      return new Response(LOGIN, { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    // ---- machine endpoints (GitHub Actions)
    if (p === "/api/sync/state" && req.method === "POST") {
      if (!(await isSync(req, env))) return json({ error: "unauthorized" }, 401);
      await env.DB.prepare("INSERT INTO kv(k,v,updated_at) VALUES('state',?,datetime('now')) ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated_at=excluded.updated_at").bind(await req.text()).run();
      return json({ ok: true });
    }
    if (p === "/api/sync/commands") {
      if (!(await isSync(req, env))) return json({ error: "unauthorized" }, 401);
      if (req.method === "GET") {
        const r = await env.DB.prepare("SELECT id, body FROM commands WHERE status='pending' ORDER BY created_at").all();
        return json(r.results.map(x => ({ id: x.id, ...JSON.parse(x.body) })));
      }
      const results = await req.json();   // [{id, ok, ...}]
      for (const r of results) await env.DB.prepare("UPDATE commands SET status=?, result=?, done_at=datetime('now') WHERE id=?").bind(r.ok ? "done" : "failed", JSON.stringify(r), r.id).run();
      return json({ ok: true });
    }
    if (p === "/manifest.webmanifest" || p === "/icon.png") {
      if (p === "/icon.png") return new Response(Uint8Array.from(atob(ICON), c => c.charCodeAt(0)), { headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" } });
      if (false) { const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/contents/brand/logo.png`, { headers: { authorization: "Bearer " + env.GH_READ_TOKEN, accept: "application/vnd.github.raw", "user-agent": "bco-office" } }); return new Response(r.body, { headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" } }); }
      if (p === "/manifest.webmanifest") return new Response(JSON.stringify({ name: "Brand Chapter One Office", short_name: "BCO Office", start_url: "/", display: "standalone", background_color: "#F6F3EC", theme_color: "#121212", icons: [{ src: "/icon.png", sizes: "512x512", type: "image/png" }] }), { headers: { "content-type": "application/manifest+json" } });
    }
    // ---- owner endpoints
    if (!(await isOwner(req, env))) return p.startsWith("/api") ? json({ error: "login" }, 401) : Response.redirect(url.origin + "/login", 302);
    if (p === "/" || p === "/index.html") {
      const exp = Date.now() + 365 * 864e5;
      return new Response(PAGE.replaceAll("__LOGO__", "/icon.png"), { headers: { "content-type": "text/html; charset=utf-8",
        "set-cookie": `bco=${exp}.${await hmac(env.OWNER_PASSWORD, "owner:" + exp)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=31536000` } });
    }
    if (p === "/api/state") {
      const r = await env.DB.prepare("SELECT v FROM kv WHERE k='state'").first();
      return new Response(r ? r.v : "{}", { headers: { "content-type": "application/json; charset=utf-8" } });
    }
    if (p === "/api/commands" && req.method === "POST") {
      const body = await req.json();
      const allowed = ["auto-publish", "pause", "resume", "send-back", "exception", "approve-publish"];
      if (!allowed.includes(body.action)) return json({ ok: false, error: "unknown action" }, 400);
      const id = crypto.randomUUID();
      await env.DB.prepare("INSERT INTO commands(id, body, created_at) VALUES(?,?,datetime('now'))").bind(id, JSON.stringify({ ...body, by: "owner" })).run();
      if (env.GH_DISPATCH_TOKEN) {   // run the control workflow now instead of waiting for its schedule
        await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/control.yml/dispatches`, {
          method: "POST", headers: { authorization: "Bearer " + env.GH_DISPATCH_TOKEN, "user-agent": "bco-dashboard", accept: "application/vnd.github+json" },
          body: JSON.stringify({ ref: "main" }) });
      }
      return json({ ok: true, id });
    }
    if (p.startsWith("/files/") && env.GH_READ_TOKEN) {   // thumbnails / preview videos from the private repo
      const path = p.slice(7);
      if (!/^(content|brand)\/[\w\-./]+$/.test(path) || path.includes("..")) return json({ error: "bad path" }, 400);
      const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/contents/${path}`, {
        headers: { authorization: "Bearer " + env.GH_READ_TOKEN, accept: "application/vnd.github.raw", "user-agent": "bco-dashboard" } });
      return new Response(r.body, { status: r.status, headers: { "content-type": r.headers.get("content-type") || "application/octet-stream", "cache-control": "private, max-age=300" } });
    }
    return json({ error: "not found" }, 404);
  },
};
