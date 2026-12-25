// External videos (owner direction 2026-11-03): any day, any time, outside the schedule.
//
// The owner uploads his own recording and pastes the script he read (so the words can be
// cross-checked against the audio). Optional: a link for the description and captions, and a
// reference (a picture of the real thing, or a link to it). The engine builds the video from
// these instead of its own script, then publishes it as soon as it is built.

export const CHANNEL_ID = "UCqaXVBSBz7iQsRHOupKt-3w";

const LONG_SCORES = {
  click_promise: 9, thumbnail_title_fit: 9, narrative_engine: 9, visual_depth: 9, evidence_strength: 8,
  retention_design: 9, broad_relevance: 8, novelty: 8, revenue_fit: 7,
};

const SHORT_SCORES = {
  scroll_stop: 9, visual_payoff: 9, curiosity_gap: 9, retention_design: 9, broad_relevance: 8,
  evidence_strength: 8, novelty: 8, replay_or_loop: 8, revenue_fit: 6,
};

// 2026-11-17 (owner): the styles a Goli video may use. Free ones (no model call) listed by key; paid ones (a model
// writes the scene) with how many, 0 to 20. Anything else is dropped. Null when nothing usable was sent.
const FREE_LOOKS = ["puppets", "white", "layers", "circuit", "glass", "xray", "blueprint"];
const PAID_LOOKS = [];   // 2026-11-18: every style is a free kit now
export function cleanLooks(value) {
  if (!value || typeof value !== "object") return null;
  const free = Array.isArray(value.free) ? [...new Set(value.free.map(String).filter((k) => FREE_LOOKS.includes(k)))] : [...FREE_LOOKS];
  const paid = {};
  for (const [key, n] of Object.entries(value.paid && typeof value.paid === "object" ? value.paid : {})) {
    const count = Math.max(0, Math.min(20, Math.round(Number(n) || 0)));
    if (PAID_LOOKS.includes(key) && count) paid[key] = count;
  }
  // owner 2026-11-26: the living studio (3D room, live Goli) for this video, a TRIAL tick next to the styles
  return value.live === true ? { free, paid, live: true } : { free, paid };
}

function text(value, max = 20000) {
  return String(value ?? "").trim().slice(0, max);
}

function lusakaStamp(date) {
  const iso = new Date(date.getTime() + 2 * 3600 * 1000).toISOString(); // Africa/Lusaka, UTC+2
  return iso.slice(0, 10) + "-" + iso.slice(11, 13) + iso.slice(14, 16);
}

// "2027-01-02T19:30" from the form is Lusaka time (UTC+2, no summer time).
function publishTime(value, now) {
  const v = text(value, 40);
  if (!v) return null;
  const at = new Date(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(v) ? v + ":00+02:00" : v);
  if (Number.isNaN(at.getTime())) throw new Error("Choose the publish date again.");
  if (at.getTime() < now.getTime() + 12 * 3600e3) throw new Error("Choose a time at least 12 hours from now, or leave the date empty to publish when it is ready.");
  if (at.getTime() > now.getTime() + 180 * 86400e3) throw new Error("Choose a date within the next 6 months.");
  return at;
}

// One link a line: "Claude: https://claude.ai", or only the address.
export function cleanLinks(value) {
  return text(value, 4000).split("\n").map((l) => l.trim()).filter(Boolean).slice(0, 12).map((line) => {
    const url = line.match(/https:\/\/\S+$/)?.[0];
    if (!url) throw new Error(`This line needs a link that starts with https:// at its end: ${line.slice(0, 60)}`);
    return { label: line.slice(0, -url.length).replace(/[\s:\-]+$/, "").slice(0, 80) || "Link", url };
  });
}

export function buildExternalSpec(payload, now = new Date()) {
  const title = text(payload.title, 100);
  const script = text(payload.script);
  const voice = text(payload.voice_ref);
  const link = text(payload.link, 600);
  const referenceRef = text(payload.reference_ref);
  const referenceLink = text(payload.reference_link, 600);
  // owner 2026-12-25: "My video": only the video is uploaded; the engine cuts, grades and edits it (edit/footage.py)
  const footage = payload.voice === "video", video = text(payload.video_ref);
  if (footage && !/^r2:\/\/temp\/goclip\/source\/[^/]+$/.test(video)) throw new Error("Upload your video first.");
  if (footage && !["short", "long"].includes(payload.format)) throw new Error("Choose the format: Short or Long video.");
  if (!footage && script.split(/\s+/).filter(Boolean).length < 8) throw new Error("Paste the script you recorded.");
  const ai = payload.voice === "ai";                      // owner 2026-12-25: the AI voice reads the pasted script
  if (!ai && !footage && !voice.startsWith("r2://")) throw new Error("Upload your recording first.");
  if (ai && script.split(/\s+/).length > 1200) throw new Error("The script is too long for one read. Keep it under 1,200 words.");
  const at = publishTime(payload.publish_at, now), links = cleanLinks(payload.links);
  const hashtags = text(payload.hashtags, 300).split(/[\s,]+/).map((t) => t.replace(/[^\p{L}\p{N}_]/gu, "")).filter(Boolean).slice(0, 8);
  for (const value of [link, referenceLink]) {
    if (value && !/^https?:\/\/\S+$/.test(value)) throw new Error("Links must start with https://");
  }
  if (referenceRef && !referenceRef.startsWith("r2://")) throw new Error("The reference picture did not finish uploading.");
  // 2026-11-17 (owner): a Short or a long video, in Goli or Inkee (the illustration engine)
  const format = payload.format === "long" ? "long" : "short";
  // Stickman (owner 2026-11-17): the third style, for Shorts (3D Shorts engine, 2026-11-22) and long videos (ReachMora)
  // "stickman_goli": Goli beside the Stickman scene as the explainer (owner's channel), chosen per video
  let style = ["goli", "illustration", "stickman", "stickman_goli"].includes(payload.video_style) ? payload.video_style : "goli";
  if (footage) style = "footage";
  // Stickman is on Shorts again (owner 2026-11-18, after the fast-cut Elon test); Stickman + Goli stays long only
  if (style === "stickman_goli" && format !== "long") style = "stickman";
  const id = "golide-external-" + lusakaStamp(now);
  const looks = style === "goli" ? cleanLooks(payload.looks) : null;
  return {
    id,
    ...(looks ? { looks } : {}),
    studio_managed: true,
    format,
    video_style: style,
    purpose: "external-video",
    title: title || "External video · " + lusakaStamp(now).slice(0, 10),
    brief: footage ? "The owner's own video, edited." : "A video built from the owner's own script and recording.",
    external: { title, script: footage ? "" : script, ...(footage ? { video_ref: video } : {}), link, reference_ref: referenceRef, reference_link: referenceLink, links, hashtags },
    ...(ai ? { voice_choice: "ai" } : { owner_voice_media_ref: footage ? video : voice }),
    owner_voice_required: true,
    budget_class: "scheduled",   // the engine accepts scheduled or independent only; this uses the normal short allocation
    generate_at: now.toISOString(),
    max_cost_usd: 6.0,
    production_authorized: true,
    output_destination: "render-and-upload",
    concept: { family: "owner-video", promise: "The owner's own script, illustrated", scores: format === "long" ? LONG_SCORES : SHORT_SCORES },
    platform_demand: { verdict: "pass", reason: "owner-started external video" },
    generation_parameters: {
      brand_preset: "golide-editorial", voice: ai ? "owner-choice" : "owner-recording-only", pacing: "fast", visual_density: 4,
      motion_intensity: 4, annotation_density: 3, avatar_frequency: 2, sound_design: 3, image_change_bias: 4,
      editorial_manifest: "beat-motion-audio-v1", schedule_rule: "studio-external-video",
    },
    music: { mood: "curious-tension" },
    avatar_reference_images: [],
    // No date: published as soon as it is built (a time already passed means "now" to the uploader). With a date the finished video is
    // kept in our storage and goes to YouTube on that day (orchestration/kept.py).
    release: { approved: true, channel_id: CHANNEL_ID, scheduled_at: (at || now).toISOString().replace(/\.\d{3}Z$/, "Z"), ...(at ? { keep: true } : {}) },
  };
}
