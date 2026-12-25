// The GOLIDE inbox (owner 2026-12-23): every golidee.com address in Studio, worked like Gmail.
//
// Receive: Cloudflare Email Routing hands every message for golidee.com to the Worker (hello@ by its rule, the rest by the
// catch-all). The addresses that exist are the rows of mail_boxes, so a new one is added in Studio; any other is refused.
// Store: conversations and text in D1; the message as it arrived, its html and its files in the private R2 bucket golide-mail.
// Send: Resend, always from the address the conversation belongs to. Cold email never goes through here (Resend forbids it).
import PostalMime from "./vendor/postal-mime/postal-mime.js";
import { EMAIL, brandShell, deliver, esc, filmCard, letterShell, MUTED } from "./mail.js";
import { labelThread, writeReply } from "./triage.js";

export const DOMAIN = "golidee.com";
const PAGE = 40, MAX_FILES = 20 * 1024 * 1024, TRASH_DAYS = 30;
const now = () => new Date().toISOString();
const clean = (v) => String(v ?? "").trim();
const low = (v) => clean(v).toLowerCase();
const parse = (v, d) => { try { return JSON.parse(v) ?? d; } catch { return d; } };
const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });

// name, what it is for, the name people see, look of what is sent from it
const BOXES = [
  ["hello", "Front desk", "GOLIDE", "brand"],
  ["esiah", "Esiah, founder", "Esiah Kapinga", "plain"],
  ["studio", "Client films and videos", "GOLIDE Studio", "plain"],
  ["support", "Help with accounts and downloads", "GOLIDE Support", "brand"],
  ["billing", "Payments and refunds", "GOLIDE Billing", "brand"],
  ["partners", "Sponsors, affiliates and tool listings", "GOLIDE Partners", "plain"],
  ["legal", "Terms, privacy and copyright", "GOLIDE Legal", "plain"],
  ["news", "The newsletter", "GOLIDE", "brand"],
  ["admin", "Company accounts and alerts", "GOLIDE Admin", "plain"],
];
// addresses every mail domain must answer (RFC 2142) land with admin
const ALSO = { postmaster: "admin", abuse: "admin", dmarc: "admin", security: "admin", privacy: "legal" };

export const MAIL_SCHEMA = [
  `CREATE TABLE IF NOT EXISTS inbox_threads (id TEXT PRIMARY KEY, platform TEXT NOT NULL, external_thread_id TEXT NOT NULL,
    account_id TEXT NOT NULL DEFAULT '', participant_ref TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open', last_message_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS inbox_messages (id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, external_message_id TEXT NOT NULL,
    direction TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS mail_boxes (name TEXT PRIMARY KEY, purpose TEXT NOT NULL DEFAULT '', display TEXT NOT NULL DEFAULT '',
    look TEXT NOT NULL DEFAULT 'plain', signature TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, position INTEGER NOT NULL DEFAULT 99)`,
  `CREATE TABLE IF NOT EXISTS mail_drafts (id TEXT PRIMARY KEY, thread_id TEXT NOT NULL DEFAULT '', mailbox TEXT NOT NULL DEFAULT 'hello',
    to_text TEXT NOT NULL DEFAULT '', cc_text TEXT NOT NULL DEFAULT '', bcc_text TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL DEFAULT '',
    html TEXT NOT NULL DEFAULT '', files_json TEXT NOT NULL DEFAULT '[]', state TEXT NOT NULL DEFAULT 'draft', send_at TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '', quote_id TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS mail_blocks (address TEXT PRIMARY KEY, at TEXT NOT NULL)`,
];
const COLUMNS = {
  inbox_threads: ["unread INTEGER NOT NULL DEFAULT 0", "label TEXT NOT NULL DEFAULT ''", "label_reason TEXT NOT NULL DEFAULT ''",
    "mailbox TEXT NOT NULL DEFAULT 'hello'", "sender_name TEXT NOT NULL DEFAULT ''", "starred INTEGER NOT NULL DEFAULT 0",
    "snippet TEXT NOT NULL DEFAULT ''", "msg_count INTEGER NOT NULL DEFAULT 0", "has_files INTEGER NOT NULL DEFAULT 0",
    "has_out INTEGER NOT NULL DEFAULT 0", "last_dir TEXT NOT NULL DEFAULT ''", "snooze_until TEXT NOT NULL DEFAULT ''", "unsubscribe TEXT NOT NULL DEFAULT ''"],
  inbox_messages: ["from_name TEXT NOT NULL DEFAULT ''", "from_email TEXT NOT NULL DEFAULT ''", "reply_to TEXT NOT NULL DEFAULT ''",
    "to_json TEXT NOT NULL DEFAULT '[]'", "cc_json TEXT NOT NULL DEFAULT '[]'", "bcc_json TEXT NOT NULL DEFAULT '[]'", "subject TEXT NOT NULL DEFAULT ''",
    "refs TEXT NOT NULL DEFAULT ''", "files_json TEXT NOT NULL DEFAULT '[]'", "has_html INTEGER NOT NULL DEFAULT 0", "bulk INTEGER NOT NULL DEFAULT 0"],
};

let ready = null;
export async function ensureMail(db) {
  if (ready === db) return;
  for (const sql of MAIL_SCHEMA) await db.prepare(sql).run();
  for (const [table, columns] of Object.entries(COLUMNS)) {
    const have = new Set(((await db.prepare(`PRAGMA table_info(${table})`).all()).results || []).map((c) => c.name));
    for (const column of columns) if (!have.has(column.split(" ")[0])) try { await db.prepare(`ALTER TABLE ${table} ADD COLUMN ${column}`).run(); } catch {}
  }
  await db.prepare(`CREATE INDEX IF NOT EXISTS idx_mail_place ON inbox_threads(status, mailbox, last_message_at)`).run();
  await db.prepare(`CREATE INDEX IF NOT EXISTS idx_mail_external ON inbox_messages(external_message_id)`).run();
  let i = 0;
  for (const [name, purpose, display, look] of BOXES)
    await db.prepare(`INSERT OR IGNORE INTO mail_boxes (name,purpose,display,look,position) VALUES (?,?,?,?,?)`).bind(name, purpose, display, look, i++).run();
  // conversations from before this inbox
  const old = (await db.prepare(`SELECT id FROM inbox_threads WHERE msg_count=0 LIMIT 200`).all()).results || [];
  for (const t of old) await refresh(db, t.id);
  ready = db;
}

// ---------------------------------------------------------------- addresses ---

export async function boxFor(db, address) {
  const [local, domain] = low(address).split("@");
  if (domain !== DOMAIN) return null;
  const name = local.split("+")[0];
  const row = await db.prepare(`SELECT * FROM mail_boxes WHERE name=? AND active=1`).bind(ALSO[name] || name).first();
  return row || null;
}
const boxAddress = (name) => `${name}@${DOMAIN}`;

/** "Ann <a@b.c>, d@e.f" to [{name,email}]; anything that is not an address is an error, never dropped quietly. */
export function people(text) {
  const out = [], seen = new Set();
  for (const part of String(text || "").match(/(?:"[^"]*"|<[^>]*>|[^,;\n])+/g) || []) {
    const item = part.trim();
    if (!item) continue;
    const angled = /^(.*?)<([^>]+)>$/.exec(item);
    const email = low(angled ? angled[2] : item);
    if (!EMAIL.test(email)) throw new Error(`"${item.slice(0, 80)}" is not an email address`);
    if (!seen.has(email)) { seen.add(email); out.push({ name: angled ? angled[1].trim().replace(/^"|"$/g, "") : "", email }); }
  }
  return out;
}
const list = (value) => (value || []).flatMap((a) => a.group ? a.group : [a]).filter((a) => a.address).map((a) => ({ name: clean(a.name), email: low(a.address) }));

// --------------------------------------------------------------------- html ---

const ALLOWED = new Set(["a", "b", "strong", "i", "em", "u", "s", "ul", "ol", "li", "p", "div", "br", "blockquote", "h2", "h3", "code", "pre"]);
/** What he writes in the composer, down to plain formatting: nothing else can leave as html. */
export function tidyHtml(html) {
  const open = [];
  let out = "";
  const source = String(html || "").replace(/<!--[\s\S]*?-->/g, "").replace(/<(script|style|title|template)\b[\s\S]*?<\/\1\s*>/gi, "");
  for (const token of source.match(/<\/?[a-zA-Z][^>]*>|[^<]+|</g) || []) {
    const tag = /^<(\/?)([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>$/.exec(token);
    if (!tag) { out += token.replace(/</g, "&lt;").replace(/>/g, "&gt;"); continue; }
    const name = tag[2].toLowerCase();
    if (!ALLOWED.has(name)) continue;
    if (name === "br") { out += "<br>"; continue; }
    if (tag[1]) {
      const at = open.lastIndexOf(name);
      if (at < 0) continue;
      while (open.length > at) out += `</${open.pop()}>`;
      continue;
    }
    let attrs = "";
    if (name === "a") {
      const href = /\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/i.exec(tag[3]);
      const url = clean(href?.[1] ?? href?.[2] ?? href?.[3]).replace(/&amp;/g, "&");
      if (!/^(https?:\/\/|mailto:)/i.test(url)) continue;
      attrs = ` href="${esc(url)}"`;
    }
    open.push(name);
    out += `<${name}${attrs}>`;
  }
  while (open.length) out += `</${open.pop()}>`;
  return out;
}

export function htmlText(html) {
  return String(html || "").replace(/<(script|style|title|head)\b[\s\S]*?<\/\1\s*>/gi, "").replace(/\r?\n/g, " ")
    .replace(/<a\b[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi, (_, url, label) => {
      const words = label.replace(/<[^>]+>/g, "").trim();
      return !words || words === url || !/^https?:/i.test(url) ? words : `${words} (${url})`; })
    .replace(/<li\b[^>]*>/gi, "\n- ").replace(/<br\s*\/?>/gi, "\n").replace(/<\/(p|h\d|ul|ol|blockquote|tr)>/gi, "\n\n").replace(/<\/div>/gi, "\n")
    .replace(/<[^>]+>/g, "").replace(/&nbsp;/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/&amp;/g, "&")
    .replace(/[ \t]+/g, " ").replace(/ ?\n ?/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}

/** The new words only: the quoted earlier conversation is left out of previews and labels. */
export function newText(text) {
  const out = [];
  const lines = String(text || "").replace(/\r/g, "").split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*On .+wrote:\s*$/.test(line) || (/^\s*On .{5,}/.test(line) && /wrote:\s*$/.test(lines[i + 1] || "")) || /^-{2,}\s*(Original|Forwarded) Message/i.test(line)
      || (/^From: .+/.test(line) && out.length && /^(Sent|Date|To|Subject): /m.test(lines.slice(i + 1, i + 4).join("\n")))) break;
    if (/^\s*>/.test(line)) continue;
    out.push(line);
  }
  return out.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

const PAGE_CSP = "default-src 'none'; img-src 'self' https: data:; style-src 'unsafe-inline' https:; font-src https: data:; form-action 'none'; base-uri 'none'; frame-ancestors 'self'; "
  + "sandbox allow-same-origin allow-popups allow-popups-to-escape-sandbox";
/** A received message as a page for the reader's frame: no scripts, forms or navigation; its own inline pictures wired in. */
export function framePage(html, id, files, pictures) {
  let page = String(html).replace(/<(script|noscript|iframe|object|embed|applet|frameset)\b[\s\S]*?<\/\1\s*>/gi, "")
    .replace(/<\/?(script|iframe|object|embed|applet|form|base|meta|link|frame)\b[^>]*>/gi, "")
    .replace(/\son[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, "").replace(/(href|src)\s*=\s*(["']?)\s*(javascript|vbscript):[^"'\s>]*/gi, "$1=$2#");
  files.forEach((f, i) => { if (f.cid) page = page.split(`cid:${f.cid}`).join(`/api/mail/file/${id}/${i}?show=1`); });
  const head = `<base target="_blank"><meta name="referrer" content="no-referrer"><style>html{color-scheme:light;background:#fff}body{margin:0;padding:16px;font:15px/1.55 Arial,Helvetica,sans-serif;color:#1b1d22;
overflow-wrap:break-word;overflow-x:auto}img{max-width:100%!important;height:auto}table{max-width:100%}pre{white-space:pre-wrap}a{color:#1a5fb4}
body:not(.show-quote) .gmail_quote,body:not(.show-quote) blockquote[type=cite],body:not(.show-quote) #divRplyFwdMsg,body:not(.show-quote) #divRplyFwdMsg~*{display:none}</style>`;
  const csp = pictures ? PAGE_CSP : PAGE_CSP.replace("img-src 'self' https: data:", "img-src 'self' data:");
  return new Response(`<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">${head}</head><body>${page}</body></html>`,
    { headers: { "content-type": "text/html; charset=utf-8", "content-security-policy": csp, "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "cache-control": "private, max-age=3600" } });
}

// ------------------------------------------------------------ conversations ---

const bare = (subject) => clean(subject).replace(/^((re|fwd?|aw|sv)\s*(\[\d+\])?\s*:\s*)+/i, "").toLowerCase();

/** The facts a list row shows, worked out from the messages. */
export async function refresh(db, id) {
  const rows = (await db.prepare(`SELECT direction,body,from_name,from_email,files_json,created_at FROM inbox_messages WHERE thread_id=? ORDER BY created_at ASC`).bind(id).all()).results || [];
  if (!rows.length) return;
  const last = rows[rows.length - 1], theirs = rows.filter((r) => r.direction === "inbound").pop();
  await db.prepare(`UPDATE inbox_threads SET snippet=?, msg_count=?, has_files=?, has_out=?, last_dir=?, last_message_at=?, sender_name=CASE WHEN ?<>'' THEN ? ELSE sender_name END, updated_at=? WHERE id=?`)
    .bind(newText(last.body).replace(/\s+/g, " ").slice(0, 180), rows.length, rows.some((r) => parse(r.files_json, []).some((f) => !f.inline)) ? 1 : 0,
      rows.some((r) => r.direction === "outbound") ? 1 : 0, last.direction, last.created_at, theirs?.from_name || "", theirs?.from_name || "", now(), id).run();
}

async function findThread(db, { box, who, subject, refs }) {
  if (refs.length) {
    const marks = refs.slice(-30);
    const hit = await db.prepare(`SELECT t.id FROM inbox_messages m JOIN inbox_threads t ON t.id=m.thread_id WHERE t.mailbox=? AND m.external_message_id IN (${marks.map(() => "?").join(",")}) ORDER BY m.created_at DESC LIMIT 1`)
      .bind(box, ...marks).first();
    if (hit) return hit.id;
  }
  // our own mail leaves with an id Resend's servers give it, so an answer to it is matched by person and subject
  const since = new Date(Date.now() - 120 * 86400e3).toISOString();
  const same = (await db.prepare(`SELECT id,subject,has_out FROM inbox_threads WHERE mailbox=? AND participant_ref=? AND last_message_at>? AND platform='email' ORDER BY last_message_at DESC LIMIT 25`).bind(box, who, since).all()).results || [];
  const reply = /^\s*(re|aw|sv)\s*(\[\d+\])?\s*:/i.test(subject) || refs.length > 0;
  return same.find((t) => reply && bare(t.subject) === bare(subject))?.id || "";
}

async function makeThread(db, { box, who, name, subject, status, unread }) {
  const id = crypto.randomUUID(), at = now();
  await db.prepare(`INSERT INTO inbox_threads (id,platform,external_thread_id,account_id,participant_ref,subject,status,last_message_at,created_at,updated_at,unread,mailbox,sender_name)
    VALUES (?,'email',?,?,?,?,?,?,?,?,?,?,?)`).bind(id, id, boxAddress(box), who, clean(subject) || "(no subject)", status, at, at, at, unread ? 1 : 0, box, clean(name)).run();
  return id;
}

async function addMessage(db, m) {
  await db.prepare(`INSERT INTO inbox_messages (id,thread_id,external_message_id,direction,body,created_at,from_name,from_email,reply_to,to_json,cc_json,bcc_json,subject,refs,files_json,has_html,bulk)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`).bind(m.id, m.thread, m.external || m.id, m.direction, String(m.body || "").slice(0, 200000), m.at || now(), clean(m.fromName), low(m.fromEmail),
    low(m.replyTo), JSON.stringify(m.to || []), JSON.stringify(m.cc || []), JSON.stringify(m.bcc || []), clean(m.subject), clean(m.refs), JSON.stringify(m.files || []), m.html ? 1 : 0, m.bulk ? 1 : 0).run();
  await refresh(db, m.thread);
}

/** A message that arrived another way (the contact panel on golidee.com). */
export async function recordInbound(db, address, subject, body, name = "", box = "hello") {
  await ensureMail(db);
  const who = low(address);
  let thread = await findThread(db, { box, who, subject: "Re: " + subject, refs: [] });
  if (thread) await db.prepare(`UPDATE inbox_threads SET status='open', unread=1 WHERE id=?`).bind(thread).run();
  else thread = await makeThread(db, { box, who, name, subject, status: "open", unread: true });
  await addMessage(db, { id: crypto.randomUUID(), thread, direction: "inbound", body: clean(body), fromName: name, fromEmail: who, replyTo: who, subject, to: [{ name: "", email: boxAddress(box) }] });
  return thread;
}

const fileName = (name, i) => clean(name).replace(/[\\/\u0000-\u001f"<>|:*?]+/g, "-").slice(0, 120) || `file-${i + 1}`;

export async function receiveMail(message, env) {
  const db = env.DB;
  await ensureMail(db);
  const box = await boxFor(db, message.to);
  if (!box) { message.setReject("550 5.1.1 This address does not exist at golidee.com"); return null; }
  const raw = await new Response(message.raw).arrayBuffer();
  let thread = null, failure = null;
  try { thread = await storeMail(env, box.name, message, raw); } catch (e) { failure = e; console.log(JSON.stringify({ mail: "store_failed", error: String(e).slice(0, 300) })); }
  if (thread) try { await labelThread(env, thread); } catch (e) { console.log(JSON.stringify({ triage: "failed", error: String(e).slice(0, 200) })); }
  let copied = false;
  if (env.EMAIL_FORWARD_TO) try { await message.forward(env.EMAIL_FORWARD_TO); copied = true; } catch (e) { console.log(JSON.stringify({ forward: "failed", error: String(e).slice(0, 200) })); }
  if (failure && !copied) throw failure;   // neither stored nor copied: the sender's server is told, and tries again
  return thread;
}

async function storeMail(env, box, message, raw) {
  const db = env.DB, id = crypto.randomUUID();
  let mail;
  try { mail = await PostalMime.parse(raw); }
  catch { mail = { subject: "", text: new TextDecoder().decode(raw).slice(0, 100000), headers: [], attachments: [] }; }
  const header = (name) => (mail.headers || []).find((h) => h.key === name)?.value || "";
  const from = list([mail.from || {}])[0] || { name: "", email: low(message.from) };   // the person, not the mail server's bounce address
  const answer = list(mail.replyTo)[0]?.email || from.email;
  const external = clean(mail.messageId);
  if (external) {   // a server that sends the same message twice
    const twice = await db.prepare(`SELECT t.id FROM inbox_messages m JOIN inbox_threads t ON t.id=m.thread_id WHERE m.external_message_id=? AND m.direction='inbound' AND t.mailbox=? LIMIT 1`).bind(external, box).first();
    if (twice) return null;
  }
  const refs = [...new Set(`${mail.references || ""} ${mail.inReplyTo || ""}`.match(/<[^<>\s]+>/g) || [])];
  const files = [];
  for (const [i, a] of (mail.attachments || []).entries()) {
    const bytes = typeof a.content === "string" ? new TextEncoder().encode(a.content) : a.content;
    const key = `mail/${id}/${i}`;
    if (env.MAIL) await env.MAIL.put(key, bytes, { httpMetadata: { contentType: a.mimeType || "application/octet-stream" } });
    const cid = clean(a.contentId).replace(/^<|>$/g, "");
    files.push({ name: fileName(a.filename, i), type: low(a.mimeType) || "application/octet-stream", size: bytes.byteLength, key, cid, inline: Boolean(cid && mail.html?.includes(`cid:${cid}`)) });
  }
  if (env.MAIL) {
    await env.MAIL.put(`mail/${id}/raw.eml`, raw, { httpMetadata: { contentType: "message/rfc822" } });
    if (mail.html) await env.MAIL.put(`mail/${id}/body.html`, mail.html, { httpMetadata: { contentType: "text/html" } });
  }
  const text = clean(mail.text) || htmlText(mail.html) || (files.length ? "(files attached)" : "(no text)");
  const bulk = Boolean(header("list-unsubscribe") || header("list-id") || /bulk|list|junk/i.test(header("precedence")) || /auto-(generated|replied)/i.test(header("auto-submitted")));
  const blocked = await db.prepare(`SELECT address FROM mail_blocks WHERE address=?`).bind(from.email).first();
  const forged = /dmarc=fail/i.test(header("authentication-results") + header("arc-authentication-results"));
  const place = blocked ? "trash" : forged ? "spam" : "open";
  let thread = await findThread(db, { box, who: answer, subject: mail.subject, refs });
  if (thread) await db.prepare(`UPDATE inbox_threads SET status=CASE WHEN ?<>'open' THEN ? WHEN status='spam' THEN 'spam' ELSE 'open' END, unread=1, snooze_until='' WHERE id=?`).bind(place, place, thread).run();
  else thread = await makeThread(db, { box, who: answer, name: from.name, subject: mail.subject, status: place, unread: !blocked });
  const unsubscribe = /<(https:\/\/[^>]+)>/.exec(header("list-unsubscribe"))?.[1] || "";
  if (unsubscribe) await db.prepare(`UPDATE inbox_threads SET unsubscribe=? WHERE id=?`).bind(unsubscribe, thread).run();
  await addMessage(db, { id, thread, external, direction: "inbound", body: text, fromName: from.name, fromEmail: from.email, replyTo: answer, to: list(mail.to), cc: list(mail.cc),
    subject: mail.subject, refs: refs.join(" "), files, html: Boolean(mail.html && env.MAIL), bulk });
  return thread;
}

// ------------------------------------------------------------------ reading ---

const PLACES = {
  inbox: "t.status='open'", starred: "t.starred=1 AND t.status NOT IN ('trash','spam')", snoozed: "t.status='snoozed'", sent: "t.has_out=1 AND t.status<>'trash'",
  archive: "t.status='closed'", spam: "t.status='spam'", trash: "t.status='trash'", all: "t.status NOT IN ('trash','spam')",
};
const TABS = { primary: "t.label IN ('','opportunity','message')", updates: "t.label IN ('update','spam','scam')", pitches: "t.label='pitch'" };
const ROW = "t.id,t.mailbox,t.participant_ref,t.sender_name,t.subject,t.snippet,t.status,t.unread,t.starred,t.label,t.label_reason,t.msg_count,t.has_files,t.last_dir,t.last_message_at,t.snooze_until,t.unsubscribe";

/** from:, to:, subject:, has:attachment, is:unread, is:starred and plain words, as in Gmail. */
export function searchTerms(q) {
  const where = [], args = [];
  const has = (sql, value) => { where.push(sql); args.push(...Array(sql.split("?").length - 1).fill(value)); };
  for (const token of String(q || "").toLowerCase().match(/(?:\w+:)?"[^"]+"|\S+/g) || []) {
    const [, field, quoted] = /^(?:(from|to|subject|has|is|in):)?(.*)$/s.exec(token);
    const value = quoted.replace(/"/g, "").slice(0, 100);
    if (!value) continue;
    if (field === "from") has("(instr(lower(t.participant_ref),?)>0 OR instr(lower(t.sender_name),?)>0)", value);
    else if (field === "to") has("EXISTS (SELECT 1 FROM inbox_messages m WHERE m.thread_id=t.id AND instr(lower(m.to_json||m.cc_json),?)>0)", value);
    else if (field === "subject") has("instr(lower(t.subject),?)>0", value);
    else if (field === "has") where.push("t.has_files=1");
    else if (field === "is") where.push(value === "starred" ? "t.starred=1" : value === "read" ? "t.unread=0" : "t.unread=1");
    else if (field === "in") has("t.mailbox=?", value);
    else has("(instr(lower(t.subject),?)>0 OR instr(lower(t.participant_ref),?)>0 OR instr(lower(t.sender_name),?)>0 OR EXISTS (SELECT 1 FROM inbox_messages m WHERE m.thread_id=t.id AND (instr(lower(m.body),?)>0 OR instr(lower(m.files_json),?)>0)))", value);
  }
  return { where, args };
}

async function threads(db, params) {
  const place = params.get("place") || "inbox", tab = params.get("tab") || "", box = params.get("box") || "", q = clean(params.get("q"));
  const page = Math.max(0, Number.parseInt(params.get("page") || "0", 10) || 0);
  const where = [q ? PLACES[place === "inbox" ? "all" : place] || PLACES.all : PLACES[place] || PLACES.inbox], args = [];
  if (place === "inbox" && !q && TABS[tab]) where.push(TABS[tab]);
  if (box) { where.push("t.mailbox=?"); args.push(box); }
  const s = searchTerms(q);
  where.push(...s.where); args.push(...s.args);
  const rows = (await db.prepare(`SELECT ${ROW}, (SELECT 1 FROM mail_drafts d WHERE d.thread_id=t.id AND d.state='draft' LIMIT 1) draft FROM inbox_threads t WHERE t.platform='email' AND ${where.map((w) => `(${w})`).join(" AND ")}
    ORDER BY t.last_message_at DESC LIMIT ${PAGE + 1} OFFSET ${page * PAGE}`).bind(...args).all()).results || [];
  return { threads: rows.slice(0, PAGE), more: rows.length > PAGE, page };
}

async function summary(env) {
  const db = env.DB;
  const rows = (await db.prepare(`SELECT mailbox, SUM(CASE WHEN ${TABS.primary} THEN 1 ELSE 0 END) mine, SUM(CASE WHEN ${TABS.updates} THEN 1 ELSE 0 END) updates, SUM(CASE WHEN ${TABS.pitches} THEN 1 ELSE 0 END) pitches
    FROM inbox_threads t WHERE status='open' AND unread=1 AND platform='email' GROUP BY mailbox`).all()).results || [];
  const drafts = await db.prepare(`SELECT SUM(CASE WHEN state='scheduled' THEN 1 ELSE 0 END) scheduled, SUM(CASE WHEN state<>'scheduled' THEN 1 ELSE 0 END) drafts FROM mail_drafts`).first();
  const spam = await db.prepare(`SELECT COUNT(*) n FROM inbox_threads WHERE status='spam' AND unread=1`).first();
  const boxes = (await db.prepare(`SELECT * FROM mail_boxes ORDER BY active DESC, position, name`).all()).results || [];
  return { boxes, unread: Object.fromEntries(rows.map((r) => [r.mailbox, r])), drafts: Number(drafts?.drafts || 0), scheduled: Number(drafts?.scheduled || 0), spam: Number(spam?.n || 0),
    sending: Boolean(env.RESEND_API_KEY), files: Boolean(env.MAIL), writer: Boolean(env.AI), domain: DOMAIN };
}

export async function unreadCount(db) {
  await ensureMail(db);
  const row = await db.prepare(`SELECT COUNT(*) n FROM inbox_threads t WHERE status='open' AND unread=1 AND ${TABS.primary}`).first();
  return Number(row?.n || 0);
}

const shown = (m) => ({ id: m.id, direction: m.direction, body: m.body, at: m.created_at, from: { name: m.from_name, email: m.from_email }, reply_to: m.reply_to, to: parse(m.to_json, []), cc: parse(m.cc_json, []), bcc: parse(m.bcc_json, []),
  subject: m.subject, html: Boolean(m.has_html), files: parse(m.files_json, []).map((f, i) => ({ i, name: f.name, type: f.type, size: f.size, inline: Boolean(f.inline) })) });

async function thread(db, id) {
  const t = await db.prepare(`SELECT ${ROW} FROM inbox_threads t WHERE t.id=?`).bind(id).first();
  if (!t) return null;
  const rows = (await db.prepare(`SELECT * FROM inbox_messages WHERE thread_id=? ORDER BY created_at ASC`).bind(id).all()).results || [];
  const draft = await db.prepare(`SELECT * FROM mail_drafts WHERE thread_id=? AND state='draft' ORDER BY updated_at DESC LIMIT 1`).bind(id).first();
  return { thread: t, messages: rows.map(shown), draft: draft ? draftOut(draft) : null };
}

const SHOW = /^(image\/(png|jpe?g|gif|webp|avif|bmp)|application\/pdf|text\/plain|audio\/|video\/)/i;
async function file(env, id, index, show) {
  const row = await env.DB.prepare(`SELECT files_json FROM inbox_messages WHERE id=?`).bind(id).first();
  const f = parse(row?.files_json, [])[index];
  const object = f && env.MAIL ? await env.MAIL.get(f.key) : null;
  if (!object) return json({ error: "file not found" }, 404);
  const view = show && SHOW.test(f.type);   // anything that could run is only ever downloaded
  return new Response(object.body, { headers: { "content-type": view ? f.type : "application/octet-stream", "content-length": String(object.size), "x-content-type-options": "nosniff",
    "content-security-policy": "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'; style-src 'unsafe-inline'", "cache-control": "private, max-age=3600",
    "content-disposition": `${view ? "inline" : "attachment"}; filename="${f.name.replace(/[^\x20-\x7e]/g, "_")}"; filename*=UTF-8''${encodeURIComponent(f.name)}` } });
}

// ------------------------------------------------------------------ actions ---

const SET = {
  read: "unread=0", unread: "unread=1", star: "starred=1", unstar: "starred=0", archive: "status='closed', unread=0, snooze_until=''", inbox: "status='open', snooze_until=''",
  trash: "status='trash', unread=0, snooze_until=''", spam: "status='spam', unread=0, snooze_until=''", notspam: "status='open', label='message', label_reason='You said it is not spam.'",
};
async function removeThreads(env, ids) {
  for (const id of ids) {
    const rows = (await env.DB.prepare(`SELECT id,files_json FROM inbox_messages WHERE thread_id=?`).bind(id).all()).results || [];
    if (env.MAIL) for (const m of rows) await env.MAIL.delete([`mail/${m.id}/raw.eml`, `mail/${m.id}/body.html`, ...parse(m.files_json, []).map((f) => f.key)]);
    await env.DB.prepare(`DELETE FROM inbox_messages WHERE thread_id=?`).bind(id).run();
    await env.DB.prepare(`DELETE FROM mail_drafts WHERE thread_id=?`).bind(id).run();
    await env.DB.prepare(`DELETE FROM inbox_threads WHERE id=?`).bind(id).run();
  }
}
async function act(env, body) {
  const db = env.DB, ids = (Array.isArray(body.ids) ? body.ids : []).map(String).slice(0, 80);
  if (!ids.length) throw new Error("nothing is selected");
  const marks = ids.map(() => "?").join(",");
  const run = (set, ...args) => db.prepare(`UPDATE inbox_threads SET ${set}, updated_at=? WHERE id IN (${marks})`).bind(...args, now(), ...ids).run();
  if (Object.hasOwn(SET, body.action)) await run(SET[body.action]);
  else if (body.action === "snooze") {
    const until = new Date(body.until);
    if (!(until > new Date())) throw new Error("choose a time still to come");
    await run("status='snoozed', snooze_until=?", until.toISOString());
  } else if (body.action === "label") {
    if (!["opportunity", "message", "update", "pitch"].includes(body.label)) throw new Error("unknown tab");
    await run("label=?, label_reason='You moved it here.', status='open'", body.label);
  } else if (body.action === "block") {
    const rows = (await db.prepare(`SELECT participant_ref, (SELECT from_email FROM inbox_messages m WHERE m.thread_id=t.id AND direction='inbound' ORDER BY created_at DESC LIMIT 1) sender FROM inbox_threads t WHERE id IN (${marks})`).bind(...ids).all()).results || [];
    for (const r of rows) await db.prepare(`INSERT OR IGNORE INTO mail_blocks (address,at) VALUES (?,?)`).bind(low(r.sender || r.participant_ref), now()).run();
    await run("status='trash', unread=0");
  } else if (body.action === "delete") {   // for good, and only from Trash or Spam
    const rows = (await db.prepare(`SELECT id FROM inbox_threads WHERE status IN ('trash','spam') AND id IN (${marks})`).bind(...ids).all()).results || [];
    await removeThreads(env, rows.map((r) => r.id));
  } else throw new Error("unknown action");
  return { status: "ok", count: ids.length };
}

// ----------------------------------------------------------- writing, sending ---

const draftOut = (d) => ({ id: d.id, thread_id: d.thread_id, mailbox: d.mailbox, to: d.to_text, cc: d.cc_text, bcc: d.bcc_text, subject: d.subject, html: d.html, state: d.state, send_at: d.send_at, error: d.error, quote_id: d.quote_id,
  updated_at: d.updated_at, files: parse(d.files_json, []).map((f) => ({ name: f.name, size: f.size, type: f.type, key: f.key })) });

async function saveDraft(db, body) {
  const id = /^[a-z0-9-]{8,60}$/i.test(body.id || "") ? body.id : crypto.randomUUID();
  const old = await db.prepare(`SELECT * FROM mail_drafts WHERE id=?`).bind(id).first();
  if (old && old.state === "sending") throw new Error("this email is already being sent");
  const pick = (key, column, max) => String(body[key] ?? old?.[column] ?? "").slice(0, max);
  const box = await db.prepare(`SELECT name FROM mail_boxes WHERE name=? AND active=1`).bind(pick("mailbox", "mailbox", 64) || "hello").first();
  if (!box) throw new Error("choose the address to send from");
  await db.prepare(`INSERT INTO mail_drafts (id,thread_id,mailbox,to_text,cc_text,bcc_text,subject,html,files_json,quote_id,state,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,'draft',?)
    ON CONFLICT(id) DO UPDATE SET thread_id=excluded.thread_id, mailbox=excluded.mailbox, to_text=excluded.to_text, cc_text=excluded.cc_text, bcc_text=excluded.bcc_text, subject=excluded.subject,
      html=excluded.html, quote_id=excluded.quote_id, state='draft', send_at='', error='', updated_at=excluded.updated_at`)
    .bind(id, pick("thread_id", "thread_id", 80), box.name, pick("to", "to_text", 4000), pick("cc", "cc_text", 4000), pick("bcc", "bcc_text", 4000), pick("subject", "subject", 500), tidyHtml(pick("html", "html", 300000)),
      old?.files_json || "[]", pick("quote_id", "quote_id", 80), now()).run();
  return draftOut(await db.prepare(`SELECT * FROM mail_drafts WHERE id=?`).bind(id).first());
}

async function attach(env, id, name, request) {
  if (!env.MAIL) throw new Error("file storage is not connected");
  const draft = await env.DB.prepare(`SELECT files_json FROM mail_drafts WHERE id=?`).bind(id).first();
  if (!draft) throw new Error("save the email first");
  const bytes = await request.arrayBuffer();
  if (!bytes.byteLength) throw new Error("this file is empty");
  const total = parse(draft.files_json, []).reduce((n, f) => n + f.size, 0) + bytes.byteLength;
  if (total > MAX_FILES) throw new Error("files can be 20 MB together; send a link for anything bigger");
  const key = `mail/out/${id}/${crypto.randomUUID()}`, type = low(request.headers.get("content-type")) || "application/octet-stream";
  await env.MAIL.put(key, bytes, { httpMetadata: { contentType: type } });
  // appended in one statement, so two files arriving together both stay
  await env.DB.prepare(`UPDATE mail_drafts SET files_json=json_insert(files_json,'$[#]',json(?)), updated_at=? WHERE id=?`)
    .bind(JSON.stringify({ name: fileName(name, 0), type, size: bytes.byteLength, key }), now(), id).run();
  return draftOut(await env.DB.prepare(`SELECT * FROM mail_drafts WHERE id=?`).bind(id).first());
}
async function detach(env, id, key) {
  const draft = await env.DB.prepare(`SELECT * FROM mail_drafts WHERE id=?`).bind(id).first();
  if (!draft) throw new Error("draft not found");
  const files = parse(draft.files_json, []);
  if (files.some((f) => f.key === key) && key.startsWith(`mail/out/${id}/`)) await env.MAIL?.delete(key);
  await env.DB.prepare(`UPDATE mail_drafts SET files_json=? WHERE id=?`).bind(JSON.stringify(files.filter((f) => f.key !== key)), id).run();
  return draftOut({ ...draft, files_json: JSON.stringify(files.filter((f) => f.key !== key)) });
}
async function dropDraft(env, id) {
  const draft = await env.DB.prepare(`SELECT files_json FROM mail_drafts WHERE id=? AND state<>'sending'`).bind(id).first();
  if (!draft) return;
  const keys = parse(draft.files_json, []).map((f) => f.key).filter((k) => k.startsWith("mail/out/"));
  if (keys.length) await env.MAIL?.delete(keys);
  await env.DB.prepare(`DELETE FROM mail_drafts WHERE id=?`).bind(id).run();
}

const line = (text) => esc(text).replace(/\n/g, "<br>");
const isPerson = (box) => !/^GOLIDE/.test(box.display);
/** What stands under his words: his own lines when he wrote some for this address, else the name and the job. */
const signer = (box) => {
  const own = clean(box.signature).split("\n").map((l) => l.trim()).filter(Boolean);
  return own.length ? { name: own[0], role: own.slice(1).join(", ") } : { name: box.display, role: isPerson(box) ? "Founder, GOLIDE" : box.name === "hello" ? "" : box.purpose };
};
export const signatureText = (box) => { const s = signer(box); return [s.name, s.role, "golidee.com"].filter(Boolean).join("\n"); };
/** The email as it leaves: his words, the address's own signature, then the message being answered. A link to one of our films on a
 * line of its own becomes the film itself. The sites that list us stand under a first email, not under every answer. */
export function outgoing(box, { subject, html, quoted }) {
  const words = tidyHtml(html).replace(/<blockquote>/g, '<blockquote style="margin:0 0 16px;padding-left:14px;border-left:3px solid #d9d8d2;color:#5f6470">').replace(/<a href=/g, '<a style="color:#8a6410" href=')
    .replace(/<p>\s*(?:<a [^>]*>)?\s*https:\/\/golidee\.com\/films\/([a-z0-9-]{1,60})\/?\s*(?:<\/a>)?\s*<\/p>/g, (_, name) => filmCard(name)).replace(/<p>/g, '<p style="margin:0 0 16px">');
  const quote = quoted ? `<div class="gmail_quote" style="margin-top:26px;color:${MUTED};font-size:14px"><div>On ${esc(quoted.when)}, ${esc(quoted.who)} wrote:</div><blockquote type="cite" style="margin:8px 0 0;padding-left:12px;border-left:2px solid #d9d8d2">${line(quoted.body)}</blockquote></div>` : "";
  const text = `${htmlText(html)}\n\n${signatureText(box)}` + (quoted ? `\n\nOn ${quoted.when}, ${quoted.who} wrote:\n${quoted.body.split("\n").map((l) => "> " + l).join("\n")}` : "");
  const mail = { subject, preheader: htmlText(html).slice(0, 120), address: boxAddress(box.name), ...signer(box), badges: !quoted };
  return { html: box.look === "brand" && !quoted ? brandShell({ ...mail, inner: words }) : letterShell({ ...mail, inner: words, quote }), text };
}

const base64 = (bytes) => { let s = ""; const b = new Uint8Array(bytes); for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000)); return btoa(s); };
const address = (p) => p.name ? `"${p.name.replace(/["\\\r\n]/g, "")}" <${p.email}>` : p.email;

export async function sendDraft(env, id) {
  const db = env.DB;
  const d = await db.prepare(`SELECT * FROM mail_drafts WHERE id=?`).bind(id).first();
  if (!d) throw new Error("this email was already sent");
  const to = people(d.to_text), cc = people(d.cc_text), bcc = people(d.bcc_text);
  if (!to.length) throw new Error("add who it goes to");
  if (to.length + cc.length + bcc.length > 50) throw new Error("50 people at most in one email");
  if (!htmlText(d.html) && !parse(d.files_json, []).length) throw new Error("the email is empty");
  const box = await db.prepare(`SELECT * FROM mail_boxes WHERE name=? AND active=1`).bind(d.mailbox).first();
  if (!box) throw new Error("the address it is sent from is switched off");
  // one sender at a time: two taps, or a tap and the clock, never send it twice
  const mine = await db.prepare(`UPDATE mail_drafts SET state='sending', updated_at=? WHERE id=? AND state<>'sending'`).bind(now(), id).run();
  if (!mine.meta?.changes) throw new Error("this email is already being sent");
  try {
    const subject = clean(d.subject) || "(no subject)";
    const earlier = d.thread_id ? (await db.prepare(`SELECT * FROM inbox_messages WHERE thread_id=? ORDER BY created_at ASC`).bind(d.thread_id).all()).results || [] : [];
    const answered = earlier.find((m) => m.id === d.quote_id) || null;
    const quoted = answered ? { who: answered.from_name || answered.from_email || "you", body: newText(answered.body).slice(0, 8000),
      when: new Date(answered.created_at).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Africa/Lusaka" }) } : null;
    const mail = outgoing(box, { subject, html: d.html, quoted });
    const files = parse(d.files_json, []), attachments = [];
    for (const f of files) {
      const object = await env.MAIL?.get(f.key);
      if (!object) throw new Error(`the file ${f.name} is missing; attach it again`);
      attachments.push({ filename: f.name, content: base64(await object.arrayBuffer()), content_type: f.type });
    }
    const parent = answered && /^<.+>$/.test(answered.external_message_id) ? answered.external_message_id : "";
    const headers = parent ? { "In-Reply-To": parent, References: [...new Set([...clean(answered.refs).split(/\s+/).filter(Boolean), parent])].slice(-20).join(" ") } : undefined;
    const from = `${box.display || "GOLIDE"} <${boxAddress(box.name)}>`;
    const sent = await deliver(env, { from, to: to.map(address), ...(cc.length ? { cc: cc.map(address) } : {}), ...(bcc.length ? { bcc: bcc.map(address) } : {}), reply_to: boxAddress(box.name), subject, html: mail.html, text: mail.text,
      ...(headers ? { headers } : {}), ...(attachments.length ? { attachments } : {}) }, `golide-${id}`);
    let threadId = d.thread_id && earlier.length ? d.thread_id : "";
    if (!threadId) threadId = await makeThread(db, { box: box.name, who: to[0].email, name: to[0].name, subject, status: "sent", unread: false });
    const message = crypto.randomUUID();
    if (env.MAIL) await env.MAIL.put(`mail/${message}/body.html`, tidyHtml(d.html), { httpMetadata: { contentType: "text/html" } });
    await addMessage(db, { id: message, thread: threadId, external: sent, direction: "outbound", body: htmlText(d.html) || "(files attached)", fromName: box.display, fromEmail: boxAddress(box.name), to, cc, bcc, subject,
      files, html: Boolean(env.MAIL) });
    await db.prepare(`UPDATE inbox_threads SET unread=0, status=CASE WHEN status IN ('snoozed','trash','spam') THEN 'open' ELSE status END, snooze_until='' WHERE id=?`).bind(threadId).run();
    await db.prepare(`DELETE FROM mail_drafts WHERE id=?`).bind(id).run();
    return { status: "sent", thread_id: threadId, to: to.map((p) => p.email) };
  } catch (e) {
    await db.prepare(`UPDATE mail_drafts SET state='draft', send_at='', error=? WHERE id=?`).bind(String(e?.message || e).slice(0, 300), id).run();
    throw e;
  }
}

/** Every quarter hour: emails due, conversations coming back from snooze, Trash and Spam older than 30 days. */
export async function mailClock(env) {
  const db = env.DB, at = now();
  await ensureMail(db);
  // a send that was cut off half way (the Worker stopped): back to Drafts; the same key means Resend never sends it twice
  await db.prepare(`UPDATE mail_drafts SET state='draft', error='Sending was cut off. Check Sent, then send it again.' WHERE state='sending' AND updated_at<?`).bind(new Date(Date.now() - 600e3).toISOString()).run();
  const due = (await db.prepare(`SELECT id FROM mail_drafts WHERE state='scheduled' AND send_at<=? LIMIT 20`).bind(at).all()).results || [];
  let sent = 0;
  for (const d of due) try { await sendDraft(env, d.id); sent += 1; } catch (e) { console.log(JSON.stringify({ mail_schedule: "failed", error: String(e).slice(0, 200) })); }
  await db.prepare(`UPDATE inbox_threads SET status='open', unread=1, snooze_until='', last_message_at=? WHERE status='snoozed' AND snooze_until<=?`).bind(at, at).run();
  const old = (await db.prepare(`SELECT id FROM inbox_threads WHERE status IN ('trash','spam') AND updated_at<? LIMIT 50`).bind(new Date(Date.now() - TRASH_DAYS * 86400e3).toISOString()).all()).results || [];
  await removeThreads(env, old.map((r) => r.id));
  return { sent, removed: old.length };
}

async function saveBox(db, body) {
  const name = low(body.name).replace(new RegExp(`@${DOMAIN.replace(".", "\\.")}$`), "");
  if (!/^[a-z0-9]([a-z0-9._-]{0,38}[a-z0-9])?$/.test(name) || Object.hasOwn(ALSO, name)) throw new Error("use letters, numbers, dots or dashes for the address");
  const old = await db.prepare(`SELECT * FROM mail_boxes WHERE name=?`).bind(name).first();
  if (body.create && old) throw new Error(`${name}@${DOMAIN} already exists`);
  if (body.active === false && name === "hello") throw new Error("hello@ is on the site and stays on");
  const v = (key, max, d = "") => String(body[key] ?? old?.[key] ?? d).slice(0, max);
  await db.prepare(`INSERT INTO mail_boxes (name,purpose,display,look,signature,active,position) VALUES (?,?,?,?,?,?,50)
    ON CONFLICT(name) DO UPDATE SET purpose=excluded.purpose, display=excluded.display, look=excluded.look, signature=excluded.signature, active=excluded.active`)
    .bind(name, clean(v("purpose", 120)), clean(v("display", 80, "GOLIDE")).replace(/[<>"\r\n]/g, "") || "GOLIDE", v("look", 10) === "brand" ? "brand" : "plain", clean(v("signature", 1000)), (body.active ?? old?.active ?? 1) ? 1 : 0).run();
  return { status: "saved", name };
}

export async function handleMail(request, env, url) {
  const db = env.DB, path = url.pathname.slice("/api/mail/".length), get = request.method === "GET", post = request.method === "POST";
  await ensureMail(db);
  try {
    if (get && path === "summary") return json(await summary(env));
    if (get && path === "threads") return json(await threads(db, url.searchParams));
    if (post && path === "act") return json(await act(env, await request.json()));
    if (get && path === "drafts") {
      const later = url.searchParams.get("state") === "scheduled";
      return json({ drafts: ((await db.prepare(`SELECT * FROM mail_drafts WHERE state${later ? "=" : "<>"}'scheduled' ORDER BY ${later ? "send_at ASC" : "updated_at DESC"} LIMIT 100`).all()).results || []).map(draftOut) });
    }
    if (post && path === "drafts") return json(await saveDraft(db, await request.json()));
    if (post && path === "boxes") return json(await saveBox(db, await request.json()));
    if (get && path === "people") {
      const q = low(url.searchParams.get("q")).slice(0, 60);
      if (!q) return json({ people: [] });
      return json({ people: (await db.prepare(`SELECT participant_ref email, MAX(sender_name) name, COUNT(*) n FROM inbox_threads WHERE status NOT IN ('trash','spam') AND label NOT IN ('update','spam','scam','pitch')
        AND (instr(lower(participant_ref),?)>0 OR instr(lower(sender_name),?)>0) GROUP BY participant_ref ORDER BY MAX(has_out) DESC, n DESC LIMIT 6`).bind(q, q).all()).results || [] });
    }
    if (post && path === "empty") {
      const place = (await request.json()).place === "spam" ? "spam" : "trash";
      const rows = (await db.prepare(`SELECT id FROM inbox_threads WHERE status=? LIMIT 200`).bind(place).all()).results || [];
      await removeThreads(env, rows.map((r) => r.id));
      return json({ status: "ok", count: rows.length });
    }
    let m;
    if (get && (m = /^thread\/([\w-]+)$/.exec(path))) { const t = await thread(db, m[1]); return t ? json(t) : json({ error: "this conversation is gone" }, 404); }
    if (post && (m = /^thread\/([\w-]+)\/write$/.exec(path))) {
      const t = await thread(db, m[1]);
      if (!t) return json({ error: "this conversation is gone" }, 404);
      const box = await db.prepare(`SELECT * FROM mail_boxes WHERE name=?`).bind(t.thread.mailbox).first();
      return json({ text: await writeReply(env, { box, subject: t.thread.subject, messages: t.messages.map((x) => ({ ours: x.direction === "outbound", who: x.from.name || x.from.email, text: newText(x.body) })), wish: clean((await request.json()).wish).slice(0, 500) }) });
    }
    if (get && (m = /^body\/([\w-]+)$/.exec(path))) {
      const row = await db.prepare(`SELECT m.files_json, t.status FROM inbox_messages m JOIN inbox_threads t ON t.id=m.thread_id WHERE m.id=?`).bind(m[1]).first();
      const object = row && env.MAIL ? await env.MAIL.get(`mail/${m[1]}/body.html`) : null;
      if (!object) return json({ error: "not found" }, 404);
      return framePage(await object.text(), m[1], parse(row.files_json, []), row.status !== "spam");
    }
    if (get && (m = /^file\/([\w-]+)\/(\d+)$/.exec(path))) return file(env, m[1], Number(m[2]), url.searchParams.get("show") === "1");
    if ((m = /^drafts\/([\w-]+)(?:\/(send|schedule|file|delete))?$/.exec(path))) {
      if (get && !m[2]) { const d = await db.prepare(`SELECT * FROM mail_drafts WHERE id=?`).bind(m[1]).first(); return d ? json(draftOut(d)) : json({ error: "draft not found" }, 404); }
      if (m[2] === "file" && request.method === "PUT") return json(await attach(env, m[1], url.searchParams.get("name"), request));
      if (m[2] === "file" && request.method === "DELETE") return json(await detach(env, m[1], url.searchParams.get("key") || ""));
      if (post && m[2] === "send") return json(await sendDraft(env, m[1]));
      if (post && m[2] === "delete") { await dropDraft(env, m[1]); return json({ status: "deleted" }); }
      if (post && m[2] === "schedule") {
        const at = new Date((await request.json()).at);
        if (!(at > new Date())) throw new Error("choose a time still to come");
        const d = await db.prepare(`SELECT to_text FROM mail_drafts WHERE id=?`).bind(m[1]).first();
        if (!d || !people(d.to_text).length) throw new Error("add who it goes to");
        await db.prepare(`UPDATE mail_drafts SET state='scheduled', send_at=? WHERE id=? AND state='draft'`).bind(at.toISOString(), m[1]).run();
        return json({ status: "scheduled", at: at.toISOString() });
      }
    }
    return json({ error: "not found" }, 404);
  } catch (e) { return json({ error: String(e?.message || e) }, 400); }
}
