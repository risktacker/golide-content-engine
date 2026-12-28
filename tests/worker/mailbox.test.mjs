// The GOLIDE inbox (owner 2026-12-23): real emails in, folders, search, drafts and sending, against a real SQLite database.
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { framePage, handleMail, mailClock, newText, outgoing, people, receiveMail, tidyHtml, unreadCount } from "../../worker/mailbox.js";

export function world(extra = {}) {
  const raw = new DatabaseSync(":memory:");
  const stmt = (sql, args = []) => ({ bind: (...a) => stmt(sql, a), first: async () => raw.prepare(sql).get(...args) ?? null, all: async () => ({ results: raw.prepare(sql).all(...args) }),
    run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...args).changes) } }) });
  const files = new Map();
  const MAIL = { files, put: async (k, v, o) => { files.set(k, { bytes: typeof v === "string" ? new TextEncoder().encode(v) : new Uint8Array(v), type: o?.httpMetadata?.contentType }); },
    get: async (k) => { const f = files.get(k); return f ? { body: f.bytes, size: f.bytes.length, text: async () => new TextDecoder().decode(f.bytes), arrayBuffer: async () => f.bytes.buffer.slice(f.bytes.byteOffset, f.bytes.byteOffset + f.bytes.length) } : null; },
    delete: async (k) => { for (const x of [k].flat()) files.delete(x); } };
  return { DB: { prepare: (sql) => stmt(sql), raw }, MAIL, RESEND_API_KEY: "test", ...extra };
}
export async function arrive(env, to, source, from = "bounce+1@servers.example") {
  const seen = {};
  await receiveMail({ to, from, raw: new Blob([source.replace(/\r?\n/g, "\r\n")]).stream(), setReject: (r) => { seen.rejected = r; }, forward: async (a) => { seen.forwarded = a; } }, env);
  return seen;
}
const call = async (env, method, path, body) => {
  const url = new URL("https://studio.golidee.com/api/mail/" + path);
  const res = await handleMail(new Request(url, { method, ...(body === undefined ? {} : { body: typeof body === "string" ? body : JSON.stringify(body) }) }), env, url);
  return { status: res.status, headers: res.headers, data: /json/.test(res.headers.get("content-type")) ? await res.json() : await res.text() };
};
const inbox = async (env, q = "") => (await call(env, "GET", "threads?" + q)).data.threads;
const ANN = `From: "Ann Lee" <ann@shop.example>
To: studio@golidee.com
Cc: Bob <bob@shop.example>
Subject: =?UTF-8?B?RmlsbSBmb3Igb3VyIGFwcCDwn46s?=
Message-ID: <a1@shop.example>
Date: Wed, 23 Dec 2026 10:00:00 +0000
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="x"

--x
Content-Type: multipart/related; boundary="y"

--y
Content-Type: text/html; charset=utf-8

<p onclick="steal()">Hi, can you make a film?</p><script>alert(1)</script><img src="cid:logo1"><a href="javascript:alert(2)">x</a><div class="gmail_quote">older</div>
--y
Content-Type: image/png; name="logo.png"
Content-ID: <logo1>
Content-Disposition: inline; filename="logo.png"
Content-Transfer-Encoding: base64

iVBORw0KGgo=
--y--
--x
Content-Type: application/pdf; name="contract.pdf"
Content-Disposition: attachment; filename="contract.pdf"
Content-Transfer-Encoding: base64

JVBERi0xLjQ=
--x--
`;

test("an email is kept whole: the person, the address it came to, its html, pictures and files", async () => {
  const env = world({ EMAIL_FORWARD_TO: "copy@x.example" });
  assert.equal((await arrive(env, "studio@golidee.com", ANN)).forwarded, "copy@x.example");
  const [row] = await inbox(env);
  assert.equal(row.participant_ref, "ann@shop.example");          // never the server's bounce address
  assert.equal(row.sender_name, "Ann Lee");
  assert.equal(row.mailbox, "studio");
  assert.equal(row.subject, "Film for our app 🎬");
  assert.equal(row.has_files, 1);
  const { data } = await call(env, "GET", "thread/" + row.id);
  const [m] = data.messages;
  assert.deepEqual(m.files.map((f) => [f.name, f.inline]), [["logo.png", true], ["contract.pdf", false]]);
  const page = await call(env, "GET", "body/" + m.id);
  assert.doesNotMatch(page.data, /<script|onclick|javascript:/i);
  assert.match(page.data, new RegExp(`/api/mail/file/${m.id}/0\\?show=1`));
  assert.match(page.headers.get("content-security-policy"), /default-src 'none'.*sandbox/);
  const pdf = await call(env, "GET", `file/${m.id}/1`);
  assert.equal(pdf.data, "%PDF-1.4");
  assert.match(pdf.headers.get("content-disposition"), /^attachment; filename="contract.pdf"/);
});

test("an address that does not exist is refused; plus-tags and postmaster find their box", async () => {
  const env = world();
  assert.match((await arrive(env, "random@golidee.com", ANN)).rejected, /does not exist/);
  await arrive(env, "studio+client@golidee.com", ANN);
  await arrive(env, "postmaster@golidee.com", ANN.replace("a1@", "a2@"));
  assert.deepEqual((await inbox(env)).map((t) => t.mailbox).sort(), ["admin", "studio"]);
});

test("the same message delivered twice is kept once", async () => {
  const env = world();
  await arrive(env, "studio@golidee.com", ANN); await arrive(env, "studio@golidee.com", ANN);
  assert.equal((await inbox(env))[0].msg_count, 1);
});

test("a newsletter goes to Updates and does not count as unread for him", async () => {
  const env = world();
  await arrive(env, "hello@golidee.com", `From: Stan <stan@list.example>\nTo: hello@golidee.com\nSubject: Top 15\nMessage-ID: <n1@list.example>\nList-Unsubscribe: <https://list.example/u/1>\n\nThe week.`);
  assert.equal((await inbox(env, "tab=primary")).length, 0);
  const [row] = await inbox(env, "tab=updates");
  assert.equal(row.label, "update"); assert.equal(row.unsubscribe, "https://list.example/u/1");
  assert.equal(await unreadCount(env.DB), 0);
});

function resend(t) {
  const sent = [];
  t.mock.method(globalThis, "fetch", async (url, init) => { sent.push({ url: String(url), headers: init.headers, body: JSON.parse(init.body) }); return new Response(JSON.stringify({ id: "re_" + sent.length })); });
  return sent;
}

test("a reply leaves from the address they wrote to, threaded, with the file, and stays in one conversation", async (t) => {
  const env = world(), sent = resend(t);
  await arrive(env, "studio@golidee.com", ANN);
  const [row] = await inbox(env), first = (await call(env, "GET", "thread/" + row.id)).data.messages[0];
  const draft = (await call(env, "POST", "drafts", { thread_id: row.id, mailbox: "studio", to: "Ann Lee <ann@shop.example>", cc: "bob@shop.example", subject: "Re: " + row.subject, html: "<p>Yes <b>we can</b><script>x</script></p>", quote_id: first.id })).data;
  assert.equal((await call(env, "PUT", `drafts/${draft.id}/file?name=price.txt`, "49")).data.files.length, 1);
  const done = await call(env, "POST", `drafts/${draft.id}/send`);
  assert.equal(done.status, 200, JSON.stringify(done.data));
  const mail = sent[0].body;
  assert.equal(mail.from, "GOLIDE Studio <studio@golidee.com>"); assert.equal(mail.reply_to, "studio@golidee.com");
  assert.deepEqual(mail.to, ['"Ann Lee" <ann@shop.example>']); assert.deepEqual(mail.cc, ["bob@shop.example"]);
  assert.equal(mail.headers["In-Reply-To"], "<a1@shop.example>");
  assert.equal(Buffer.from(mail.attachments[0].content, "base64").toString(), "49");
  assert.match(mail.html, /<b>we can<\/b>/); assert.doesNotMatch(mail.html, /script/); assert.match(mail.html, /gmail_quote/);
  assert.equal((await call(env, "POST", `drafts/${draft.id}/send`)).status, 400);     // gone once sent
  assert.equal(sent.length, 1);
  // their answer carries Resend's own message id, unknown to us: matched by person and subject
  await arrive(env, "studio@golidee.com", `From: Ann Lee <ann@shop.example>\nTo: studio@golidee.com\nSubject: Re: =?UTF-8?B?RmlsbSBmb3Igb3VyIGFwcCDwn46s?=\nMessage-ID: <a9@shop.example>\nIn-Reply-To: <unknown@ses.example>\n\nGreat, thanks.`);
  const all = await inbox(env);
  assert.equal(all.length, 1); assert.equal(all[0].msg_count, 3); assert.equal(all[0].unread, 1);
});

test("a new email waits in Sent, not the inbox, until they answer; two taps send it once", async (t) => {
  const env = world(), sent = resend(t);
  const d = (await call(env, "POST", "drafts", { mailbox: "esiah", to: "new@client.example", subject: "Hello", html: "<p>Hi</p>" })).data;
  const both = await Promise.all([call(env, "POST", `drafts/${d.id}/send`), call(env, "POST", `drafts/${d.id}/send`)]);
  assert.deepEqual(both.map((r) => r.status).sort(), [200, 400]); assert.equal(sent.length, 1);
  assert.equal((await inbox(env)).length, 0); assert.equal((await inbox(env, "place=sent")).length, 1);
  await arrive(env, "esiah@golidee.com", `From: new@client.example\nTo: esiah@golidee.com\nSubject: Re: Hello\nMessage-ID: <q@client.example>\n\nHi back`);
  assert.equal((await inbox(env))[0].msg_count, 2);
});

test("a failed send stays a draft with the reason, and nothing is lost", async (t) => {
  const env = world();
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ message: "domain is paused" }), { status: 403 }));
  const d = (await call(env, "POST", "drafts", { mailbox: "hello", to: "a@b.example", subject: "S", html: "<p>Long words</p>" })).data;
  assert.match((await call(env, "POST", `drafts/${d.id}/send`)).data.error, /domain is paused/);
  const [kept] = (await call(env, "GET", "drafts")).data.drafts;
  assert.match(kept.html, /Long words/); assert.match(kept.error, /paused/);
});

test("folders: archive, star, snooze and back, spam, trash, delete for good", async () => {
  const env = world();
  await arrive(env, "studio@golidee.com", ANN);
  const id = (await inbox(env))[0].id, act = (action, more = {}) => call(env, "POST", "act", { ids: [id], action, ...more });
  await act("star"); assert.equal((await inbox(env, "place=starred")).length, 1);
  await act("archive"); assert.equal((await inbox(env)).length, 0); assert.equal((await inbox(env, "place=archive")).length, 1);
  await act("inbox"); assert.equal((await inbox(env)).length, 1);
  assert.equal((await act("snooze", { until: "2020-01-01" })).status, 400);
  await act("snooze", { until: new Date(Date.now() + 5000).toISOString() }); assert.equal((await inbox(env, "place=snoozed")).length, 1);
  env.DB.raw.exec("UPDATE inbox_threads SET snooze_until='2020-01-01T00:00:00.000Z'");
  await mailClock(env); assert.equal((await inbox(env))[0].unread, 1);
  await act("delete"); assert.equal((await inbox(env)).length, 1);                  // never straight from the inbox
  await act("trash"); await act("delete");
  assert.equal((await inbox(env, "place=trash")).length, 0); assert.equal(env.MAIL.files.size, 0);
});

test("a blocked sender goes to Trash; an unknown action or a prototype name changes nothing", async () => {
  const env = world();
  await arrive(env, "studio@golidee.com", ANN);
  const id = (await inbox(env))[0].id;
  assert.equal((await call(env, "POST", "act", { ids: [id], action: "constructor" })).status, 400);
  await call(env, "POST", "act", { ids: [id], action: "block" });
  await arrive(env, "studio@golidee.com", ANN.replace("a1@", "b2@").replace("RmlsbSBmb3Igb3VyIGFwcCDwn46s", "T3RoZXI="));
  assert.equal((await inbox(env)).length, 0);
});

test("search finds words, senders, files and boxes", async () => {
  const env = world();
  await arrive(env, "studio@golidee.com", ANN);
  for (const q of ["film", "from:ann", "contract.pdf", "has:attachment", "is:unread", "in:studio", "subject:app", "to:bob", '"make a film"'])
    assert.equal((await inbox(env, "q=" + encodeURIComponent(q))).length, 1, q);
  for (const q of ["nothinghere", "from:zed", "in:legal", "'; DROP TABLE inbox_threads;--"]) assert.equal((await inbox(env, "q=" + encodeURIComponent(q))).length, 0, q);
});

test("scheduled mail goes out when its time comes", async (t) => {
  const env = world(), sent = resend(t);
  const d = (await call(env, "POST", "drafts", { mailbox: "hello", to: "a@b.example", subject: "Later", html: "<p>x</p>" })).data;
  assert.equal((await call(env, "POST", `drafts/${d.id}/schedule`, { at: new Date(Date.now() + 3600e3).toISOString() })).status, 200);
  assert.equal((await mailClock(env)).sent, 0);
  env.DB.raw.exec("UPDATE mail_drafts SET send_at='2020-01-01T00:00:00.000Z'");
  assert.equal((await mailClock(env)).sent, 1); assert.equal(sent.length, 1);
});

test("a new address works at once and can be switched off; hello@ stays", async () => {
  const env = world();
  assert.equal((await call(env, "POST", "boxes", { name: "Max", display: "Max", purpose: "Sales", create: true })).data.name, "max");
  await arrive(env, "max@golidee.com", ANN); assert.equal((await inbox(env, "box=max")).length, 1);
  await call(env, "POST", "boxes", { name: "max", active: false });
  assert.match((await arrive(env, "max@golidee.com", ANN.replace("a1@", "z@"))).rejected, /not exist/);
  assert.equal((await call(env, "POST", "boxes", { name: "hello", active: false })).status, 400);
  assert.equal((await call(env, "POST", "boxes", { name: "a b" })).status, 400);
});

test("small tools", () => {
  assert.deepEqual(people('"Lee, Ann" <ann@x.example>, bob@x.example; bob@x.example'), [{ name: "Lee, Ann", email: "ann@x.example" }, { name: "", email: "bob@x.example" }]);
  assert.throws(() => people("ann@x.example, nobody"), /nobody/);
  assert.equal(tidyHtml('<p>a<img src=x onerror=1><a href="javascript:1">b</a><a href="https://x.example/?a=1&amp;b=2">c</a></p></div>'), '<p>ab<a href="https://x.example/?a=1&amp;b=2">c</a></p>');
  assert.equal(newText("New\n\nOn Tue, Dec 1, 2026 at 10:00 Ann <a@b.c>\nwrote:\n> old"), "New");
  assert.match(outgoing({ name: "esiah", display: "Esiah Kapinga", look: "plain", signature: "" }, { subject: "s", html: "<p>Hi</p>" }).text, /^Hi\n\nEsiah Kapinga\nFounder, GOLIDE/);
  assert.match(framePage("<p>x</p>", "1", [], false).headers.get("content-security-policy"), /img-src 'self' data:;/);
});

test("what leaves has our look: who writes, the film itself, the sites that list us only on a first email", () => {
  const esiah = { name: "esiah", display: "Esiah Kapinga", look: "plain", purpose: "Esiah, founder", signature: "" };
  const first = outgoing(esiah, { subject: "A film", html: '<p>Hi,</p><p><a href="https://golidee.com/films/posy">https://golidee.com/films/posy</a></p>' }).html;
  assert.match(first, /films\/posy\.jpg/); assert.match(first, /Watch the film/); assert.match(first, /Founder, GOLIDE/); assert.match(first, /peerpush\.com\/p\/golide/);
  assert.equal(/<a [^>]*style="[^"]*"[^>]*style=/.test(first), false);
  const answer = outgoing(esiah, { subject: "Re", html: "<p>Yes</p>", quoted: { when: "Thu", who: "Ann", body: "Hello?" } }).html;
  assert.equal(/peerpush/.test(answer), false); assert.match(answer, /Ann wrote/);
  assert.match(outgoing({ ...esiah, name: "support", display: "GOLIDE Support", look: "brand" }, { subject: "x", html: "<p>Hi</p>" }).html, /wordmark-dark/);
  assert.match(outgoing({ ...esiah, signature: "Esiah\nLusaka" }, { subject: "x", html: "<p>Hi</p>" }).html, /Lusaka/);
});

test("a scam goes to Spam in red with its reason; Not spam is his word and stays", async () => {
  const env = world(), fake = (id, more = "") => `From: "Namecheap" <x1@hinome-japan.com>\nTo: hello@golidee.com\nSubject: Your domain is suspended\nMessage-ID: <${id}@h.example>\n${more}\nPayment failed for golidee.com. Log in and pay the open invoice.\n`;
  await arrive(env, "hello@golidee.com", fake("s1"));
  assert.equal((await inbox(env)).length, 0);
  const [t] = await inbox(env, "place=spam");
  assert.equal(t.label, "scam");
  assert.match(t.label_reason, /came from hinome-japan\.com/);
  await call(env, "POST", "act", { ids: [t.id], action: "notspam" });
  await arrive(env, "hello@golidee.com", fake("s2", "References: <s1@h.example>\n"));
  assert.equal((await inbox(env)).length, 1);
});

test("a system email never leaves as bare lines: it opens with a headline, its facts on a slip, nothing in it can carry html", async () => {
  const { emailHtml } = await import("../../worker/mail.js");
  assert.match(emailHtml({ subject: "Your clips <b>", body: "Hello" }), /<h1[^>]*>Your clips &lt;b&gt;<\/h1>/);
  assert.match(emailHtml({ subject: "s", title: "9 clips", body: "Hello", facts: [["Clips", "<i>9"]] }), /9 clips[\s\S]*&lt;i&gt;9/);
});
