"""Private, offline JSON-lines inference worker. Native crashes cannot kill HTTP."""
import contextlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
import runtime_config  # Configure UTF-8 before capturing the private stdout pipe.
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false')
PROTOCOL = sys.stdout


def emit(value):
    PROTOCOL.write(json.dumps(value,ensure_ascii=False)+'\n'); PROTOCOL.flush()


def token_words(tokens, starts, ends):
    words=[]
    for token,start,end in zip(tokens,starts,ends):
        token=token.replace('▁',' ')
        if not token: continue
        if not words or token[:1].isspace():
            words.append(SimpleNamespace(word=token,start=float(start),end=float(end)))
        else:
            words[-1].word+=token;words[-1].end=float(end)
    return words


class Worker:
    def __init__(self,config):
        from local_engine import LocalEngine
        from hardware_info import configure_gpu_libraries
        configure_gpu_libraries()
        self.config=config;self.engine=LocalEngine();path=config['path']
        if config['kind']=='translation':
            self.engine.load(lambda:None,lambda _:None,config['device'])
        elif config['backend']=='mlx':
            import mlx.core as mx
            from parakeet_mlx import from_pretrained
            self.model=from_pretrained(path,dtype=mx.bfloat16)
            mx.eval(self.model.parameters());mx.synchronize()
        else:
            import onnx_asr
            import onnxruntime as ort
            from model_catalog import profile_path
            if config['device']=='cuda':
                import torch
                if hasattr(ort,'preload_dlls'): ort.preload_dlls()
            options=ort.SessionOptions();options.intra_op_num_threads=min(6,os.cpu_count() or 2)
            options.inter_op_num_threads=1
            providers=['CUDAExecutionProvider','CPUExecutionProvider'] if config['device']=='cuda' else ['CPUExecutionProvider']
            base=onnx_asr.load_model('nemo-conformer-tdt',path,quantization='int8' if config['backend']=='onnx-int8' else None,providers=providers,sess_options=options)
            if config['device']=='cuda':
                encoder=getattr(base.asr,'encoder',getattr(base.asr,'_encoder',None))
                if encoder is None or 'CUDAExecutionProvider' not in encoder.get_providers():
                    raise RuntimeError('CUDA encoder unavailable')
            vad=onnx_asr.load_vad('silero',str(profile_path('vad')),providers=['CPUExecutionProvider'])
            self.model=base.with_vad(vad,max_speech_duration_s=20,min_silence_duration_ms=350,batch_size=1).with_timestamps()

    def speech_segments(self,audio):
        if self.config['backend']=='mlx':
            import mlx.core as mx
            data=self.model.transcribe(audio,dtype=mx.bfloat16,chunk_duration=120,overlap_duration=15)
            for s in data.sentences:
                words=token_words([t.text for t in s.tokens],[t.start for t in s.tokens],[t.end for t in s.tokens])
                yield SimpleNamespace(start=s.start,end=s.end,text=s.text,words=words,no_speech_prob=0,avg_logprob=0)
        else:
            for s in self.model.recognize(audio):
                starts=[s.start+t for t in (s.timestamps or [])]
                ends=[min(s.end,t+max(.04,min((starts[i+1] if i+1<len(starts) else s.end)-t,.6))) for i,t in enumerate(starts)]
                words=token_words(s.tokens or [],starts,ends)
                yield SimpleNamespace(start=s.start,end=s.end,text=s.text,words=words,no_speech_prob=0,avg_logprob=0)

    def perform(self,request):
        if request['action']=='transcribe':
            self.engine.speech=SimpleNamespace(transcribe=lambda *a,**k:(self.speech_segments(request['audio']),None))
            return list(self.engine.transcribe(Path(request['audio']),request['quality'],lambda:None,lambda n:emit({'progress':n})))
        return self.engine.translate(request['rows'],request['quality'],lambda:None)


def main():
    worker=None
    for line in sys.stdin:
        try:
            request=json.loads(line)
            with contextlib.redirect_stdout(sys.stderr):
                if request['action']=='load':worker=Worker(request['config']);result=True
                else:result=worker.perform(request)
            emit({'result':result})
        except Exception as exc:
            emit({'error':type(exc).__name__})


if __name__=='__main__':main()
