# Képtörténet stúdió (still-picture story channel) — `still_studio.py`

Owner's brief (30 Nov – 1 Dec 2026): a second YouTube channel next to the stickman animation studio. **No animation**:
a good, detailed story told by a narrator over **still pictures of ONE consistent main character**, long 16:9 videos
(tuned for 8 / 10 / 15 minutes), every person speaking in their own voice, subtitles all the way through, explanatory
diagrams with arrows and labels. Nothing is uploaded from here: finished videos appear on the Publikálás page.

## The channel: The Night Fixer

- Tagline: *One night. One thing about to fail. One man with a tool bag.*
- Hero: **Cal Mercer**, 34, night-shift repair technician (mustard-yellow work jacket with reflective stripes, head
  torch, battered red 12-tool bag). Calm, methodical, dry humour, measures before he touches.
- Recurring: **Rosa** the dispatcher (only ever heard over the radio, never drawn), Cal's rules ("Rule one: measure
  before you touch."), the tool he needs is never in the bag, a `JOB #N` card at the start, "job N — CLOSED" on the
  worksheet at the end, one question to the viewers.
- Every field lives in the project settings `series` (UI: Főszereplő page) and goes into every writer prompt
  (`SERIES`, `series_of(cfg)`, `format_rules(cfg)`). Narration third person ("Cal has forty minutes.") or second.

## Story format (`FORMAT`, `SCRIPT_RULES`, `OUTLINE_SCHEMA`)

One job = one problem = one solution, clear for a 12-year-old and detailed for an engineer:
cold open (worst moment, from late in the story) → setup (the call, the place, THE PROBLEM in one sentence, the
deadline, why the obvious fix fails) → 3-5 attempts (method, tools, steps do→result, one true checkable fact each,
why it fails / half works) → twist → low point → solution in full detail (the moment it works is shown) → payoff,
callback, worksheet, viewer question. Chapters are clock-time cards counting toward the deadline.
`chapters_for(minutes)`: 2-3 min → 3, 8 → 4, 10 → 6, 15 → 8. Words = minutes × 60 × `WPS` (2.75).

Shots: `say` (1-2 sentences, ~16 words) + `picture` (one still) + `framing` wide|medium|close|detail|top|crowd|diagram,
`place`, `cast`, `same_picture` (= the previous picture edited, e.g. only the face changes), `speaker`/`radio` for
spoken lines, `labels`/`motion` for diagrams. A cut-away to the stakes every 5-7 shots.

## Pipeline: job kind `still_story`, one job per step, own worker lane

| step | what | where |
|---|---|---|
| outline | ChatGPT writes the episode outline (`write_outline`, `clean_outline`) | `ask()` → `codex_help.chat` (owner's ChatGPT subscription), Claude second, else `Later` |
| script | ChatGPT writes every part as shots (`write_script`), then one **story-editor pass** (`edit_script`: clarity, cause→effect, numbers, clocks, stakes, key moment shown) | |
| images | ChatGPT image generation, `IMAGE_CHUNK`=12 pictures per job, `parallel` (2) at a time (`draw_chunk`, `draw`) | `codex_help.image` |
| sound | every voice separately (`speak`), radio filter (`radio`), Whisper word times, ACE-Step score, mixer | reuses `stickman_studio.narrate / align_lines / timeline / music`, `stickman_audio.py mix` |
| render | `still_render.py` moves every still (sub-pixel cv2 warp), ffmpeg day/clock cards, concat, burned-in ASS subtitles, cover, upload text, ChatGPT review | `render()` |

- Plan file: `projects/<pid>/runs/<run>/still/plan.json` (status, shots, voices, editor notes …); pictures in
  `…/still/images/NNN.png`; clips in `…/still/clips/`; voice clips under `runs/<run>[-<voice>]/stickman/voice/`.
- Output: `projects/<pid>/renders/still-<run>.mp4` (+ `-cover.jpg`), artifacts rows (kind video/image), upload text,
  `runs/<run>/still-render-check.json` (+ `gpt_review`). `publish_library.evidence` reads that check for the
  Publish page's 'story' score profile.
- Consistency: one hero model sheet `projects/<pid>/still/hero-sheet.png` (redrawn when the hero/style text changes),
  a sheet per side character who appears, and the last wide picture of the same place as extra references.
- **Plan limits**: when ChatGPT says "usage limit … try again at 2:22 AM", the step raises `Later`; `resume_at()` reads
  the time and the job is re-queued with `retry_at` (claim() honours it). Nothing is lost; the UI shows the wait.
  A picture that fails 3 times (not a limit) is replaced by the nearest earlier picture (`reuse_picture`).
- A cancelled running step keeps its work but never enqueues the next step. Worker restarts re-queue a running step
  (`assistant_resilience.recover_interrupted`, ≤3 times).
- Production line: settings `line {on, count, made}`; `tick()` (worker `still_lane`, every 30 s) starts the next episode;
  Önműködés entry `still:<pid>`; master pause respected.

## Why things are the way they are (measured)

- **Camera shake**: ffmpeg `zoompan` rounds the crop to whole input pixels each frame → ~1 px jerk per frame (measured
  with phase correlation). `still_render.py` warps a 2× master with sub-pixel affine transforms → 0.01 px. Don't go back
  to zoompan for moving stills. Test: `test_the_camera_does_not_shake`.
- **Parallel ChatGPT images**: Codex saves pictures in `~/.codex/generated_images/<thread_id>/`; `codex_help.image`
  reads the `thread.started` event and takes the PNG from that folder, so parallel calls never swap pictures.
- **Picture threads never touch SQLite** (objects are per thread): paths are computed before the threads start.
- **Voices**: Chatterbox Turbo (installed on the model SSD) clones the folder's `narrator.wav`; each voice therefore
  narrates in its own run-key folder. Real human references: LibriTTS-R (CC BY 4.0) in
  `<Orbit>/models/voices-libritts/` (`voices.json`, `lt_<speaker>.wav`; 6 male, 8 female, classified by pitch). The
  owner picked **lt_260** as narrator; Cal lt_7176, Rosa lt_4970. The description gets [request] Without Chatterbox a real voice falls back to Kokoro (am_michael / af_heart).

- **Subtitles**: `caption_lines()` from the Whisper-aligned word times, ≤7 words / 40 chars, broken at punctuation;
  speaker lines yellow, radio lines italic; burned in with ffmpeg `ass` (libass is in the media runtime).
- First tests: 3-min "Avalanche Cutoff" (GPT review 68; 3 minutes is too short for the format), 8-min "18 Students Hang
  Over a Canyon. Cal Has 24 Minutes." (GPT 78, story 8, picture 6; weak: 70 of 81 pictures in one machine room → the
  stakes cut-away rule). ChatGPT image limit was reached after ~120 pictures in one evening.

## Tests and deploy

`test_still_studio.py` (24 tests: app, settings, outline/shot cleaning, cards spoken, job chain incl. the editor,
waiting on limits, pictures with sheets/edits, voices per speaker, real voices, captions, diagrams, camera smoothness,
publish text, restart/cancel). The media-runtime python is needed for the cv2 test. Deploy with
`python3 tools/deploy.py --allow-dirty --no-push` (runs every test, waits for a moment with no running job).
New files must be added to `install.py`'s list (deploy copies only listed backend files).
