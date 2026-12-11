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

// ---- media (preview videos, thumbnails) kept in D1 as 512 KB chunks: no extra Cloudflare product needed
const MEDIA_RE = /^content\/[\w\-.]+\/(renders|thumbnails)\/[\w\-.]+\.(mp4|jpg|png)$/;
async function mediaSig(env, name, e) { return hmac(env.OWNER_PASSWORD, "media:" + name + ":" + e); }
async function signedOk(env, url, name) {
  const e = +url.searchParams.get("e"), s = url.searchParams.get("s") || "";
  return e * 1000 > Date.now() && s === await mediaSig(env, name, e);
}
function bytes(d) { return d instanceof ArrayBuffer ? new Uint8Array(d) : ArrayBuffer.isView(d) ? new Uint8Array(d.buffer, d.byteOffset, d.byteLength) : Uint8Array.from(d); }
async function serveMedia(req, env, name) {
  const m = await env.DB.prepare("SELECT type,size,chunk,parts FROM media WHERE name=?").bind(name).first();
  if (!m) return json({ error: "not found" }, 404);
  const MAX = 1048576;   // at most 1 MB per response: browsers ask again for the rest (keeps Worker CPU low)
  let start = 0, end = m.size - 1, partial = false;
  const r = (req.headers.get("range") || "").match(/bytes=(\d*)-(\d*)/);
  if (r) { partial = true; if (r[1] === "") { start = Math.max(0, m.size - +r[2]); } else { start = +r[1]; if (r[2] !== "") end = Math.min(+r[2], m.size - 1); } }
  if (start >= m.size) return new Response(null, { status: 416, headers: { "content-range": `bytes */${m.size}` } });
  if (partial || m.size > MAX) { end = Math.min(end, start + MAX - 1); partial = true; }
  const a = Math.floor(start / m.chunk), b = Math.floor(end / m.chunk);
  const rows = (await env.DB.prepare("SELECT idx,data FROM media_chunks WHERE name=? AND idx BETWEEN ? AND ? ORDER BY idx").bind(name, a, b).all()).results;
  const out = new Uint8Array(end - start + 1); let pos = 0;
  for (const row of rows) {
    const d = bytes(row.data), base = row.idx * m.chunk;
    const from = Math.max(start, base) - base, to = Math.min(end + 1, base + d.length) - base;
    if (to > from) { out.set(d.subarray(from, to), pos); pos += to - from; }
  }
  const h = { "content-type": m.type, "accept-ranges": "bytes", "content-length": String(out.length), "cache-control": "private, max-age=3600" };
  if (partial) h["content-range"] = `bytes ${start}-${end}/${m.size}`;
  return new Response(out, { status: partial ? 206 : 200, headers: h });
}
function playerPage(name, qs, title) {
  const esc = t => String(t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  return `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>${esc(title)}</title>
<body style="margin:0;background:#121212;color:#F6F3EC;font-family:system-ui,sans-serif"><div style="max-width:960px;margin:0 auto;padding:16px">
<p style="margin:0 0 10px;font-size:14px;color:#bdb7ad">Brand Chapter One · ตัวอย่างก่อนเผยแพร่ (ลิงก์ส่วนตัว)</p><h1 style="font-size:20px;margin:0 0 12px">${esc(title)}</h1>
<video controls playsinline preload="metadata" style="width:100%;background:#000;border-radius:4px" src="/m/${esc(name)}?${esc(qs)}"></video>
<p style="font-size:14px;color:#bdb7ad">ดูจบแล้ว กลับไปที่อีเมล แล้วตอบว่า <b style="color:#FF5100">อนุมัติ</b> หรือ <b>ไม่อนุมัติ ตามด้วยเหตุผล</b></p></div>`;
}
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const httpUrl = u => /^https:\/\/[^\s"<>]+$/.test(u || "") ? u : "";
function creditsPage(id, credits) {
  const rows = Object.entries(credits).sort().map(([scene, c]) => {
    const title = esc(String(c.file || "").replace(/^File:/, "").replace(/\.[a-z]+$/i, ""));
    const m = String(c.license || "").match(/^CC (BY(?:-SA|-NC|-ND|-NC-SA|-NC-ND)?) (\d\.\d)$/i);
    const src = httpUrl(c.page), lic = httpUrl(c.license_url) || (m ? `https://creativecommons.org/licenses/${m[1].toLowerCase()}/${m[2]}` : "");
    return `<li><b>${src ? `<a href="${esc(src)}">${title}</a>` : title}</b><br>` +
      `${c.artist ? "by " + esc(c.artist) + " · " : ""}Wikimedia Commons · ` +
      `${lic ? `<a href="${esc(lic)}">${esc(c.license)}</a>` : esc(c.license || "licence on source page")}` +
      `${c.modified ? " · " + esc(c.modified) : " · cropped and resized for video"} <small>(scene ${esc(scene)})</small></li>`;
  }).join("");
  return `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Photo credits · ${id} · Brand Chapter One</title>` +
    `<body style="font-family:system-ui;max-width:720px;margin:0 auto;padding:24px;line-height:1.5;color:#121212;background:#F6F3EC">` +
    `<h2 style="margin-top:0">Photo credits · ${id}</h2><p>Photos used in this Brand Chapter One video, with title, author, source and licence. Graphics, music and the AI narration are made by the channel.</p>` +
    `<ol>${rows}</ol><p style="color:#666;font-size:14px">Brand Chapter One is not affiliated with the brands featured.</p>`;
}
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
    if (p.startsWith("/api/sync/media/")) {   // PUT ?i=N chunk bytes, POST ?done=1 {type,size,chunk,parts}
      if (!(await isSync(req, env))) return json({ error: "unauthorized" }, 401);
      const name = decodeURIComponent(p.slice(16));
      if (!MEDIA_RE.test(name)) return json({ error: "bad name" }, 400);
      if (req.method === "DELETE") {   // cleanup after a clip has been live for 7 days, or an old version
        await env.DB.prepare("DELETE FROM media_chunks WHERE name=?").bind(name).run();
        await env.DB.prepare("DELETE FROM media WHERE name=?").bind(name).run();
        return json({ ok: true });
      }
      if (req.method === "PUT") {
        await env.DB.prepare("INSERT OR REPLACE INTO media_chunks(name,idx,data) VALUES(?,?,?)").bind(name, +url.searchParams.get("i"), await req.arrayBuffer()).run();
        return json({ ok: true });
      }
      const m = await req.json();
      await env.DB.prepare("DELETE FROM media_chunks WHERE name=? AND idx>=?").bind(name, m.parts).run();
      await env.DB.prepare("INSERT OR REPLACE INTO media(name,type,size,chunk,parts,at) VALUES(?,?,?,?,?,datetime('now'))").bind(name, m.type, m.size, m.chunk, m.parts).run();
      return json({ ok: true });
    }
    if (p.startsWith("/v/") || p.startsWith("/m/")) {   // signed links from the approval email: no login needed until they expire
      const name = decodeURIComponent(p.slice(3));
      if (!MEDIA_RE.test(name)) return json({ error: "bad name" }, 400);
      if (!(await signedOk(env, url, name)) && !(await isOwner(req, env))) return new Response("ลิงก์หมดอายุหรือไม่ถูกต้อง เปิดดูได้จากออฟฟิศ", { status: 403, headers: { "content-type": "text/plain; charset=utf-8" } });
      if (p.startsWith("/m/")) return serveMedia(req, env, name);
      return new Response(playerPage(name, url.search.slice(1), url.searchParams.get("t") || name.split("/").pop()), { headers: { "content-type": "text/html; charset=utf-8", "referrer-policy": "no-referrer" } });
    }
    if (p === "/manifest.webmanifest" || p === "/icon.png") {
      if (p === "/icon.png") return new Response(Uint8Array.from(atob(ICON), c => c.charCodeAt(0)), { headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" } });
      if (false) { const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/contents/brand/logo.png`, { headers: { authorization: "Bearer " + env.GH_READ_TOKEN, accept: "application/vnd.github.raw", "user-agent": "bco-office" } }); return new Response(r.body, { headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" } }); }
      if (p === "/manifest.webmanifest") return new Response(JSON.stringify({ name: "Brand Chapter One Office", short_name: "BCO Office", start_url: "/", display: "standalone", background_color: "#F6F3EC", theme_color: "#121212", icons: [{ src: "/icon.png", sizes: "512x512", type: "image/png" }] }), { headers: { "content-type": "application/manifest+json" } });
    }
    if (p === "/about" || p === "/privacy") {   // public: Google OAuth consent screen needs a home page and privacy policy
      return new Response(PRIVACY_PAGE, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=86400" } });
    }
    if (p.startsWith("/credits/")) {   // public photo-credits page (TASL), linked once from each video description
      const id = p.slice(9);
      if (!/^BCO-\d{3}$/.test(id)) return new Response("not found", { status: 404 });
      const row = await env.DB.prepare("SELECT v FROM kv WHERE k='state'").first();   // synced by every control run
      const credits = row && (JSON.parse(row.v).public_credits || {})[id];
      if (!credits || !Object.keys(credits).length) return new Response("not found", { status: 404 });
      return new Response(creditsPage(id, credits), { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=3600" } });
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
    if (p.startsWith("/files/") && MEDIA_RE.test(p.slice(7)) && await env.DB.prepare("SELECT 1 FROM media WHERE name=?").bind(p.slice(7)).first()) return serveMedia(req, env, p.slice(7));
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

const PRIVACY_PAGE = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Brand Chapter One: about and privacy</title>
<body style="font-family:system-ui;max-width:680px;margin:40px auto;padding:0 20px;line-height:1.6;color:#121212;background:#F6F3EC">
<h1>Brand Chapter One</h1>
<p>Brand Chapter One is a YouTube and Facebook channel of short documentaries about how well-known brands began.
This site and its tools are used only by the channel's owner to produce and publish the channel's own videos.</p>
<h2>Privacy policy</h2>
<p>The tools sign in with Google and Facebook only to the channel owner's own accounts. They use that access to upload the channel's own videos,
set their titles, descriptions, thumbnails and schedule, and read the channel's own view statistics.</p>
<p>They do not collect, store or share any data about viewers or any other person. Access tokens are kept as encrypted secrets
in the owner's private repository and are never published or sold. The owner can revoke access at any time in their Google or Facebook account settings.</p>
<p>Questions can be sent through the Brand Chapter One YouTube channel or Facebook page.</p>
<hr><p lang="th">นโยบายความเป็นส่วนตัว: เครื่องมือนี้ใช้เฉพาะบัญชีของเจ้าของช่องเพื่อลงคลิปและอ่านสถิติของช่องเอง ไม่เก็บหรือแบ่งปันข้อมูลของผู้ชมหรือบุคคลอื่น</p>
</body></html>`;
