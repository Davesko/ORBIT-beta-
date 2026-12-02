"""ChatGPT in ORBIT's model pickers through the owner's own ChatGPT subscription (owner, 30 Nov: [request]).


The Codex command line bundled with the ChatGPT app (`codex exec`, signed in with ChatGPT) answers one request at a
time. It is an agent by default, so every call here is made answer-only: read-only sandbox, an empty working folder,
no session saved, no MCP servers, no plugins/apps/skills/shell/browser/computer-use, no notify hook. Nothing here
holds or reads a key; a missing login or any failure sends the request to the local model (ai_runtime).

Models: chatgpt/<slug> for every current model the subscription lists (Codex's own models_cache.json), never picked
by "auto". Switch: <Orbit>/chatgpt-help.json {"mode": "auto" | "off", "effort": "low"}.
"""
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import claude_help   # shared: the test guard, data compaction and JSON reading

BUNDLED = Path('/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex')
FALLBACK_MODELS = ('gpt-6.2-astra', 'gpt-6.2-sol', 'gpt-6.1-terra', 'gpt-6-luna')
# Measured 30 Nov: with these off a call costs ~11k input tokens of Codex overhead instead of ~19k.
FEATURES_OFF = ('apps', 'browser_use', 'browser_use_external', 'computer_use', 'image_generation', 'multi_agent',
                'plugins', 'remote_plugin', 'skill_search', 'shell_tool', 'unified_exec', 'goals', 'hooks',
                'tool_suggest', 'view_image', 'in_app_browser', 'sleep_tool', 'guardian_approval')


def _root():
    return Path.home() / 'Library/Application Support/Orbit'


def config(root=None):
    try:
        got = json.loads(((root and Path(root)) or _root()).joinpath('chatgpt-help.json').read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def binary():
    if claude_help._testing():
        return None
    if BUNDLED.exists():
        return str(BUNDLED)
    return shutil.which('codex')


def slugs():
    """Current models of the subscription: listed, not legacy / previous generation; the CLI's cache, else a fixed list."""
    try:
        data = json.loads((Path.home() / '.codex/models_cache.json').read_text())
        found = [m['slug'] for m in sorted(data.get('models') or [], key=lambda m: m.get('priority', 99))
                 if m.get('visibility') == 'list' and m.get('slug')
                 and not str(m.get('description') or '').lower().startswith(('legacy', 'previous'))]
        if found:
            return found
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return list(FALLBACK_MODELS)


def chat_models(root=None):
    if str(config(root).get('mode') or 'auto') == 'off' or not binary():
        return []
    return [dict(name='chatgpt/' + slug, size=0, storage='ChatGPT', capabilities=['completion', 'vision']) for slug in slugs()]


def _workdir():
    d = Path.home() / 'Library/Caches/Orbit/chatgpt-run'   # empty: no AGENTS.md, no project files for the agent to read
    d.mkdir(parents=True, exist_ok=True)
    return d


def _log(usage, model, seconds, purpose='chat'):
    if claude_help._testing():
        return
    try:
        line = dict(at=round(time.time()), provider='chatgpt', model=model, purpose=purpose,
                    input=usage.get('input_tokens', 0), cache_read=usage.get('cached_input_tokens', 0), cache_write=0,
                    output=usage.get('output_tokens', 0) + usage.get('reasoning_output_tokens', 0), seconds=round(seconds, 1))
        f = _root() / 'logs/claude-usage.jsonl'   # one usage log for both subscriptions
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open('a') as h:
            h.write(json.dumps(line) + '\n')
    except (OSError, TypeError):
        pass


def _toml(text):
    return json.dumps(text)   # a JSON string with \\uXXXX escapes is a valid TOML basic string


def chat(data, timeout=240):
    """An ORBIT chat request (Ollama shape) answered by ChatGPT; the answer in the same shape. A format (json or a
    schema) is asked for as JSON text and read back, as with Claude (ORBIT's schemas are not OpenAI-strict)."""
    name = str(data.get('model') or '')
    slug = name.split('/', 1)[1] if name.startswith('chatgpt/') else ''
    if not slug or slug not in slugs():
        raise ValueError('ismeretlen ChatGPT-modell: ' + name)
    exe = binary()
    if not exe:
        raise ValueError('a ChatGPT (Codex) nincs telepítve')
    import cloud_quota
    cloud_quota.check('chatgpt')       # 2 Dec: a used-up allowance is not asked again until it resets
    msgs = data.get('messages') or []
    system = '\n\n'.join(str(m.get('content') or '') for m in msgs if m.get('role') == 'system') or 'You are ORBIT. Reply in Hungarian.'
    system = ('You are answering ONE request inside the ORBIT app. Do not run commands, edit files or use tools; '
              'answer from the supplied text only.\n\n' + system)
    rest = [dict(m, content=claude_help.compact(str(m.get('content') or ''))) for m in msgs if m.get('role') != 'system']
    if len(rest) == 1 and rest[0].get('role') == 'user':
        user = str(rest[0].get('content') or '')
    else:
        user = 'Conversation so far (oldest first). Answer the last USER turn.\n\n' + '\n\n'.join(
            '[' + str(m.get('role') or 'user').upper() + ']\n' + str(m.get('content') or '') for m in rest)
    fmt = data.get('format')
    if fmt:
        user += ('\n\nOUTPUT: exactly one JSON object and nothing else — no prose, no markdown fences. Arrays are JSON '
                 'arrays ([]), never strings like "[]".' + (' It must match this JSON schema: ' + json.dumps(fmt) if isinstance(fmt, dict) else ''))
    effort = str(config().get('effort') or 'low')
    with tempfile.TemporaryDirectory(dir=_workdir()) as tmp:
        last = Path(tmp, 'answer.txt')
        cmd = [exe, 'exec', '--ephemeral', '--skip-git-repo-check', '-s', 'read-only', '--json', '-m', slug,
               '-c', 'model_reasoning_effort=' + _toml(effort), '-c', 'notify=[]', '-c', 'mcp_servers={}',
               '-c', 'include_environment_context=false', '-c', 'include_permissions_instructions=false',
               '-c', 'developer_instructions=' + _toml(system), '-o', str(last)]
        for feature in FEATURES_OFF:
            cmd += ['-c', f'features.{feature}=false']
        for n, m in enumerate(msgs):
            for k, encoded in enumerate(m.get('images') or []):
                try:
                    raw = base64.b64decode(str(encoded).split(',', 1)[-1])
                    img = Path(tmp, f'image-{n}-{k}.' + ('jpg' if raw[:3] == b'\xff\xd8\xff' else 'png'))
                    img.write_bytes(raw)
                    cmd += ['-i', str(img)]
                except (ValueError, OSError):
                    raise ValueError('a képet nem lehetett átadni')
        cmd.append('-')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CODEX_', 'OPENAI_', 'CLAUDE_CODE_', 'CLAUDECODE'))}
        started = time.time()
        try:
            p = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=timeout, env=env, cwd=tmp)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(str(error)[:200])
        usage, problem = {}, ''
        for line in (p.stdout or '').splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get('type') == 'turn.completed':
                usage = event.get('usage') or {}
            elif event.get('type') in ('turn.failed', 'error'):
                problem = str((event.get('error') or {}).get('message') or event.get('message') or 'hiba')
        _log(usage, slug, time.time() - started, str(data.get('_purpose') or 'chat'))
        text = last.read_text() if last.exists() else ''
    if not text.strip():
        cloud_quota.note('chatgpt', problem + ' ' + (p.stderr or '')[-600:])
        raise ValueError('ChatGPT: ' + (problem or (p.stderr or 'üres válasz').strip()[-200:]))
    if fmt:
        got = claude_help._unstring(claude_help._json_text(text))
        if not got:
            raise ValueError('ChatGPT: nem JSON-választ adott')
        content = json.dumps(got, ensure_ascii=False)
    else:
        content = text.strip()
    return dict(model=name, message=dict(role='assistant', content=content), done=True, usage=usage,
                _orbit_route=dict(model=name, provider='chatgpt', engine=slug, policy='manual'))


def image(prompt, references=(), timeout=600, model=None, purpose='chat'):
    """A picture made by ChatGPT's own image generation (owner, 30 Nov: a YouTube cover from a reference photo; local
    FLUX draws from text only). The reference images go with -i; the PNG Codex saves under ~/.codex/generated_images
    is returned (the caller copies it into the project). ValueError when nothing was made."""
    exe = binary()
    if not exe:
        raise ValueError('a ChatGPT (Codex) nincs telepítve')
    import cloud_quota
    cloud_quota.check('chatgpt')
    slug = model or str(config().get('image_model') or (slugs() or FALLBACK_MODELS)[0])
    store = Path.home() / '.codex/generated_images'
    before = {str(p) for p in store.rglob('*.png')} if store.exists() else set()
    ask = ('Generate exactly ONE image with your image generation tool for this request. '
           + ('Use the attached image(s) as the reference: keep the people, their look and the scene recognisable unless asked otherwise. ' if references else '')
           + 'Do not run commands or edit files. When the image is made, reply with the word DONE.\n\nRequest:\n' + str(prompt)[:3000])
    started = time.time()
    with tempfile.TemporaryDirectory(dir=_workdir()) as tmp:
        cmd = [exe, 'exec', '--ephemeral', '--skip-git-repo-check', '-s', 'read-only', '--json', '-m', slug,
               '-c', 'model_reasoning_effort=' + _toml(str(config().get('effort') or 'low')), '-c', 'notify=[]',
               '-c', 'mcp_servers={}', '-c', 'features.image_generation=true']
        for feature in FEATURES_OFF:
            if feature != 'image_generation':
                cmd += ['-c', f'features.{feature}=false']
        for ref in references:
            if Path(ref).is_file():
                cmd += ['-i', str(ref)]
        cmd.append('-')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CODEX_', 'OPENAI_', 'CLAUDE_CODE_', 'CLAUDECODE'))}
        try:
            p = subprocess.run(cmd, input=ask, capture_output=True, text=True, timeout=timeout, env=env, cwd=tmp)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(str(error)[:200])
    usage, thread, problem = {}, None, ''
    for line in (p.stdout or '').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('type') == 'turn.completed':
            usage = event.get('usage') or {}
        elif event.get('type') == 'thread.started':
            thread = str(event.get('thread_id') or '') or None
        elif event.get('type') in ('turn.failed', 'error'):
            problem = str((event.get('error') or {}).get('message') or event.get('message') or '')[:200]
    _log(usage, slug + ' (kép)', time.time() - started, purpose)
    # Codex saves each run's pictures in generated_images/<thread id>/: with that folder several image calls can run at
    # once (the Képtörténet stúdió draws pictures in parallel) without one taking the other's picture.
    own = store / thread if thread and (store / thread).is_dir() else None
    made = sorted((q for q in (own or store).rglob('*.png') if str(q) not in before and q.stat().st_mtime >= started - 5),
                  key=lambda q: q.stat().st_mtime) if store.exists() else []
    if not made:
        cloud_quota.note('chatgpt', problem + ' ' + (p.stderr or '')[-600:])
        raise ValueError('a ChatGPT nem készített képet' + (': ' + problem if problem else ': ' + (p.stderr or '').strip()[-160:] if p.stderr else ''))
    return str(made[-1])
