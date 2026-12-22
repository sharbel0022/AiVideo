from packages import *
import wave
NARR="Jag trodde att nyckeln gick till vinden. Den gick till en annan vinter."
def speech(text,dest):
    from piper_tts import PiperVoice
    f=source(next(f for f in FILES if f['target'].endswith('.onnx')))
    voice=PiperVoice.load(str(f))
    with wave.open(str(dest),'wb') as wav:voice.synthesize_wav(text,wav)
def speech_text(audio):
    from faster_whisper import WhisperModel
    directory=source(next(f for f in FILES if f['target'].endswith('model.bin'))).parent
    model=WhisperModel(str(directory),device="cpu",compute_type="int8",cpu_threads=5,local_files_only=True)
    import numpy as np,subprocess
    raw=subprocess.check_output([H/"tools/ffmpeg.exe","-v","error","-nostdin","-protocol_whitelist","file,pipe","-i",audio,"-vn","-ac","1","-ar","16000","-f","f32le","pipe:1"])
    seg,info=model.transcribe(np.frombuffer(raw,np.float32),beam_size=5,word_timestamps=True)
    lines=[dict(start=s.start,end=s.end,text=s.text.strip()) for s in seg if s.end>s.start]
    return dict(segments=lines,text=' '.join(s['text'] for s in lines),language=info.language)
if __name__=='__main__':
    dest=H/'exports/demo/voice.wav'
    t=time.monotonic()
    speech(NARR,dest)
    tts=time.monotonic()-t
    t=time.monotonic()
    d=speech_text(dest)
    d.update(tts=tts,asr=time.monotonic()-t,expected=NARR)
    print(d)
    atomic(H/'reports/speech.json',d)
