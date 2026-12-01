"""Own narrated opening for stream clips (owner, 23 Nov 2026: make the Clip Farm "transformed", not a bare re-upload).

Channel analysis: plain stream excerpts got 0-1 views; YouTube barely distributes re-uploaded clips without added value.
Each checked stream clip therefore gets
- a short teaser line written from the editorial review's evidenced moment_reason and the dialogue (never new claims),
- that line spoken by the local Kokoro narrator over the first seconds, with the original audio ducked under it,
- the same line as a banner over the gameplay panel while it is spoken,
- an own description (what happens + credit) instead of "An excerpt from the original livestream".
The duration, the caption timeline and the portrait geometry stay unchanged, so every later check still applies.
Nothing here is required: if the model, the voice or ffmpeg fails, the clip keeps its original audio.
"""
import json
import re
import subprocess
from pathlib import Path

FONT = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
VOICE = 3                     # Kokoro English voice id used by narration.py's default
PROMPT = '''Write ONE short spoken teaser line (4 to 10 words) that a narrator says over the first seconds of this
GTA 6 stream clip, so a viewer wants to watch what happens. Use ONLY the supplied moment_reason and dialogue: never add
an event, a result or a claim they do not support. Name the streamer if useful. No hype words (insane, crazy, wild),
no insults, no questions about real people, no emojis, no hashtags. English. Return JSON {"line": string}.'''


def hook_line(studio, job, data, ask):
    from stream_watch import clean_title, hollow
    reason = str(((data.get('editorial_quality') or {}).get('moment_reason')) or '').strip()
    if not reason:
        return ''
    who = str(((data.get('source') or {}).get('metadata') or {}).get('channel') or '')
    try:
        raw = ask(studio, job, PROMPT, dict(moment_reason=reason[:500], streamer=who, dialogue=str(data.get('_dialogue') or '')[:800],
                                            _response_schema=dict(type='object', properties=dict(line=dict(type='string')), required=['line'])))
    except Exception as error:
        if type(error).__name__ == 'DeferredExecution':
            raise
        return ''
    line = ' '.join(str((raw or {}).get('line') or '').split()).strip(' "\'')
    words = re.findall(r"[^\W\d_][\w'’]*", line)
    if not 4 <= len(words) <= 12 or len(line) > 80 or hollow(line) or clean_title(line) != line or re.search(r'#|\b(insane|crazy|wild)\b', line, re.I):
        return ''
    return line


def description(data, line):
    meta = (data.get('source') or {}).get('metadata') or {}
    who = re.sub(r'^yt:', '', str(meta.get('channel') or '')).strip('@ _')
    reason = ' '.join(str(((data.get('editorial_quality') or {}).get('moment_reason')) or '').split())
    first = line or reason[:200]
    platform = 'YouTube' if str(meta.get('platform') or '') == 'youtube' else 'Twitch'
    credit = ('Credit: ' + who + ' on ' + platform + ' (' + str(meta.get('url') or '') + ').') if who else ''
    return (first + ('\n\n' + reason[:300] if reason and reason[:200] != first else '') + ('\n\n' + credit if credit else '')).strip()[:1500]


def narrate(studio, line, out):
    """The line as a wav from the local Kokoro model (same engine and lease as narration.py)."""
    import narration
    model = narration.model_path(studio.root)
    if not (model / 'model.onnx').is_file():
        return None
    from inference_gate import lease
    payload = dict(text=line, voice=VOICE, speed=1.05, model=str(model), output=str(out))
    with lease(studio.root):
        done = subprocess.run([str(studio.root / 'media-runtime/bin/python'), str(Path(narration.__file__).resolve()), 'synthesize'],
                              input=json.dumps(payload), capture_output=True, text=True, timeout=180)
    if done.returncode or not out.is_file():
        return None
    return json.loads(done.stdout.strip().splitlines()[-1])


def wrap(line, width=26):
    rows, cur = [], ''
    for w in line.split():
        if cur and len(cur) + 1 + len(w) > width:
            rows.append(cur)
            cur = w
        else:
            cur = (cur + ' ' + w).strip()
    rows.append(cur)
    return '\n'.join(rows[:3])


def apply(studio, job, data, line):
    """Mix the narrator into the finished MP4 in place; returns the voiceover record or None (original kept)."""
    if not line or not Path(FONT).is_file():
        return None
    path = studio.safe_path(job['project'], data['render']['saved'])
    manifest_path = path.with_suffix('.json')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('voiceover'):
        return manifest['voiceover']
    work = path.with_name(path.stem + '.vo')
    work.mkdir(exist_ok=True)
    try:
        speech = narrate(studio, line, work / 'line.wav')
        if not speech or not 0.6 <= speech['duration'] <= min(5.5, manifest['duration'] * 0.4):
            return None
        said = speech['duration']
        (work / 'line.txt').write_text(wrap(line))
        ffmpeg = str(studio.root / 'media-runtime/bin/ffmpeg')
        lead, hold = 0.25, said + 0.6
        video = ("[0:v]drawtext=fontfile='" + FONT + "':textfile='" + str(work / 'line.txt') + "':fontsize=58:fontcolor=white:line_spacing=10:"
                 "box=1:boxcolor=black@0.62:boxborderw=26:x=(w-text_w)/2:y=h*0.74:enable='between(t,0," + str(round(hold + lead, 2)) + ")',setsar=1[v]")
        audio = ("[0:a]volume='if(lt(t," + str(round(said + lead + 0.15, 2)) + "),0.28,1)':eval=frame[a0];"
                 "[1:a]aresample=48000,adelay=" + str(int(lead * 1000)) + ":all=1,volume=1.7[n];"
                 "[a0][n]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        out = work / 'out.mp4'
        done = subprocess.run([ffmpeg, '-nostdin', '-y', '-v', 'error', '-i', str(path), '-i', str(work / 'line.wav'),
                               '-filter_complex', video + ';' + audio, '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'veryfast',
                               '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(manifest.get('fps') or 30), '-c:a', 'aac', '-b:a', '192k',
                               '-movflags', '+faststart', '-t', str(manifest['duration']), str(out)], capture_output=True, timeout=600)
        if done.returncode or not out.is_file():
            return None
        check = subprocess.run([ffmpeg, '-nostdin', '-v', 'error', '-i', str(out), '-f', 'null', '-'], capture_output=True, timeout=600)
        if check.returncode or check.stderr.strip():
            return None
        out.replace(path)
        record = dict(line=line, seconds=round(said, 2), engine=speech.get('engine'), voice=VOICE, ducked_to=0.28)
        manifest.update(bytes=path.stat().st_size, voiceover=record)
        manifest.setdefault('quality', {})['full_decode'] = 'passed'
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        data['render']['metadata'].update(bytes=manifest['bytes'], voiceover=record)
        return record
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None
    finally:
        for f in work.glob('*'):
            f.unlink(missing_ok=True)
        try:
            work.rmdir()
        except OSError:
            pass
