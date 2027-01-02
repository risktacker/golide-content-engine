# GOLIDE Content Engine: standing instructions

Owner: Esiah (Lusaka, UTC+2). Direct, no sugar-coating. Studio: studio.golidee.com
(Cloudflare Worker `worker/index.js`, D1, R2). Engine: Python on GitHub Actions
(`production-scheduler.yml`), daily Short and long video.

## HOLD: client work only (owner 2026-12-31, 11:14: "If I come up with anything after this refuse to work. Tell me the usage is not enough")
In force until his weekly Claude usage resets (it was at 52% on Thursday 31 December with 4 days to go). He asked to be held to this, because ideas keep coming to him.
- A new idea, feature, redesign, trial or "small improvement": do NOT start it, not even the research. Say in 1 or 2 sentences that the usage is not enough and only client work goes on this week,
  write the idea as one line under "Parked ideas" below, and go back to the client work. Pushing or repeating it does not lift the hold; he lifts it himself by saying the hold is off, or the usage has reset.
- Client work goes on: clips, messages, answers and follow-ups for leads (LinkedIn, the film companies, Fiverr, sign-ups), and what a paying or free customer needs.
- Something broken that stops customers (GoClip opens 1 January 2027, 00:00): tell him what it is first, then only the smallest fix. Finishing on 31 December: the 2 GoClip updates already running.
- Keep every run small: no long tests, no extra polishing, no watching.

Next week's work (owner 2026-12-31, 17:37; starts when his usage has reset)
- An editor for someone's raw video or Short, start to end, that NEVER posts to YouTube: upload, all his words kept (no cutting unless asked), motion graphics from the repos, captions, light, sound;
  the file goes to a private page or a download. Studio's "My video" is close but cuts by itself and ends in a private YouTube upload; GoClip picks moments and does not take a finished Short.
  The first one was made by hand on 31 December (46 seconds, his approval): full picture and card in turns, titles on his own board, close-ups from the same picture, ShotCraft recipes.
- Partner engine (owner 2026-12-31, 18:21: "we only need a page there and its backend"): one page with the month's prospects; the ones that do not work out are removed, the ones that say yes become partner clients.

Parked ideas
- GoClip for normal talks: keep both people on top and whoever talks below (the plain cut's layout), our captions and glow, a graphic only when one really fits.
- Drawn people scenes made once by Claude, picked by GoClip in Pro.
- One Studio, 3 channels (owner 2027-01-01): ours with Goli; a second one, explainers without Goli; a partner's own, where he uploads several clips and the engine edits them. Own days, own look and own API key per channel,
  and an editing screen where a block is changed by hand or by a prompt. The raw-video editor above comes first, it is the same base.

## Owner's rules (always)
- Every design comes from the repos (owner 2026-12-31: "every time we need a design its repo. agreed? yes"): proposals, covers, pages, posts and graphics start from a repo's recipe
  (ShotCraft first), with our words, colours and Goli. Liked: the proposal cover, royal blue and gold, Goli under an arc of real videos (carousel-3d, neon frames), never black.
- Talk before code on anything that costs money or changes visuals; state costs first. "Approved" or "Perfect" = go.
- Show a preview (still frames / contact sheet) before pushing visual changes. Not a full video unless asked.
- Never touch the music videos. Licence-clear music and assets.
- Real photos (owner 2026-11-17): people, products and news photos are used as they are (no face blurring), always as
  commentary: framed card with the source named on screen and in the description, never a full-screen background.
  Search order: official/Wikipedia first, then news and social pictures. Thumbnails show the person's real photo when
  the title is about one person (`photo_card` design). Never fake a person's quote or make a look-alike.
- Thumbnails (owner 2026-11-10): real logos of the products and apps in the story are used; no owner avatar
  (only when he is in the video); real objects, never generative look-alikes; real people's photos allowed (2026-11-17).
- Thumbnail engine (owner 2026-11-12, `vector/thumb_engine.py`): long videos only. Designs copied from the owner's
  model thumbnails with Goli in place of the person; each keeps its model's own lettering and finish (no blanket
  shadows or glow). Picked per video against the modelled video's thumbnail; never the last two designs; every
  design passes the collision, small-words and empty-frame checks before use. Add a design only with a model.
- Goli openings and endings (owner 2026-11-12, `edit/editor.py` INTROS/OUTROS, `edit/compose.py` bookends): long
  videos open with one of 7 and close with one of 5 (our own end card, not YouTube's), never one of the last 3 used.
  Goli is the default for long videos too (`config/edit-engine.json`).
- Parked (owner 2026-11-10): a Skool community (videos posted there, classroom of repos and sources) comes
  after the Advanced list.
- No cloned voice. AI voice = ElevenLabs "Mark - Natural Conversations" (UgBBYS2sOqTuMpoF3BR0), only when the
  owner taps "Use AI voice" for that video; otherwise his own recording. Monthly cap 115,000 characters.
  Eleven v4 (owner 2026-11-13, after his own test): ONE read per video (v4 takes 10,000 characters; split only past
  that, at paragraphs); no hook takes. The writer writes plainly (no tags, capitals, "..." or hype); a separate voice
  director (`engine/story.py` direction_instructions) adds 2-4 tags in a Short, about one per 120-150 words in a long
  video, only where the feeling changes, never stacked; it may not change a word (checked, else the plain script).
- Two doors to the same voice (owner 2027-01-02: "interchangeably... we are not removing ElevenLabs"): Mark on Eleven v4 through OpenRouter (paid by use, about $0.30 a long video) or
  through his ElevenLabs plan. `config/providers.json` voice.first says who reads first; out of credit, the other reads (`providers/elevenlabs.py` doors). Try a line: `voice-read.yml` with
  `config/voice-tests/openrouter-line.txt`.
- One way to say golidee.com (owner 2026-12-03: the AI voice said it two ways in two videos): before an ElevenLabs read
  each written word in `config/voice-pronunciation.json` is swapped for its spoken spelling ("Go-ly-dee dot com", his
  sound: GO-lih-dee with a bit of LIE); the word timings are put back to the written word, so captions show golidee.com.
- Link first (owner 2026-11-14): every scheduled slot waits in Studio ("Needs your link") for the video he pastes;
  the engine writes the script from it (tagged copy shown for ElevenLabs) and waits for his recording. No link by
  the slot's time (Short 13:00, long 19:30): the engine picks the topic, reads it with the AI voice and publishes
  30 minutes after the render (`orchestration/queue.py` waiting_for_link / link_fallback). The voice is never
  processed after ElevenLabs (no EQ/compressor chain), only levelled.
- Trials are labelled as trials. Don't paste API tokens. Digits for numbers.
- What is theirs stays theirs (owner 2026-11-25, the law): steps, tools, prompts and results anyone can repeat may be
  told as ours; what is personal to another creator (the name of their product, their life) is never claimed: it is left
  out or handed to the viewer ("name yours whatever you like"); our build gets a GOLIDE trial name
  (`story.CLOSE_MODEL`, `config/script-voice.md`).
- We are the ones in the video (owner 2026-12-23): no "the user said", "the creator says" (`story.NARRATOR` sends it back). The
  condensing method itself (their 15 minutes to our 4-5) stays as it is: "I can't change it".
- SEO names (owner 2026-12-23): the famous person or product a video is about goes in the title; the creator we modelled is
  credited with a link at the end of the description (`production.model_credit`), never in title or hashtags; never their title word for word.
- The pulling name (owner 2026-12-24: "it's both title and hashtag, this in description and keywords tags"): the most searched name of the
  story is in the title's WORDS and in its hashtags, in the description and the tags, never only one of them. Shorts and long videos:
  `youtube_metadata.with_main_name` (a name the script says). GoClip: the creator by the name people search (MKBHD), `named` in `worker/goclip.js`.
- Never a role for a name (owner 2026-12-26: "the words are generic, 'creator' all that"): a story about a person has his real full name in the title next to
  the product (`with_person`); 'creator', 'founder', 'CEO' alone are refused, next to the name they are fine. His favourite shape: "Boris Cherny Built Claude Code. Here's How He Uses It". The Engine's pick card shows OUR title (`pick.name_it`), theirs small under it.
- Searched titles (owner 2026-12-27: "we are not that big so we need more of... searchable key words"): the last word on every title is one
  phrase people really type into YouTube (its own search box, free: `youtube/searches.py` searched_title), the narrow one ("starship flight 16", not
  "starship"), backed by the script OR the verified facts. His own typed title is never touched. What finds us: `title-searches.yml`.
- No course titles (owner 2026-12-28: "when the title reads like a course my videos suck"): never "for Beginners", "Explained", "Tutorial", "Guide", "Step by Step"
  (`searches.COURSE`, the last check on every title; his own typed title is never touched). A teaching video takes the newest searched name plus a hook, his shapes:
  "Claude 2.0: The Only 12 Concepts You Need to Know in 2027", "You only need to watch this video to understand Claude in 2027".
- Timestamps (owner 2027-01-02: "those timestamps are SEO themselves, all versions of titles we didn't add"): every long video's description has them, a pasted script's too (they were lost there from 5 December:
  chapters came only from scripts the engine wrote). 5 to 9 titles people search for, timed from the spoken words (`vector/chapters.py` spoken_marks). By hand: `add-chapters.yml`; a kept video: `external.chapters` in its spec.
- Playlists (owner 2026-12-27, `youtube/playlists.py`): at upload every GoClip clip goes to "GoClip shorts", every Short to "Golide shorts", every long
  video to "Technology"; nothing to "best content". End screens and a Short's related video have no API: he sets them, or Claude in his Chrome.
- Tutorial blocks (owner 2026-12-05, course part 1: "commands should be written down... people need to learn"):
  a sentence that says what to type, run, paste or press shows exactly that, first in line (`edit/tutorial.py`, after
  the room and before the showreel): a typed terminal (`claude --version`, `mkdir my-first-project`, `/help`, typed as
  he says it, Enter pressed on the word) or real keycaps (`keys_card`: Esc, ↑, Shift+Tab). The storyboard has the same
  two types (`command`, `keys`). A teaching block already there (prompt, real run, walkthrough, page) stays; nothing
  is removed from the engine, the other blocks just do not take those sentences.
- Owner 2026-12-08: word-by-word headline (`compose.headline`, storyboard type `headline`): only the biggest lines,
  at most 2 a long video and 1 a Short, the exception to "no words blocks". Laptop push-in: a laptop showing the real
  page ends with the camera diving into the screen and the page filling the frame. 3D blocks use a free CC0 model of
  the named thing when one exists (`compose.cc0_model`). Cuts never fade to an empty frame. The newspaper puppet only
  on news lines (`stickman/scene.doc_for`).
- Studio TV (owner 2026-11-25, long and Shorts): no decoration chart; it shows the real thing being said: a picture
  whose page names what the line names (never black/blank/texture, never twice unless it is the product, 3 at most),
  else the line's own words with the key word lit (`editor._screen_pictures`, `studio.back3d`).
- 3D devices (owner 2026-11-25): repeating a laptop is fine; the same look, the same angle and an empty screen are not.
  A laptop or phone shows the real page or picture of what is said on its screen, else another block; every 3D
  showing gets its own look and view (`editor._object_variety`, glass3d.js screen). Other objects need their name said.
- Broken screens (owner 2026-11-25): a captured page whose styles did not load, an error/block/bot page, broken
  pictures or a near-empty page is never used (`source_capture.broken_page`); another block takes the beat.
- Studio set (owner 2026-11-25): a wide boardroom smart screen standing off the wall on its mount with a neon glow behind
  it (`goli3d/studio_model.py` TV_PX, plates rendered locally or by goli3d-library.yml kind=studio); pictures and
  words fill it (`studio.screen_rect`). The laptop is in front of Goli, its screen facing him.
- Shorts = long videos in 9:16 (owner 2026-11-25: "the only difference is framing"): the same blocks and flow; the
  proof on top, captions under it, Goli standing below (`place: side`). The living 3D studio plays on Shorts with the long flow (owner 2026-12-01,
  approved from stills): `studio_live.js` lifts the TV above his desk on a tall canvas (0.55 size, own glow) and has a
  measured 9:16 station per shot (main, close, wide, screen): TV whole inside the phone crop, captions in 1062-1205,
  his head under them. His walk is told in cuts (he leaves the main shot right, enters the screen shot under the TV);
  one following shot cannot hold him, the TV and the captions in 9:16. The chair rolls back 4 cm (no room behind it).
  Stills in minutes: `room-stills.yml` (`tools/room_stills.py`). Metaphor objects step the camera back until they sit
  inside the safe frame.
- Chapter cards (owner 2026-11-25): leave the moment their stage is named (1-2 s, `editor._chapter_end`), smooth exit.
- Small neon edge on photo cards, steps on a page and the logo dock (owner 2026-11-25).
- Goli's closet (owner 2026-11-25: "each uploaded video he wears something else"): 7 kits, hoodie colour plus glasses
  style, in rotation per upload (`goli3d/kits.py` choose: the next after the last record's "kit"), in the video sprites
  and the thumbnail library (`full/kits/<outfit>/`, goli3d-library.yml kind=library kit=all). Blinks are smooth:
  half, closed, half (0.2 s), a double blink now and then. Eye movement (gaze) waits for the Blender motion session.
- Living studio (owner 2026-11-26: "real and smooth, like real talking", "full 3D, including the back", "the whole office
  equipment", "don't change his colour, don't make him fade"): Goli rigged once in Blender (`goli3d/rig_build.py`,
  `tools/goli3d_rig.py`: skeleton with knees, skinned parts, baked eyes and crease shading, swap mouths/lids/glasses,
  kit colours) and the studio as one 3D room (`goli3d/studio_export.py`, `tools/goli3d_studio_live.py`: whole room,
  real chair, Cycles light baked per piece, reflections except the floor), played in the video by three.js
  (`assets/edit/g3d/goli_live.js`, `studio_live.js`): Blender's AgX Punchy look and fitted light (his real colours),
  breathing, seeded blinks and glances, lip-sync, gestures from the spoken words with beats, 17+ moves (point at the
  real screen, sip from the real mug, close/open the lid, push back from the desk), walking with knees and turns,
  sitting/standing, the chair rolling, camera shots (main = the plates' shot, wide, close, screen). Switch:
  `edit-engine.json` live_studio (off until the owner approves a TRIAL video) or spec.live_studio per video; long studio
  scenes and the standing Goli on Shorts. About 1 s a frame at 1080p on 2 CPUs.
- Off for good (owner 2026-12-22 and 23): the emailed reel cover, and the old daily static post (GPT picture and 7 slides): code,
  tests, command and workflow deleted. The posting loop's 7-second design Reels and its still posts are OFF since 2026-12-26 (`config/distribution.json` on: false, code kept);
  the loop follows Studio's master switch only.
- A new long video is announced (owner 2026-12-23, `distribution/announce.py`): once per platform, thumbnail, what it is about, link.
  On top of the video itself. LinkedIn only when he ticks it. Facebook and Threads: the thumbnail as an uploaded picture, never a link card (owner 2026-12-30:
  links "don't go far"); Threads has the link in the first reply. Videos are always uploaded, their caption opens with the story, a link is the last line.
- Instagram videos are ALWAYS trial reels (owner 2026-12-26): Shorts, long videos and his GoClip clips, no switch to turn it off. Check what Instagram made of them:
  `goclip-post.yml` mode trials.
- TikTok and Instagram captions are direct (owner 2027-01-01): the title, one sentence, 5 hashtags (`youtube_metadata.direct_caption`). The long text stays on YouTube, Facebook and LinkedIn.
- TikTok (owner 2026-12-23): through Buffer's free plan (`providers/tiktok.py`, key on Connections). A choice on every Short, long video
  and GoClip clip once the key is saved; a video goes there only when it is ticked. ONLY VIDEOS go to TikTok: no picture announcements, not on the 7-second loop.
- No style list in Studio (owner 2026-12-22, "we are not going back"): the ticks for Puppets, White Model, Layer Stack,
  Circuit City, Glass and Light, X-Ray, Blueprint and the living-studio trial are gone; the form only names the 7
  repositories (`app/app.js` REPOS). Goli starts on one tap.
- LinkedIn is his professional page (owner 2026-12-22: "I choose content which goes to LinkedIn"): never on the posting
  loop, never by default; a video goes there only when he ticks LinkedIn on it in Studio (`reels.ONLY_WHEN_TICKED`).
- Pausing a platform: `config/edit-engine.json` paused_platforms (empty = normal production on every connected platform,
  `reels.paused_platforms`). Only on the owner's word; "off that video" means that one video, not all of them.
- Short models (owner 2026-11-25): channels like Outskill, AI how-to and the tech industry told as tech (the GTA 6 Short,
  1.1K), all Goli (`trend-sources.json` focus.short_channels); the Short script is the tech chain again, not the Ricks
  Clips skit formula, while 3D Shorts are off.
- The doctor (owner 2026-11-25: "if something is broken before it goes, it has to be fixed before it goes"):
  `edit/doctor.py`, stage doctor-v1 after the render. Reads the finished video every 0.5 s against the script: black or
  empty blocks, repeated pictures, pictures off the words, cards held too long. Free fixes (next real matching picture,
  else Goli in the studio with the line's words), re-render, read again; 2 rounds, then the studio block. Never blocks.
- Storyboard per call (owner 2026-12-02, after comparing two cuts of the AI Utopia Short: he chose the one made from
  ONE storyboard call plus the storyboard check and repairs, version A): the editor writes the whole storyboard in one
  call; `edit/board_check.py` checks every row and sends broken rows back. A one-call-per-sentence writer was tried the
  same day and removed: it wrote one picture per sentence, so long sentences became Goli with words.
- The storyboard check (owner 2026-12-02, the AI Utopia Short opened on Goli under a black frame and showed a padlock for
  universal income: "the fallback shouldn't even happen, it's a backup, not the plan"; "I don't care about the cost, I
  need quality"): `edit/board_check.py`. Before drawing, every storyboard row is checked against its block (a recipe's
  fill, a puppet shot, a 3D object the line names, a metaphor's items, a page or photo, the plan row's named thing);
  free fixes first (a part list written as one string, a close-up without who); broken rows go back to the model with
  their exact reasons, only those rows (`edit-repair-<n>`, up to 3 rounds, the job's allowance raised for it); a block
  that fails when made (the kit's check, a crash) is sent back the same way. Only after the last round a block takes
  its stand-in (`editor.stand_in`: its own 3D/metaphor stand-in, a real page or photo of what is said, our 3D model of
  a thing named, else Goli in the studio): a block is never removed (that left Goli on an empty stage). On a Short the
  first 8 s are never Goli with words only. Unlock (a padlock) only for lines about locks, access or security. The
  doctor also reads an empty stage (Goli beside nothing) and puts a picture there. A re-cut can take a corrected
  storyboard (`rebuild-video.yml` edit_plan, `config/remakes/`).
- Storyboard per sentence (owner 2026-11-25, from the Stickman engine): the editor writes a PICTURE PLAN first (one row
  per sentence: named, proof, block), then the scenes from it (`editor.PLAN_TEXT`, `plan_coverage`: a sentence whose
  named thing is not on screen is a miss; its TV takes the named words).
- Lessons (owner 2026-11-25): the doctor's fixes and plan misses become general rules counted in R2
  (`edit/lessons.py`, goli-lessons/lessons.json); the editor reads the top 12; a rule unseen for 8 videos retires.
- Studio buttons (owner 2026-11-25: "they are not there for decoration"): every control on a video is pressed in
  `tests/worker/studio_buttons.test.mjs` (real SQLite, run in CI) and the engine side in `tests/test_studio_buttons.py`.
  A new button gets a test there. Each finished video reports "Made with" (`orchestration/made_with.py`: type, blocks,
  styles, platforms, kit, doctor fixes), shown on its card. Platform ticks are read again when the posts are queued.
- Don't poll or babysit long runs; it burns the owner's usage.
- WORK BY SCHEDULE, NEVER WAIT (owner 2026-12-26, after 1 hour 9 minutes in one run with nothing to show: "no uselessly waiting"): when something runs
  without you (a GitHub run, a render, a deploy), start it, set a scheduled task for when it should be done (`send_later`, even 10 minutes) and END the
  run. No sleep, no loop that checks a run, no watching. The scheduled run reads the result once: done = next piece; still running = schedule again and
  leave. One piece of work a run, one test round a run. NEVER STOP UNFINISHED (owner 2026-12-27: "your job is to work on schedule till you are done"):
  a failed test is fixed in the next scheduled run; no waiting for his go on work he already ordered. Every run ends with the next one scheduled, until all steps are done.
- Never start with limits. Build the general capability the owner asks for, not a fixed short list.

## Written scenes (owner 2026-12-22, "never thought it could get this good"): how every long video and Short is drawn now
This wins over every older picture rule in this file (word-swapped shots, Goli's share, metaphors, stand-ins).
- `edit/scene_writer.py` (switch: `edit-engine.json` written_scenes). The storyboard stays; its beats merge into whole
  sentences (`shotkit.merge_beats`, 4-13 s, a shot never ends before its motion), and Claude Code WRITES each one as a
  Remotion scene from the repos' own recipes (`scene-edit.yml`, brief `config/scene-edit-brief.md`, example
  `remotion/trials/full-duplex`). The repos are never edited and no demo is played with its words swapped.
- It draws what is said: a horse is drawn when he says horse. Kept as they are: real pages, photos, typed commands,
  chapter cards, 2 premium 3D, the closing offer.
- Goli: his studio once a long video, 2-3 s, as the signature, on a line the engine picks per video (`scene_writer.signature`), else standing whole at the right of the scene (Short: under the captions).
  No fallback: a missing scene stops the video; the doctor never swaps a page for Goli.
- Opening and ending (owner 2026-12-24, "opening the same every time... automated look"): `edit-engine.json` story_ends, a picture of the video's own
  story in place of Goli's studio (scene roles opening / ending). ON since 2026-12-24, approved from stills (`written-trial.yml` seconds = ends).
- One light stage: scenes, real pages (framed card, address bar names the source) and chapter cards (`compose.LIGHT_BLOCKS`).
- Every scene passes `tools/check_scenes.py`: there, whole, never empty or frozen, words inside the box, no figure nobody said.
- Who pays: his Claude plan; the API only when the WEEKLY usage is finished; at the 5-hour limit the writer waits for the reset
  (`tools/claude_edit.sh`, GoClip's editor too). The machine that runs Claude holds no other key.
- Finished scenes are kept in storage: a re-run writes only what is missing. Trials: `written-trial.yml` (never published).
- `config/keep-media.json`: jobs the 48 h cleanup never deletes.

## Real pictures first (owner 2026-12-26: "why can't 8 be reached... not every video you will be monitoring"): every long video and Short
- `engine/pictures.py`, stage pictures-v1, before any scene is written: at least 8 real pictures of the story, found by the engine itself: the photos on its
  pages, his own videos, a video search and Wikimedia Commons for every real thing the script names, then the products' own screens. Never a message to him.
- `deal` gives each picture to the scenes it shows (`real` on the beat), one picture at most twice a video. The writer builds the scene around it; a drawing
  only for what no picture shows (`config/scene-edit-brief.md`, REAL FIRST). Free try: `pictures-trial.yml`.

## Goli the presenter (owner 2026-12-24: "gestures like a normal person presenting", "the voice is speaking, he is quiet"): wins over older Goli rules
- Standing, he is the live rigged Goli on Shorts AND long videos (`compose.live_side`); the flat pictures are only for when live_studio is off.
- He acts from the words: `presenter` in `goli_live.js` cuts the script into phrases, one gesture each, its stroke on the word that calls for it
  (big, small, stop, weigh, count, roll, show, cheer, let_down ...); good and bad news set his face and posture ("not easy" is bad news). No fixed
  poses come from the storyboard (`auto`). A new gesture goes in MOVES plus a line in CUES.
- Mouth: Rhubarb gives the kind of shape, the voice's loudness opens it frame by frame (`render.seen`); clenched teeth never stand for speech, silence shuts it.
  Check it by numbers (mouth opening against loudness), not by eye alone.
- A filming machine loads only the 3D its span shows (`remote.mark_span`).

## One theme, and which links open a new tab (owner 2026-12-24)
- Light or dark is one choice for golidee.com, Studio and GoClip: the cookie `golide-theme` on .golidee.com (site: `app/theme.ts`; here: index, goclip, goclip-saas).
- New tab: a product with its own screen (Studio, GoClip, business desk, Partner Engine) and any other company's site. Same tab: every page of the site,
  sign-in and checkout. Site rule: `app/new-tab.ts`.

## Written thumbnails (owner 2026-12-23, approved from stills): wins over every older thumbnail rule in this file
- Every long video: `vector/thumb_writer.py` (switch `edit-engine.json` thumb_writer). Claude Code WRITES it in Remotion for the
  story (`thumb-edit.yml`, brief `config/thumb-edit-brief.md`, approved examples and kit `remotion/thumb/`), on his plan. No image model.
- Goli's gestures are the picture. Icons never replace them; an icon only where one is needed, and then a real 3D object
  (`tools/thumb_icons.py`, Blender), the brand's logo tile too, and a key number, price or symbol ("7¢", `text:7¢`): never flat.
- EVERY company or product logo, from 2026-12-23 on, on every thumbnail: molten or glass, the symbol as well as its tile; the gate refuses a
  flat one. The GPT-Live thumbnail already on YouTube (`r-vOG-74-0k`) stays as it is.
- ONE finish per thumbnail, never both: `molten` = a solid soft Blender mesh with a satin shine (as the icons of Nate Herk's Grok Bot
  thumbnail, the usual choice); `glass` = see-through.
- The picture tells a small story (owner 2026-12-24): before and after with Goli in the middle (Nate Herk's Claude Projects thumbnail), or a line-up of
  tools with one leader (Cash Kali's /motion-graphics); the writer's own ideas stay. Logo looks from the same two: glass = a coloured face in a thick
  clear shell, molten = the brand's own colour, satin.
- Never the same composition again (owner 2026-12-30: 3 in a row were Goli in the middle, trouble left, cure right, each under another slug): the designer is
  shown our last 3 pictures (`thumb_writer.last_ones`, recent-1..3.jpg) and writes its `shape` and where Goli stands; the gate refuses the shape of the last two.
- `tools/check_thumb.py` is the gate. Asked twice, then the stage stops: no old design takes over. By hand on a finished video:
  `thumb-edit.yml` production_id + option, then `new-thumbnail.yml` upload=<option>.

## Product films (owner 2026-12-23, approved from the Tonen film: "I didn't even expect that")
- A voiceless 20-second film of someone's product: `config/films/<name>.json` (true facts only) -> `product-film.yml`, brief
  `config/product-film-brief.md`, `edit/product_film.py`. The writer decides the story and the words on screen: the client's own brand and the
  one problem their flagship solves. On his Claude plan only, never the API.
- The week (owner 2026-12-24): 50 companies, 25 get their own film, the other 25 are shown the best matching one. `film-queue.yml`
  (`tools/film_queue.py`) makes every film whose json has a `week` and no page yet, one after another; the daily videos go first.
- For new launches AND businesses with a good product and no video of it.
- Studio's page Client films (owner 2026-12-24, `app/films.js`, `worker/films.js`, table client_films): the bucket says what exists, the table what he decided
  (watch, good, sent, replied, paid). A film from a website alone reads its true facts first (`config/film-facts-brief.md`); "Change it" goes back into the
  film's own code (kept 14 days). An answer from the company's domain marks it replied. Tests: `tests/worker/films.test.mjs`.
- Two kinds (owner 2026-12-24): the 20-second film (the sample that opens the door, not what we sell: watch only, no download, the small GOLIDE logo, `tools/film_mark.py`; owner 2026-12-27) and the paid video (Short $29, full video $49, the AI voice, 1 to 5 minutes; "we can't create more than
  4-5 minutes unless the client pays more"): `client-video.yml`, `edit/client_video.py`, briefs `client-script-brief.md` and `client-video-brief.md`. The client's brand, no Goli,
  his plan only, never the API; one paid read, kept. Its name ends in -full. Every message to a company states the length (`config/first-message.md`).
- Ready to share (owner 2026-12-24; paid videos only since 2026-12-27): each finished one carries its length, size, sound, download and a caption, in Studio and on the client's own page; the caption is built
  the same way in `app/films.js` and the site's `app/films/[name]/page.tsx`.
- NEVER YouTube, not even private: films and trial clips are watched at golidee.com/films/<name> (`film-to-site.yml`, storage golide-paid/films/,
  unlisted, noindex). Nothing is sent to a client by itself.

## His own script, the AI voice, a day to publish (owner 2026-12-25), Studio's "Your own video"
- The AI voice can read a script he pastes (the voice director adds the tags, never a word), with his links one a line and his hashtags first.
- With a date the finished video is kept in storage (`orchestration/kept.py`, kept-videos/, never swept), watched at golidee.com/films/<id>, and
  uploaded only on its day; that day's automatic slot of the same format stays empty.

- Same pipeline as the daily videos (owner 2026-12-25: "after that the pipeline was to be same"): only the way in differs. The daily research runs
  before its script is written, so a pasted script gets the same research after it (`external.SCRIPT_RESEARCH`): real pages and photos of what it
  says, never a word changed. Then the same board, storyboard, scenes. A line still failing the storyboard check after its repairs is never
  shown on a page: the scene writer draws it from the picture plan (`scene_writer.drop_misfit_pages`, all videos).

## The real person (owner 2026-12-25: "he is famous and his channel is public, why is he missing... we need real stuff there too"): all videos
- `engine/people.py`, stage people-v1: one small question names the real people; YouTube's API finds each one's own channel (every word of his name, 10,000+
  subscribers). Its page, his picture and stills of his 2 most watched videos go where he is spoken of (`place`), whatever the storyboard chose; the source is named.
- Touching an approved cut: `"recut": "touch"` in a kept video's spec keeps the storyboard, the voice and every approved scene; only changed lines are written.
- A run of a long video is looked at every 30 minutes at most, never an hour.

## His own video, edited (owner 2026-12-25: "No goli. Lightroom editing should be on. And professionally YouTuber edited"), Studio's "My video"
- He uploads only the video (the GoClip upload, in parts), picks Short or Long. `edit/footage.py`: cut (repeated takes, false starts, silences over 0.55 s; then
  whole points, weakest first, until it fits: Short 1:30, Long 8:00), graded per light (never on a screen recording; no skin is lightened), framed (a Short follows his
  face), then the scene writers over HIS picture (`config/footage-edit-brief.md`, kit `remotion/footage/`), ReachMora mix with the writers' own sound notes.
- Never Goli in it, on its thumbnail neither (thumb writer `presenter`: real cut-outs of him). No word he says is changed or moved.
- The cut and the scene list are kept (`productions/<id>/footage/`); the heavy files are made again on a re-run (`.footage/`, never in the cache).
- `edit-engine.json` footage.hold_private: private on YouTube, nowhere else, until he approves the first one. Tests: `tests/test_footage.py`.

## Company email (owner 2026-12-23): Studio's Inbox is the mailbox, no Zoho, no Gmail
- `worker/mailbox.js` (receive, store, folders, drafts, send), `app/mail.js` + `app/mail.css` (the screen, worked like Gmail), `worker/triage.js`
  (Primary, Updates, Sales pitches, Spam; Workers AI, free), `worker/mail.js` (the look and Resend). Tests: `tests/worker/mailbox.test.mjs`.
- Cloudflare's catch-all sends every golidee.com address to the Worker; the ones that exist are the table mail_boxes (hello, esiah, studio, support,
  billing, partners, legal, news, admin). A new one is added in Studio (Addresses), never in Cloudflare; the rest are refused.
- Scams (owner 2026-12-25, a fake Namecheap): `worker/scam.js` compares the sender's name with its address before anything else; a company name on
  another domain that asks to pay or sign in goes to Spam as Scam, red, with the reason and its links off. New company: one line in REAL.
- People get an address, jobs get an address; a reply always leaves from the address they wrote to, never from Gmail. The person is the From/Reply-To
  header, never the envelope (that is a bounce address).
- Emails and files live in the private bucket golide-mail; never swept. Received html is shown only in the sealed frame (`framePage`).
- Cold outreach never goes through Resend (its rules forbid it and would close the account).
- No email leaves without the design (owner 2026-12-28, an old plain weekly report reached him): a headline of 23 px, facts on a paper slip, one button. Tests: `tests/test_email_design.py`, the site's
  `tests/receipt-mail.test.mjs`. The sign-up, password and new-address emails are Supabase's: ours are in the site repo, `docs/supabase-emails/`, live in its dashboard since 2026-12-28, sent through Resend (SMTP, from support@, 30 an hour). The confirm button lands on /auth/oauth-callback, which signs them in (`app/api/auth/confirm`).
- One look for every email (owner 2026-12-24, approved): `worker/mail.js` brandShell (company) and letterShell (a person writing), the site's
  `worker/mail-look.ts`, the engine's `operations/email.py` _frame: white, our gold on buttons, a cream foot, never a black slab; the 4 sites that list us
  in words with links, on a first email only. A golidee.com/films/<name> link on its own line becomes the film. Each email leaves from the address whose
  job it is (billing@ receipts, news@ newsletter, support@ clips).
- First messages to companies (owner 2026-12-28): from his own Gmail, one by one, signed with esiah@golidee.com, never from Studio (Resend forbids them); the talk moves to esiah@ once they answer. Only films marked Good, only wording he approved.

## GoClip (owner 2026-12-23), `worker/goclip.js` + `worker/goclip-plus.js`, `src/golide_engine/goclip/`
- The 3 best moments of a link are edited by themselves; edited clips carry an "Edited" badge.
- Branding is a switch (off by default): the brand kit's tag, shown twice, y=1420-1500. Never by itself on a campaign's clip.
- Campaign check: a clip that breaks its campaign's rules is stopped at posting with the reason; "Post anyway" is his call.
- His own edits are always directed by Claude, never picked from the library (owner 2026-12-27), on the shared screen (owner 2026-12-30, approved on David's podcast: "Shared
  screen. Voice track and face for who is talking. Big frame for all"): whoever talks NEVER leaves the picture. `remotion/goclip/own.tsx` Stage: `full` (he fills it), `share`
  (he on top, the picture of what he says under him), `big` (bigger picture). The engine reads who talks and where from the uncropped picture (`goclip/stage.py` camera,
  `-wide.mp4`), Claude writes stage.json and the pictures: a story is drawn, a product is shown for real. `stage.py check` sends a wrong screen back to him.
- No effect ever covers a word (`stage.py` clean_sound: 12 dB under the voice, -14 LUFS), whatever the editor did. A new look is tried on a clip in Claude's own workspace first, the engine after his yes.
- Change this edit (`goclip-edit.yml` mode fix, `config/goclip-fix-brief.md`): shorten or add the hook, remove a block, or his own
  words, on the edit's kept project; the version before stays for Undo; a failed change never touches the edit.
- Results: YouTube only, nothing is ever typed by hand; views read once a day (05:15 UTC), used for the next moments from 6 clips that have been out 2 days.
- Usage is told in minutes and who paid, with the real API amount only. No estimates.
- The screen (owner 2026-12-24, `app/goclip.html`, his and the customers'): Home, one page per video, cards that show only the picture, a title, Details
  and Download. Details zooms the clip out of its card over a blurred page; the rest waits in drop-downs. No filler text. Every action is pressed in
  `tests/goclip_screen.py`. Links are downloaded by Apify only, never cookies: 5 tries over 3 downloaders (`apify_video.py`).
- GoClip for customers (owner 2026-12-23: "the whole code and the whole configuration should be done now", money = switches):
  `worker/goclip-saas.js` (accounts, plans, credits, queue, runner door, cockpit), `runner/`, `goclip-runner.yml`,
  `src/golide_engine/goclip/{runner,task_store}.py`, `tools/goclip_agent.py`. Sales page and sign-in on golidee.com/goclip,
  the app at /goclip/app (the same `app/goclip.html`, `window.GOCLIP`), his cockpit at studio.golidee.com/goclip-saas.
- Customers pay for minutes IN, never for clips out (owner 2026-12-23: "we can't be doing 5 edits... this is users"): EVERY clip gets the
  shot library's edit (`goclip/auto_edit.py` reads, `library_edit.py` draws): graphics made once, one small Workers AI call says which goes on which words, the code
  keeps only what was said. No Claude, no API key; about 2 cents a clip. The Claude-written edit is his own only.
- On-screen words never change the speaker's meaning (`auto_edit.turned`: "don't think ... is convincing" never shows as "is convincing"); "vs" only
  where he compares; a picture only for a proper name; a photo only with a free licence, its author named. Try changes with `goclip-auto.yml`.
- The shot library (owner 2026-12-26: "all of them are great to be sold", "a notable difference which should include also the caption"): `remotion/library/`, `catalog.json` (what
  each shot can show, what it needs, its ShotCraft recipe). Claude makes a shot ONCE from the repos' recipes; a clip only picks finished shots, so no model writes code for a
  customer. The repos are never edited. A new shot is looked at first: `tools/library_stills.py` (free). `goclip/library_edit.py` picks and times them; mistakes are fixed as rules.
  No switch and no older editor (owner 2026-12-27: "why are you keeping old shit"): finished work replaces the old at once, the old code goes (`goclip-saas.js editorOf` = the plan). The bar is HIS OWN GoClip, never OpusClip.
- By plan: Free 11 shots and the tag, Starter 21, Pro all 32 ($49, 300 minutes; the Studio plan is gone, owner 2026-12-27) in the customer's colour with his logo, own captions (`captions.tsx`) and glow. The sales page counts them
  (site `app/goclip/page.tsx` EDIT): change both together.
- The shared screen on every plan (owner 2026-12-30, "Yes" to the split): a graphic that would cover the one who talks (`library_edit.HIDES`, 15 of them) stands in the lower card and he keeps talking
  above it (`remotion/library/screen.tsx`, `on_stage`); the 8 others leave his face free already. Free follows one person, Starter whoever talks (`talkers.frame` cards=False), Pro the second card too
  (the other person listening, the screen they talk about). Customers never get drawn stories like David's: those are Claude's, his own clips and Fiverr only.
- Pro follows who talks (`goclip/talkers.py`, no model): every face followed, the mouth read on a steadied head against the voice; one big person = the frame follows him; more people, a
  call or a screen = two frames, the talker on top, below what they talk about; captions on the seam. Trial: `goclip-talkers.yml`.
- Pro tools, on the edit's kept plan (project.tgz), no model: swap or take out a graphic, own pictures by the words said, a second version of the 2 best clips. A change is 1 minute.
- The customers' machine is tested whole on every push (`tests/goclip_runner_e2e.py`: every plan, a look, a swap, a second version). A folder the Dockerfile copies must be in
  `runner/Dockerfile.dockerignore`.
- Upgrade (owner 2026-12-27, approved from stills): the app's button beside the minutes opens the card with the plans above theirs (`#upgrade` does the same from
  outside); the minutes open Plan and payments. A free user's first visit goes once to golidee.com/goclip/welcome (`welcomed`).
- Emails to customers (owner 2026-12-27, "what professionals use"): `worker/goclip-mails.js` says who and when, from what they used (never two reminders in 3 days,
  none for Pro); the site's `worker/goclip-mail.ts` has the words, signed "Esiah at GOLIDE". golidee.com fetches them through the private door GoclipMail
  (`worker/main.js`); its outbox sends, 80 a day at most before only receipts go.
- Plan and payments (owner 2026-12-27: "when someone clicks payments what are they looking for"): the plan, paid until, upgrade, minutes, what was paid, how to cancel. Footer: help first
  (support@), Payments, Terms, Privacy; his own: Studio, Customers, Sales page.
- A customer's work NEVER runs on his Claude plan nor on GitHub Actions: our container on Cloudflare (`goclip-runner.yml` deploy).
  His own clips (owner_id '') stay on his plan and GitHub. Every query on clips, jobs, settings and files carries the owner.
- Whose is it (owner 2026-12-31, "Add it"): `worker/goclip.js` isHis asks again at every clip, video, upload and file a customer names, whatever the door in front checked; not his = "not found". A new route that takes an id
  or a file goes through it, and into the 2-customer test (`tests/worker/goclip.test.mjs`).
- Plans and prices live twice and must match: PLANS/PACKS here, `app/offers.ts` on the site (tests/test_goclip_saas.py).
- Captions are a layer of their own (owner 2026-12-30: "minor changes like captions got be optional for every clip, like you click it, it updates", his and the customers'):
  the edit is rendered without them, `caption_layer.py` lays them over; style and colour change on the finished clip, no minutes, seen live first by the same code
  (`tools/build_caption_preview.mjs` after any change in `remotion/library/styles.tsx`). 7 styles: Free 2, Starter 4, Pro all.
- Light (owner 2026-12-30, "like Premiere Pro or Lightroom", never the background, never a glow): `light.py` corrects each camera's exposure, white balance and contrast, nothing else.
- Speech is read by large-v3-turbo, which names the language itself (an African accent was written as Swahili).
- Pro, one man on each camera: `listener.py` finds the other one listening in the same video for the lower card; no such moment, no two cards.
- The cut is shown first (owner 2026-12-31: "people don't wait for that long"): every clip goes up as it was filmed (`render_clip` plain, `-first.mp4`, pro 'soon'), then each one is repaired, lit and framed (job status polishing) and its edit starts at once.
  A card (`cutCard`) says once a video which edit comes now, in the words of the plan. A repaired picture is never blown up past 3.9 times what was filmed (`screen.tsx` aim, camera.low).
- Side by side (owner 2027-01-02, a 33-minute video took 1 hour 36 minutes: "if users have to wait for this we are done"): clips are cut 3 at a time; a customer's clip is made ready (repair, light, who talks)
  by the machine that edits it (`clip.ready_here`, the video handed over in pieces, deleted after the last edit), so every clip goes at once. His own: 2 at a time, best first, their edits start at once.
- A 360p source is repaired before its edit (`sharp.py`, openvino, free, 10 to 15 minutes a clip). Files between two jobs of the public repository go locked (`tools/locked.sh`).
- Upload first (owner 2026-12-31: "we cant suffer ourself"): YouTube blocks downloaders, so the link box names Drive and Dropbox, and a pasted YouTube link shows a card (`#ytcard`) that says upload is faster. YouTube links still work when they work.
- Never ask a client for his original file (owner 2026-12-30): work with what we have, show him.
- What is clipped of one video at a time and file size per plan (owner 2026-12-24): Free 20 min / 1 GB, Starter 60 / 2 GB, Pro 90 / 2 GB (PLANS longest, gb; the site's
  app/goclip/page.tsx says the same). Checked on the phone, before the upload, before the job (`worker/video-length.js`: a few bytes of the file, or YouTube's own answer
  for a link, before any download) and by the engine before it transcribes. His own GoClip keeps 4 hours.
- Links, parts, accounts, the upgrade card (owner 2026-12-25): a customer pastes a YouTube link (Free 2, Starter 15, Pro 30 a month; 10 cents at
  most a link, `APIFY_LINK_CAP_USD`) or uploads, up to 3 hours, and picks the PART to clip (at most `longest` minutes; only the part is counted). Every limit answers
  with `upgrade:<what>` and the app opens the plans card. Paid plans connect ONE YouTube, Instagram and TikTok each by signing in there (`worker/goclip-social.js`,
  sent from the Worker, never GitHub); a platform is shown to customers only after it approved our app (cockpit switch), he sees every one that has its keys.
- Paid minutes are paid before they are used and always go first.
- Links from Google Drive and Dropbox (owner 2026-12-28): `worker/shared-file.js` and `goclip/shared_file.py` (same cases, `tests/fixtures/shared_links.json`): taken straight from there, no
  downloader paid, not counted as a YouTube link, the address never printed as a clip's source. TikTok, Instagram, Vimeo, Facebook and X (`worker/other-sites.js`, `apify_video.MANY_SITES`): one downloader, under 1 cent to 6 cents, 10 cents at most; counted as a link. A site that does not tell the length is measured by the engine before any minute is counted. A new site is tried first with `link-trial.yml`. A long video is never refused (owner 2026-12-28): they pick the part, only that part is fetched, never the whole stream; Twitch is Pro, up to 12 hours (`goclip/stream_part.py`: the stream's own list of pieces, only those inside the part, free). YouTube links stay at 3 hours (owner 2026-12-28: no 12-hour downloads; a longer one could only be made whole at the downloader first). From any link only the picked part reaches our machine (`apify_video._bring`).
- Free is a promotion, never a plan that goes on (owner 2026-12-28: "only few slots for 3 dollars... nothing for free continuously"): 60 people get 30 minutes ONCE
  (owner 2026-12-29, before: 20 people, 90 minutes; about $1 each, $60 in all; `SWITCHES.spots`, raised in the cockpit when he has the money). A spot is taken when a first video starts (`spotsLeft`), a failed one gives it back.
  When they are gone GoClip is paid only: the site, the emails and the app say so by themselves. The $3 a day for all free users is gone.
- Up to 400 machines at once (`runner/cloudflare`), an idle one costs nothing.
- The edit's mistakes are fixed as rules in `auto_edit.py`, tried on the kept readings (`tests/fixtures/goclip_readings.json`, `goclip-auto.yml`) without paying for a new one.
- GoClip opens by itself on 1 January 2027, 00:00 in Lusaka (owner 2026-12-27; `SWITCHES.opens`); "Nobody" in the cockpit holds it. Who was invited or on the waiting list gets "GoClip is open".
- Only he turns on: Workers Paid, link downloads. Design and go-live: project doc claude/goclip-saas-2026-12-23.md.

## Explainer videos with the repos (owner 2026-12-15)
- Videos are made the way Cash Kali's "I Gave Claude 7 GitHub Repos" is: Claude writes each video as code in Remotion
  (`remotion/`), taking from the repos what each line needs; AI voice; no block library to build or store.
- Repos pinned in `config/video-repos.json`: Remotion, Lemo Opuscar (styles), Manim (numbers), pixelfx, librosa
  (beats), Video ShotCraft (motion graphics), Blender MCP (Blender headless on GitHub Actions: `tools/blender_mcp_run.py`,
  `blender-mcp.yml`, a job of MCP commands in, picture/.glb/log out; never on the owner's computer), React Three Rapier (physics).
  `bash tools/setup_video_repos.sh` installs them all and links their Claude skills into `.claude/skills`; CI uses
  `.github/actions/video-repos-setup`. Lemo Opuscar's style docs are CC BY-NC: they are instructions for making our own
  video and are never pasted into anything we publish (owner 2026-12-15). Remotion is free for us (individual / up to 3 employees).
- A line that names a tool shows that tool on screen: its real page, a real run, its real logo. Never a stand-in block.
- Problems are fixed the repos' way (owner 2026-12-15: "go back to the 7 repos and get the solution... proven
  solutions"): never our own means that bend the repo's intent. Pages are captured with ShotCraft's capture-template
  (`remotion/scripts/capture_pages.mjs`, only its CONFIG is ours); shots are the recipe cards' demos played as made, only
  their data swapped (`remotion/src/shotcraft/demos/`); targets follow the card's own rules (`shotcraft.pick_target`).
- Music and sound stay ours (owner 2026-12-15: the mix we have is okay): the ReachMora mix, not ShotCraft's sound design.
- The goal (owner 2026-12-15): "we show the people what they really want... they learn, they get the value." Real pages
  (ShotCraft crash-zoom), real runs, logos, photos and real numbers (Manim, Lemo dark-keynote look) carry every video.
- Looks (owner 2026-12-15, approved from stills): tech videos in sky blue, A sky-tinted / B on neutral white, alternating
  per video; story and news videos in paper (cream, ink, red) (`shotcraft.pick_look`, SCHEMES). Page shots, Manim
  numbers and the clip frames all take the video's look; page cards stay flat (no lean-back). Fonts: Inter (text),
  Inter Display (big numbers), JetBrains Mono (labels, code), installed on the render machines.
- ShotCraft's shots are used as made (owner 2026-12-16: "So it has 125 we used 1?" ... "Wire."): `edit/shotkit.py`.
  `config/shotcraft-catalog.json` (`tools/shotcraft_catalog.py`) lists every demo, its recipe card and its on-screen texts
  (TypeScript's parser, `remotion/scripts/shot_texts.cjs`). Per video one call picks a shot per scene (action ->
  interaction, steps -> ui-entrance/typography, change -> transition/data), a second writes our texts in place of the
  samples; only texts and the palette are swapped (dark-built shots keep a dark stage, `skynight`). Every finished shot
  is read (OCR): a number nobody said, the repo's name or an unswapped sample text and the scene keeps its block.
  Page shots stay on the crash-zoom path; shots that count up figures are out (real numbers are Manim's).
- The video is made of the repos' shots; Goli is the explainer (owner 2026-12-16, approved, no trial): EVERY Goli/text beat
  gets a shot (`shotkit.candidates`; the director gives a first choice and 2 spares; a refused shot is remade from the
  next spare, its words written again). Goli stays only for his moments (`shotkit.protected`): long = the opening hook,
  the first beat after each chapter card, the last 10 s and the follow ask; Short = the last 6 s (the standing Goli
  under the proof stays as the Short's layout). On a long video shots fill the frame (`recipe_clip` data.full, no frame,
  no Goli beside them; corner/side Goli over them is removed); a Goli beat before a shot shows it on his TV (camera
  "screen") and the shot dives out of the TV (entrance "dive"). Remotion joins all shots in one pass: the "reel"
  composition (a Series of every shot), cut per scene with ffmpeg (`shotkit.reel_render`). Log: goli_share.
- 3D is premium (owner 2026-12-15): only the approved website objects (golidee.com/free: 5 glass devices, 8 hero models,
  the metaphors), at most 2 a long video and 1 a Short, where it matters most (`editor._premium_3d`). Things built from
  boxes (parts3d), free CC0 models, file windows and Blender things are out of the code; the recipe 3D styles
  (Futurepedia's) are off (`editor.FREE_LOOKS`). This replaces the older 3D rules below where they differ.

## Script writer (`src/golide_engine/engine/story.py`)
One story call writes the whole narration the way working videos do (model scripts of the day plus
`config/story-example.txt` and `config/story-example-2.txt`), in the owner's voice guide
(`config/script-voice.md`), facts only from verified research. Code cuts it into screen lines; a separate
storyboard call picks gold words and pictures. Copy the method of model scripts, never their sentences.
Close model (owner 2026-11-22, replaces 2026-11-17): a video he pastes with its transcript (the Studio box under the link,
or the engine's own fetch: the Studio Worker reads the captions first, `worker/transcript.js`) is CONDENSED to our length
without changing its context: the model's own sentences word for word, cut repeats, side stories, intros and filler first,
then the weakest beats; a few joining words only where a cut leaves a gap; the creator's own plugs out
(`story.CLOSE_MODEL`, `spec.model_transcript`).

A script needs a storyteller (owner 2026-12-24, the Starship video was condensed from a launch broadcast): `engine/storyteller.py`. A pasted
video nobody tells (broadcast, keynote, raw interview) is swapped for the best-watched creator's video on the same event; none found: written
from the research. A finished script is heard once by a "first listener"; only the places he lost the thread go back. The condensing stays.

Trending leads the long video (owner 2026-12-27: "big news can't be ignored but not every big news is trending within 48 hours"; `youtube/trending.py`):
a tech story several channels put out in the last 48 hours AND that people are watching now (3 channels, 10,000 views an hour together) comes before the
model channels below; one small question refuses a shared name that is no event and a story we told. An ordinary day: the model channels. Try: `title-searches.yml` trending=yes.

Model channels (owner 2026-11-22, no end date since 2026-12-24: it had lapsed on 22 December, `config/trend-sources.json` "focus"): the engine models ONLY
Crayon Capital (suggests Stickman + Goli) and Outskill, Nate Herk, Matt Penny, Sanji Nai-Chien (suggest Goli); their
best unmodelled video of the last 45 days, no numbers bar. The channel's style is used only when the owner picked none.

## 3D engine (`src/golide_engine/vector/motion3d.py`)
- Any object: the storyboard writes `3d: object=<name>; move=<lift|slide|open|swing|spin|explode|rise>;
  on=<spoken word>; <box|cyl|sphere|cone x y z w d h [rx90] [gold] [mover]>; ...` (parsed in
  `vector/figures/devices.py`). Presets: laptop, phone, server, chip, battery.
- Look: rounded parts (convex hulls), smooth normals, key/fill/specular/rim light, polished gold, contact
  shadow, no wireframe. Rasterizer compiled with numba.
- Placement and drawing in `vector/render.py` (`_motion*`, `_draw_motion`); 3D scenes stand on the house
  floor grid and horizon glow (`vector/stage.py`, stage "grid"), floor at the object's base.
- Balance rule (in `vector/illustrate.py`): 3D for real things, line drawings/charts/diagrams for
  explanations, about half the scenes 3D, never more than 3 in a row.
- Moves 0.6 s on the spoken word; slow turn through the scene; poses reused until visibly turned.

## Edit engine scenes (owner 2026-11-13, `edit/`)
- Real runs (`edit/demos.py`): read-only commands only (allowlist), shown as a terminal with the proving line lit.
- Visual metaphors (`edit/metaphors.py`): scales, unlock, magnify, funnel, stack, gauge, transform, iceberg, cycle;
  about 1 in 4 scenes of a long video (max 6), 1 per Short, never the same twice in a video.
- Owner review 2026-11-14: long videos are mostly pictures (glass 3D up to 4, metaphors, nodes, real runs); a words
  block is rare and shows a complete headline phrase, never a cut sentence or keyword pile; a long picture holds
  instead of cutting to word fragments; owner 2026-11-17: NO words blocks at all (`editor.WORDS_MAX = 0`). Text only where it is the
  content: a real quote, a prompt to copy, the key number. His recording is the script: changed words rebuild lines, captions and
  blocks from what he said (`owner_changes.reading_from_audio`).
- Glass 3D (`assets/edit/g3d/glass3d.js`, three.js in the video): laptop, phone, server, chip, battery in clear glass
  with lit edges, one gold part with a callout line to its label, two other parts named. Max 4 per long video, 2 per
  Short. A planned block of the same kind as the one before is kept, never thrown for the studio (owner 2026-11-27,
  "you bring what was thrown"; `editor._kept_in_row`); a thrown block's note names what its row lacked (`_missing`). Goli faces the content (mirrored on the right).

## Sound and the offer (owner 2026-12-01)
- The mix is ReachMora's, step by step, not modelled (`edit/mix.py`, his `vendor/reachmora/engine/audio.py` run as
  it is): long videos on his arranged mood bed (mood from the title), silent with a boom on every chapter card; Shorts
  on their one track with the same rules; music ducks 45% on the speech's own envelope, sits 17 dB under the voice,
  sounds 9 dB under (peak at most 70% of the voice's), his sounds on our scene events (ticks while a number counts,
  a step every 0.285 s while Goli walks), his fades and room tone, the whole mix to -14 LUFS; the voice untouched.
  No spacing rules of ours on top. `edit-engine.json` "mix": "reachmora" | "classic".
- 3D blocks draw through ONE shared WebGL renderer (`assets/edit/g3d/blockgl.js`, owner 2026-12-01: 19 metaphors + the
  studio passed the browser's 16 contexts and the first blocks filmed white); a metaphor kind is never repeated in a
  video (a repeat takes an unused kind, `editor._fresh_metaphor`); the doctor reads a one-tone 3D block as empty.
- 3D blocks are one family (objects, the 8 Blender hero models by name, metaphors): about one beat in three; each
  item coloured from the storyboard's `colors` (house palette when unsaid; gold only for the story's one thing).
- No per-video guide PDF ("the value is our web"): the closing line and the description send people to golidee.com,
  where our 3D blocks play live and are free (`config/script-offer.json`, the site's /free kit from
  `tools/free_library_export.py`).
- Every script ends with the follow ask and the golidee.com line (owner 2026-12-01): `story.ensure_close` adds
  whichever a condensed, fixed or written script lacks, at the very end, before the voice director.

## Models and fallbacks (owner 2026-12-01)
- Every text call tries OpenAI first and goes to Anthropic (`providers/anthropic_text.py`, thinking on: Sonnet 5.5 for the script, Haiku 5.5 for the rest; key
  ANTHROPIC_API_KEY in every workflow) when OpenAI cannot answer (no credit, key, outage). From 12 December (OpenAI
  credit ends): `config/providers.json` text.prefer = "anthropic" puts Anthropic first, OpenAI behind it.
- Captions: OpenAI whisper-1, else faster-whisper small.en on the machine (free; `openai_media.local_words`),
  checked by `fallback-check.yml`.

## Shorts are stories (owner 2026-12-24, "do that"): wins over older Short rules
- About a famous person or company and what was at stake (money, a fight, a secret, a fall). No app reviews: those are long videos. Models:
  Afterhour Theory and PureBusiness, by views (`trend-sources.json` short_channels, `storyteller.choose_story`), never a story we told.
- Never past 1:30 (owner 2026-12-24: cost, "we condense scripts"): 60-76 s of story plus the closing lines (`content_rules.SHORT_MODEL_SECONDS`);
  a recording 45 s to 1:30.
- A longer model Short (about 2:10 and up) is CONDENSED like a long video; one already our length is RETOLD in new sentences
  (`storyteller.RETELL`; more than 10% copied goes back).
- Over 90 s Facebook takes it as a Page video, not through the Reels API (`reels_payload` seconds).
- First 6 are the test: judge on views and % watched.

## Shorts (owner 2026-11-13, after the broken USB Short)
- Script: its own method (`engine/story.py` short shape): one direction, a hook that puts the
  viewer in someone's shoes, then a chain where each step causes the next, a turn, a payoff tied to the first line.
  Model: `8e4TYDVZTwk` (read for every Short, `config/model-videos.txt` "always"). No "..." in a Short; long at most 1;
  "..." is never shown on screen. One read; voice parts must add up to the script.
- Sound: no pops or ticks; whoosh on cuts, an impact only on a big number (`edit/render.py` sound_plan).
- Music: Discipline Finishes under every Short until 2026-12-13 (`short_signature`), 3D Shorts included, one steady
  bed, no dips.
- Frame: content stays inside the phone crop (130 px left, 160 right, 230 top) at every moment (`layout.keep_inside`).
- Floors (owner 2026-11-25, "captions collided with Goli"): the proof ends above the captions (1040), captions own
  1062-1205 (2 lines at most, a longer line split on its word timings, `compose.short_lines`), Goli's head starts under
  them; a caption only moves up, never down into Goli (`layout.bands`).
- Pace: no picture under 1.0 s (Short; 3D Shorts 0.7 s, owner 2026-11-24) / 1.5 s (long); 1 metaphor per Short, 3 per long; a strong transition
  (zoom, flash, iris, whip) at most once in three cuts, the rest glide or cut.

## Stickman (owner 2026-11-17): the third visual style, next to Inkee and Goli
- Long videos are made with ReachMora's own package, imported not copied (`vendor/reachmora`, `stickman/longform.py`);
  its rules win for them (its music, SFX, captions, chapter cards). Shorts are made in the 3D Shorts engine (see
  "3D Shorts" below); the flat-card cartoon-short-kit was removed on 2026-11-22.
- The characters are actors and they talk (owner 2026-11-23): mouths move when they speak the script's quoted lines.
  Real people are generic puppets, no likeness.
- Our engine feeds only the voice, our word timings and research; Sol writes story.json (long) from the kit's own
  documents. No paid retries (owner 2026-11-22): Sol writes the storyboard ONCE and it is
  saved at once; the plan / look checks are repaired by the engine for free on that same storyboard (camera guard, more
  light, safe helpers, collisions taken out) and it re-renders. Nothing goes back to Sol and nothing falls back to Goli.
- Stickman + Goli (owner 2026-11-17, `stickman/goli_layer.py`): a fourth choice in Studio, per video. The finished
  Stickman video plays in a framed panel; Goli stands full-body beside it ("beside" place in `edit/compose.py`),
  facing it, mouth on the voice, reactions on the story's events (numbers -> point, shock lines -> shock, lists and
  versus -> explain, payoff -> both hands up), at least 2.2 s apart. The video's own sound is kept untouched.
  Long videos only (owner 2026-11-17): on a Short Goli would distract, so a Stickman Short runs without him.
- Stickman + Goli stays long only (a Short asked for it is a 3D Short). Stickman + Goli thumbnails are Goli
  thumbnails with Stickman small behind; the Stickman board thumbnail is for pure Stickman videos only.
- Fast cut (owner 2026-11-18, long): one shot per sentence, 1.5-4 s, from the real word timings.

## 3D Shorts (owner 2026-11-22: "Bingo. Now this is the direction")
- OFF since 2026-11-24 (owner: "call this shit off"; we could not reach Ricks Clips): `edit-engine.json` shorts3d.enabled
  false, a Stickman Short is made in Goli's style. Focus moves to Goli visuals. The engine stays for later.
- Engine: thuann-vn/claude-3d-animated-shorts (MIT), Ricks Clips style (white deadpan heads, pear bodies, noodle limbs,
  lit office/home sets, CC0 furniture), cloned at the pinned `ENGINE_COMMIT` (`shorts3d/build.py`), assets cached on
  GitHub; Chrome through the software-WebGL wrapper (`.github/actions/shorts3d-setup`). Our code hooks in at its skit
  branch (`assets/shorts3d/hook.py`, refuses if that line moves); the engine's own files are never edited.
- A Short in the Stickman style goes here (`production._shorts3d_short`). NOTHING IS PRE-DECIDED (owner 2026-11-23:
  "you don't know what's coming with another script, but you are prepared to make whatever will come", like Inkee).
  No sets, no prop lists, no topic examples in what Sol is told. Sol writes ONE open storyboard as data
  (`shorts3d/board.py`): the place from the script (ground, sky, walls, size), every thing the words name (name, search
  words, real height, spot, and its own 3D parts), the people (role, start, look), what each DOES on which word (walk,
  run, hold, pick up, give, throw, kick, push, pull, sit, lie, fall, jump, ride, point ... with any target), what the
  things do (move along a path, spin, shake, bend, break, fall, appear, vanish, glow, smoke, fire, change their words)
  and the shots (frame, angle, lens, move, the engine's own shot plan). Only the body moves are a vocabulary; every noun
  and place is free text. Strict schema, capped at $1.50 (owner 2026-11-24, was $0.86; output limit; the provider's re-ask off), saved at once in R2
  under a fingerprint of the recording (`shorts3d-board-v2/`), never paid twice. Everything wrong is repaired for free
  (`board.repair`). Things are found by name in free CC0 libraries on the render machine (Poly Haven's catalogue,
  Kenney's 3D kits; only when the thing's own noun matches) or built from their parts (`shorts3d/things.py`), never
  dropped. One generic scene builds any storyboard (`assets/shorts3d/board.js`); travelling subjects are followed by
  the camera. Trials are free: a storyboard for a trial is written by hand with the same instructions, never paid.
- Stolen from the Ricks Clips kits (owner 2026-11-24: "steal it"): Sol writes the film brief and the PICTURE PLAN first
  (their columns), then builds every row; the camera is written as STATIONS (cam [x, z, height], aim, lens in mm) and
  played exactly as written; camera v2 travel between stations (1.5 s + 0.25 s/m, at most 6 s, 0.7 s hold, roll only in
  travel); the director only checks a written station, steps it out of a thing it sits in, and falls back to its own
  framing only when the station cannot work (camera inside, subject hidden or out of shot). Every thing carries five
  story-specific details.
- Sentence by sentence (owner 2026-11-24: "he's building storyboards almost for every full stop"): every sentence is its
  own little scene of 2-4 pictures (one per 1.2-2 s of its voice, `board.sentences`), the whole chain of action link by
  link, failures shown as failures; one camera move per sentence (a cut to the next), stations 1.2-2.5 s apart;
  `board.coverage` measures it for free.
- Ricks Clips' own pirates Short, measured (owner 2026-11-24, "ride with a finding";
  claude/golide-3d-shorts-ricks-pirates-breakdown-2026-11-24.md): about one picture per second (4-8 per sentence, 0.7 s
  minimum), every picture close on the named thing, a small place per idea, words only painted on things. THE ENGINE
  STANDS THE CAMERA from the shot's intent (`board.js` intent: frame, angle, lens, mm; Sol's cam gives only the side;
  `place: written` keeps a hand-written station). Look: set pieces in toon with painted surfaces (planks, brick, stone,
  metal ...) tiled by metres, constant-width ink hulls, hard edges by default, real shapes (taper, turned, ring, wedge,
  prow, `recipes.PART_SHAPES`), cartoon day sky with clouds; the screen-space ink pass was removed (puppets flickered).
- The engine learns (owner 2026-11-24, `shorts3d/lessons.py`): after every film the repairs, sentence coverage and
  the director's report become general rules (never a topic or thing name), counted in R2 (`shorts3d-lessons/`);
  Sol reads the top 12 next time; a rule not seen for 8 films retires. A script he hands over runs through
  `shorts3d-script.yml` (`tools/shorts3d_script.py`, free with a hand-written board). Notes: claude/golide-3d-shorts-storyboard-research-2026-11-23.md.
- The director (`assets/shorts3d/director.js`, owner: "heads and bodies well contained... nothing cropped and nothing
  crashing"): each shot frames its `who` inside the phone crop (130/160/230 px) and every 0.1 s checks: anyone who
  shows is whole; no head under the captions; no face hidden; heads never overlap; words in the set (TV) never cut
  or behind a head; a head never touches the TV; the camera never inside walls, props or people; nobody through
  furniture. Failures are repaired for free (step back, orbit, rise/drop, lens); a shot it cannot repair stops the
  render with its reasons. People behind a desk are framed from the desk top up (owner: "zoom a little").
- Render: `shorts3d-render.yml` (director check, then one browser per machine across `parts` machines: several
  browsers on one machine were slower than one; then join). Production hands over through R2 and waits
  (`shorts3d/remote.py`); captions ("short3d": 2 words, lower third), the voice levelled only, Discipline Finishes
  as one steady bed (`build.finish`). Trials: `shorts3d.yml` (scene trials), `shorts3d-selftest.yml` (the production
  handoff with a hand-written storyboard, free).
- First 3D Shorts upload PRIVATE with no Reels until the owner approves the engine (`config/edit-engine.json`
  shorts3d.hold_private).
- Scripts for Shorts follow the Ricks Clips formula (`engine/story.py` short shape): odd act as fact, context with
  one number, a doubter's line, a stubborn reply, early evidence for the doubters, the turn, "You see," + one number +
  one everyday comparison, payoff on the doubter, last line cut to loop. Length stays 45-75 s.

## No collision (owner 2026-11-17: "I don't want collision in anything")
- Recipe scenes (`edit/recipes.py`, `assets/recipes/player.html`): every word on screen is measured on 4 moments,
  overlay text and 3D text planes (trimmed to their letters); touching or leaving the frame sends the scene back.
  Words painted on a texture (silkscreen, glass marks) may not touch on the same surface; Blueprint's line lettering
  (STROKEFONT, `assets/recipes/strokefont.js`) is registered by the scene with K.words and measured too. 3D words may
  pass the frame edge while the camera travels (the recipes' own camera language), never on the held last frame.
- 3D Shorts: the director (see "3D Shorts").
- Stickman long (`stickman/collide.py`): real frames of every shot; text touching text, leaving the frame or over a
  head goes back to Sol, and whatever still collides is taken out of the story. Goli never covers the panel.
- All six Futurepedia prompts are recipes (owner 2026-11-17): xray, layers, white, circuit, glass, blueprint.

## Styles in Goli videos: cost in cents (owner 2026-11-17)
- Free (no model call, the storyboard fills them): Layer Stack, Circuit City, Glass and Light (the reference's own
  "content (change this block for a new topic)" block, `recipes.fill_code`, timing stretched to the beat) and
  Puppets: beats about people who are not one named real person as ONE ReachMora shot (`stickman/scene.py`, the
  kit's story format, drawn by its own engine). A free scene that fails its check is not retried: its stand-in shows.
- White Model is a free kit of pieces (owner 2026-11-18, `assets/recipes/kits/white-kit.js`): the recipe's own whites,
  daylight, accent conduits, labels and crane camera, with 35 pieces (buildings, nature, roads, vehicles, people,
  power); the storyboard names the stops and extras, `recipes.white_layout` places them (no overlaps).
- ANY object (owner 2026-11-18: "every script has different objects"): no fixed object lists. The storyboard writes
  the real thing as named parts in the engine's 3D part format ("name: box|cyl|sphere|cone x y z w d h [rx90] [gold]",
  `recipes.object_parts` reads, checks and fits it). X-Ray and Blueprint draw only from parts (any object inside, any
  structure built); White Model's 35 pieces take a "custom" piece from parts for anything else; Circuit City draws a
  part it does not know as a chip with its name. Never a look-alike swap, never a dropped thing.
- No paid styles left (2026-11-18). The paid path stays for later ones: only when switched on for the video in Studio,
  each up to the count he sets (`spec.looks = {free: [...], paid: {key: n}}`, `editor.looks_for`); scheduled
  automatic runs never switch paid ones on. Real people stay real photo cards, never puppets.

## Checks
`python3 -m pytest -q` must pass before every push (692 tests as of 2026-11-25).
- Files are real (owner 2026-12-10: "yellow glass blocks... you can't even tell what they are"): a custom 3D object that is a
  file, page or document (`editor.file_of`) is drawn as one editor window, its name on the tab and its lines written on it
  (glass3d.js `file`), no callouts. Captions split two script words that timing glued ("Claudereads", `_glued_pairs`).
