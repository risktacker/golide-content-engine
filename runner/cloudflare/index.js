// Every minute: how many customer jobs wait in Studio? Start that many machines (never more than MAX_MACHINES at once).
// A machine takes one job, does it and switches itself off, so an idle GoClip costs nothing.
import { Container } from "@cloudflare/containers";

export class GoclipMachine extends Container {
  sleepAfter = "4h";
  enableInternet = true;
  async begin(vars) { await this.start({ envVars: vars, enableInternet: true }); }
  onError(error) { console.log(JSON.stringify({ goclip_machine: "error", error: String(error?.message || error) })); }
}

export async function wake(env, fetcher = fetch) {
  const can = `edit=${env.ANTHROPIC_API_KEY ? 1 : 0}&links=${env.APIFY_TOKEN ? 1 : 0}`;
  const res = await fetcher(`${env.STUDIO}/api/runner/queue?${can}`, { headers: { authorization: `Bearer ${env.GOCLIP_RUNNER_KEY}`, "user-agent": "GOLIDE-GoClip-Runner/1.0" } });
  if (!res.ok) throw new Error(`Studio answered ${res.status}`);
  const { waiting, running } = await res.json();
  const start = Math.max(0, Math.min(waiting, Number(env.MAX_MACHINES || 5) - running));
  const vars = { GOLIDE_STUDIO_BASE_URL: env.STUDIO, GOCLIP_RUNNER_KEY: env.GOCLIP_RUNNER_KEY, GOCLIP_EDIT_MAX_USD: env.GOCLIP_EDIT_MAX_USD || "3" };
  for (const k of ["ANTHROPIC_API_KEY", "APIFY_TOKEN"]) if (env[k]) vars[k] = env[k];
  let started = 0;
  for (let i = 0; i < start; i += 25) {                  // 25 at a time; one that does not start never holds back the others
    const got = await Promise.allSettled(Array.from({ length: Math.min(25, start - i) }, () => env.MACHINE.get(env.MACHINE.idFromName(crypto.randomUUID())).begin(vars)));
    started += got.filter((g) => g.status === "fulfilled").length;
  }
  return started;
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(wake(env).then((n) => n && console.log(JSON.stringify({ goclip_machines_started: n })), (e) => console.log(JSON.stringify({ goclip_wake: "error", error: String(e?.message || e) }))));
  },
  async fetch() { return new Response("GoClip runner"); },
};
