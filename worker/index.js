import { ANALYTICS_SCHEMA, analyticsReport, storeAnalytics } from "./analytics.js";
import { keyedRows, saveKeyed, removeKeyed, keyedCredentials } from "./keyed.js";
import { WISHES_SCHEMA, listWishes, markWishDone, storeWishes } from "./wishes.js";
import { transcript } from "./transcript.js";
import { restartStuckProduction } from "./watchdog.js";
import { labelMissing } from "./triage.js";
import { buildExternalSpec, cleanLooks } from "./external.js";
import { handleContact } from "./contact.js";
import { sweepMedia } from "./storage.js";
import { ensureGoclipSchema, handleGoclipApi, handleGoclipMachine, refreshGoclipResults, removeJob } from "./goclip.js";
import { handleCockpit, handleRunner, handleSaas, sweepTasks, taskFromToken, taskMay } from "./goclip-saas.js";
import { collectHealth, renderHealth, sendHealthEmail } from "./health.js";
import { closeThread, deleteThread, emailScript, markRead, receiveMail, sendAndRecord, unreadCount } from "./mail.js";
import {
  ensureSocialOauthSchema,
  handleSocialOauthCallback,
  startSocialOauth,
  studioSocialConnectionRows,
  studioSocialCredential,
  tiktokSaved,
} from "./social-oauth.js";

const ADMIN_EMAILS = new Set(["esiahkapinga@gmail.com", "esiahsbusiness@gmail.com"]);
const ROUTES = {
  post: ["instagram", "facebook", "linkedin", "x"],
  short: ["instagram", "facebook", "linkedin", "youtube", "tiktok"],
  long: ["youtube", "instagram", "facebook", "linkedin", "tiktok"],
};
const LANES = new Set(["awareness","authority","proof","story","conversion","education","flexible"]);
const LIFECYCLE_WEIGHT = { IDEA:20, PRE_LAUNCH:75, NEW:100, ACTIVE:55, MATURE:20, PAUSED:0 };

const FALLBACK_PRODUCTS = [{
  id:"job-search-conversion-system",
  name:"Easy With Golide — Job Search Conversion System",
  lifecycle_status:"ACTIVE",
  target_audience:"Job seekers actively applying but not converting enough applications into interviews.",
  problem_solved:"Turns scattered job applications into a clearer repeatable application-to-interview system.",
  marketplace_url:"https://golidee.com/marketplace/jobsearch/jobsearch-toolkit/",
  keywords:["job search","applications","interviews","resume","career"],
  creator_niches:["career coach","job search creator","resume creator","HR creator","remote work creator"],
  target_geographies:["US","India","UK","Canada","global English-speaking"],
  priority:70, affiliate_rate:80, launch_date:"", partner_coverage:0, recent_post_count:0, paused:false,
}];

const POLICY = {
  routing:{
    version:1,locked:true,timezone:"Africa/Lusaka",
    content_types:{
      post:{platforms:ROUTES.post,daily_core_items:1,weekly_core_items:7,product_context:{modes:["brand","specific_product","auto_product"],default_mode:"auto_product"}},
      short:{platforms:ROUTES.short,weekly_items:3,voice:"owner_recording_only",product_centered:false},
      long_video:{platforms:ROUTES.long,weekly_items:3,voice:"owner_recording_only",product_centered:false},
    },
    pinterest:{native_engine_integration:false,workflow:"manual reconnect and Instagram-derived distribution"},
  },
  calendar:{
    version:1,locked:true,timezone:"Africa/Lusaka",
    daily_posts:[],   // parked (owner 2026-12-22)
    shorts:[
      {day:"monday",time:"13:00",platforms:ROUTES.short},
      {day:"wednesday",time:"13:00",platforms:ROUTES.short},
      {day:"friday",time:"13:00",platforms:ROUTES.short},
    ],
    long_videos:[
      {day:"tuesday",time:"19:30",platforms:ROUTES.long},
      {day:"thursday",time:"19:30",platforms:ROUTES.long},
      {day:"saturday",time:"19:30",platforms:ROUTES.long},
    ],
  },
  social_image:{profile_name:"GOLIDE Social Post Editorial",generation:{temporary_media_only:true,approval_required_before_publish:false,provider:"openai",model:"gpt-image-2",quality:"medium"}},
  video:{style_name:"GOLIDE Reference Editorial Motion",voice:{source:"owner_recording_only",ai_voice_allowed:false,cloned_voice_allowed:false}},
  product_registry:{version:1,products:FALLBACK_PRODUCTS},
  budget:{
    currency:"USD",
    openai_deposit_target_usd:10,
    scheduled_video_guard_usd:7,
    static_post_guard_usd:3.5,
    x_opening_credit_usd:5,
  },
};

let schemaReady = false;

function json(data,status=200){return new Response(JSON.stringify(data),{status,headers:{"content-type":"application/json; charset=utf-8","cache-control":"no-store"}});}
function err(message,status=400){return json({error:message},status);}
function nowIso(){return new Date().toISOString();}
function safeText(v){return String(v??"").trim();}
function safeInt(v,d=0){const n=Number.parseInt(v,10);return Number.isFinite(n)?n:d;}
function bool(v){return Boolean(v);}
function hasAll(env,names){return names.every((name)=>safeText(env[name]));}

// Each Studio page load makes several API calls; checking the golidee.com
// session once per minute per browser keeps the dashboard fast.
const SESSION_CACHE=new Map();
async function adminSession(request){
  const cookie=request.headers.get("cookie")||"";
  if(!cookie) return null;
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(cookie))))
    .map((b)=>b.toString(16).padStart(2,"0")).join("");
  const cached=SESSION_CACHE.get(digest);
  if(cached&&cached.until>Date.now()) return cached.user;
  const user=await fetchAdminSession(cookie);
  if(user){
    if(SESSION_CACHE.size>200) SESSION_CACHE.clear();
    SESSION_CACHE.set(digest,{user,until:Date.now()+60*1000});
  }
  return user;
}

async function fetchAdminSession(cookie){
  try{
    const response=await fetch("https://golidee.com/api/auth/session",{headers:{accept:"application/json",cookie,"user-agent":"GOLIDE-Content-Engine/2.0"}});
    if(!response.ok) return null;
    const payload=await response.json();
    const user=payload?.user||null;
    if(!user?.isAdmin || !ADMIN_EMAILS.has(safeText(user.email).toLowerCase())) return null;
    return user;
  }catch{return null;}
}

async function ensureSchema(db){
  if(schemaReady) return;
  const statements=[
    `CREATE TABLE IF NOT EXISTS content_posts (
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, content_class TEXT NOT NULL,
      title TEXT NOT NULL DEFAULT '', master_text TEXT NOT NULL,
      weekly_theme TEXT NOT NULL DEFAULT '', content_lane TEXT NOT NULL DEFAULT '',
      value_units_json TEXT NOT NULL DEFAULT '[]',
      product_bridge_position INTEGER, product_url TEXT NOT NULL DEFAULT '',
      product_mode TEXT NOT NULL DEFAULT 'brand', product_id TEXT NOT NULL DEFAULT '',
      owner_voice_media_ref TEXT, media_approved INTEGER NOT NULL DEFAULT 0,
      qa_approved INTEGER NOT NULL DEFAULT 0, release_approved INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL, scheduled_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS social_variants (
      id TEXT PRIMARY KEY, post_id TEXT NOT NULL, platform TEXT NOT NULL,
      title TEXT NOT NULL DEFAULT '', body TEXT NOT NULL, parts_json TEXT NOT NULL DEFAULT '[]',
      media_ref TEXT, status TEXT NOT NULL DEFAULT 'pending', platform_content_id TEXT,
      published_url TEXT, last_error TEXT, published_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      UNIQUE(post_id, platform)
    )`,
    `CREATE TABLE IF NOT EXISTS publish_attempts (
      id INTEGER PRIMARY KEY AUTOINCREMENT, post_id TEXT NOT NULL, variant_id TEXT NOT NULL,
      platform TEXT NOT NULL, status TEXT NOT NULL, remote_id TEXT, error TEXT, created_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS inbox_threads (
      id TEXT PRIMARY KEY, platform TEXT NOT NULL, external_thread_id TEXT NOT NULL,
      account_id TEXT NOT NULL DEFAULT '', participant_ref TEXT NOT NULL DEFAULT '',
      subject TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
      last_message_at TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS inbox_messages (
      id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, external_message_id TEXT NOT NULL,
      direction TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS temporary_media (
      id TEXT PRIMARY KEY, object_key TEXT NOT NULL UNIQUE, media_kind TEXT NOT NULL,
      post_id TEXT, status TEXT NOT NULL DEFAULT 'active', expires_at TEXT NOT NULL,
      created_at TEXT NOT NULL, deleted_at TEXT
    )`,
    `CREATE TABLE IF NOT EXISTS production_jobs (
      job_id TEXT PRIMARY KEY,
      format TEXT NOT NULL,
      spec_json TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'queued',
      stage TEXT NOT NULL DEFAULT 'registered',
      title TEXT NOT NULL DEFAULT '',
      selected_topic TEXT NOT NULL DEFAULT '',
      script TEXT NOT NULL DEFAULT '',
      owner_voice_media_ref TEXT,
      generate_at TEXT,
      scheduled_at TEXT,
      actual_cost_usd REAL NOT NULL DEFAULT 0,
      openai_cost_usd REAL NOT NULL DEFAULT 0,
      run_url TEXT,
      release_url TEXT,
      error TEXT,
      claimed_at TEXT,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS engine_connections (
      platform TEXT PRIMARY KEY,
      connected INTEGER NOT NULL DEFAULT 0,
      account_label TEXT NOT NULL DEFAULT '',
      external_account_id TEXT NOT NULL DEFAULT '',
      synced_at TEXT NOT NULL,
      verification_status TEXT NOT NULL DEFAULT 'unknown',
      verification_note TEXT NOT NULL DEFAULT ''
    )`,
    `CREATE TABLE IF NOT EXISTS automation_control (
      id INTEGER PRIMARY KEY CHECK(id=1),
      enabled INTEGER NOT NULL DEFAULT 0,
      updated_at TEXT NOT NULL,
      updated_by TEXT NOT NULL DEFAULT 'system'
    )`,
    // 2026-11-17 (owner): one switch per automation section under the master Start/Pause
    `CREATE TABLE IF NOT EXISTS automation_sections (
      name TEXT PRIMARY KEY,
      enabled INTEGER NOT NULL,
      updated_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS x_oauth_sessions (
      state TEXT PRIMARY KEY,
      verifier TEXT NOT NULL,
      expires_at TEXT NOT NULL,
      created_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS x_oauth_tokens (
      id INTEGER PRIMARY KEY CHECK(id=1),
      access_token_enc TEXT NOT NULL,
      refresh_token_enc TEXT NOT NULL,
      expires_at TEXT NOT NULL,
      scope TEXT NOT NULL DEFAULT '',
      user_id TEXT NOT NULL DEFAULT '',
      username TEXT NOT NULL DEFAULT '',
      display_name TEXT NOT NULL DEFAULT '',
      updated_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS social_oauth_sessions (
      state TEXT PRIMARY KEY,
      platform TEXT NOT NULL,
      expires_at TEXT NOT NULL,
      created_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS social_oauth_tokens (
      platform TEXT PRIMARY KEY,
      access_token_enc TEXT NOT NULL,
      refresh_token_enc TEXT NOT NULL DEFAULT '',
      expires_at TEXT NOT NULL DEFAULT '',
      scope TEXT NOT NULL DEFAULT '',
      account_id TEXT NOT NULL DEFAULT '',
      account_label TEXT NOT NULL DEFAULT '',
      metadata_json TEXT NOT NULL DEFAULT '{}',
      updated_at TEXT NOT NULL
    )`,
    `CREATE TABLE IF NOT EXISTS cron_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, workflow TEXT NOT NULL, ok INTEGER NOT NULL, detail TEXT NOT NULL DEFAULT '', at TEXT NOT NULL)`,
    `CREATE INDEX IF NOT EXISTS idx_content_posts_due ON content_posts(status, scheduled_at)`,
    `CREATE INDEX IF NOT EXISTS idx_social_variants_post ON social_variants(post_id, status)`,
    `CREATE INDEX IF NOT EXISTS idx_inbox_threads_open ON inbox_threads(status, last_message_at)`,
    `CREATE INDEX IF NOT EXISTS idx_inbox_messages_thread ON inbox_messages(thread_id, created_at)`,
    `CREATE INDEX IF NOT EXISTS idx_temporary_media_cleanup ON temporary_media(status, expires_at)`,
    `CREATE INDEX IF NOT EXISTS idx_production_jobs_queue ON production_jobs(status, generate_at, updated_at)`,
  ];
  for(const sql of [...statements, ...ANALYTICS_SCHEMA, ...WISHES_SCHEMA]) await db.prepare(sql).run();
  try{await db.prepare(`ALTER TABLE engine_connections ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'unknown'`).run();}catch{}
  try{await db.prepare(`ALTER TABLE engine_connections ADD COLUMN verification_note TEXT NOT NULL DEFAULT ''`).run();}catch{}
  try{await db.prepare(`ALTER TABLE inbox_threads ADD COLUMN unread INTEGER NOT NULL DEFAULT 0`).run();}catch{}
  try{await db.prepare(`ALTER TABLE inbox_threads ADD COLUMN label TEXT NOT NULL DEFAULT ''`).run();}catch{}
  try{await db.prepare(`ALTER TABLE inbox_threads ADD COLUMN label_reason TEXT NOT NULL DEFAULT ''`).run();}catch{}
  try{await db.prepare(`ALTER TABLE production_jobs ADD COLUMN archived_at TEXT`).run();}catch{}
  // 2026-11-21 (owner): the voice is counted in characters of the monthly plan, never in made-up dollars
  try{await db.prepare(`ALTER TABLE production_jobs ADD COLUMN voice_characters INTEGER NOT NULL DEFAULT 0`).run();}catch{}
  // 2026-12-22 (owner): Claude answers since OpenAI's credit ran out; its cost and the models used are kept per job
  try{await db.prepare(`ALTER TABLE production_jobs ADD COLUMN anthropic_cost_usd REAL NOT NULL DEFAULT 0`).run();}catch{}
  try{await db.prepare(`ALTER TABLE production_jobs ADD COLUMN models_json TEXT NOT NULL DEFAULT '[]'`).run();}catch{}
  await ensureSocialOauthSchema(db);
  await db.prepare(`INSERT OR IGNORE INTO automation_control(id,enabled,updated_at,updated_by) VALUES(1,0,?,'deployment-default')`)
    .bind(nowIso()).run();
  // first defaults (owner 2026-11-17): Shorts and long videos on
  for(const [name,on] of Object.entries(SECTION_DEFAULTS))
    await db.prepare(`INSERT OR IGNORE INTO automation_sections(name,enabled,updated_at) VALUES(?,?,?)`).bind(name,on?1:0,nowIso()).run();
  schemaReady=true;
}

async function count(db,sql,...args){
  const row=await db.prepare(sql).bind(...args).first();
  return Number(row?.count||0);
}

async function overview(env){
  const db=env.DB;
  const videoSpend=await db.prepare(`SELECT COALESCE(SUM(openai_cost_usd),0) total, COALESCE(SUM(anthropic_cost_usd),0) claude FROM production_jobs WHERE substr(created_at,1,7)=substr(datetime('now'),1,7)`).first();
  const lastModels=await db.prepare(`SELECT models_json FROM production_jobs WHERE models_json<>'[]' ORDER BY updated_at DESC LIMIT 1`).first();
  const staticMonth=await db.prepare(`SELECT COUNT(*) count FROM content_posts WHERE id LIKE ?`).bind(`golide-post-${new Date().toISOString().slice(0,7)}-%`).first();
  return {
    posts_today:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE content_class='post' AND date(created_at)=date('now')`),
    scheduled:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE status='scheduled'`),
    published:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE status='published'`),
    failed:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE status IN ('failed','partial')`),
    open_responses:await count(db,`SELECT COUNT(*) count FROM inbox_threads WHERE status='open'`),
    temporary_media:await count(db,`SELECT COUNT(*) count FROM temporary_media WHERE status!='deleted'`),
    draft_posts:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE content_class='post' AND status='draft'`),
    draft_shorts:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE content_class='short' AND status='draft'`),
    draft_longs:await count(db,`SELECT COUNT(*) count FROM content_posts WHERE content_class='long' AND status='draft'`),
    production_jobs:await count(db,`SELECT COUNT(*) count FROM production_jobs`),
    waiting_voice:await count(db,`SELECT COUNT(*) count FROM production_jobs WHERE status='waiting_owner_voice'`),
    production_running:await count(db,`SELECT COUNT(*) count FROM production_jobs WHERE status IN ('claimed','running')`),
    video_openai_spend_usd:Number(videoSpend?.total||0),
    video_claude_spend_usd:Number(videoSpend?.claude||0),
    last_models:(()=>{try{return JSON.parse(lastModels?.models_json||"[]");}catch{return [];}})(),
    voice_month_characters:Number((await db.prepare(`SELECT COALESCE(SUM(voice_characters),0) total FROM production_jobs WHERE substr(updated_at,1,7)=substr(datetime('now'),1,7)`).first())?.total||0),
    voice_month_limit:115000,
    static_openai_estimate_usd:Number(staticMonth?.count||0)*0.049,
    r2_ready:hasAll(env,["R2_ACCOUNT_ID","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","R2_BUCKET"]),
  };
}

async function listPosts(db,status){
  let stmt=db.prepare(`SELECT id,kind,content_class,title,master_text,weekly_theme,content_lane,value_units_json,
    product_bridge_position,product_url,product_mode,product_id,owner_voice_media_ref,media_approved,qa_approved,
    release_approved,status,scheduled_at,created_at,updated_at FROM content_posts
    ${status?"WHERE status=?":""} ORDER BY COALESCE(scheduled_at,created_at) DESC`);
  if(status) stmt=stmt.bind(status);
  const {results=[]}=await stmt.all();
  for(const row of results){
    try{row.value_units=JSON.parse(row.value_units_json||"[]");}catch{row.value_units=[];}
    delete row.value_units_json;
    const variants=await db.prepare(`SELECT id,post_id,platform,title,body,parts_json,media_ref,status,platform_content_id,published_url,last_error,published_at
      FROM social_variants WHERE post_id=? ORDER BY platform ASC`).bind(row.id).all();
    row.variants=(variants.results||[]).map((v)=>{try{v.parts=JSON.parse(v.parts_json||"[]");}catch{v.parts=[];} delete v.parts_json; return v;});
  }
  return results;
}

async function inbox(db){
  const threads=(await db.prepare(`SELECT id,platform,participant_ref,subject,status,last_message_at,unread,label,label_reason FROM inbox_threads WHERE status='open' ORDER BY CASE label WHEN 'opportunity' THEN 0 WHEN 'message' THEN 1 WHEN '' THEN 1 WHEN 'pitch' THEN 2 ELSE 3 END, COALESCE(last_message_at,created_at) DESC`).all()).results||[];
  for(const thread of threads){
    thread.messages=(await db.prepare(`SELECT direction,body,created_at FROM inbox_messages WHERE thread_id=? ORDER BY created_at ASC`).bind(thread.id).all()).results||[];
  }
  return threads;
}

async function connectionRows(db,env){
  const social=await studioSocialConnectionRows(db,env);
  const row=await db.prepare(`SELECT platform,connected,account_label,external_account_id,synced_at,verification_status,verification_note FROM engine_connections WHERE platform='x'`).first();
  const stored=await db.prepare(`SELECT id FROM x_oauth_tokens WHERE id=1`).first();
  const connected=Boolean(stored)&&Number(row?.connected||0)===1;
  const x={
    id:"x",platform:"x",configured:xClientConfigured(env),connected,
    account_label:connected?safeText(row?.account_label):"",
    external_account_id:connected?safeText(row?.external_account_id):"",
    transport:"studio_oauth",status:connected?"connected":"needs_attention",
    verification_note:safeText(row?.verification_note),
    synced_at:connected?(row?.synced_at||null):null,
  };
  const map=new Map([...social,x].map((item)=>[item.platform,item]));
  return ["instagram","facebook","linkedin","x","youtube"].map((platform)=>map.get(platform));
}

async function liveRegistry(request){
  try{
    const response=await fetch("https://golidee.com/api/product-registry",{headers:{accept:"application/json",cookie:request.headers.get("cookie")||"","user-agent":"GOLIDE-Content-Engine/2.0"}});
    if(!response.ok) throw new Error("registry unavailable");
    const payload=await response.json();
    if(!Array.isArray(payload?.products)) throw new Error("invalid registry");
    return payload;
  }catch{return POLICY.product_registry;}
}

function productWeight(p){
  const lifecycle=LIFECYCLE_WEIGHT[safeText(p.lifecycle_status).toUpperCase()]??40;
  const coverageGap=Math.max(0,40-safeInt(p.partner_coverage,0))*2;
  const postingGap=Math.max(0,8-safeInt(p.recent_post_count,0))*5;
  const priority=Math.max(0,Math.min(100,safeInt(p.priority,50)));
  return Math.max(1,lifecycle+priority+coverageGap+postingGap);
}

async function seedNumber(seed){
  const bytes=new TextEncoder().encode(String(seed??""));
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  let n=0; for(let i=0;i<8;i++) n=(n*256+digest[i])%2147483647;
  return n;
}

async function resolveProduct(payload,db){
  const mode=safeText(payload.product_mode||"brand").toLowerCase();
  if(!["brand","specific_product","auto_product"].includes(mode)) throw new Error("unsupported product mode");
  if(mode==="brand") return null;
  const source=Array.isArray(payload.registry_products)&&payload.registry_products.length?payload.registry_products:FALLBACK_PRODUCTS;
  const enriched=[];
  for(const raw of source){
    const p={...raw};
    if(p.id){
      const row=await db.prepare(`SELECT COUNT(*) count FROM content_posts WHERE content_class='post' AND product_id=? AND datetime(created_at)>=datetime('now','-14 days')`).bind(String(p.id)).first();
      p.recent_post_count=Number(row?.count||0);
    }
    enriched.push(p);
  }
  const eligible=enriched.filter((p)=>p.id&&p.name&&!p.paused&&safeText(p.lifecycle_status).toUpperCase()!=="PAUSED");
  if(mode==="specific_product"){
    const found=eligible.find((p)=>String(p.id)===safeText(payload.product_id));
    if(!found) throw new Error("specific_product requires an active product");
    return found;
  }
  if(!eligible.length) throw new Error("no active products are available for auto product selection");
  const resolvedId=safeText(payload.resolved_product_id);
  if(resolvedId){
    const resolved=eligible.find((p)=>String(p.id)===resolvedId);
    if(!resolved) throw new Error("resolved auto product is not active");
    return resolved;
  }
  const weights=eligible.map(productWeight);
  const total=weights.reduce((a,b)=>a+b,0);
  let point=(await seedNumber(payload.selection_seed))%total;
  for(let i=0;i<eligible.length;i++){if(point<weights[i]) return eligible[i]; point-=weights[i];}
  return eligible[eligible.length-1];
}

function validateSchedule(payload,klass,variants,units){
  const scheduled=Boolean(payload.scheduled_at);
  if(!scheduled) return;
  const actual=variants.map((v)=>safeText(v.platform).toLowerCase());
  const expected=ROUTES[klass];
  // 2026-11-18 (owner picks the platforms per video): any of the route's platforms, never one outside it
  if(!actual.length||actual.some((p)=>!expected.includes(p))||new Set(actual).size!==actual.length) throw new Error(`${klass} route allows only: ${expected.join(", ")}`);
  if(!payload.release_approved) throw new Error("release approval is required before scheduling");
  if(klass==="post"){
    if(units.length<3||units.length>5) throw new Error("static posts require 3 to 5 related value units");
    if(!payload.media_approved) throw new Error("static image approval is required before scheduling");
    if(variants.some((v)=>!safeText(v.media_ref))) throw new Error("every static platform variant requires approved media");
  }else{
    if(!payload.qa_approved) throw new Error("video QA approval is required before scheduling");
    if(!safeText(payload.owner_voice_media_ref)) throw new Error("owner-recorded voice is required before scheduling video");
    if(variants.some((v)=>!safeText(v.media_ref))) throw new Error("every video route requires a final approved video media reference");
  }
}

export async function createPost(env,payload){
  const db=env.DB;
  const klass=safeText(payload.content_class||"post").toLowerCase();
  if(!ROUTES[klass]) throw new Error("unsupported content class");
  const lane=safeText(payload.content_lane);
  if(lane&&!LANES.has(lane)) throw new Error("unsupported content lane");
  let units=klass==="post"?(Array.isArray(payload.value_units)?payload.value_units.map(safeText).filter(Boolean):[]):[];
  let productMode=klass==="post"?safeText(payload.product_mode||"brand").toLowerCase():"brand";
  let productId="", productUrl="", productName="";
  let bridge=payload.product_bridge_position?safeInt(payload.product_bridge_position):null;
  if(klass==="post"){
    const product=await resolveProduct(payload,db);
    if(product){
      productId=String(product.id); productUrl=safeText(product.marketplace_url); productName=safeText(product.name);
    }else{productMode="brand"; bridge=null;}
    if(bridge!==null){
      if(![2,3].includes(bridge)||bridge>units.length) throw new Error("product bridge must be at value unit 2 or 3");
      if(!productUrl.startsWith("https://")) throw new Error("a product bridge requires an HTTPS product URL");
      if(!units[bridge-1].includes(productUrl)) units[bridge-1]=units[bridge-1].replace(/\s+$/,"")+"\n"+productUrl;
    }
    if(units.length&& (units.length<3||units.length>5)) throw new Error("static posts require 3 to 5 related value units");
  }else{bridge=null;}

  const variants=Array.isArray(payload.variants)?payload.variants.map((v)=>({
    platform:safeText(v.platform).toLowerCase(),title:safeText(v.title),body:safeText(v.body),
    media_ref:safeText(v.media_ref)||null,
    // X gets its own single post (written under 280 characters); the value units would
    // become a paid four-post thread. Other networks only fall back to units when body is empty.
    // Posts may carry their own parts: Instagram carousel slides ("slide:r2://...") and
    // the two X replies.
    parts:(()=>{const own=Array.isArray(v.parts)?v.parts.map(safeText).filter(Boolean):[];
      if(klass!=="post") return own;
      if(own.length) return own;
      return safeText(v.platform).toLowerCase()==="x"?[]:units;})()
  })):[];
  const unsupported=variants.map((v)=>v.platform).filter((p)=>!ROUTES[klass].includes(p));
  if(unsupported.length) throw new Error(`${klass} cannot route to: ${[...new Set(unsupported)].join(", ")}`);
  validateSchedule(payload,klass,variants,units);

  const requestedId=safeText(payload.id);
  if(requestedId){
    const existing=await db.prepare(`SELECT id,status,content_class,product_mode,product_id FROM content_posts WHERE id=?`).bind(requestedId).first();
    if(existing) return {...existing,product_name:"",existing:true};
  }
  const id=requestedId||crypto.randomUUID(), now=nowIso(), scheduled=safeText(payload.scheduled_at)||null;
  const status=scheduled?"scheduled":"draft", kind=klass==="post"?"social":"video";
  const master=safeText(payload.master_text)||(units.length?units.join("\n\n"):"");
  await db.prepare(`INSERT INTO content_posts
    (id,kind,content_class,title,master_text,weekly_theme,content_lane,value_units_json,product_bridge_position,product_url,product_mode,product_id,
     owner_voice_media_ref,media_approved,qa_approved,release_approved,status,scheduled_at,created_at,updated_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
    .bind(id,kind,klass,safeText(payload.title),master,safeText(payload.weekly_theme),lane,JSON.stringify(units),bridge,productUrl,productMode,productId,
      safeText(payload.owner_voice_media_ref)||null,bool(payload.media_approved)?1:0,bool(payload.qa_approved)?1:0,bool(payload.release_approved)?1:0,
      status,scheduled,now,now).run();

  const refs=new Set();
  // 2026-11-21 (owner): a platform he disconnected is off: its post is not queued at all (no failed post, no to-do)
  const {results:onRows}=await db.prepare(`SELECT platform FROM engine_connections WHERE connected=1`).all();
  const onNow=new Set((onRows||[]).map((r)=>String(r.platform).toLowerCase()));
  if(await tiktokSaved(db)) onNow.add("tiktok");   // connected by its key, not a login (2026-12-23: its first post was dropped here)
  // 2026-11-25 (owner: "I choose what goes to LinkedIn"): the platforms he ticks on the video in Studio are read
  // here, when its posts are queued, so a change made while the video is still being made counts too
  const jobId=String(id).replace(/-(reels|social)(-\d+)?$/,"");
  if(jobId!==String(id)){
    const job=await db.prepare(`SELECT json_extract(spec_json,'$.platforms') AS p FROM production_jobs WHERE job_id=?`).bind(jobId).first();
    let picked=null; try{picked=job&&job.p?JSON.parse(job.p):null;}catch{picked=null;}
    if(Array.isArray(picked)){
      const keep=new Set(picked.map((x)=>String(x).toLowerCase()));
      for(const p of [...onNow]) if(p!=="youtube"&&!keep.has(p)) onNow.delete(p);
    }
  }
  for(const v of variants){
    if(!onNow.has(v.platform)) continue;
    if(v.media_ref) refs.add(v.media_ref);
    await db.prepare(`INSERT INTO social_variants
      (id,post_id,platform,title,body,parts_json,media_ref,status,created_at,updated_at)
      VALUES (?,?,?,?,?,?,?,'pending',?,?)`)
      .bind(crypto.randomUUID(),id,v.platform,v.title,v.body,JSON.stringify(v.parts),v.media_ref,now,now).run();
  }
  const voice=safeText(payload.owner_voice_media_ref); if(voice) refs.add(voice);
  for(const ref of refs){
    let expiry=null;
    if(scheduled){const d=new Date(scheduled); if(!Number.isNaN(d.valueOf())) expiry=new Date(d.getTime()+24*3600*1000).toISOString();}
    if(expiry) await db.prepare(`UPDATE temporary_media SET post_id=?, expires_at=CASE WHEN expires_at<? THEN ? ELSE expires_at END WHERE object_key=?`).bind(id,expiry,expiry,ref).run();
    else await db.prepare(`UPDATE temporary_media SET post_id=? WHERE object_key=?`).bind(id,ref).run();
  }
  return {id,status,content_class:klass,product_mode:productMode,product_id:productId,product_name:productName};
}

async function listProductionJobs(db){
  const {results=[]}=await db.prepare(`SELECT job_id,format,status,stage,title,selected_topic,script,owner_voice_media_ref,
    json_extract(spec_json,'$.video_style') AS video_style,
    json_extract(spec_json,'$.suggested_model') AS suggested_model,
    json_extract(spec_json,'$.modelled_on') AS modelled_on,
    json_extract(spec_json,'$.platforms') AS platforms,
    json_extract(spec_json,'$.looks') AS looks,
    json_extract(spec_json,'$.made_with') AS made_with,
    generate_at,scheduled_at,actual_cost_usd,openai_cost_usd,anthropic_cost_usd,models_json,voice_characters,run_url,release_url,error,claimed_at,created_at,updated_at
    FROM production_jobs
    WHERE archived_at IS NULL
      -- finished videos leave the list on their own three days after release
      AND NOT (status IN ('scheduled','completed','published','topic_rejected','skipped')
               AND COALESCE(scheduled_at,updated_at) < datetime('now','-3 days'))
    ORDER BY COALESCE(scheduled_at,generate_at,created_at) DESC LIMIT 100`).all();
  return results;
}

async function registerProductionJob(db,payload){
  const jobId=safeText(payload.jobId);
  const spec=payload.spec;
  if(!jobId||!spec||typeof spec!=="object") throw new Error("jobId and spec are required");
  const now=nowIso();
  const existing=await db.prepare(`SELECT status,script,owner_voice_media_ref FROM production_jobs WHERE job_id=?`).bind(jobId).first();
  const voice=safeText(spec.owner_voice_media_ref)||safeText(existing?.owner_voice_media_ref)||null;
  if(voice) spec.owner_voice_media_ref=voice;
  let status=existing?.status||"queued";
  if(!existing) status="queued";
  else if(voice && status==="waiting_owner_voice") status="queued";
  await db.prepare(`INSERT INTO production_jobs
    (job_id,format,spec_json,status,stage,title,selected_topic,script,owner_voice_media_ref,generate_at,scheduled_at,created_at,updated_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(job_id) DO UPDATE SET
      format=excluded.format,spec_json=excluded.spec_json,
      status=CASE WHEN production_jobs.status='waiting_owner_voice' AND excluded.owner_voice_media_ref IS NOT NULL THEN 'queued' ELSE production_jobs.status END,
      title=CASE WHEN excluded.title<>'' THEN excluded.title ELSE production_jobs.title END,
      owner_voice_media_ref=COALESCE(excluded.owner_voice_media_ref,production_jobs.owner_voice_media_ref),
      generate_at=excluded.generate_at,scheduled_at=excluded.scheduled_at,updated_at=excluded.updated_at`)
    .bind(
      jobId,safeText(spec.format)||"short",JSON.stringify(spec),status,"registered",
      safeText(spec.title),safeText(spec.brief),safeText(existing?.script),voice,
      safeText(spec.generate_at)||null,safeText(spec.release?.scheduled_at)||null,
      now,now
    ).run();
  return {jobId,status};
}

async function claimNextProduction(db,nowValue){
  const now=safeText(nowValue)||nowIso();
  const row=await db.prepare(`SELECT job_id,spec_json FROM production_jobs
    WHERE status IN ('queued','paused_funds')
      AND (generate_at IS NULL OR generate_at='' OR generate_at<=?)
    ORDER BY COALESCE(generate_at,created_at) ASC LIMIT 1`).bind(now).first();
  if(!row) return null;
  const claimed=nowIso();
  await db.prepare(`UPDATE production_jobs SET status='claimed',stage='claimed-by-engine',claimed_at=?,updated_at=? WHERE job_id=?`)
    .bind(claimed,claimed,row.job_id).run();
  return {jobId:row.job_id,spec:JSON.parse(row.spec_json)};
}

export { updateProductionStatus as updateProductionStatusForTest };
async function updateProductionStatus(db,jobId,payload){
  const current=await db.prepare(`SELECT spec_json FROM production_jobs WHERE job_id=?`).bind(jobId).first();
  if(!current) throw new Error("production job not found");
  const status=safeText(payload.status)||"running";
  const stage=safeText(payload.stage)||status;
  const title=safeText(payload.title);
  const script=safeText(payload.script);
  const topic=safeText(payload.selectedTopic);
  let spec=JSON.parse(current.spec_json);
  if(title) spec.title=title;
  if(topic) spec.brief=topic;
  // A rejected recording (wrong length) sends the job back to the owner with
  // the voice slot cleared, so the next upload is a clean replacement.
  const clearVoice=payload.clearVoice===true&&status==="waiting_owner_voice";
  if(clearVoice) delete spec.owner_voice_media_ref;
  // 2026-11-25 (owner): what the engine really used (type, styles, platforms, kit, doctor), shown on the card
  if(payload.madeWith&&typeof payload.madeWith==="object") spec.made_with=payload.madeWith;
  await db.prepare(`UPDATE production_jobs SET
    spec_json=?,status=?,stage=?,
    owner_voice_media_ref=CASE WHEN ?=1 THEN NULL ELSE owner_voice_media_ref END,
    title=CASE WHEN ?<>'' THEN ? ELSE title END,
    selected_topic=CASE WHEN ?<>'' THEN ? ELSE selected_topic END,
    script=CASE WHEN ?<>'' THEN ? ELSE script END,
    actual_cost_usd=?,openai_cost_usd=?,anthropic_cost_usd=?,models_json=?,voice_characters=MAX(voice_characters,?),
    run_url=?,release_url=?,error=?,updated_at=?
    WHERE job_id=?`)
    .bind(
      JSON.stringify(spec),status,stage,clearVoice?1:0,
      title,title,topic,topic,script,script,
      Number(payload.actualCostUsd||0),Number(payload.providerUsage?.openAiCostUsd||0),
      Number(payload.providerUsage?.anthropicCostUsd||0),
      JSON.stringify(Array.isArray(payload.providerUsage?.models)?payload.providerUsage.models.slice(0,12):[]),
      Math.max(0,Math.round(Number(payload.providerUsage?.elevenLabsCharacters||0))),
      safeText(payload.runUrl)||null,safeText(payload.releaseUrl)||null,safeText(payload.error)||null,
      nowIso(),jobId
    ).run();
  return {jobId,status,stage};
}

// 2026-11-04 (owner): where a video goes, chosen with the recording. null = not given (everywhere).
const VIDEO_PLATFORMS=["youtube","instagram","facebook","linkedin","tiktok"];
export function normalizePlatforms(value){
  if(!Array.isArray(value)) return null;
  const picked=VIDEO_PLATFORMS.filter((p)=>value.map((v)=>String(v).toLowerCase()).includes(p));
  return picked.length?picked:["none"];
}

// 2026-11-21 (owner): a platform he disconnected is off; it is never on a video's list (that is where the
// "did not reach Facebook" errors came from). No choice = every CONNECTED platform, not every platform.
export async function onlyConnected(db,platforms){
  const {results}=await db.prepare(`SELECT platform FROM engine_connections WHERE connected=1`).all();
  const on=new Set((results||[]).map((r)=>String(r.platform).toLowerCase()));
  if(await tiktokSaved(db)) on.add("tiktok");      // connected by its Buffer key (owner 2026-12-23)
  // 2026-12-22 (owner): LinkedIn is his professional page; it is never on a list he did not tick himself.
  // 2026-12-23: TikTok too, "it depends on me when I'm choosing which social to go to"
  const list=platforms===null?VIDEO_PLATFORMS.filter((p)=>p!=="linkedin"&&p!=="tiktok"):platforms;
  if(list.length===1&&list[0]==="none") return list;
  const kept=list.filter((p)=>on.has(p));
  return kept.length?kept:["none"];
}

async function attachOwnerVoice(db,jobId,mediaRef,platforms=null){
  const ref=safeText(mediaRef);
  if(!ref.startsWith("r2://")) throw new Error("owner voice must be a temporary R2 media reference");
  const row=await db.prepare(`SELECT spec_json,scheduled_at FROM production_jobs WHERE job_id=?`).bind(jobId).first();
  if(!row) throw new Error("production job not found");
  const spec=JSON.parse(row.spec_json);
  spec.owner_voice_media_ref=ref;
  if(platforms) spec.platforms=platforms;
  const scheduled=safeText(row.scheduled_at);
  if(scheduled){
    const d=new Date(scheduled);
    if(!Number.isNaN(d.valueOf())){
      const expiry=new Date(d.getTime()+24*3600*1000).toISOString();
      await db.prepare(`UPDATE temporary_media SET expires_at=CASE WHEN expires_at<? THEN ? ELSE expires_at END WHERE object_key=?`)
        .bind(expiry,expiry,ref).run();
    }
  }
  await db.prepare(`UPDATE production_jobs SET spec_json=?,owner_voice_media_ref=?,status='queued',stage='owner-voice-ready',error=NULL,updated_at=? WHERE job_id=?`)
    .bind(JSON.stringify(spec),ref,nowIso(),jobId).run();
  return {jobId,status:"queued",stage:"owner-voice-ready",mediaRef:ref};
}

async function syncEngineConnections(db,payload){
  const rows=Array.isArray(payload.connections)?payload.connections:[];
  let synced=0;
  for(const item of rows){
    const platform=safeText(item.platform).toLowerCase();
    if(!["instagram","facebook","linkedin","x","youtube"].includes(platform)) continue;
    if(platform==="x"&&!item.connected){
      const stored=await db.prepare(`SELECT id FROM x_oauth_tokens WHERE id=1`).first();
      if(stored) continue;
    }
    const connected=Boolean(item.connected);
    const requested=safeText(item.status).toLowerCase();
    const status=connected?"connected":(requested==="connection_failed"?"connection_failed":"needs_attention");
    const verifiedAt=safeText(item.verifiedAt)||nowIso();
    const note=safeText(item.verificationNote).slice(0,300);
    await db.prepare(`INSERT INTO engine_connections
      (platform,connected,account_label,external_account_id,synced_at,verification_status,verification_note)
      VALUES(?,?,?,?,?,?,?)
      ON CONFLICT(platform) DO UPDATE SET
        connected=excluded.connected,
        account_label=excluded.account_label,
        external_account_id=excluded.external_account_id,
        synced_at=excluded.synced_at,
        verification_status=excluded.verification_status,
        verification_note=excluded.verification_note`)
      .bind(platform,connected?1:0,safeText(item.accountLabel),safeText(item.externalAccountId),verifiedAt,status,note).run();
    synced+=1;
  }
  return {synced};
}

let githubJwksCache={expires:0,keys:[]};
function b64urlBytes(value){
  const normalized=value.replace(/-/g,"+").replace(/_/g,"/");
  const padded=normalized+"=".repeat((4-normalized.length%4)%4);
  const binary=atob(padded);
  return Uint8Array.from(binary,(ch)=>ch.charCodeAt(0));
}
function b64urlJson(value){
  return JSON.parse(new TextDecoder().decode(b64urlBytes(value)));
}
async function githubJwks(){
  if(githubJwksCache.expires>Date.now()&&githubJwksCache.keys.length) return githubJwksCache.keys;
  const response=await fetch("https://token.actions.githubusercontent.com/.well-known/jwks");
  if(!response.ok) throw new Error("GitHub OIDC JWKS unavailable");
  const payload=await response.json();
  githubJwksCache={expires:Date.now()+3600_000,keys:payload.keys||[]};
  return githubJwksCache.keys;
}
async function machineAuthorized(request){
  const auth=request.headers.get("authorization")||"";
  if(!auth.startsWith("Bearer ")) return false;
  const token=auth.slice(7).trim();
  const parts=token.split(".");
  if(parts.length!==3) return false;
  try{
    const header=b64urlJson(parts[0]);
    const claims=b64urlJson(parts[1]);
    if(header.alg!=="RS256"||!header.kid) return false;
    if(claims.aud!=="golide-studio-engine") return false;
    if(claims.repository!=="risktacker/golide-content-engine") return false;
    const now=Math.floor(Date.now()/1000);
    if(Number(claims.exp||0)<=now||Number(claims.nbf||0)>now+60) return false;
    const keys=await githubJwks();
    const jwk=keys.find((key)=>key.kid===header.kid);
    if(!jwk) return false;
    const key=await crypto.subtle.importKey("jwk",jwk,{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
    const signed=new TextEncoder().encode(parts[0]+"."+parts[1]);
    return await crypto.subtle.verify("RSASSA-PKCS1-v1_5",key,b64urlBytes(parts[2]),signed);
  }catch{return false;}
}

async function registerEngineMedia(db,payload){
  const records=Array.isArray(payload.records)?payload.records:[];
  const now=nowIso();
  for(const item of records){
    const ref=safeText(item.media_ref);
    const kind=safeText(item.media_kind);
    if(!ref.startsWith("r2://")||!["image","audio","video","render_asset"].includes(kind)) continue;
    const expires=safeText(item.expires_at)||new Date(Date.now()+24*3600*1000).toISOString();
    await db.prepare(`INSERT INTO temporary_media(id,object_key,media_kind,status,expires_at,created_at)
      VALUES(?,?,?,'active',?,?)
      ON CONFLICT(object_key) DO UPDATE SET media_kind=excluded.media_kind,status='active',
      expires_at=CASE WHEN temporary_media.expires_at<excluded.expires_at THEN excluded.expires_at ELSE temporary_media.expires_at END`)
      .bind(crypto.randomUUID(),ref,kind,expires,now).run();
  }
  return {registered:records.length};
}

async function claimDueSocial(db,nowValue){
  const moment=safeText(nowValue)||nowIso();
  // Each network of a post is retried at most 3 times, never sooner than 30 minutes after
  // its last failure, so one broken network cannot loop or block newer posts. A post left
  // in 'publishing' for 45 minutes (a run that died mid-way) is picked up again
  // (2026-10-08 audit).
  const cooldown=new Date(Date.now()-30*60*1000).toISOString();
  const stale=new Date(Date.now()-45*60*1000).toISOString();
  const claimable=`(p.status IN ('scheduled','partial','failed') OR (p.status='publishing' AND p.updated_at<?))`;
  const row=await db.prepare(`SELECT id FROM content_posts p
    WHERE content_class IN ('post','short','long') AND ${claimable}
      AND scheduled_at IS NOT NULL AND scheduled_at<=?
      AND EXISTS (SELECT 1 FROM social_variants v WHERE v.post_id=p.id AND v.status<>'published'
        AND (SELECT COUNT(*) FROM publish_attempts a WHERE a.variant_id=v.id AND a.status='failed')<3)
      AND NOT EXISTS (SELECT 1 FROM publish_attempts a WHERE a.post_id=p.id AND a.status='failed' AND a.created_at>?)
    ORDER BY scheduled_at ASC,created_at ASC LIMIT 1`).bind(stale,moment,cooldown).first();
  if(!row) return null;
  // Claim atomically: if another run took it in between, nothing changes and we stop.
  const claim=await db.prepare(`UPDATE content_posts SET status='publishing',updated_at=?
    WHERE id=? AND (status IN ('scheduled','partial','failed') OR (status='publishing' AND updated_at<?))`)
    .bind(nowIso(),row.id,stale).run();
  if(!claim.meta||!claim.meta.changes) return null;
  const tries=await db.prepare(`SELECT variant_id,COUNT(*) n FROM publish_attempts WHERE post_id=? AND status='failed' GROUP BY variant_id`).bind(row.id).all();
  const exhausted=new Set((tries.results||[]).filter((r)=>Number(r.n)>=3).map((r)=>r.variant_id));
  const posts=await listPosts(db,null);
  const post=posts.find((item)=>item.id===row.id);
  if(!post) return null;
  post.variants=post.variants.filter((v)=>v.status!=="published"&&!exhausted.has(v.id));
  return post;
}

async function recordSocialResult(db,postId,variantId,payload){
  const status=safeText(payload.status);
  if(!["published","failed"].includes(status)) throw new Error("invalid social result status");
  const variant=await db.prepare(`SELECT platform FROM social_variants WHERE id=? AND post_id=?`).bind(variantId,postId).first();
  if(!variant) throw new Error("social variant not found");
  const now=nowIso();
  await db.prepare(`INSERT INTO publish_attempts(post_id,variant_id,platform,status,remote_id,error,created_at)
    VALUES(?,?,?,?,?,?,?)`).bind(postId,variantId,variant.platform,status,safeText(payload.remote_id)||null,safeText(payload.error)||null,now).run();
  if(status==="published"){
    // A warning (e.g. "carousel fell back to one image") stays visible on a published variant.
    await db.prepare(`UPDATE social_variants SET status='published',platform_content_id=?,published_url=?,last_error=?,published_at=?,updated_at=? WHERE id=?`)
      .bind(safeText(payload.remote_id),safeText(payload.url)||null,safeText(payload.error)||null,now,now,variantId).run();
  }else{
    await db.prepare(`UPDATE social_variants SET status='failed',last_error=?,updated_at=? WHERE id=?`)
      .bind(safeText(payload.error)||"publish failed",now,variantId).run();
  }
  const counts=await db.prepare(`SELECT
    SUM(CASE WHEN status='published' THEN 1 ELSE 0 END) published,
    SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) failed,
    COUNT(*) total FROM social_variants WHERE post_id=?`).bind(postId).first();
  let postStatus="publishing";
  if(Number(counts.published)===Number(counts.total)) postStatus="published";
  else if(Number(counts.failed)>0&&Number(counts.published)>0) postStatus="partial";
  else if(Number(counts.failed)===Number(counts.total)) postStatus="failed";
  await db.prepare(`UPDATE content_posts SET status=?,updated_at=? WHERE id=?`).bind(postStatus,now,postId).run();
  return {post_id:postId,status:postStatus,published:Number(counts.published),failed:Number(counts.failed),total:Number(counts.total)};
}

async function markMediaDeleted(db,payload){
  const refs=Array.isArray(payload.media_refs)?payload.media_refs.map(safeText).filter(Boolean):[];
  const now=nowIso();
  for(const ref of refs){
    await db.prepare(`UPDATE temporary_media SET status='deleted',deleted_at=? WHERE object_key=?`).bind(now,ref).run();
  }
  return {deleted:refs.length};
}

// 2026-11-17 (owner): shorts / long = the scheduled video slots, each with its own switch.
// 2026-12-22 (owner): the emailed cover is deleted, and the daily static post with slides is parked ("off it
// permanently now, maybe later"). Both had been switched back on in Studio (16 and 17 Dec), so neither has a switch
// any more: the engine is always told static is off, whatever an old row in the table says.
const SECTION_DEFAULTS={shorts:true,long:true};
const PARKED_SECTIONS={static:false};

async function automationState(db){
  const row=await db.prepare(`SELECT enabled,updated_at,updated_by FROM automation_control WHERE id=1`).first();
  const sections={...SECTION_DEFAULTS};
  try{
    const rows=(await db.prepare(`SELECT name,enabled FROM automation_sections`).all()).results||[];
    for(const r of rows) if(r.name in sections) sections[r.name]=Number(r.enabled)===1;
  }catch{}
  return {
    enabled:Boolean(Number(row?.enabled||0)),
    state:Number(row?.enabled||0)===1?"running":"paused",
    updated_at:row?.updated_at||null,
    updated_by:row?.updated_by||"system",
    sections:{...sections,...PARKED_SECTIONS},
  };
}

async function setSection(db,name,enabled){
  if(!(name in SECTION_DEFAULTS)) throw new Error("unknown section");
  await db.prepare(`INSERT INTO automation_sections(name,enabled,updated_at) VALUES(?,?,?)
    ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled,updated_at=excluded.updated_at`).bind(name,enabled?1:0,nowIso()).run();
  return automationState(db);
}

async function setAutomationState(db,enabled,actor){
  const now=nowIso();
  await db.prepare(`INSERT INTO automation_control(id,enabled,updated_at,updated_by)
    VALUES(1,?,?,?)
    ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,updated_at=excluded.updated_at,updated_by=excluded.updated_by`)
    .bind(enabled?1:0,now,safeText(actor)||"admin").run();
  return automationState(db);
}

const X_OAUTH_REDIRECT="https://studio.golidee.com/api/x/callback";
const X_OAUTH_SCOPES="tweet.read tweet.write users.read media.write offline.access";

function xBase64Url(bytes){
  let binary="";
  for(const byte of bytes) binary+=String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
}
function xRandomUrlSafe(size=32){
  const bytes=new Uint8Array(size);
  crypto.getRandomValues(bytes);
  return xBase64Url(bytes);
}
async function xPkceChallenge(verifier){
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(verifier)));
  return xBase64Url(digest);
}
async function xTokenKey(env){
  const secret=safeText(env.X_OAUTH_CLIENT_SECRET);
  if(!secret) throw new Error("X OAuth client secret is not configured");
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode("golide-x-token:"+secret));
  return crypto.subtle.importKey("raw",digest,{name:"AES-GCM"},false,["encrypt","decrypt"]);
}
function xB64(bytes){
  let binary="";
  for(const byte of bytes) binary+=String.fromCharCode(byte);
  return btoa(binary);
}
function xUnb64(value){
  const binary=atob(value);
  return Uint8Array.from(binary,(ch)=>ch.charCodeAt(0));
}
async function xSeal(env,value){
  const iv=new Uint8Array(12);
  crypto.getRandomValues(iv);
  const key=await xTokenKey(env);
  const encrypted=new Uint8Array(await crypto.subtle.encrypt({name:"AES-GCM",iv},key,new TextEncoder().encode(value)));
  return xB64(iv)+"."+xB64(encrypted);
}
async function xOpen(env,value){
  const parts=safeText(value).split(".");
  if(parts.length!==2) throw new Error("invalid encrypted X token");
  const key=await xTokenKey(env);
  const clear=await crypto.subtle.decrypt({name:"AES-GCM",iv:xUnb64(parts[0])},key,xUnb64(parts[1]));
  return new TextDecoder().decode(clear);
}
function xClientConfigured(env){
  return Boolean(safeText(env.X_OAUTH_CLIENT_ID)&&safeText(env.X_OAUTH_CLIENT_SECRET));
}
function xBasicAuth(env){
  return "Basic "+btoa(safeText(env.X_OAUTH_CLIENT_ID)+":"+safeText(env.X_OAUTH_CLIENT_SECRET));
}
async function xStartOauth(env){
  if(!xClientConfigured(env)) throw new Error("X OAuth credentials are not configured in Studio");
  const state=xRandomUrlSafe(32);
  const verifier=xRandomUrlSafe(64);
  const challenge=await xPkceChallenge(verifier);
  const created=nowIso();
  const expires=new Date(Date.now()+10*60*1000).toISOString();
  await env.DB.prepare(`DELETE FROM x_oauth_sessions WHERE expires_at<?`).bind(created).run();
  await env.DB.prepare(`INSERT INTO x_oauth_sessions(state,verifier,expires_at,created_at) VALUES(?,?,?,?)`)
    .bind(state,verifier,expires,created).run();
  const params=new URLSearchParams({
    response_type:"code",
    client_id:safeText(env.X_OAUTH_CLIENT_ID),
    redirect_uri:X_OAUTH_REDIRECT,
    scope:X_OAUTH_SCOPES,
    state,
    code_challenge:challenge,
    code_challenge_method:"S256",
  });
  return "https://x.com/i/oauth2/authorize?"+params.toString();
}
function xCallbackRedirect(status){
  return Response.redirect("https://studio.golidee.com/?x="+encodeURIComponent(status),302);
}
async function xSaveTokens(env,tokenPayload,identity){
  const access=safeText(tokenPayload.access_token);
  const refresh=safeText(tokenPayload.refresh_token);
  if(!access||!refresh) throw new Error("X did not return both access and refresh tokens");
  const expiresIn=Math.max(60,Number(tokenPayload.expires_in||7200));
  const expiresAt=new Date(Date.now()+expiresIn*1000).toISOString();
  const now=nowIso();
  await env.DB.prepare(`INSERT INTO x_oauth_tokens
    (id,access_token_enc,refresh_token_enc,expires_at,scope,user_id,username,display_name,updated_at)
    VALUES(1,?,?,?,?,?,?,?,?)
    ON CONFLICT(id) DO UPDATE SET
      access_token_enc=excluded.access_token_enc,
      refresh_token_enc=excluded.refresh_token_enc,
      expires_at=excluded.expires_at,
      scope=excluded.scope,
      user_id=excluded.user_id,
      username=excluded.username,
      display_name=excluded.display_name,
      updated_at=excluded.updated_at`)
    .bind(
      await xSeal(env,access),
      await xSeal(env,refresh),
      expiresAt,
      safeText(tokenPayload.scope),
      safeText(identity?.id),
      safeText(identity?.username),
      safeText(identity?.name),
      now
    ).run();
  const username=safeText(identity?.username);
  await env.DB.prepare(`INSERT INTO engine_connections
    (platform,connected,account_label,external_account_id,synced_at,verification_status,verification_note)
    VALUES('x',1,?,?,?,'connected','X OAuth identity verified.')
    ON CONFLICT(platform) DO UPDATE SET
      connected=1,
      account_label=excluded.account_label,
      external_account_id=excluded.external_account_id,
      synced_at=excluded.synced_at,
      verification_status='connected',
      verification_note='X OAuth identity verified.'`)
    .bind(username?"@"+username:"X",safeText(identity?.id),now).run();
}
async function xHandleCallback(env,url){
  await ensureSchema(env.DB);
  const oauthError=safeText(url.searchParams.get("error"));
  if(oauthError) return xCallbackRedirect("cancelled");
  const code=safeText(url.searchParams.get("code"));
  const state=safeText(url.searchParams.get("state"));
  if(!code||!state||!xClientConfigured(env)) return xCallbackRedirect("error");
  const session=await env.DB.prepare(`SELECT verifier,expires_at FROM x_oauth_sessions WHERE state=?`).bind(state).first();
  if(!session||new Date(session.expires_at).valueOf()<=Date.now()) return xCallbackRedirect("expired");
  await env.DB.prepare(`DELETE FROM x_oauth_sessions WHERE state=?`).bind(state).run();

  const tokenResponse=await fetch("https://api.x.com/2/oauth2/token",{
    method:"POST",
    headers:{
      authorization:xBasicAuth(env),
      "content-type":"application/x-www-form-urlencoded",
      accept:"application/json",
    },
    body:new URLSearchParams({
      code,
      grant_type:"authorization_code",
      redirect_uri:X_OAUTH_REDIRECT,
      code_verifier:safeText(session.verifier),
    }),
  });
  if(!tokenResponse.ok) return xCallbackRedirect("token-error");
  const tokenPayload=await tokenResponse.json();
  if(!safeText(tokenPayload.access_token)||!safeText(tokenPayload.refresh_token)) return xCallbackRedirect("token-error");

  const meResponse=await fetch("https://api.x.com/2/users/me",{
    headers:{authorization:"Bearer "+safeText(tokenPayload.access_token),accept:"application/json"},
  });
  if(!meResponse.ok) return xCallbackRedirect("verify-error");
  const mePayload=await meResponse.json();
  const identity=mePayload?.data||{};
  await xSaveTokens(env,tokenPayload,identity);
  return xCallbackRedirect("connected");
}
async function xAccessToken(env){
  if(!xClientConfigured(env)) throw new Error("X OAuth credentials are not configured");
  const row=await env.DB.prepare(`SELECT access_token_enc,refresh_token_enc,expires_at,scope,user_id,username,display_name FROM x_oauth_tokens WHERE id=1`).first();
  if(!row) throw new Error("X is not connected");
  const expiry=new Date(row.expires_at).valueOf();
  if(Number.isFinite(expiry)&&expiry>Date.now()+5*60*1000){
    return {
      access_token:await xOpen(env,row.access_token_enc),
      expires_at:row.expires_at,
      username:safeText(row.username),
      user_id:safeText(row.user_id),
    };
  }
  const refreshToken=await xOpen(env,row.refresh_token_enc);
  const response=await fetch("https://api.x.com/2/oauth2/token",{
    method:"POST",
    headers:{
      authorization:xBasicAuth(env),
      "content-type":"application/x-www-form-urlencoded",
      accept:"application/json",
    },
    body:new URLSearchParams({
      grant_type:"refresh_token",
      refresh_token:refreshToken,
    }),
  });
  if(!response.ok) throw new Error("X access token refresh failed");
  const payload=await response.json();
  const nextRefresh=safeText(payload.refresh_token)||refreshToken;
  const expiresIn=Math.max(60,Number(payload.expires_in||7200));
  const expiresAt=new Date(Date.now()+expiresIn*1000).toISOString();
  await env.DB.prepare(`UPDATE x_oauth_tokens SET access_token_enc=?,refresh_token_enc=?,expires_at=?,scope=?,updated_at=? WHERE id=1`)
    .bind(
      await xSeal(env,safeText(payload.access_token)),
      await xSeal(env,nextRefresh),
      expiresAt,
      safeText(payload.scope)||safeText(row.scope),
      nowIso()
    ).run();
  return {
    access_token:safeText(payload.access_token),
    expires_at:expiresAt,
    username:safeText(row.username),
    user_id:safeText(row.user_id),
  };
}


async function handleMachineApi(request,env,url){
  await ensureSchema(env.DB);
  if(url.pathname.startsWith("/api/engine/goclip/")) return handleGoclipMachine(request,env,url);
  if(url.pathname==="/api/engine/automation/status"&&request.method==="GET"){
    return json(await automationState(env.DB));
  }
  if(url.pathname==="/api/engine/connections/expiry"&&request.method==="GET"){
    // Expiry dates only (never tokens), so the engine can warn the owner
    // before a platform that cannot auto-renew (LinkedIn) stops posting.
    let rows=[];
    try{
      ({results:rows=[]}=await env.DB.prepare(
        "SELECT platform,expires_at,account_label FROM social_oauth_tokens WHERE platform='linkedin'"
      ).all());
    }catch{}
    return json({connections:rows.map((r)=>({platform:r.platform,expires_at:r.expires_at||null,account:r.account_label||""}))});
  }
  if(url.pathname==="/api/engine/keyed-credentials"&&request.method==="GET"){
    try{return json({values:await keyedCredentials(env)});}catch(e){return err(e?.message||String(e),503);}
  }
  if(url.pathname==="/api/engine/social-credentials"&&request.method==="GET"){
    const platform=safeText(url.searchParams.get("platform")).toLowerCase();
    try{
      if(platform==="x"){
        const t=await xAccessToken(env);
        return json({platform:"x",access_token:t.access_token,expires_at:t.expires_at,user_id:t.user_id,username:t.username});
      }
      return json(await studioSocialCredential(env,platform));
    }catch(e){return err(e?.message||String(e),503);}
  }
  if(url.pathname==="/api/engine/x/access-token"&&request.method==="GET"){
    try{return json(await xAccessToken(env));}catch(e){return err(e?.message||String(e),503);}
  }
  if(url.pathname==="/api/engine/next"&&request.method==="GET"){
    const claimed=await claimNextProduction(env.DB,url.searchParams.get("now"));
    return claimed?json(claimed):new Response(null,{status:204});
  }
  if(url.pathname==="/api/engine/jobs/register"&&request.method==="POST"){
    try{return json(await registerProductionJob(env.DB,await request.json()),201);}catch(e){return err(e?.message||String(e),400);}
  }
  const statusMatch=url.pathname.match(/^\/api\/engine\/jobs\/([^/]+)\/status$/);
  if(statusMatch&&request.method==="GET"){
    // 2026-11-06: the engine asks before building a scheduled video, so a skipped or removed one is never made.
    const row=await env.DB.prepare(`SELECT status,archived_at FROM production_jobs WHERE job_id=?`).bind(decodeURIComponent(statusMatch[1])).first();
    return row?json({status:row.status,archived:Boolean(row.archived_at)}):err("not found",404);
  }
  if(statusMatch&&request.method==="POST"){
    try{return json(await updateProductionStatus(env.DB,decodeURIComponent(statusMatch[1]),await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/engine/posts"&&request.method==="POST"){
    try{return json(await createPost(env,await request.json()),201);}catch(e){return err(e?.message||String(e),400);}
  }
  const enginePost=url.pathname.match(/^\/api\/engine\/posts\/([^/]+)$/);
  if(enginePost&&request.method==="GET"){
    const id=decodeURIComponent(enginePost[1]);
    const row=await env.DB.prepare(`SELECT id,status,content_class,scheduled_at FROM content_posts WHERE id=?`).bind(id).first();
    return row?json({exists:true,post:row}):json({exists:false});
  }
  if(url.pathname==="/api/engine/static-count"&&request.method==="GET"){
    const month=safeText(url.searchParams.get("month"));
    if(!/^\d{4}-\d{2}$/.test(month)) return err("month must use YYYY-MM",400);
    const row=await env.DB.prepare(`SELECT COUNT(*) count FROM content_posts WHERE id LIKE ?`).bind(`golide-post-${month}-%`).first();
    return json({month,count:Number(row?.count||0)});
  }
  if(url.pathname==="/api/engine/recent-posts"&&request.method==="GET"){
    // What the engine already said, so new posts never repeat a hook or angle.
    const days=Math.min(60,Math.max(1,Number(url.searchParams.get("days")||21)));
    const since=new Date(Date.now()-days*86400000).toISOString();
    const {results=[]}=await env.DB.prepare(`SELECT p.id,p.title,p.product_id,p.master_text,
        (SELECT body FROM social_variants v WHERE v.post_id=p.id AND v.platform='x') AS x_body
      FROM content_posts p WHERE p.content_class='post' AND COALESCE(p.scheduled_at,p.created_at)>=?
      ORDER BY COALESCE(p.scheduled_at,p.created_at) DESC LIMIT 60`).bind(since).all();
    return json({posts:results.map((r)=>({id:r.id,title:r.title,product_id:r.product_id||"",
      hook:String(r.x_body||"").split("\n")[0].slice(0,200),points:String(r.master_text||"").slice(0,400)}))});
  }
  if(url.pathname==="/api/engine/media/register"&&request.method==="POST"){
    try{return json(await registerEngineMedia(env.DB,await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/engine/social/next"&&request.method==="GET"){
    const claimed=await claimDueSocial(env.DB,url.searchParams.get("now"));
    return claimed?json(claimed):new Response(null,{status:204});
  }
  const socialResult=url.pathname.match(/^\/api\/engine\/social\/([^/]+)\/variants\/([^/]+)$/);
  if(socialResult&&request.method==="POST"){
    try{return json(await recordSocialResult(env.DB,decodeURIComponent(socialResult[1]),decodeURIComponent(socialResult[2]),await request.json()));}
    catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/engine/media/deleted"&&request.method==="POST"){
    try{return json(await markMediaDeleted(env.DB,await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  // owner 2026-11-22: the morning pick. The engine lists the slots still waiting for his link and shows its choice
  // of video to model on each (he can fetch its transcript and paste it; otherwise the slot makes that video).
  if(url.pathname==="/api/engine/link-slots"&&request.method==="GET"){
    const {results=[]}=await env.DB.prepare(`SELECT job_id,format,scheduled_at,json_extract(spec_json,'$.suggested_model') AS suggested_model,
        json_extract(spec_json,'$.rejected_models') AS rejected_models
      FROM production_jobs WHERE status='waiting_owner_link' AND archived_at IS NULL
        AND json_extract(spec_json,'$.replace_model.url') IS NULL`).all();
    return json({slots:results.map(r=>({...r,suggested_model:r.suggested_model?JSON.parse(r.suggested_model):null,
      rejected_models:r.rejected_models?JSON.parse(r.rejected_models):[]}))});
  }
  const suggestPick=url.pathname.match(/^\/api\/engine\/jobs\/([^/]+)\/suggest$/);
  if(suggestPick&&request.method==="POST"){
    try{
      const pick=await request.json();
      if(!pick||!/^https:\/\/(www\.)?(youtube\.com|youtu\.be)\//.test(String(pick.url||""))) return err("a YouTube url is required",400);
      // owner 2026-11-22: {modelled:true} records the video the engine actually modelled (shown on the script card)
      const r=pick.modelled
        ? await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_set(spec_json,'$.modelled_on',json(?)),updated_at=? WHERE job_id=?`)
          .bind(JSON.stringify(pick),new Date().toISOString(),decodeURIComponent(suggestPick[1])).run()
        : await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_set(spec_json,'$.suggested_model',json(?)),updated_at=? WHERE job_id=? AND status='waiting_owner_link'`)
          .bind(JSON.stringify(pick),new Date().toISOString(),decodeURIComponent(suggestPick[1])).run();
      return json({ok:(r.meta?.changes||0)>0});
    }catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/engine/transcript"&&request.method==="GET"){
    // owner 2026-11-22: free transcript of a model video, read by the Studio's own Worker.
    return json(await transcript(url.searchParams.get("v")||url.searchParams.get("url")||""));
  }
  if(url.pathname==="/api/engine/stickman/wishes"&&request.method==="POST"){
    try{return json(await storeWishes(env.DB,await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/engine/analytics"&&request.method==="POST"){
    // 2026-10-24: stored for the dashboard (it used to be dropped).
    try{return json(await storeAnalytics(env.DB,await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  return err("not found",404);
}

function safeFilename(name){
  const base=String(name||"").replace(/\\/g,"/").split("/").pop().trim().replace(/[^A-Za-z0-9._-]+/g,"-").replace(/^[-._]+|[-._]+$/g,"");
  return (base||"media.bin").slice(0,120);
}
function hex(bytes){return Array.from(bytes).map((b)=>b.toString(16).padStart(2,"0")).join("");}
async function sha256Bytes(data){return new Uint8Array(await crypto.subtle.digest("SHA-256",typeof data==="string"?new TextEncoder().encode(data):data));}
async function hmac(key,data){
  const cryptoKey=await crypto.subtle.importKey("raw",key,{name:"HMAC",hash:"SHA-256"},false,["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC",cryptoKey,new TextEncoder().encode(data)));
}
async function signatureKey(secret,dateStamp){
  const kDate=await hmac(new TextEncoder().encode("AWS4"+secret),dateStamp);
  const kRegion=await hmac(kDate,"auto");
  const kService=await hmac(kRegion,"s3");
  return hmac(kService,"aws4_request");
}
function rfc3986(value){return encodeURIComponent(value).replace(/[!'()*]/g,(c)=>"%"+c.charCodeAt(0).toString(16).toUpperCase());}
async function presign(env,method,key,expires=900,at=new Date()){
  if(!hasAll(env,["R2_ACCOUNT_ID","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","R2_BUCKET"])) throw new Error("temporary R2 storage is not configured");
  const dateStamp=at.toISOString().slice(0,10).replace(/-/g,"");
  const amzDate=dateStamp+"T"+at.toISOString().slice(11,19).replace(/:/g,"")+"Z";
  const scope=`${dateStamp}/auto/s3/aws4_request`;
  const host=`${env.R2_ACCOUNT_ID}.r2.cloudflarestorage.com`;
  const canonicalUri="/"+[env.R2_BUCKET,...key.split("/")].map(rfc3986).join("/");
  const params={
    "X-Amz-Algorithm":"AWS4-HMAC-SHA256",
    "X-Amz-Credential":`${env.R2_ACCESS_KEY_ID}/${scope}`,
    "X-Amz-Date":amzDate,
    "X-Amz-Expires":String(expires),
    "X-Amz-SignedHeaders":"host",
  };
  const canonicalQuery=Object.keys(params).sort().map((k)=>`${rfc3986(k)}=${rfc3986(params[k])}`).join("&");
  const canonicalRequest=[method.toUpperCase(),canonicalUri,canonicalQuery,`host:${host}\n`,"host","UNSIGNED-PAYLOAD"].join("\n");
  const requestHash=hex(await sha256Bytes(canonicalRequest));
  const stringToSign=["AWS4-HMAC-SHA256",amzDate,scope,requestHash].join("\n");
  const keyBytes=await signatureKey(env.R2_SECRET_ACCESS_KEY,dateStamp);
  const signature=hex(await hmac(keyBytes,stringToSign));
  return `https://${host}${canonicalUri}?${canonicalQuery}&X-Amz-Signature=${signature}`;
}

async function prepareMedia(env,payload){
  if(!hasAll(env,["R2_ACCOUNT_ID","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","R2_BUCKET"])) throw new Error("temporary R2 storage is not configured");
  const kind=safeText(payload.media_kind);
  if(!["image","audio","video","render_asset"].includes(kind)) throw new Error("unsupported media kind");
  const filename=safeFilename(payload.filename);
  const at=new Date(), day=at.toISOString().slice(0,10).replace(/-/g,"/");
  const key=`temp/${day}/${crypto.randomUUID().replace(/-/g,"")}-${filename}`, ref=`r2://${key}`;
  const expiresAt=new Date(at.getTime()+24*3600*1000).toISOString();
  await env.DB.prepare(`INSERT INTO temporary_media (id,object_key,media_kind,status,expires_at,created_at) VALUES (?,?,?,'active',?,?)`)
    .bind(crypto.randomUUID(),ref,kind,expiresAt,at.toISOString()).run();
  return {media_ref:ref,upload_url:await presign(env,"PUT",key,900,at),expires_at:expiresAt};
}

async function receiveUpload(env,request,refValue){
  const ref=safeText(refValue);
  if(!ref.startsWith("r2://temp/")) throw new Error("invalid media reference");
  if(!env.MEDIA) throw new Error("R2 media binding is not configured");
  const row=await env.DB.prepare(`SELECT status FROM temporary_media WHERE object_key=?`).bind(ref).first();
  if(!row||row.status!=="active") throw new Error("upload slot is not active; prepare the upload again");
  if(!request.body) throw new Error("empty upload");
  await env.MEDIA.put(ref.slice(5),request.body,{
    httpMetadata:{contentType:safeText(request.headers.get("content-type"))||"application/octet-stream"},
  });
  return {media_ref:ref,status:"uploaded"};
}

export async function handleApi(request,env,url){
  await ensureSchema(env.DB);
  if(url.pathname.startsWith("/api/goclip/")) return handleGoclipApi(request,env,url);
  if(url.pathname.startsWith("/api/goclip-saas")){await ensureGoclipSchema(env.DB);return handleCockpit(request,env,url);}
  if(url.pathname==="/api/health"&&request.method==="GET") return json({status:"ok"});
  if(url.pathname==="/api/overview"&&request.method==="GET") return json(await overview(env));
  if(url.pathname==="/api/policy"&&request.method==="GET") return json(POLICY);
  if(url.pathname==="/api/youtube-analytics"&&request.method==="GET") return json(await analyticsReport(env.DB,url.searchParams.get("days")));
  if(url.pathname==="/api/stickman/wishes"&&request.method==="GET") return json(await listWishes(env.DB));
  if(url.pathname==="/api/stickman/wishes/done"&&request.method==="POST"){
    try{return json(await markWishDone(env.DB,await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/product-registry"&&request.method==="GET") return json(await liveRegistry(request));
  if(url.pathname==="/api/posts"&&request.method==="GET") return json({posts:await listPosts(env.DB,url.searchParams.get("status"))});
  if(url.pathname==="/api/posts"&&request.method==="POST"){
    try{return json(await createPost(env,await request.json()),201);}catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/inbox"&&request.method==="GET"){ await labelMissing(env); return json({threads:await inbox(env.DB)}); }
  if(url.pathname==="/api/inbox/send"&&request.method==="POST"){
    try{return json(await sendAndRecord(env,await request.json()));}catch(e){return err(e?.message||String(e),400);}
  }
  const closeMatch=url.pathname.match(/^\/api\/inbox\/([^/]+)\/close$/);
  if(closeMatch&&request.method==="POST"){await closeThread(env.DB,decodeURIComponent(closeMatch[1]));return json({status:"closed"});}
  const archiveMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/archive$/);
  if(archiveMatch&&request.method==="POST"){
    await env.DB.prepare(`UPDATE production_jobs SET archived_at=? WHERE job_id=? AND status NOT IN ('claimed','running','waiting_owner_voice','waiting_owner_link','queued')`)
      .bind(nowIso(),decodeURIComponent(archiveMatch[1])).run();
    return json({status:"archived"});
  }
  // 2026-11-06 (owner): each day he chooses: his recording, or the AI voice (Bradford) reads it.
  const aiMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/ai-voice$/);
  if(aiMatch&&request.method==="POST"){
    const id=decodeURIComponent(aiMatch[1]);
    let body={}; try{body=await request.json();}catch{}
    const platforms=await onlyConnected(env.DB,normalizePlatforms(body.platforms));
    const style=["goli","illustration","stickman","stickman_goli"].includes(String(body.style||""))?String(body.style):"goli";
    // 2026-11-17 (owner): a Goli video carries its style switches (free on, paid by count); none sent = the defaults
    const looks=style==="goli"?cleanLooks(body.looks):null;
    const r=await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_set(spec_json,'$.voice_choice','ai','$.platforms',json(?),'$.video_style',?,'$.looks',json(?)),status='queued',stage='ai-voice',error=NULL,updated_at=? WHERE job_id=? AND status='waiting_owner_voice'`)
      .bind(platforms?JSON.stringify(platforms):"null",style,looks?JSON.stringify(looks):"null",nowIso(),id).run();
    if(!r.meta?.changes) return json({status:"unchanged"});
    try{await dispatchWorkflow(env,"production-scheduler.yml");}catch(e){console.log(JSON.stringify({dispatch:"ai_voice_failed",error:String(e?.message||e)}));}
    return json({status:"queued"});
  }
  // 2026-11-11 (owner): each video's style is his choice: "goli" (the edit engine with Goli, the default)
  // or "illustration" (the drawn-illustration engine, kept as an option). Changeable until the video is built.
  const styleMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/style$/);
  if(styleMatch&&request.method==="POST"){
    const id=decodeURIComponent(styleMatch[1]);
    let body={}; try{body=await request.json();}catch{}
    const style=String(body.style||"");
    // 2026-11-17 (owner): Stickman is the third style (long videos; a Short asked for it is made in Goli)
    if(!["goli","illustration","stickman","stickman_goli"].includes(style)) return err("Choose goli, illustration, stickman or stickman_goli.",400);
    const r=await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_set(spec_json,'$.video_style',?),updated_at=? WHERE job_id=? AND status IN ('waiting_owner_voice','queued','scheduled_generation','pending')`)
      .bind(style,nowIso(),id).run();
    if(!r.meta?.changes) return err("This video is already being built; its style can no longer change.",409);
    return json({status:"saved",style});
  }
  // 2026-11-10 (owner): Studio's script editor. His words become the script (before any voice).
  const editMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/script$/);
  if(editMatch&&request.method==="POST"){
    const id=decodeURIComponent(editMatch[1]);
    let body={}; try{body=await request.json();}catch{}
    const script=String(body.script??"").replace(/\r\n/g,"\n").trim().slice(0,60000);
    if(script.split(/\s+/).filter(Boolean).length<8) return err("The script is too short.",400);
    const r=await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_set(spec_json,'$.script_edit',?),script=?,updated_at=? WHERE job_id=? AND status='waiting_owner_voice'`)
      .bind(script,script,nowIso(),id).run();
    if(!r.meta?.changes) return err("This script can no longer be edited (its voice is already being made).",409);
    return json({status:"saved",script});
  }
  // 2026-11-10 (owner): "Replace script": a pasted YouTube video becomes today's model and title;
  // the engine researches it from other sources and writes a new script.
  const replaceMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/replace-script$/);
  if(replaceMatch&&request.method==="POST"){
    const id=decodeURIComponent(replaceMatch[1]);
    let body={}; try{body=await request.json();}catch{}
    const link=String(body.link??"").trim();
    if(!/^https:\/\/(www\.|m\.)?(youtube\.com\/(watch\?v=|shorts\/)|youtu\.be\/)[A-Za-z0-9_-]{11}/.test(link))
      return err("Paste a YouTube video link (youtube.com/watch?v=..., youtu.be/... or a Shorts link).",400);
    // 2026-11-17 (owner): the model's transcript pasted with the link (from any free transcript site), so the
    // script follows the model closely even when the engine cannot fetch it
    const transcript=String(body.transcript??"").replace(/\s+/g," ").trim().slice(0,120000);
    const ask=JSON.stringify(Object.assign({url:link,requested_at:nowIso()},transcript.split(" ").length>=40?{transcript}:{}));
    // 2026-11-14 (owner): the same paste starts a slot that is waiting for his link
    const r=await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_remove(json_set(spec_json,'$.replace_model',json(?)),'$.script_edit'),script='',status='queued',stage='replace-script',error=NULL,updated_at=? WHERE job_id=? AND status IN ('waiting_owner_voice','waiting_owner_link')`)
      .bind(ask,nowIso(),id).run();
    if(!r.meta?.changes) return err("Only a slot waiting for your link, or a script waiting for its voice, can take a link.",409);
    try{await dispatchWorkflow(env,"production-scheduler.yml");}catch(e){console.log(JSON.stringify({dispatch:"replace_script_failed",error:String(e?.message||e)}));}
    return json({status:"queued"});
  }
  // 2026-11-18 (owner): "Find a topic" on a slot waiting for his link: the engine researches the topic now and
  // writes the script as usual (it then waits for his recording or the AI voice tap). One research run per slot.
  const findMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/find-topic$/);
  if(findMatch&&request.method==="POST"){
    const id=decodeURIComponent(findMatch[1]);
    // 2026-12-02 (owner): "Find a topic" means ANOTHER topic: the shown pick is rejected for this slot and a script
    // already written from it (not yet recorded) is thrown away; the engine finds the next makeable topic.
    const now=nowIso();
    const r=await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_remove(json_set(spec_json,'$.research_now',json('true'),
        '$.new_topic',json_object('requested_at',?),
        '$.rejected_models',json_insert(coalesce(json_extract(spec_json,'$.rejected_models'),json('[]')),'$[#]',
          coalesce(json_extract(spec_json,'$.suggested_model.url'),json_extract(spec_json,'$.source_breakout.url'),''))),
        '$.suggested_model','$.replace_model','$.source_breakout'),
      status='queued',stage='find-topic',error=NULL,updated_at=? WHERE job_id=? AND status IN ('waiting_owner_link','waiting_owner_voice')`)
      .bind(now,now,id).run();
    if(!r.meta?.changes) return err("Only a slot waiting for your link or your recording can look for another topic.",409);
    try{await dispatchWorkflow(env,"production-scheduler.yml");}catch(e){console.log(JSON.stringify({dispatch:"find_topic_failed",error:String(e?.message||e)}));}
    return json({status:"queued"});
  }
  // 2026-11-04 (owner): a short he will not record is skipped, not left "Needs your recording".
  const skipMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/skip$/);
  if(skipMatch&&request.method==="POST"){
    const r=await env.DB.prepare(`UPDATE production_jobs SET status='skipped',stage='skipped-by-owner',updated_at=? WHERE job_id=? AND status IN ('waiting_owner_voice','waiting_owner_link')`)
      .bind(nowIso(),decodeURIComponent(skipMatch[1])).run();
    return json({status:r.meta?.changes?"skipped":"unchanged"});
  }
  if(url.pathname==="/api/storage/sweep"&&request.method==="POST") return json(await sweepMedia(env));
  if(url.pathname==="/api/health-report"){
    if(request.method==="POST") return json(await sendHealthEmail(env));
    const report=await collectHealth(env.DB,new Date());
    if(url.searchParams.get("format")==="json") return json(report);
    return new Response(renderHealth(report).html,{headers:{"content-type":"text/html; charset=utf-8"}});
  }
  if(url.pathname==="/api/attention"&&request.method==="GET"){
    const {results=[]}=await env.DB.prepare(`SELECT p.id,p.title,p.content_class,p.status,p.scheduled_at,
        v.platform,v.status vstatus,v.last_error FROM content_posts p JOIN social_variants v ON v.post_id=p.id
      WHERE p.status IN ('failed','partial')
         OR (p.status='publishing' AND p.updated_at<strftime('%Y-%m-%dT%H:%M:%fZ','now','-45 minutes'))
         OR (p.status<>'dismissed' AND p.id IN (SELECT post_id FROM social_variants
             WHERE status='published' AND last_error IS NOT NULL AND published_at>=strftime('%Y-%m-%dT%H:%M:%fZ','now','-3 days')))
      ORDER BY p.scheduled_at DESC`).all();
    const items={};
    for(const r of results){
      const item=items[r.id]||(items[r.id]={id:r.id,title:r.title,content_class:r.content_class,status:r.status,scheduled_at:r.scheduled_at,failed:[],published:[]});
      if(r.vstatus==="published"){
        item.published.push(r.platform);
        // Published, but not as intended (e.g. the carousel went out as one image).
        if(r.last_error) item.failed.push({platform:r.platform,error:"Published, but "+r.last_error});
      }else item.failed.push({platform:r.platform,error:r.last_error||""});
    }
    return json({items:Object.values(items)});
  }
  const postActionMatch=url.pathname.match(/^\/api\/posts\/([^/]+)\/(retry|dismiss)$/);
  if(postActionMatch&&request.method==="POST"){
    const id=decodeURIComponent(postActionMatch[1]);
    if(postActionMatch[2]==="retry"){
      // Clear the failed attempts so the next publishing run tries the failed networks once more.
      await env.DB.prepare(`DELETE FROM publish_attempts WHERE post_id=? AND status='failed'`).bind(id).run();
      await env.DB.prepare(`UPDATE content_posts SET status='partial',updated_at=? WHERE id=? AND status IN ('failed','partial')`).bind(nowIso(),id).run();
      return json({status:"retry_queued"});
    }
    await env.DB.prepare(`UPDATE content_posts SET status='dismissed',updated_at=? WHERE id=? AND status IN ('failed','partial')`).bind(nowIso(),id).run();
    await env.DB.prepare(`UPDATE social_variants SET last_error=NULL WHERE post_id=? AND status='published'`).bind(id).run();
    return json({status:"dismissed"});
  }
  const scriptMailMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/email-script$/);
  if(scriptMailMatch&&request.method==="POST"){
    const job=await env.DB.prepare(`SELECT job_id,format,title,script FROM production_jobs WHERE job_id=?`).bind(decodeURIComponent(scriptMailMatch[1])).first();
    if(!job) return err("job not found",404);
    try{return json(await emailScript(env,job));}catch(e){return err(e?.message||String(e),400);}
  }
  const readMatch=url.pathname.match(/^\/api\/inbox\/([^/]+)\/read$/);
  if(readMatch&&request.method==="POST"){await markRead(env.DB,decodeURIComponent(readMatch[1]));return json({status:"read"});}
  const deleteMatch=url.pathname.match(/^\/api\/inbox\/([^/]+)\/delete$/);
  if(deleteMatch&&request.method==="POST"){await deleteThread(env.DB,decodeURIComponent(deleteMatch[1]));return json({status:"deleted"});}
  if(url.pathname==="/api/inbox/unread"&&request.method==="GET") return json({count:await unreadCount(env.DB)});
  if(url.pathname==="/api/inbox/status"&&request.method==="GET") return json({sending:Boolean(env.RESEND_API_KEY),address:"hello@golidee.com"});
  if(url.pathname==="/api/connections"&&request.method==="GET") return json({connections:await connectionRows(env.DB,env)});
  // 2026-12-16 (owner): key-based platforms (TikTok, Whop forum, Telegram, Threads, Bluesky, Pinterest) on Connections
  if(url.pathname==="/api/keyed"&&request.method==="GET") return json({platforms:await keyedRows(env)});
  const keyedMatch=url.pathname.match(/^\/api\/keyed\/([a-z]+)(\/remove)?$/);
  if(keyedMatch&&request.method==="POST"){
    try{
      if(keyedMatch[2]) return json(await removeKeyed(env,keyedMatch[1]));
      const body=await request.json().catch(()=>({}));
      return json(await saveKeyed(env,keyedMatch[1],body.values||{}));
    }catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/x/connect"&&request.method==="GET"){
    try{return Response.redirect(await xStartOauth(env),302);}catch(e){return err(e?.message||String(e),503);}
  }
  // 2026-11-18 (owner): Disconnect in Studio. The stored login is removed and the account shows as not connected;
  // publishing skips it ("<platform> is not connected") and carries on with the others. Connect brings it back.
  const socialDisconnect=url.pathname.match(/^\/api\/(instagram|facebook|linkedin|youtube|x)\/disconnect$/);
  if(socialDisconnect&&request.method==="POST"){
    const platform=socialDisconnect[1];
    if(platform==="x") await env.DB.prepare(`DELETE FROM x_oauth_tokens WHERE id=1`).run();
    else await env.DB.prepare(`DELETE FROM social_oauth_tokens WHERE platform=?`).bind(platform).run();
    await env.DB.prepare(`UPDATE engine_connections SET connected=0,verification_note='Disconnected in Studio' WHERE platform=?`).bind(platform).run();
    return json({status:"disconnected",platform});
  }
  const socialConnect=url.pathname.match(/^\/api\/(instagram|facebook|linkedin|youtube)\/connect$/);
  if(socialConnect&&request.method==="GET"){
    try{return Response.redirect(await startSocialOauth(env,socialConnect[1]),302);}catch(e){return err(e?.message||String(e),503);}
  }
  if(url.pathname==="/api/automation-control"&&request.method==="GET") return json(await automationState(env.DB));
  if(url.pathname==="/api/automation-control"&&request.method==="POST"){
    try{
      const payload=await request.json();
      if(typeof payload.enabled!=="boolean") return err("enabled must be a boolean",400);
      if(payload.section) return json(await setSection(env.DB,String(payload.section),payload.enabled));
      return json(await setAutomationState(env.DB,payload.enabled,"studio-admin"));
    }catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/production-jobs"&&request.method==="GET") return json({jobs:await listProductionJobs(env.DB)});
  // 2026-11-03: an external video, started by hand: the owner's own script and recording.
  if(url.pathname==="/api/external-videos"&&request.method==="POST"){
    try{
      const body=await request.json();
      const spec=buildExternalSpec(body);
      spec.platforms=await onlyConnected(env.DB,normalizePlatforms(body.platforms));
      const saved=await registerProductionJob(env.DB,{jobId:spec.id,spec});
      await env.DB.prepare(`UPDATE production_jobs SET script=?,stage='external-video-queued' WHERE job_id=?`)
        .bind(spec.external.script,spec.id).run();
      try{await dispatchWorkflow(env,"production-scheduler.yml");}catch(e){console.log(JSON.stringify({dispatch:"external_video_failed",error:String(e?.message||e)}));}
      return json(saved,201);
    }catch(e){return err(e?.message||String(e),400);}
  }
  const voiceMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/voice$/);
  if(voiceMatch&&request.method==="POST"){
    try{
      const payload=await request.json();
      const jobId=decodeURIComponent(voiceMatch[1]);
      const before=await env.DB.prepare(`SELECT owner_voice_media_ref FROM production_jobs WHERE job_id=?`).bind(jobId).first();
      // 2026-11-11 (owner): after the upload he picks the video type (goli or illustration)
      if(["goli","illustration","stickman","stickman_goli"].includes(String(payload.style||""))){
        const looks=String(payload.style)==="goli"?cleanLooks(payload.looks):null;   // 2026-11-17: the video's style switches
        await env.DB.prepare(`UPDATE production_jobs SET spec_json=json_set(spec_json,'$.video_style',?,'$.looks',json(?)) WHERE job_id=?`).bind(String(payload.style),looks?JSON.stringify(looks):"null",jobId).run();
      }
      const attached=await attachOwnerVoice(env.DB,jobId,payload.media_ref,await onlyConnected(env.DB,normalizePlatforms(payload.platforms)));
      // 2026-10-18: replacing a recording stops any build still using the old one;
      // the next run resets the voice-built checkpoints (see voice_reset.py).
      if(before?.owner_voice_media_ref&&before.owner_voice_media_ref!==attached.mediaRef){
        try{await cancelProductionRuns(env);}catch(e){console.log(JSON.stringify({cancel:"failed",error:String(e?.message||e)}));}
      }
      // 2026-10-14: a recording starts its build straight away instead of waiting
      // for the next scheduled run (a 20:37 upload waited until 14:00 the next day).
      try{await dispatchWorkflow(env,"production-scheduler.yml");}catch(e){console.log(JSON.stringify({dispatch:"after_voice_failed",error:String(e?.message||e)}));}
      return json(attached);
    }catch(e){return err(e?.message||String(e),400);}
  }
  const retryMatch=url.pathname.match(/^\/api\/production-jobs\/([^/]+)\/retry$/);
  if(retryMatch&&request.method==="POST"){
    const id=decodeURIComponent(retryMatch[1]);
    await env.DB.prepare(`UPDATE production_jobs SET status='queued',stage='manual-retry',error=NULL,updated_at=? WHERE job_id=?`).bind(nowIso(),id).run();
    // 2026-11-04: start a run now instead of waiting for the next scheduled one.
    try{await dispatchWorkflow(env,"production-scheduler.yml");}catch(e){console.log(JSON.stringify({dispatch:"retry_failed",error:String(e?.message||e)}));}
    return json({jobId:id,status:"queued"});
  }
  if(url.pathname==="/api/media/preview"&&request.method==="GET"){
    const ref=safeText(url.searchParams.get("ref"));
    if(!ref.startsWith("r2://")) return err("invalid media reference",400);
    try{return json({preview_url:await presign(env,"GET",ref.slice(5),900)});}catch(e){return err(e?.message||String(e),503);}
  }
  if(url.pathname==="/api/media/upload"&&request.method==="PUT"){
    try{return json(await receiveUpload(env,request,url.searchParams.get("ref")));}
    catch(e){return err(e?.message||String(e),400);}
  }
  if(url.pathname==="/api/media/prepare"&&request.method==="POST"){
    try{return json(await prepareMedia(env,await request.json()),201);}catch(e){return err(e?.message||String(e),503);}
  }
  if(url.pathname==="/api/social-image/generate"&&request.method==="POST"){
    if(safeText(env.GOLIDE_ENABLE_PAID_PRODUCTION)!=="1") return err("paid image generation is locked; enable paid production only for an approved creative",503);
    return err("paid image generation is not enabled in the Worker runtime; upload an approved image manually",503);
  }
  return err("not found",404);
}

// ---------------------------------------------------------------------------
// On-time automation. GitHub's own cron can start hours late, so Cloudflare's
// cron (accurate to the minute) asks GitHub to start the workflow instead.
// Needs the Worker secret GITHUB_DISPATCH_TOKEN: a fine-grained token for
// risktacker/golide-content-engine with only "Actions: Read and write".
// Without the secret this does nothing and GitHub's own cron stays the backup.
// Times are UTC (Lusaka is UTC+2).
// ---------------------------------------------------------------------------
const ENGINE_REPO="risktacker/golide-content-engine";
const CRON_WORKFLOWS={
  "0 4 * * TUE,THU,SAT":"production-scheduler.yml",       // 06:00 long script
  "0 7 * * MON,WED,FRI":"production-scheduler.yml",       // 09:00 short script
  // 13:00 releases the short's social copies on time; 14:00/20:00 build from voice.
  "0 11,12,18 * * *":"production-scheduler.yml"
};

async function cancelProductionRuns(env){
  const token=env.GITHUB_DISPATCH_TOKEN;
  if(!token) return 0;
  const headers={"Authorization":`Bearer ${token}`,"Accept":"application/vnd.github+json",
    "X-GitHub-Api-Version":"2022-11-28","User-Agent":"golide-studio"};
  let cancelled=0;
  for(const status of ["in_progress","queued"]){
    const res=await fetch(`https://api.github.com/repos/${ENGINE_REPO}/actions/workflows/production-scheduler.yml/runs?status=${status}&per_page=10`,{headers});
    if(!res.ok) continue;
    const {workflow_runs=[]}=await res.json();
    for(const run of workflow_runs){
      const r=await fetch(`https://api.github.com/repos/${ENGINE_REPO}/actions/runs/${run.id}/cancel`,{method:"POST",headers});
      if(r.ok||r.status===202) cancelled+=1;
    }
  }
  console.log(JSON.stringify({cancelled_production_runs:cancelled}));
  return cancelled;
}

async function dispatchWorkflow(env,workflow){
  const token=env.GITHUB_DISPATCH_TOKEN;
  if(!token){console.log(JSON.stringify({dispatch:"skipped",workflow,reason:"GITHUB_DISPATCH_TOKEN not set"}));return;}
  // 2026-12-04: GitHub answered 500 once at 05:23 and the Short's script waited 1.5 h. A 5xx or a network error is
  // tried again (3 tries: now, after 2 s, after 6 s); a 4xx is final.
  let response;
  for(let attempt=0;attempt<3;attempt++){
    if(attempt) await new Promise((r)=>setTimeout(r,attempt===1?2000:6000));
    try{
      response=await fetch(`https://api.github.com/repos/${ENGINE_REPO}/actions/workflows/${workflow}/dispatches`,{
        method:"POST",
        headers:{
          "Authorization":`Bearer ${token}`,
          "Accept":"application/vnd.github+json",
          "X-GitHub-Api-Version":"2022-11-28",
          "User-Agent":"golide-studio-cron"
        },
        body:JSON.stringify({ref:"main"})
      });
    }catch(e){if(attempt===2) throw e;continue;}
    if(response.ok||response.status<500) break;
  }
  const detail=response.ok?"":(await response.text()).slice(0,300);
  console.log(JSON.stringify({dispatch:response.ok?"ok":"failed",workflow,status:response.status,detail}));
  try{
    await env.DB.prepare(`INSERT INTO cron_runs(workflow,ok,detail,at) VALUES(?,?,?,?)`).bind(workflow,response.ok?1:0,detail||String(response.status),nowIso()).run();
    await env.DB.prepare(`DELETE FROM cron_runs WHERE at<?`).bind(new Date(Date.now()-14*86400e3).toISOString()).run();
  }catch{}
  if(!response.ok) throw new Error(`dispatch ${workflow} failed: ${response.status}`);
}

export default {
  async email(message,env,ctx){
    await ensureSchema(env.DB);
    await receiveMail(message,env);
  },
  async scheduled(controller,env,ctx){
    await ensureSchema(env.DB);
    // 2026-12-16 (owner: the loop must run on its own): GitHub's own */15 schedule on loop-posting.yml never fired, and
    // the account is at Cloudflare's 5-cron limit, so the old "0 11,12,18" trigger became "*/15": every quarter hour it
    // starts the posting loop, and at 11:00, 12:00 and 18:00 UTC it still does what that trigger always did.
    let cron=controller.cron;
    if(cron==="*/15 * * * *"){
      ctx.waitUntil(dispatchWorkflow(env,"loop-posting.yml").catch((e)=>console.log(JSON.stringify({loop_dispatch:"error",error:String(e?.message||e)}))));
      ctx.waitUntil(restartStuckProduction(env,dispatchWorkflow).then((r)=>console.log(JSON.stringify({watchdog:r}))).catch((e)=>console.log(JSON.stringify({watchdog:"error",error:String(e?.message||e)}))));
      const at=new Date(controller.scheduledTime||Date.now());
      ctx.waitUntil(sweepTasks(env).catch((e)=>console.log(JSON.stringify({goclip_tasks:"error",error:String(e?.message||e)}))));
      // 2026-12-23 (owner): GoClip learns from its posted clips; their views are read once a day, 07:15 Lusaka
      if(at.getUTCHours()===5&&at.getUTCMinutes()===15) ctx.waitUntil(refreshGoclipResults(env).catch((e)=>console.log(JSON.stringify({goclip_results:"error",error:String(e?.message||e)}))));
      if(at.getUTCMinutes()===0&&[11,12,18].includes(at.getUTCHours())) cron="0 11,12,18 * * *";
      else return;
    }
    const workflow=CRON_WORKFLOWS[cron];
    if(!workflow){console.log(JSON.stringify({dispatch:"unknown_cron",cron:controller.cron}));return;}
    ctx.waitUntil(dispatchWorkflow(env,workflow).catch(async(e)=>{
      // Network failure before GitHub answered: record it so the health email reports it.
      if(!String(e?.message||"").startsWith("dispatch ")) try{await env.DB.prepare(`INSERT INTO cron_runs(workflow,ok,detail,at) VALUES(?,0,?,?)`).bind(workflow,String(e?.message||e).slice(0,300),nowIso()).run();}catch{}
      throw e;
    }));
    // 20:00 Lusaka: the daily health email (rides the existing 18:00 UTC trigger).
    // Every trigger also clears temporary media older than 72 hours; the
    // 20:00 Lusaka trigger then sends the daily health email with the result.
    const sweep=sweepMedia(env).catch((e)=>{console.log(JSON.stringify({media_sweep:"error",error:String(e?.message||e)}));return null;});
    if(cron==="0 11,12,18 * * *"&&new Date(controller.scheduledTime||Date.now()).getUTCHours()===18){
      ctx.waitUntil(sweep.then((storage)=>sendHealthEmail(env,new Date(),storage)).catch((e)=>console.log(JSON.stringify({health_email:"error",error:String(e?.message||e)}))));
    }else ctx.waitUntil(sweep);
  },
  async fetch(request,env){
    const url=new URL(request.url);
    if(["/favicon.ico","/favicon.png","/apple-touch-icon.png"].includes(url.pathname)){
      if(!env.ASSETS) return new Response("Not found",{status:404});
      return env.ASSETS.fetch(request);
    }
    // 2026-11-10 (owner): each video's free guide, linked in its description (public, no login).
    const guide=url.pathname.match(/^\/guides\/([a-z0-9][a-z0-9_-]{0,80})\.pdf$/);
    if(guide&&request.method==="GET"){
      const object=env.MEDIA?await env.MEDIA.get(`guides/${guide[1]}.pdf`):null;
      if(!object) return new Response("Guide not found",{status:404});
      return new Response(object.body,{headers:{"content-type":"application/pdf","cache-control":"public, max-age=86400",
        "content-disposition":`inline; filename="golide-${guide[1]}.pdf"`}});
    }
    // 2026-10-24: the public contact panel on golidee.com (no login; checks in contact.js).
    if(url.pathname==="/api/public/contact"){
      await ensureSchema(env.DB);
      return handleContact(request,env);
    }
    // 2026-12-09 (owner): golidee.com's Studio section lists the channel's newest long videos (public, no login). The
    // titles and ids come from the channel's own daily stats in D1; nothing private is returned.
    if(url.pathname==="/api/public/videos"&&request.method==="GET"){
      await ensureSchema(env.DB);
      const rows=await env.DB.prepare(`SELECT video_id, MAX(title) AS title, MAX(format) AS format, MAX(published_at) AS published_at
        FROM yt_video_daily WHERE is_golide=1 OR title IN (SELECT title FROM production_jobs WHERE title<>'') GROUP BY video_id
        HAVING MAX(updated_at) >= datetime('now','-3 days') OR MAX(published_at) >= datetime('now','-3 days')
        ORDER BY published_at DESC LIMIT 40`).all().catch(()=>({results:[]}));
      const videos=(rows.results||[]).filter(r=>r.format!=="short").map(r=>({id:String(r.video_id),title:String(r.title||""),published:String(r.published_at||"")}));
      return new Response(JSON.stringify({videos}),{headers:{"content-type":"application/json","cache-control":"public, max-age=900",
        "access-control-allow-origin":"*"}});
    }
    if(url.pathname==="/api/x/callback"&&request.method==="GET"){
      try{return await xHandleCallback(env,url);}catch{return xCallbackRedirect("error");}
    }
    const socialCallback=url.pathname.match(/^\/api\/oauth\/(instagram|facebook|linkedin|youtube)\/callback$/);
    if(socialCallback&&request.method==="GET"){
      await ensureSchema(env.DB);
      return handleSocialOauthCallback(env,socialCallback[1],url);
    }
    // 2026-12-23 (owner): GoClip as a service. /saas/* is the customers' door (golidee.com/goclip/app sends people here,
    // each one signed in with their golidee.com account); /api/runner/* is the container that does their jobs.
    if(url.pathname.startsWith("/saas/")){
      await ensureSchema(env.DB);
      return handleSaas(request,env,url,{api:handleGoclipApi,remove:removeJob,ensure:ensureGoclipSchema});
    }
    if(url.pathname.startsWith("/api/runner/")){
      await ensureGoclipSchema(env.DB);
      return handleRunner(request,env,url);
    }
    if(url.pathname.startsWith("/api/engine/")){
      if(/^Bearer gct_/i.test(request.headers.get("authorization")||"")){
        const task=await taskFromToken(request,env,url);
        if(!task||!(await taskMay(request,task,url))) return err("not this task's call",401);
        return handleGoclipMachine(request,env,url,task);
      }
      if(!(await machineAuthorized(request))) return err("engine authentication required",401);
      return handleMachineApi(request,env,url);
    }
    const user=await adminSession(request);
    if(!user){
      if(url.pathname.startsWith("/api/")) return err("admin authentication required",401);
      return Response.redirect("https://golidee.com/login?returnTo=%2Fstudio",302);
    }
    // 2026-12-08 (owner): the account line in Studio's menu, like golidee.com's ("Admin · Esiah  Sign out")
    if(url.pathname==="/api/me") return json({displayName:safeText(user.displayName),email:safeText(user.email),isAdmin:Boolean(user.isAdmin)});
    if(url.pathname.startsWith("/api/")) return handleApi(request,env,url);
    if(!env.ASSETS) return new Response("GOLIDE Studio assets binding is unavailable",{status:503});
    return env.ASSETS.fetch(request);
  }
};
