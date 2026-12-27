// What Cloudflare starts (wrangler.jsonc main). The Worker itself is index.js; this adds the one door golidee.com uses for GoClip's emails.
// A named entrypoint is reached only through a service binding (golide wrangler.jsonc GOCLIP_MAIL), never from the internet.
import { WorkerEntrypoint } from "cloudflare:workers";
import { dueMails, mailsTaken, openedAt } from "./goclip-mails.js";

export { default } from "./index.js";
export class GoclipMail extends WorkerEntrypoint {
  due() { return dueMails(this.env); }
  opened() { return openedAt(this.env); }
  taken(ids) { return mailsTaken(this.env, ids); }
}
