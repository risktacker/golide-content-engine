// GOLIDE email: the look and the sending (Resend). The company inbox itself (addresses, conversations, folders,
// attachments) is worker/mailbox.js.

export const MAIL_FROM = "GOLIDE <hello@golidee.com>";
export const MAIL_ADDRESS = "hello@golidee.com";

const clean = (v) => String(v ?? "").trim();

// ---------------------------------------------------------------- design ---

export function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// One look for every email that leaves golidee.com (owner 2026-12-24: "no email sent from us should look primitive").
//   brandShell   a company email: wordmark, white card, dark footer
//   letterShell  a person writing to a person: his words first, a real signature, a quiet footer
// Tables and bgcolor so every mail app keeps it. No picture carries words that matter: many apps hide pictures at first.
const MARK = "https://golidee.com/brand/favicon.png", WORDMARK = "https://golidee.com/email/wordmark-dark.png";
export const INK = "#16181d", MUTED = "#5f6470", GOLD_TEXT = "#8a6410", GOLD = "#e9c46a";
const LINE = "#e8e6df", FAINT = "#7d818b", FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif";
const T = (style = "", extra = "") => `<table role="presentation" cellpadding="0" cellspacing="0" border="0" ${extra} style="${style}">`;

// The sites that list us, each linked to our own page there (the same four as in golidee.com's footer). Written, not pictures: mail apps
// do not show two of the four badges (SVG).
export const LISTED = [["PeerPush", "https://peerpush.com/p/golide"], ["SaaSHub", "https://www.saashub.com/golide"], ["Turbo0", "https://turbo0.com/item/golide"], ["SitePatent", "https://sitepatent.com/"]];
// Our own colours (owner 2026-12-24, no black slab): ink on white, the gold only where it matters, a warm paper foot.
const listed = () => `<div style="font-size:12px;line-height:1.4;color:#6b6552;margin:0 0 9px">Find GOLIDE on</div>` + LISTED.map(([name, url]) =>
  `<a href="${url}" style="display:inline-block;margin:0 6px 7px 0;padding:7px 12px;border:1px solid #e3d6b3;border-radius:8px;background:#ffffff;font-size:13px;line-height:1;font-weight:600;color:${INK};text-decoration:none"><span style="color:${GOLD_TEXT}">&#10003;</span>&nbsp;${name}</a>`).join("");
export const button = (label, url) => `${T("margin:6px 0 20px")}<tr><td bgcolor="${GOLD}" style="background:${GOLD};border-radius:10px"><a href="${esc(url)}" style="display:inline-block;padding:14px 22px;font-size:15px;line-height:1;font-weight:600;color:#1a1407;text-decoration:none">${esc(label)}</a></td></tr></table>`;
/** Who is writing: a person with his role, or the desk that answers. */
export function signature({ name = "GOLIDE", role = "", address = MAIL_ADDRESS }) {
  return `${T("margin:26px 0 0")}<tr><td valign="top" width="44" style="padding-right:14px"><a href="https://golidee.com"><img src="${MARK}" width="44" height="44" alt="" style="display:block;border:0;border-radius:11px"></a></td>
<td valign="middle" style="font-size:14px;line-height:1.5;color:${MUTED}"><strong style="font-size:15px;font-weight:600;color:${INK}">${esc(name)}</strong><br>${role ? `${esc(role)}<br>` : ""}<a href="https://golidee.com" style="color:${GOLD_TEXT};text-decoration:none">golidee.com</a> &nbsp;&middot;&nbsp; <a href="mailto:${esc(address)}" style="color:${MUTED};text-decoration:none">${esc(address)}</a></td></tr></table>`;
}
const page = (subject, preheader, bg, inner) => `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>${esc(subject)}</title>
<style>@media (max-width:620px){.gp{padding-left:22px!important;padding-right:22px!important}.go{padding:0!important}.gc{border-radius:0!important;border-left:0!important;border-right:0!important}}</style></head>
<body style="margin:0;padding:0;background:${bg};font-family:${FONT}" bgcolor="${bg}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">${esc(preheader)}</div>
${inner}</body></html>`;

export function brandShell({ subject, preheader = "", inner, address = MAIL_ADDRESS, name = "GOLIDE", role = "", badges = true }) {
  return page(subject, preheader, "#f1f0ec", `${T("background:#f1f0ec", 'width="100%" bgcolor="#f1f0ec"')}<tr><td class="go" align="center" style="padding:32px 12px">
${T(`max-width:600px;border-radius:16px;overflow:hidden;border:1px solid ${LINE};font-family:${FONT}`, 'width="100%" class="gc"')}
<tr><td class="gp" bgcolor="#ffffff" style="background:#ffffff;padding:28px 40px 0"><a href="https://golidee.com" style="text-decoration:none"><img src="${WORDMARK}" height="22" alt="GOLIDE" style="display:block;border:0;height:22px;width:auto;font-size:18px;font-weight:600;letter-spacing:4px;color:${INK}"></a></td></tr>
<tr><td class="gp" bgcolor="#ffffff" style="background:#ffffff;padding:30px 40px 38px;font-size:16px;line-height:1.6;color:${INK}">
${inner}
${signature({ name, role, address })}
</td></tr>
<tr><td class="gp" bgcolor="#fbf6e9" style="background:#fbf6e9;border-top:1px solid #ece2c8;padding:24px 40px 26px">
${badges ? listed() : ""}
<div style="margin:${badges ? 14 : 0}px 0 0;font-size:12px;line-height:1.6;color:#6b6552">GOLIDE, Lusaka, Zambia. A person reads every reply to ${esc(address)}.</div>
</td></tr></table></td></tr></table>`);
}

export function letterShell({ subject, preheader = "", inner, address = MAIL_ADDRESS, name = "GOLIDE", role = "", quote = "", badges = true }) {
  return page(subject, preheader, "#ffffff", `${T(`max-width:640px;font-family:${FONT}`, 'width="100%"')}<tr><td class="gp" style="padding:26px 28px 30px;font-size:16px;line-height:1.6;color:${INK}">
${inner}
${signature({ name, role, address })}
${quote}
${badges ? `<div style="margin:26px 0 0;padding:18px 0 0;border-top:1px solid ${LINE}">${listed()}</div>` : ""}
</td></tr></table>`);
}

/** Our film of their product, as they see it in the email: its last picture, which opens the page where it plays. */
export function filmCard(name) {
  const url = `https://golidee.com/films/${name}`;
  return `${T(`margin:6px 0 22px;border:1px solid ${LINE};border-radius:14px;overflow:hidden;max-width:560px`, 'width="100%"')}<tr><td style="font-size:0;line-height:0"><a href="${url}"><img src="${url}.jpg" width="560" alt="The film" style="display:block;width:100%;height:auto;border:0"></a></td></tr>
<tr><td bgcolor="${GOLD}" style="background:${GOLD};border-radius:0 0 13px 13px"><a href="${url}" style="display:block;padding:15px 20px;font-size:15px;line-height:1.2;font-weight:600;color:#1a1407;text-decoration:none">&#9654;&nbsp; Watch the film &nbsp;<span style="font-weight:400;color:#5c4a17">20 seconds</span></a></td></tr></table>`;
}

/** The line an email opens with, the same as golidee.com's (golide worker/mail-look.ts h). */
export const headline = (t) => `<h1 style="margin:0 0 12px;font-size:23px;line-height:1.3;letter-spacing:-.2px;font-weight:500;color:${INK}">${esc(t)}</h1>`;
/** Facts in two columns on a slip of our own paper. */
export const slip = (rows) => `${T("margin:4px 0 24px", 'width="100%"')}<tr><td bgcolor="#fbf6e9" style="background:#fbf6e9;border:1px solid #ece2c8;border-radius:14px;padding:8px 22px">${T("", 'width="100%"')}${rows.map(([k, v], i) => { const top = i ? "border-top:1px solid #ece2c8;" : "";
  return `<tr><td valign="top" style="padding:11px 14px 11px 0;${top}font-size:15px;line-height:1.5;color:${MUTED};white-space:nowrap">${esc(k)}</td><td align="right" style="padding:11px 0;${top}font-size:15px;line-height:1.5;font-weight:500;color:${INK}">${esc(v)}</td></tr>`; }).join("")}</table></td></tr></table>`;
// No email leaves as bare lines (owner 2026-12-28): without a title of its own it opens with its subject.
export function emailHtml({ subject, body, action, title = subject, facts, ...who }) {
  const paragraphs = clean(body).split(/\n{2,}/).map((p) =>
    `<p style="margin:0 0 16px">${esc(p).replace(/\n/g, "<br>").replace(/\bhttps?:\/\/[^\s<]+[^\s<.,;:!?)\]]/g, (u) => `<a href="${u}" style="color:${GOLD_TEXT}">${u}</a>`)}</p>`).join("");
  return brandShell({ subject, preheader: clean(body).slice(0, 120), inner: headline(title) + paragraphs + (facts ? slip(facts) : "") + (action ? button(action.label, action.url) : ""), ...who });
}

// ----------------------------------------------------------------- send ----

export const EMAIL = /^[^\s@<>",;]+@[^\s@<>",;]+\.[^\s@<>",;]{2,}$/;

/** One call to Resend. `key` makes a retry of the same email safe: Resend sends it once. */
export async function deliver(env, mail, key = "") {
  if (!env.RESEND_API_KEY) throw new Error("email sending is not set up yet (RESEND_API_KEY missing)");
  const response = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json", ...(key ? { "idempotency-key": key } : {}) },
    body: JSON.stringify(mail),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(`email was not sent: ${data.message || response.status}`);
  return clean(data.id);
}

/** A simple system email in the GOLIDE design, from the desk it belongs to (`box`: hello, support, billing ...). */
export async function sendMail(env, { to, subject, body, action, title, facts, box = "hello", name = "GOLIDE", role = "" }) {
  const address = clean(to).toLowerCase();
  if (!EMAIL.test(address)) throw new Error("enter a valid email address");
  if (!clean(subject)) throw new Error("subject is required");
  if (!clean(body)) throw new Error("message is empty");
  const mine = `${box}@golidee.com`;
  const id = await deliver(env, { from: `${name} <${mine}>`, to: [address], reply_to: mine, subject: clean(subject),
    html: emailHtml({ subject, body, action, title, facts, address: mine, name, role }), text: clean(body) + (facts ? "\n\n" + facts.map(([k, v]) => `${k}: ${v}`).join("\n") : "") + (action ? `\n\n${action.label}: ${action.url}` : "") + `\n\n${name} · golidee.com` });
  return { id, to: address };
}

// The record-needed script, re-sent on demand from Studio (same look as the engine's).
export function scriptEmailHtml({ title, label, window, script, link }) {
  const rows = String(script).split("\n").map((row) => row.trim()).filter(Boolean).map((row) =>
    /^\[.+\]$/.test(row)
      ? `<p style="margin:20px 0 6px;font-size:12px;letter-spacing:2px;color:${GOLD_TEXT};font-weight:600">${esc(row.slice(1, -1))}</p>`
      : `<p style="margin:0 0 10px;font-size:17px;line-height:1.55;color:${INK}">${esc(row)}</p>`).join("");
  const inner = `<p style="margin:0 0 8px;font-size:12px;letter-spacing:2px;color:${GOLD_TEXT};font-weight:600">${esc(label.toUpperCase())} &middot; RECORD ${esc(window)}</p>
<h1 style="margin:0 0 18px;font-size:22px;line-height:1.3;font-weight:600;color:${INK}">${esc(title)}</h1>
<p style="margin:0 0 18px;font-size:14px;color:${MUTED}">Headings in gold are not read aloud. Pause briefly at each one.</p>
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"><tr><td width="3" bgcolor="${GOLD}" style="background:${GOLD}"></td><td style="padding:2px 0 2px 18px">${rows}</td></tr></table>
<div style="height:18px"></div>${button("Upload recording", link)}`;
  return brandShell({ subject: title, preheader: `${label} script ready: record ${window}`, inner, name: "GOLIDE Studio", badges: false });
}

export async function emailScript(env, job) {
  if (!env.RESEND_API_KEY) throw new Error("email sending is not set up yet (RESEND_API_KEY missing)");
  if (!env.OWNER_EMAIL) throw new Error("OWNER_EMAIL is not set");
  if (!clean(job.script)) throw new Error("this job has no script yet");
  const long = job.format === "long";
  const label = long ? "Long video" : "Short";
  const window = long ? "2:30 to 10:00" : "0:30 to 1:30";
  const link = `https://studio.golidee.com/#job-${job.job_id}`;
  const response = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: MAIL_FROM, to: [env.OWNER_EMAIL], subject: `Record today: [${label}] ${clean(job.title)}`.slice(0, 180),
      html: scriptEmailHtml({ title: clean(job.title), label, window, script: job.script, link }),
      text: `${label} script. Record it in your own voice, ${window}.\n\n${job.script}\n\nUpload your recording: ${link}`,
    }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(`email was not sent: ${data.message || response.status}`);
  return { status: "sent", to: env.OWNER_EMAIL };
}
