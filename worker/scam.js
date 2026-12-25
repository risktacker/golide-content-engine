// Scams (owner 2026-12-25: a "Namecheap" email about golidee.com came from hinome-japan.com and sat in the inbox as "A person
// writing to you"). Two facts decide, no model: does the address belong to the company the email says it is, and does it push
// him to pay or sign in. The reason names the address, because a phone hides it.

// the company names scammers wear most -> the domains those companies really write from
const REAL = {
  namecheap: ["namecheap.com"], godaddy: ["godaddy.com", "secureserver.net"], cloudflare: ["cloudflare.com"], hostinger: ["hostinger.com"], icann: ["icann.org"],
  paypal: ["paypal.com", "paypal.co.uk"], stripe: ["stripe.com"], payoneer: ["payoneer.com"], wise: ["wise.com"], visa: ["visa.com"], mastercard: ["mastercard.com"],
  google: ["google.com", "googlemail.com", "youtube.com", "withgoogle.com"], gmail: ["google.com"], youtube: ["youtube.com", "google.com"], adsense: ["google.com"],
  apple: ["apple.com", "icloud.com"], icloud: ["apple.com", "icloud.com"], microsoft: ["microsoft.com", "microsoftonline.com", "office.com", "outlook.com"], outlook: ["microsoft.com", "outlook.com"],
  facebook: ["facebook.com", "facebookmail.com", "meta.com"], meta: ["meta.com", "facebookmail.com", "facebook.com"], instagram: ["instagram.com", "facebookmail.com", "meta.com"], whatsapp: ["whatsapp.com", "meta.com"],
  linkedin: ["linkedin.com"], tiktok: ["tiktok.com", "bytedance.com"], amazon: ["amazon.com", "amazon.co.uk", "amazonaws.com", "amazonses.com"], netflix: ["netflix.com"], dhl: ["dhl.com"], fedex: ["fedex.com"], ups: ["ups.com"],
  whop: ["whop.com"], openai: ["openai.com"], anthropic: ["anthropic.com", "claude.ai"], claude: ["anthropic.com", "claude.ai", "claude.com"], github: ["github.com"], elevenlabs: ["elevenlabs.io"], buffer: ["buffer.com"], resend: ["resend.com"],
  exness: ["exness.com"], ftmo: ["ftmo.com"], binance: ["binance.com"], coinbase: ["coinbase.com"], golide: ["golidee.com"], golidee: ["golidee.com"],
};
// "Namecheap", "Namecheap Billing", "PayPal Support Team", "service@paypal.com": the company itself, not a person who mentions it
const OFFICE = new Set(("the inc llc ltd com net io team support service services billing account accounts security alert alerts notice notification notifications customer care help helpdesk center centre domain domains "
  + "domainrenewal renewal renewals admin administrator no noreply reply info payments payment invoice invoices verification studio ads business workspace pay via from and of").split(" "));
const THREAT = /\b(suspend(ed|sion)?|terminat(ed|ion)|deactivat(ed|ion)|disabled|restricted|on hold|locked|blocked|expir(es?|ed|ing|ation)|overdue|past due|payment (has )?(failed|declined)|could not (charge|process|renew)|unable to (charge|process|renew)|unauthori[sz]ed|unusual (activity|sign-?in)|final (notice|warning)|will be (deleted|closed|removed))\b/i;
const DEMAND = /\b(pay (the|your|now|this)|payment (method|details)|open invoice|billing (information|details)|update your|log ?in|sign ?in|verify (your|now)|confirm your|restore|renew(al)? (now|your|today)|reactivate|click (here|below|the)|act now)\b/i;
const THING = /\b(domain|hosting|dns|website|mailbox|e-?mail|account|subscription|channel|page|wallet|card)\b/i;

const PERSONAL = /^(gmail|googlemail|outlook|hotmail|live|icloud|me|yahoo|proton|protonmail)\.[a-z.]{2,6}$/;    // anyone's own mailbox, not a dressed-up company

const wordsOf = (s) => String(s || "").toLowerCase().normalize("NFKC").split(/[^a-z0-9]+/).filter(Boolean);
export const hostOf = (email) => String(email || "").toLowerCase().split("@").pop().trim();
const belongs = (host, domains) => domains.some((d) => host === d || host.endsWith("." + d)) || (domains.includes("amazon.com") && /(^|\.)amazon\.(com?\.)?[a-z]{2,3}$/.test(host));

/** The company an email's sender name claims to be, or "". */
export function claims(name) {
  const words = wordsOf(name), brand = words.find((w) => Object.hasOwn(REAL, w));
  return brand && words.every((w) => Object.hasOwn(REAL, w) || OFFICE.has(w) || /^\d+$/.test(w)) ? brand : "";
}
const shown = (name) => String(name).replace(/\s+/g, " ").trim().slice(0, 60);

/** { reason } when the email is a scam by its own facts, else null. */
export function scam({ name = "", from = "", subject = "", body = "" }) {
  const host = hostOf(from), text = `${subject}\n${body}`.slice(0, 20000);
  if (!host) return null;                                   // older mail was stored without its address: nothing to compare
  const push = THREAT.test(text) && DEMAND.test(text);
  const brand = claims(name);
  if (brand && !belongs(host, REAL[brand])) {
    if (push || DEMAND.test(text) || THREAT.test(text)) return { reason: `It says it is ${shown(name)}, but it came from ${host}. Do not click, pay or sign in from it.` };
    return null;
  }
  if (brand) return null;                                   // the company's own domain (a forged one fails DMARC and is in Spam already)
  // an address dressed up as a company: namecheap-billing.com, paypal.secure-login.net
  const worn = !PERSONAL.test(host) && wordsOf(host).find((w) => w.length > 4 && Object.hasOwn(REAL, w) && !belongs(host, REAL[w]));
  if (worn && push) return { reason: `The address ${host} only looks like ${worn[0].toUpperCase() + worn.slice(1)}. Do not click, pay or sign in from it.` };
  // no known company: a stranger who says OUR domain or mailbox is in trouble
  const ours = /\bgolidee\.com\b/i.test(text) && /\b(domain|hosting|dns|mailbox|e-?mail (account|storage)|website)\b/i.test(text);
  if (ours && push && THING.test(text) && !/^\s*(re|fwd?)\s*:/i.test(subject) && !belongs(host, ["golidee.com", ...REAL.namecheap, ...REAL.cloudflare, ...REAL.google, ...REAL.icann])) {
    return { reason: `It says golidee.com is in trouble and asks you to pay or sign in, but ${host} does not run your domain. Your domain is at Namecheap and Cloudflare.` };
  }
  return null;
}
