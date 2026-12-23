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
