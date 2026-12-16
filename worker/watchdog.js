// 2026-12-16 (owner: "stuck runs... yes"): a production run that waits more than 10 minutes for a GitHub machine
// ("queued") while no run holding the production lock is working is cancelled and started again. A run waiting behind
// the lock (another state writer still running) is left alone: that wait is real work ahead of it. Called by the
// quarter-hour cron; each restart is written to cron_runs so the daily health email reports it.
const ENGINE_REPO = "risktacker/golide-content-engine";
const LOCK = /production-scheduler|rebuild-video|production-correction|flagship|daily-analytics|media-retention|transcript-probe/;

export async function restartStuckProduction(env, dispatchWorkflow, now = Date.now()) {
  const token = env.GITHUB_DISPATCH_TOKEN;
  if (!token) return { skipped: "no token" };
  const gh = (path, init = {}) => fetch(`https://api.github.com/repos/${ENGINE_REPO}${path}`, {
    ...init,
    headers: {
      "Authorization": `Bearer ${token}`, "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "golide-studio-watchdog",
    },
  });
  const list = async (status) => {
    const r = await gh(`/actions/runs?status=${status}&per_page=30`);
    return r.ok ? ((await r.json()).workflow_runs || []) : [];
  };
  const waiting = (await list("queued")).filter((r) => String(r.path || "").endsWith("production-scheduler.yml"));
  if (!waiting.length) return { waiting: 0 };
  const working = (await list("in_progress")).filter((r) => LOCK.test(String(r.path || "")));
  if (working.length) return { waiting: waiting.length, behind: working.map((r) => r.id) };
  const old = waiting.filter((r) => now - Date.parse(r.created_at) > 10 * 60 * 1000);
  if (!old.length) return { waiting: waiting.length, young: true };
  for (const r of old) {
    const c = await gh(`/actions/runs/${r.id}/cancel`, { method: "POST" });
    console.log(JSON.stringify({ watchdog: "cancel_stuck", run: r.id,
      minutes: Math.round((now - Date.parse(r.created_at)) / 60000), status: c.status }));
  }
  await dispatchWorkflow(env, "production-scheduler.yml");
  try {
    await env.DB.prepare(`INSERT INTO cron_runs(workflow,ok,detail,at) VALUES(?,1,?,?)`).bind("production-scheduler.yml",
      `watchdog restarted a run stuck in the queue (${old.map((r) => r.id).join(",")})`, new Date(now).toISOString()).run();
  } catch { /* the restart itself is what matters */ }
  return { restarted: old.map((r) => r.id) };
}
