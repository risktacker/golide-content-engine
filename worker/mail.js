// GOLIDE email: the look and the sending (Resend). The company inbox itself (addresses, conversations, folders,
// attachments) is worker/mailbox.js.

export const MAIL_FROM = "GOLIDE <hello@golidee.com>";
export const MAIL_ADDRESS = "hello@golidee.com";

const clean = (v) => String(v ?? "").trim();

// ---------------------------------------------------------------- design ---

export function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// The GOLIDE email shell. Branded dark header with the logo, white body with
// dark, readable text, a GOLIDE signature and footer. Tables + bgcolor so every
// mail app keeps the colours.
const LOGO = "https://golidee.com/brand/wordmark.png";
const MARK = "https://golidee.com/brand/favicon.png";
export const INK = "#1b1d22", MUTED = "#5f6470", GOLD_TEXT = "#9a6f12", GOLD = "#e9c46a";

export function brandShell({ subject, preheader = "", inner, address = MAIL_ADDRESS }) {
  return `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>${esc(subject)}</title></head>
<body style="margin:0;padding:0;background:#f2f2ef" bgcolor="#f2f2ef">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">${esc(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f2f2ef" style="background:#f2f2ef"><tr><td align="center" style="padding:28px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;border-radius:14px;overflow:hidden;border:1px solid #e3e2dc">
<tr><td bgcolor="#0b0c10" style="background:#0b0c10;padding:22px 30px">
<a href="https://golidee.com" style="text-decoration:none"><img src="${LOGO}" width="132" alt="GOLIDE" style="display:block;border:0;height:auto;width:132px;color:#ecedef;font:600 18px Arial,sans-serif;letter-spacing:4px"></a>
</td></tr>
<tr><td bgcolor="${GOLD}" style="background:${GOLD};height:3px;line-height:3px;font-size:0">&nbsp;</td></tr>
<tr><td bgcolor="#ffffff" style="background:#ffffff;padding:32px 30px 8px;font-family:Arial,Helvetica,sans-serif;color:${INK}">
${inner}
</td></tr>
<tr><td bgcolor="#ffffff" style="background:#ffffff;padding:8px 30px 28px;font-family:Arial,Helvetica,sans-serif">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-top:1px solid #ecebe6;padding-top:18px;width:100%"><tr>
<td width="44" valign="top" style="padding-top:18px"><img src="${MARK}" width="36" height="36" alt="" style="display:block;border:0;border-radius:9px"></td>
<td valign="top" style="padding:18px 0 0 12px;font-size:14px;line-height:1.45;color:${INK}"><strong style="font-weight:600">GOLIDE</strong><br>
<span style="color:${MUTED}">Software, markets and research &middot; Lusaka</span><br>
<a href="https://golidee.com" style="color:${GOLD_TEXT};text-decoration:none">golidee.com</a></td></tr></table>
</td></tr>
<tr><td bgcolor="#f7f7f4" style="background:#f7f7f4;padding:16px 30px;font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:1.5;color:#8a8e98">
Sent by GOLIDE from ${esc(address)}. Reply to this email to reach us.
</td></tr>
</table></td></tr></table></body></html>`;
}

export function emailHtml({ subject, body }) {
  const paragraphs = clean(body).split(/\n{2,}/).map((p) =>
    `<p style="margin:0 0 16px;font-size:16px;line-height:1.65;color:${INK}">${esc(p).replace(/\n/g, "<br>")}</p>`).join("");
  return brandShell({ subject, preheader: clean(body).slice(0, 120), inner: paragraphs });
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

/** A simple system email from hello@ in the GOLIDE design. */
export async function sendMail(env, { to, subject, body }) {
  const address = clean(to).toLowerCase();
  if (!EMAIL.test(address)) throw new Error("enter a valid email address");
  if (!clean(subject)) throw new Error("subject is required");
  if (!clean(body)) throw new Error("message is empty");
  const id = await deliver(env, { from: MAIL_FROM, to: [address], reply_to: MAIL_ADDRESS, subject: clean(subject),
    html: emailHtml({ subject, body }), text: clean(body) + "\n\nGOLIDE · golidee.com" });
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
<p style="margin:26px 0 8px"><a href="${esc(link)}" style="display:inline-block;background:#0b0c10;color:#ffffff;padding:13px 24px;border-radius:999px;font-weight:600;text-decoration:none;font-size:15px">Upload recording</a></p>`;
  return brandShell({ subject: title, preheader: `${label} script ready: record ${window}`, inner });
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
