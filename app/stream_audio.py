"""Independent MPEG-1 Layer III frames for a paced, joinable 44.1 kHz mono stream."""
import functools
import subprocess
from .exporter import ExportError

RATE=44100
FRAME_SECONDS=1152/RATE
BITRATES=(0,32,40,48,56,64,80,96,112,128,160,192,224,256,320,0)

def frames(data):
    pos=0
    while pos<len(data):
        if pos+4>len(data):raise ExportError("Trama MP3 incompleta.")
        a,b,c,d=data[pos:pos+4]
        if a!=255 or b&0xfe!=0xfa or (c>>2)&3!=0 or d>>6!=3:
            raise ExportError("La emisión requiere MP3 MPEG-1 Layer III mono de 44.1 kHz.")
        bitrate=BITRATES[c>>4];n=144000*bitrate//RATE+((c>>1)&1)
        if not bitrate or pos+n>len(data):raise ExportError("Trama MP3 truncada.")
        yield data[pos:pos+n]
        pos+=n

def packets(data,group=9):
    batch=[]
    for frame in frames(data):
        batch.append(frame)
        if len(batch)>=group:
            yield b"".join(batch),len(batch)*FRAME_SECONDS;batch=[]
    if batch:yield b"".join(batch),len(batch)*FRAME_SECONDS

@functools.lru_cache(maxsize=1)
def quiet_packet():
    """Encode once locally; use whole independent frames, no music or TTS."""
    args=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono",
          "-t","1","-c:a","libmp3lame","-b:a","128k","-reservoir","0","-write_xing","0","-id3v2_version","0","-f","mp3","pipe:1"]
    try:data=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=15).stdout
    except (OSError,subprocess.SubprocessError):raise ExportError("No se pudo preparar el transporte de audio neutro.") from None
    found=list(packets(data))
    if not found:raise ExportError("No hay tramas de espera válidas.")
    return found[0]
