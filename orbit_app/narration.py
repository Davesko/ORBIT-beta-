"""Explicit local narration tool; never silently replaces a source speaker."""
import json,subprocess,time,uuid
from pathlib import Path


def model_path(root):
    try:config=json.loads((Path(root)/'model-storage.json').read_text())
    except (OSError,ValueError):config={}
    return Path(config['base'])/'audio/kokoro-multi-lang-v1_0' if config.get('base') else Path(root)/'models/kokoro-multi-lang-v1_0'


def validate(args):
    text=args.get('text');voice=args.get('voice',3);speed=args.get('speed',1.)
    if not isinstance(text,str) or not 1<=len(text.strip())<=1800:raise ValueError('A helyi narrációhoz 1–1800 karakteres angol szöveget adj meg.')
    if type(voice) is not int or not 0<=voice<=27:raise ValueError('Érvénytelen angol hangazonosító (0–27).')
    if type(speed) not in (int,float) or not .8<=speed<=1.2:raise ValueError('A beszédtempó 0,8–1,2 lehet.')
    return dict(text=text.strip(),voice=voice,speed=speed)


def synthesize(s,agent,args,job):
    payload=validate(args);model=model_path(s.root)
    if not (model/'model.onnx').is_file():raise ValueError('A Kokoro hangmodell nem érhető el. Ellenőrizd az SSD-t és a Modellek oldalt.')
    name='renders/narration-'+uuid.uuid4().hex[:12]+'.wav';output=s.safe_path(agent['project'],name);output.parent.mkdir(parents=True,exist_ok=True)
    payload.update(model=str(model),output=str(output))
    s.job_stage(job,'narration','Helyi angol narráció készítése')
    from inference_gate import lease
    with lease(s.root):
        result=subprocess.run([str(s.root/'media-runtime/bin/python'),str(Path(__file__).resolve()),'synthesize'],input=json.dumps(payload),capture_output=True,text=True,timeout=180)
    if result.returncode or not output.is_file():
        output.unlink(missing_ok=True);raise ValueError('A helyi narráció nem készült el; a videó eredeti hangját nem módosítottuk.')
    metadata=json.loads(result.stdout)
    if s.cancelled(job):output.unlink(missing_ok=True);raise ValueError('A narráció leállítva.')
    s.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)',(uuid.uuid4().hex,agent['project'],output.name,str(output),'audio',time.time(),job));s.db.commit()
    return dict(saved=name,**metadata,instruction='Narration is an audio asset. Transcribe and align it before planning a narrated video; never invent word times.')


KOKORO_FILES=('model.onnx','voices.bin','tokens.txt','lexicon-us-en.txt')


def local_mirror(p):
    """A copy of the Kokoro files on the internal disk. The models live on the exFAT SSD (an FSKit volume); from the
    background worker its 325 MB model load is interrupted ("system error number 4", 28 Nov: two sound steps failed
    after four tries), while the same files load at once from the internal disk."""
    import shutil
    home=Path.home()/'Library/Caches/Orbit/kokoro-local'
    home.mkdir(parents=True,exist_ok=True)
    for name in KOKORO_FILES:
        src,dst=p/name,home/name
        if src.is_file() and (not dst.is_file() or dst.stat().st_size!=src.stat().st_size):
            tmp=dst.with_name(dst.name+'.part');shutil.copyfile(src,tmp);tmp.replace(dst)
    data=home/'espeak-ng-data'
    if (p/'espeak-ng-data').is_dir() and not data.is_dir():
        shutil.copytree(p/'espeak-ng-data',home/'espeak-ng-data.part',ignore=shutil.ignore_patterns('._*'));(home/'espeak-ng-data.part').replace(data)
    return home


def _kokoro(p):
    import sherpa_onnx
    config=sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
        kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(model=str(p/'model.onnx'),voices=str(p/'voices.bin'),
            tokens=str(p/'tokens.txt'),data_dir=str(p/'espeak-ng-data'),lexicon=str(p/'lexicon-us-en.txt')),
        num_threads=2))
    if not config.validate():raise ValueError('Invalid Kokoro configuration')
    return sherpa_onnx.OfflineTts(config)


def engine(model):
    import time
    p=Path(model)
    mirror=Path.home()/'Library/Caches/Orbit/kokoro-local'
    if all((mirror/n).is_file() and (p/n).is_file() and (mirror/n).stat().st_size==(p/n).stat().st_size for n in KOKORO_FILES):
        try:return _kokoro(mirror)
        except RuntimeError:pass
    for attempt in range(2):
        try:return _kokoro(p)
        except RuntimeError as error:
            if 'system error' not in str(error):raise
            time.sleep(2)
    return _kokoro(local_mirror(p))


def generate(payload):
    import wave,numpy as np
    audio=engine(payload['model']).generate(text=payload['text'],sid=payload['voice'],speed=payload['speed'])
    with wave.open(payload['output'],'wb') as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(audio.sample_rate)
        f.writeframes((np.clip(audio.samples,-1,1)*32767).astype('<i2').tobytes())
    return dict(engine='kokoro-local',sample_rate=audio.sample_rate,duration=len(audio.samples)/audio.sample_rate,voice=payload['voice'])


if __name__=='__main__':
    import sys
    print(json.dumps(generate(json.loads(sys.stdin.read(32768)))))
