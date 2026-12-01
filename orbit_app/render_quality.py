"""Check the actual export; a stationary source is not automatically a broken render."""
import json,math,re,subprocess


def master_clip_audio(ffmpeg,output,tmp):
    """Measure the final mix, then correct the audio alone when it needs headroom or gain."""
    target='loudnorm=I=-16:TP=-2:LRA=11'
    probe=subprocess.run([ffmpeg,'-nostdin','-hide_banner','-i',str(output),'-vn','-af',target+':print_format=json','-f','null','-'],
                         capture_output=True,text=True,timeout=120)
    if 'Audio:' not in probe.stderr:return
    probe.check_returncode()
    match=re.search(r'\{\s*"input_i".*?\}',probe.stderr,re.S)
    if not match:raise ValueError('Hiányzik az export hangosságmérése.')
    levels=json.loads(match.group())
    values=[float(levels[k]) for k in ('input_i','input_tp','input_lra','input_thresh','target_offset')]
    if not all(math.isfinite(v) for v in values):return
    loudness,peak,spread,threshold,offset=values
    if -19<=loudness<=-14 and peak<=-1:return
    settings=f':measured_I={loudness}:measured_TP={peak}:measured_LRA={spread}:measured_thresh={threshold}:offset={offset}:linear=true'
    mixed=tmp/'mastered-clip.mp4'
    subprocess.run([ffmpeg,'-nostdin','-v','error','-i',str(output),'-map','0:v:0','-map','0:a:0','-c:v','copy',
                    '-af',target+settings,'-ar','48000','-c:a','aac','-b:a','192k','-movflags','+faststart','-n',str(mixed)],check=True,timeout=180)
    import shutil
    shutil.move(str(mixed),str(output))


def verify_export(ffmpeg,output,duration):
    result=subprocess.run([ffmpeg,'-nostdin','-hide_banner','-v','info','-xerror',
        '-i',str(output),'-vf','scale=160:-2,freezedetect=n=-50dB:d=1.5',
        '-af','astats=metadata=0:reset=0','-f','null','-'],
        capture_output=True,text=True,timeout=max(90,round(duration*3)))
    if result.returncode:raise ValueError('A teljes render dekódolása hibát jelzett; a videót nem jelöljük késznek.')
    freezes=[float(x) for x in re.findall(r'freeze_duration: ([0-9.]+)',result.stderr)]
    starts=re.findall(r'freeze_start: ([0-9.]+)',result.stderr)
    if len(starts)>len(freezes):freezes.append(max(0,duration-float(starts[-1])))
    peaks=[float(x) for x in re.findall(r'Peak level dB: (-?[0-9.]+)',result.stderr)]
    return dict(full_decode='passed',freeze_intervals_observed=len(freezes),
        longest_stationary_seconds=max(freezes,default=0),
        audio_peak_db=max(peaks) if peaks else None,
        assessment='Stationary frames are observations, not proof of an editing error. Compare source before rejecting.')
