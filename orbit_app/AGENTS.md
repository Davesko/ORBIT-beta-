# ORBIT — developer map (for ChatGPT/Codex and Claude continuing the work)

ORBIT (hu.orbit.studio) is the owner's own macOS app: a Swift/WebKit shell (`OrbitApp.swift`) around a Python + SQLite
core (`studio.py` and many modules here) and a web UI (`web/`). Goal: an autonomous assistant that produces and
publishes content (animation studio, still-story studio, Clip Farm, publishing hub) and runs business R&D. The owner
writes in Hungarian; UI text is Hungarian, video content is English.

## Where things live

- Source (edit here): this folder (`orbit_app/`), git repo at the parent folder (GitHub example/orbit, branch main).
  `../sources/` is read-only ChatGPT-project material; `../AGENTS.md` is synced by ChatGPT, do not edit it.
- Installed core: `~/Library/Application Support/Orbit/core` (copied by deploy); UI: `/Applications/ORBIT.app/Contents/Resources/Studio`.
- Data: `~/Library/Application Support/Orbit/` — `studio.sqlite` (never edit by hand while the app runs), `projects/<pid>/`,
  `logs/`, `models/`, `media-runtime/` (python3 with cv2/numpy/torch + ffmpeg + node), `voice-runtime/` (Chatterbox).
- Models: Ollama on :11435 and big models on `/Volumes/MODELS/ORBIT-Models` (FLUX, ACE-Step, Chatterbox, Kokoro).
- LaunchAgents: `hu.orbit.studio-worker` (runs `worker.py`: job lanes + ticks), `hu.orbit.ssd-models`.

## How to change things safely

- Tests: `ORBIT_TESTS=1 ~/Library/Application\ Support/Orbit/media-runtime/bin/python3 -m unittest discover -s . -p 'test_*.py'`.
  Tests must never call the real Claude/ChatGPT (`claude_help._testing()`; patch `codex_help` / `ask` in new tests).
- Deploy: `python3 ../tools/deploy.py --allow-dirty --no-push` during the day (tests → backup → copy changed files →
  restart the worker in a gap with no running job → codesign). One summary commit + `git push` at the end of the day.
- A new backend file must be listed in `install.py`; a new web file must be included in `web/index.html`.
- The Swift shell only lets known bridge actions through. New features therefore go through the existing
  `project_app` action: `project_apps.py` routes ops by prefix (`still_`, `clip_`, `TOOL_ROUTES` …) and a
  project kind can bring its own Műhely app (`APPS`). New background work = a job kind + a lane in `worker.py` (and a
  branch in `Studio.run_next`) or an `assist` task in `assist_jobs.py`.
- Web code: no functions in bare `{ }` blocks (they replace globals); each app UI is an IIFE that wraps
  `loadProjectApp` / `renderProjectApp` / `syncProjectApp` (see `web/still_studio_ui.js`).
- Everything self-starting must be listed in `autonomy.py` (Önműködés page) and respect the master pause.
- Outward actions (uploads, mails, payments, orders) are never automatic unless the owner switched them on.

## Subscription models

- `codex_help.py`: ChatGPT through the Codex CLI bundled in /Applications/ChatGPT.app (owner's subscription):
  `chat()` (answer-only, JSON via text) and `image()` (image generation, references with -i, parallel-safe).
- `claude_help.py`: Claude through `claude -p` (owner's login). `studio_ai.py`: which one the animation studio uses
  (`<Orbit>/anim-ai.json`). Usage of both is logged to `<Orbit>/logs/claude-usage.jsonl`.

## Studios (read the matching document first)

- Stickman animation studio (`stickman_*.py`, project "Animációs stúdió", channel Stick vs. Stuck): `STICKMAN_STUDIO.md`.
- Képtörténet stúdió (still pictures, one hero, channel The Night Fixer): `STILL_STUDIO.md`.
- Videoklip stúdió (`musicvideo.py`), Élő adás figyelő (`stream_watch.py`), publishing
  (`publish_*.py`), Clip Farm (`clip_*.py`), Szimgyár (`szim_*.py`), Autopilot (`venture*.py`, `autopilot_hub.py`).
