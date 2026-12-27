"""Measure prefix RMS and conservative peak of the existing local SFX library.
Run from anywhere: python scripts/measure_sfx_clips.py (requires FFmpeg).
No new assets, API calls, or credits; regenerate only if the library changes.
"""
import array
import concurrent.futures
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"app"/"assets"/"sfx"
RATE=44100
WINDOWS=[100,250,500,750,1000,1250,1500,1800,2000,2500,3000,4000,6500]
def db(x):
    return round(20*math.log10(max(x,1e-8)),2)
def rms(samples):
    return math.sqrt(sum(x*x for x in samples)/max(1,len(samples)))
def measure(asset):
    samples=array.array("f")
    samples.frombytes(subprocess.check_output(["ffmpeg","-loglevel","error","-i",str(ROOT/asset["file"]),"-ac","1","-ar",str(RATE),"-f","f32le","-"]))
    if sys.byteorder!="little":samples.byteswap()
    step=round(RATE*.02)
    frames=[rms(samples[i:i+step]) for i in range(0,len(samples)-step+1,step)] or [rms(samples)]
    threshold=max(10**(-65/20),max(frames)*10**(-27/20))
    onset=next((i for i,x in enumerate(frames) if x>=threshold),0)
    offset=min(max(0,onset*20-40),max(0,int(len(samples)/RATE*1000)-250))
    if asset.get("scene_loop"):offset=0
    trimmed=samples[round(RATE*offset/1000):]
    profiles=[]
    for ms in WINDOWS+([asset["duration_ms"]] if asset.get("scene_loop") else []):
        clip=trimmed[:max(1,round(RATE*ms/1000))]
        profiles.append([ms,db(rms(clip)),round(db(max(map(abs,clip),default=0))+1,2)])
    return {**asset,"playback_start_ms":offset,"clip_levels_dbfs":profiles}
def main():
    path=ROOT/"manifest.json"
    manifest=json.loads(path.read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        manifest["assets"]=list(pool.map(measure,manifest["assets"]))
    manifest["clip_calibration"]="Mono PCM 44.1 kHz, useful onset with 40 ms pre-roll; prefix RMS and sample peak with 1 dB headroom; unchanged audio assets."
    path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print(f"Measured {len(manifest['assets'])} assets.")
if __name__=="__main__":main()
