"""Build two seamless 12s non-musical ambience beds per scene category.
Only edits existing ElevenLabs environmental clips; no model/API requests.
Requires FFmpeg and NumPy (development only, not deployed).
"""
import hashlib
import json
import math
import random
import re
import subprocess
from pathlib import Path
import numpy as np
from measure_sfx_clips import measure

ROOT=Path(__file__).resolve().parents[1]/"app"/"assets"/"sfx"
RATE=44100
CATEGORIES=("rain","wind","room_tone","forest","night","traffic")
SECONDS=12

def decode(a):
    samples=np.frombuffer(subprocess.check_output(["ffmpeg","-loglevel","error","-i",str(ROOT/a["file"]),"-ac","1","-ar",str(RATE),"-f","f32le","-"]),dtype="<f4").copy()
    # Rebalance variants without bringing up silence or crushing transients.
    samples=samples[int(a.get("playback_start_ms",0)*RATE/1000):]
    rms=max(1e-7,float(np.sqrt(np.mean(samples*samples))))
    peak=max(1e-7,float(np.max(np.abs(samples))))
    return samples*min(.032/rms,.24/peak)

def join(a,b):
    n=min(round(.18*RATE),len(a)//3,len(b)//3)
    if not n:return np.concatenate((a,b))
    fade=np.linspace(0,1,n,dtype=np.float32)
    return np.concatenate((a[:-n],a[-n:]*(1-fade)+b[:n]*fade,b[n:]))

def build(assets,seed):
    rng=random.Random(seed)
    data=[decode(a) for a in assets]
    order=list(range(len(data)));rng.shuffle(order)
    mix=data[order.pop()].copy()
    last=-1
    n=round(.18*RATE)
    while len(mix)<SECONDS*RATE+n:
        if not order:
            order=list(range(len(data)));rng.shuffle(order)
        index=order.pop()
        if index==last and order:
            order.insert(0,index);index=order.pop()
        last=index
        mix=join(mix,data[index]*rng.uniform(.85,1.1))
    mix=mix[:SECONDS*RATE+n]
    # Cyclic head/tail join: last samples flow into the first sample, then
    # a gentle crossfade enters the head without adding a new sound layer.
    fade=np.linspace(0,1,n,dtype=np.float32)
    loop=np.concatenate((mix[-n:]*(1-fade)+mix[:n]*fade,mix[n:-n]))
    peak=max(float(np.max(np.abs(loop))),1e-7)
    return np.asarray(loop*min(1,.35/peak),dtype="<f4")

def main():
    path=ROOT/"manifest.json";manifest=json.loads(path.read_text())
    originals=[a for a in manifest["assets"] if not (a.get("scene_loop") and a["category"] in CATEGORIES)]
    derived=[]
    for cat in CATEGORIES:
        assets=[a for a in originals if a["category"]==cat]
        for variant in (5,6):
            id=f"{cat}_{variant:02d}";target=ROOT/(id+".mp3")
            data=build(assets,f"{cat}-{variant}")
            subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-f","f32le","-ar",str(RATE),"-ac","1","-i","-","-c:a","libmp3lame","-b:a","64k",str(target)],input=data.tobytes(),check=True)
            raw=target.read_bytes()
            probe=subprocess.run(["ffmpeg","-hide_banner","-i",str(target),"-af","ebur128=peak=true","-f","null","-"],capture_output=True,text=True,check=True).stderr
            lufs=float(re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS",probe)[-1])
            peak=float(re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS",probe)[-1] if re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS",probe) else 20*math.log10(max(1e-7,float(np.max(np.abs(data))))))
            a=dict(category=cat,variant=variant,id=id,file=target.name,duration_ms=SECONDS*1000,
                sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),provider="ElevenLabs",model="local_crossfade",
                generation_id=None,prompt="Montaje local de variantes existentes; ambiente continuo no musical",scene_loop=True,
                derived_from=[x["id"] for x in assets],loudness_lufs=lufs,peak_dbfs=peak)
            a=measure(a)
            derived.append(a)
            print(id,len(raw),lufs,peak,a["playback_start_ms"],flush=True)
    manifest["assets"]=originals+derived
    manifest["scene_beds"]="12 local non-musical circular 12-second montage beds, two per environmental category; original audio bytes preserved."
    path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
if __name__=="__main__":main()
