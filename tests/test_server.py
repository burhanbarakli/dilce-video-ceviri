import json
import math
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
import local_engine


def audio_file(path):
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,16000,0,'NONE','not compressed'))
        f.writeframes(b''.join(struct.pack('<h',int(5000*math.sin(2*math.pi*220*i/16000))) for i in range(16000)))


class FakeEngine:
    def transcribe(self, audio, quality, check, report):
        check()
        assert audio.is_file() and audio.suffix == '.wav'
        report(.9)
        yield {'start':0,'end':.9,'text':'Hello world.'}

    def translate(self, rows, quality, check):
        check()
        return [dict(row,tr='Merhaba dünya.') for row in rows]


class DataTests(unittest.TestCase):
    def test_nonfinite_and_outside_timestamps_rejected(self):
        raw=[{'start':-1,'end':2,'text':' First '},{'start':3,'end':9,'text':'Hello'},{'start':float('nan'),'end':3,'text':'Bad'},{'start':8,'end':9,'text':'Outside'}]
        rows=server.normalize_segments(raw,600,5)
        self.assertEqual([(r['start'],r['end'],r['original']) for r in rows],[(600,602,'First'),(603,605,'Hello')])

    def test_low_confidence_silence_discarded(self):
        self.assertEqual(server.normalize_segments([{'start':0,'end':1,'text':'Made up','no_speech_prob':.99,'avg_logprob':-2}],0,2),[])

    def test_missing_models_give_setup_error_before_inference(self):
        with patch.object(local_engine,'models_ready',return_value=False):
            with self.assertRaisesRegex(local_engine.LocalModelError,'Baslat'):
                local_engine.LocalEngine().load(lambda:None,lambda _:None)

    def test_local_mode_has_no_remote_api_code_or_key_fields(self):
        root=Path(__file__).resolve().parents[1]
        self.assertNotIn('api.openai.com',(root/'server.py').read_text(encoding='utf-8'))
        self.assertNotIn('apiKey',(root/'web/app.js').read_text(encoding='utf-8'))
        self.assertIn('local_files_only=True',(root/'local_engine.py').read_text(encoding='utf-8'))

    def test_sentence_is_kept_across_speech_model_segment_boundaries(self):
        def word(text,start,end):
            return SimpleNamespace(word=text,start=start,end=end)
        def segment(words):
            return SimpleNamespace(text=''.join(w.word for w in words),words=words,start=words[0].start,end=words[-1].end,no_speech_prob=0,avg_logprob=0)
        first=segment([word('So',0,.3),word(' we',.3,.5),word(' can',.5,.8),word(' navigate',.8,1.3)])
        second=segment([word(' through',1.3,1.6),word(' all',1.6,1.8),word(' this',1.8,2),word(' stuff.',2,2.5)])
        engine=local_engine.LocalEngine()
        engine.speech=SimpleNamespace(transcribe=lambda *a,**k:(iter([first,second]),None))
        rows=list(engine.transcribe(Path('unused.wav'),'balanced',lambda:None,lambda _:None))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['text'],'So we can navigate through all this stuff.')
        self.assertEqual((rows[0]['start'],rows[0]['end']),(0,2.5))


@unittest.skipUnless(server.binary('ffmpeg') and server.binary('ffprobe'),'FFmpeg required')
class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.directory=Path(tempfile.mkdtemp(prefix='dilce-test-'))
        audio_file(self.directory/'input.media')
        self.job={'workdir':self.directory,'cancel':threading.Event(),'segments':[]}
        server.ACTIVE.acquire()

    def tearDown(self):
        shutil.rmtree(self.directory,ignore_errors=True)

    def test_real_media_pipeline_no_outbound_network(self):
        with patch.object(local_engine,'get_engine',return_value=FakeEngine()), patch.object(socket,'create_connection',side_effect=AssertionError('Outbound network forbidden')):
            server.process_job(self.job,'en','balanced')
        self.assertEqual(self.job['status'],'done',self.job)
        self.assertEqual(self.job['segments'][0],{'start':0,'end':.9,'original':'Hello world.','tr':'Merhaba dünya.'})
        self.assertFalse(self.directory.exists())

    def test_cancel_before_models_load(self):
        self.job['cancel'].set()
        with patch.object(local_engine,'get_engine') as get:
            server.process_job(self.job,'en','balanced')
        get.assert_not_called()
        self.assertEqual(self.job['status'],'cancelled')
        self.assertFalse(self.directory.exists())

    def test_model_error_and_cleanup(self):
        with patch.object(local_engine,'get_engine',side_effect=local_engine.LocalModelError('Model dosyaları eksik.')):
            server.process_job(self.job,'en','balanced')
        self.assertEqual(self.job['status'],'error')
        self.assertEqual(self.job['error'],'Model dosyaları eksik.')
        self.assertFalse(self.directory.exists())

    def test_silent_media_reports_no_speech(self):
        fake=FakeEngine()
        fake.transcribe=lambda *a: iter([])
        with patch.object(local_engine,'get_engine',return_value=fake):
            server.process_job(self.job,'en','balanced')
        self.assertEqual(self.job['status'],'error')
        self.assertIn('konuşma bulunamadı',self.job['error'])
        self.assertFalse(self.directory.exists())


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.url='http://127.0.0.1:%s'%cls.http.server_port
        threading.Thread(target=cls.http.serve_forever,daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def get(self,path,headers=None):
        return urllib.request.urlopen(urllib.request.Request(self.url+path,headers=headers or {}),timeout=5)

    def test_health_and_static_assets(self):
        with self.get('/api/health') as r:
            data=json.load(r)
            self.assertEqual(data['mode'],'local')
            self.assertEqual(data['token'],server.TOKEN)
            self.assertIn('modelsReady',data)
            self.assertNotIn('Access-Control-Allow-Origin',r.headers)
        for path in ['/','/app.js','/style.css','/favicon.svg']:
            with self.get(path) as r:
                self.assertEqual(r.status,200)
                self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy'])

    def test_foreign_origin_and_host_rejected(self):
        for headers in [{'Origin':'https://foreign.example'},{'Host':'evil.example'}]:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.get('/api/health',headers)
            self.assertEqual(ctx.exception.code,403)

    def test_mutations_and_results_need_session_token(self):
        for path,method in [('/api/jobs','POST'),('/api/jobs/unknown','GET'),('/api/settings','GET'),('/api/settings','POST'),('/api/models/install','POST')]:
            req=urllib.request.Request(self.url+path,method=method,data=b'x' if method=='POST' else None)
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code,403)

    def test_unknown_models_and_settings_are_rejected_before_installation(self):
        for path, data in [('/api/models/install',{'model':'../../private','backend':'ct2'}),('/api/settings',{'device':'remote','speech_model':'small.en'}),('/api/settings',{'url':'https://example.com'})]:
            req=urllib.request.Request(self.url+path,data=json.dumps(data).encode(),headers={'X-App-Token':server.TOKEN},method='POST')
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code,400)

    def test_upload_without_api_key_and_poll_results(self):
        if not server.binary('ffmpeg') or not server.binary('ffprobe'):
            self.skipTest('FFmpeg required')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'audio.wav'; audio_file(p)
            headers={'X-App-Token':server.TOKEN,'X-Filename':'audio.wav','X-Language':'en','X-Quality':'balanced'}
            with patch.object(server,'models_ready',return_value=True), patch.object(server.importlib.util,'find_spec',return_value=object()), patch.object(local_engine,'get_engine',return_value=FakeEngine()):
                req=urllib.request.Request(self.url+'/api/jobs',data=p.read_bytes(),headers=headers,method='POST')
                with urllib.request.urlopen(req,timeout=10) as r:
                    self.assertEqual(r.status,202); job_id=json.load(r)['id']
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    with self.get('/api/jobs/'+job_id,{'X-App-Token':server.TOKEN}) as r:
                        result=json.load(r)
                    if result['status'] in ('done','error'): break
                    time.sleep(.05)
            self.assertEqual(result['status'],'done',result)
            self.assertEqual(result['segments'][0]['tr'],'Merhaba dünya.')
            self.assertNotIn('workdir',result)
            self.assertNotIn('worker',result)

    def test_unavailable_models_return_actionable_error(self):
        req=urllib.request.Request(self.url+'/api/jobs',data=b'x',headers={'X-App-Token':server.TOKEN},method='POST')
        with patch.object(server,'binary',return_value='ffmpeg'), patch.object(server,'models_ready',return_value=False), patch.object(server,'check_model_storage',return_value=Path('.')):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code,503)
        self.assertIn('Baslat',json.load(ctx.exception)['error'])

    def test_missing_ffmpeg_has_its_own_setup_error(self):
        req=urllib.request.Request(self.url+'/api/jobs',data=b'x',headers={'X-App-Token':server.TOKEN},method='POST')
        with patch.object(server,'binary',return_value=None):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code,503)
        self.assertIn('FFmpeg',json.load(ctx.exception)['error'])

    def test_disconnected_model_disk_has_its_own_setup_error(self):
        req=urllib.request.Request(self.url+'/api/jobs',data=b'x',headers={'X-App-Token':server.TOKEN},method='POST')
        with patch.object(server,'binary',return_value='ffmpeg'), patch.object(server,'models_ready',return_value=False), patch.object(server,'check_model_storage',side_effect=RuntimeError('Harici disk bağlı değil.')):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code,503)
        self.assertIn('disk bağlı değil',json.load(ctx.exception)['error'])


if __name__=='__main__': unittest.main()
