// node --test tests/worker/triage.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { classify, ruleLabel } from "../../worker/triage.js";

const COMMEUNE = {
  from: "tabitha.caldermark@commeunethrivehub.info", subject: "Re: G$LIDE - Is This You?",
  body: "Quick one - is @esiah.1 your YouTube channel? We've crafted a system that's helped creators generate an additional 20,000+ (USD) in revenue from YouTube in a month... We work exclusively on a results-based compensation model. https://www.loom.com/share/16356c2ca9314d70932949fcbef75ae9",
};

test("the 2026-10-30 growth-agency email is a pitch", () => {
  assert.equal(ruleLabel(COMMEUNE).label, "pitch");
});

test("a paid sponsorship is an opportunity, a viewer is a message, no-reply is an update", () => {
  assert.equal(ruleLabel({ from: "anna@acme.com", subject: "Sponsored segment", body: "We'd like a sponsored segment in your next video; our budget is 300 dollars." }).label, "opportunity");
  assert.equal(ruleLabel({ from: "john@gmail.com", subject: "robots", body: "Loved the Microduck video, how do they train them?" }).label, "message");
  assert.equal(ruleLabel({ from: "noreply@service.com", subject: "Your receipt", body: "Thanks" }).label, "update");
});

test("without a model key the rules decide", async () => {
  assert.equal((await classify({}, COMMEUNE)).label, "pitch");
});

test("a newsletter is an update without asking the model, and the model's answer is used for people", async () => {
  let asked = 0;
  const env = { AI: { run: async () => { asked += 1; return { response: { label: "opportunity", reason: "They offer to pay." } }; } } };
  assert.equal((await classify(env, { from: "stan@list.example", subject: "Top 15", body: "Our sponsors this week", bulk: true })).label, "update");
  assert.equal(asked, 0);
  assert.equal((await classify(env, { from: "ann@shop.example", subject: "Hi", body: "Hello" })).label, "opportunity");
});

test("the model alone never sends a person to Spam (2026-12-23: it did, to a plain Gmail message)", async () => {
  const env = { AI: { run: async () => ({ response: { label: "spam", reason: "Throwaway domain." } }) } };
  assert.equal((await classify(env, { from: "client@gmail.com", subject: "A film", body: "Can you make one for our shop?" })).label, "message");
  assert.equal((await classify(env, { from: "x@prize.top", subject: "You won", body: "Send your seed phrase" })).label, "spam");
});

const FAKE = { name: "Namecheap", from: "0df29ac49a21db4a2e1fe2c9d38af784@hinome-japan.com", subject: "Warning regarding service suspension for the domain golidee.com",
  body: "Action required: payment failed for golidee.com. Your domain has been suspended. Log in, update your payment method and pay the open invoice. The domain comes back as soon as the payment clears." };

test("the fake Namecheap of 2026-12-25 is a scam, whatever the model says, and the reason names where it came from", async () => {
  const env = { AI: { run: async () => ({ response: { label: "message", reason: "A person." } }) } };
  const got = await classify(env, FAKE);
  assert.equal(got.label, "scam");
  assert.match(got.reason, /Namecheap.*hinome-japan\.com/);
  for (const other of [{ name: "PayPal Support", from: "noreply@paypal-billing.com" }, { name: "Billing Dept", from: "a@mail.example" }, { name: "", from: "service@namecheap.account-help.net" }, { name: "GOLIDE Admin", from: "x@gmail.com" }]) {
    assert.equal((await classify({}, { ...FAKE, ...other })).label, "scam", other.name + other.from);
  }
});

test("the real companies, people who mention them and ordinary notices are never called scams", async () => {
  const label = async (m) => (await classify({}, { ...FAKE, ...m })).label;
  assert.notEqual(await label({ from: "support@namecheap.com" }), "scam");
  assert.notEqual(await label({ from: "billing@mail.namecheap.com" }), "scam");
  assert.notEqual(await label({ name: "Buffer", from: "hello@buffer.com", subject: "Payment failed", body: "We could not charge your card. Update your payment method." }), "scam");
  assert.notEqual(await label({ name: "Loom", from: "billing@loom.com", subject: "Payment failed", body: "Your subscription has expired. Update your payment method." }), "scam");
  assert.notEqual(await label({ name: "Ann from Stripe Tees", from: "ann@tees.example", subject: "A film", body: "Can you make one? Sign in to our shop to see it." }), "scam");
  assert.notEqual(await label({ name: "Derrick", from: "d@gmail.com", subject: "Fwd: " + FAKE.subject }), "scam");
  assert.notEqual(await label({ name: "Google", from: "", body: "Your account expired, log in" }), "scam");      // no address kept: nothing to compare
});
