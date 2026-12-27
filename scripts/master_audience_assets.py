"""Offline mastering of ElevenLabs audience assets. Source recordings are
provided by the operator; no network/API calls. Keeps generation provenance
in manifest and measures decoded audio actually served by the studio.
Usage: python scripts/master_audience_assets.py /path/to/raw_mp3s /path/to/records.json
"""
import array
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from measure_sfx_clips import measure

ROOT=Path(__file__).resolve().parents[1]/"app"/"assets"/"sfx"
RATE=44100

def run(args,**kwargs):
    return subprocess.run(["ffmpeg","-nostdin","-hide_banner",*args],check=True,**kwargs)

def master(entry,source_root):
    source=source_root/entry["file"]
    room=entry["category"]=="audience_room"
    # Moderate studio compression lowers transient crest, making applause
    # perceptible without letting its peaks compete with either host.
    af="anull" if room else "acompressor=threshold=0.063:ratio=4:attack=1:release=40:makeup=1"
    data=run(["-loglevel","error","-i",str(source),"-af",af,"-ac","1","-ar",str(RATE),"-f","f32le","-"],stdout=subprocess.PIPE).stdout
    pcm=array.array("f");pcm.frombytes(data)
    if sys.byteorder!="little":pcm.byteswap()
    peak=max(map(abs,pcm),default=0)
    rms=math.sqrt(sum(x*x for x in pcm)/max(1,len(pcm)))
    if not peak or not rms:raise ValueError("Archivo sin señal: "+str(source))
    target_rms=10**((-34 if room else -17.5)/20)
    max_peak=10**((-13 if room else -4)/20)
    gain=min(target_rms/rms,max_peak/peak)
    mastered=array.array("f",(x*gain for x in pcm))
    if sys.byteorder!="little":mastered.byteswap()
    path=ROOT/entry["file"]
    run(["-loglevel","error","-y","-f","f32le","-ar",str(RATE),"-ac","1","-i","-","-c:a","libmp3lame","-b:a","96k",str(path)],input=mastered.tobytes())
    raw=path.read_bytes()
    decoded=run(["-loglevel","error","-i",str(path),"-ac","1","-ar",str(RATE),"-f","f32le","-"],stdout=subprocess.PIPE).stdout
    result=run(["-i",str(path),"-af","ebur128=peak=true","-f","null","-"],capture_output=True,text=True).stderr
    lufs=float(re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS",result)[-1])
    peak=float(re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS",result)[-1])
    asset=dict(category=entry["category"],variant=entry["variant"],id=entry["id"],file=path.name,duration_ms=round(len(decoded)/4/RATE*1000),
        sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),provider="ElevenLabs",model="eleven_text_to_sound_v2",
        generation_id=entry["generation_id"],prompt=entry["prompt"],source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        processing="Local mono RMS leveling and peak control" if room else "Local compression, mono RMS leveling and peak control",
        loudness_lufs=lufs,peak_dbfs=peak)
    if room:asset["scene_loop"]=True
    return measure(asset)

def main():
    source_root=Path(sys.argv[1]);records=json.loads(Path(sys.argv[2]).read_text())
    if source_root.resolve()==ROOT.resolve():raise ValueError("Usa una carpeta de MP3 de origen distinta a la biblioteca final.")
    if isinstance(records,dict):records=[a for a in records["assets"] if a["category"].startswith("audience_")]
    manifest_path=ROOT/"manifest.json";manifest=json.loads(manifest_path.read_text())
    for entry in sorted(records,key=lambda r:r["id"]):
        asset=master(entry,source_root)
        manifest["assets"]=[a for a in manifest["assets"] if a["id"]!=asset["id"]]+[asset]
        print(asset["id"],asset["duration_ms"],asset["loudness_lufs"],asset["peak_dbfs"],asset["clip_levels_dbfs"][-1],flush=True)
    manifest["studio_audience"]="28 original ElevenLabs Sound Effects v2 assets for simulated audience production, mastered locally; four alternatives per category. No music or real audience recordings."
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":main()
