#!/usr/bin/env python3
"""Dilce — private local speech recognition and Turkish subtitle server."""
import argparse
import importlib.util
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from runtime_config import models_ready, check_model_storage
from model_catalog import load_settings, validate_settings, save_settings, settings_info, execution_plan, SPEECH_MODELS
from hardware_info import get_hardware

ROOT = Path(__file__).resolve().parent
MAX_UPLOAD = 2 * 1024 ** 3
MAX_DURATION = 6 * 3600
TOKEN = secrets.token_urlsafe(32)
JOBS = {}
CANCELLED_IDS = set()
LOCK = threading.RLock()
ACTIVE = threading.Semaphore(1)
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def local_ready():
    return models_ready() and all(importlib.util.find_spec(name) is not None for name in ("onnx_asr", "onnxruntime", "transformers", "torch", "sentencepiece"))


class AppError(Exception):
    pass


class Cancelled(AppError):
    pass


def binary(name):
    suffix = ".exe" if os.name == "nt" else ""
    bundled = ROOT / "bin" / (name + suffix)
    if bundled.is_file():
        return str(bundled)
    return shutil.which(name) or next((str(Path(p) / name) for p in ("/opt/homebrew/bin", "/usr/local/bin") if (Path(p) / name).is_file()), None)


def check_cancel(event):
    if event.is_set():
        raise Cancelled("İşlem iptal edildi.")


def run_media(args, event, timeout=1800):
    check_cancel(event)
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    started = time.monotonic()
    while True:
        try:
            out, err = process.communicate(timeout=0.3)
            break
        except subprocess.TimeoutExpired:
            if event.is_set() or time.monotonic() - started > timeout:
                process.kill()
                process.communicate()
                check_cancel(event)
                raise AppError("Medya işlemi zaman aşımına uğradı. Daha kısa bir video deneyin.")
    check_cancel(event)
    if process.returncode:
        raise AppError("Video/ses dosyası okunamadı. Dosyanın bozuk, şifreli veya sessiz olmadığını kontrol edin. MP4 ya da MP3 deneyin.")
    return out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def probe(path, event):
    out, _ = run_media([binary("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], event)
    data = json.loads(out)
    if not any(s.get("codec_type") == "audio" for s in data.get("streams", [])):
        raise AppError("Bu dosyada ses kanalı bulunamadı. Konuşma içeren bir video seçin.")
    try:
        duration = float(data["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise AppError("Dosyanın süresi okunamadı. MP4 ya da MP3 olarak yeniden kaydedin.")
    if not math.isfinite(duration) or duration <= 0 or duration > MAX_DURATION:
        raise AppError("Dosyanın süresi 0 ile 6 saat arasında olmalı.")
    return duration


def normalize_segments(raw, offset, duration):
    result = []
    for row in raw:
        text = str(row.get("text", "")).strip()
        try:
            start = float(row["start"])
            end = float(row["end"])
        except (ValueError, TypeError, KeyError):
            continue
        if not text or not math.isfinite(start) or not math.isfinite(end):
            continue
        start, end = max(0.0, start), min(duration, end)
        if end <= start:
            continue
        if row.get("no_speech_prob", 0) > 0.85 and row.get("avg_logprob", 0) < -1:
            continue
        result.append({"start": round(start + offset, 3), "end": round(end + offset, 3), "original": text, "tr": ""})
    return sorted(result, key=lambda row: row["start"])


def update(job, **values):
    with LOCK:
        job.update(values)


def process_job(job, language, quality):
    event = job["cancel"]
    started = time.monotonic()
    try:
        check_cancel(event)
        from local_engine import get_engine, LocalModelError
        path = job["workdir"] / "input.media"
        update(job, status="processing", stage="Ses hazırlanıyor", progress=2)
        duration = probe(path, event)
        update(job, duration=duration)
        engine = get_engine(lambda: check_cancel(event), lambda text: update(job, stage=text, progress=4), job.get("settings"))
        update(job, timing="approximate" if getattr(engine, "plan", {}).get("speech_backend", "").startswith("onnx") else "precise")
        chunk_count = math.ceil(duration / 600)
        translated = []
        for index in range(chunk_count):
            check_cancel(event)
            offset = index * 600
            length = min(600, duration - offset)
            base_progress = 5 + 94 * index / chunk_count
            span = 94 / chunk_count
            audio = job["workdir"] / "audio.wav"
            update(job, stage="Ses hazırlanıyor (%s/%s)" % (index + 1, chunk_count), progress=int(base_progress))
            run_media([binary("ffmpeg"), "-nostdin", "-y", "-v", "error", "-ss", str(offset), "-i", str(path), "-t", str(length), "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(audio)], event)
            def report(seconds):
                update(job, stage="İngilizce konuşma yazıya dökülüyor (%s/%s)" % (index + 1, chunk_count), progress=int(base_progress + .6 * span * min(seconds / length, 1)))
            rows = normalize_segments(list(engine.transcribe(audio, quality, lambda: check_cancel(event), report)), offset, length)
            audio.unlink(missing_ok=True)
            for start in range(0, len(rows), 4):
                check_cancel(event)
                batch = rows[start:start + 4]
                translated.extend(engine.translate(batch, quality, lambda: check_cancel(event)))
                update(job, segments=list(translated), progress=int(base_progress + span * (.6 + .4 * min((start + len(batch)) / max(len(rows), 1), 1))), stage="Türkçeye çevriliyor · %s altyazı hazır" % len(translated))
                update(job, execution=getattr(engine, "plan", None), warning=getattr(engine, "warning", ""))
        if not translated:
            raise AppError("Anlaşılır İngilizce konuşma bulunamadı. Konuşmanın duyulduğu başka bir dosya deneyin.")
        check_cancel(event)
        update(job, status="done", progress=100, stage="Türkçe altyazınız hazır", elapsedSeconds=round(time.monotonic() - started, 2))
    except Cancelled:
        update(job, status="cancelled", stage="İşlem iptal edildi")
    except AppError as exc:
        update(job, status="error", error=str(exc), stage="İşlem tamamlanamadı")
    except Exception as exc:
        # No transcript or file content is logged; show an actionable setup error.
        from local_engine import LocalModelError
        message = str(exc) if isinstance(exc, LocalModelError) else "Yerel çeviri çalıştırılamadı (%s). Baslat dosyasını yeniden açın; ilk kurulumun tamamlandığını kontrol edin." % type(exc).__name__
        update(job, status="error", error=message, stage="İşlem tamamlanamadı")
    finally:
        shutil.rmtree(job["workdir"], ignore_errors=True)
        ACTIVE.release()


def install_model(job, model_id, backend):
    process = None
    try:
        update(job, status="processing", stage="Model indiriliyor · İlk kurulum birkaç dakika sürebilir", progress=10)
        options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        process = subprocess.Popen([sys.executable, str(ROOT / "prepare_extra.py"), model_id, "--backend", backend], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        while process.poll() is None:
            if job["cancel"].wait(.3):
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    import signal
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise Cancelled()
        if process.returncode:
            raise AppError("Model indirilemedi. İnternet bağlantısını ve boş disk alanını kontrol edip yeniden deneyin.")
        update(job, status="done", progress=100, stage="Model yüklendi. Seçiminizi kaydedebilirsiniz.")
    except Cancelled:
        update(job, status="cancelled", stage="İndirme iptal edildi")
    except Exception as exc:
        update(job, status="error", error=str(exc) if isinstance(exc, AppError) else "Model kurulumu tamamlanamadı.")
    finally:
        get_hardware(refresh=True)
        shutil.rmtree(job["workdir"], ignore_errors=True)
        ACTIVE.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "DilceLocal/1.0"

    def log_message(self, format, *args):
        # Never log filenames, headers, or media content.
        pass

    def safe_request(self, auth=False):
        expected = {"127.0.0.1:%d" % self.server.server_port, "localhost:%d" % self.server.server_port}
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in expected or (origin and origin != "http://" + host):
            self.reply(403, {"error": "Yalnızca yerel uygulama erişebilir."})
            return False
        if auth and not secrets.compare_digest(self.headers.get("X-App-Token", ""), TOKEN):
            self.reply(403, {"error": "Oturum doğrulanamadı. Sayfayı yenileyin."})
            return False
        return True

    def reply(self, status, data, content_type="application/json; charset=utf-8"):
        raw = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, dict) else data
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if not self.safe_request():
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/health":
            try:
                check_model_storage(); storage_error = ""
            except RuntimeError as exc:
                storage_error = str(exc)
            return self.reply(200, {"ok": True, "ffmpeg": bool(binary("ffmpeg") and binary("ffprobe")), "token": TOKEN, "maxUpload": MAX_UPLOAD, "mode": "local", "modelsReady": local_ready(), "storageError": storage_error})
        if path == "/api/settings":
            if not self.safe_request(auth=True): return
            return self.reply(200, settings_info(get_hardware()))
        if path.startswith("/api/jobs/"):
            if not self.safe_request(auth=True):
                return
            with LOCK:
                job = JOBS.get(path.rsplit("/", 1)[-1])
                if not job:
                    return self.reply(404, {"error": "İşlem bulunamadı. Program yeniden başlatılmış olabilir."})
                data = {k: v for k, v in job.items() if k not in ("cancel", "workdir", "created", "worker")}
            return self.reply(200, data)
        assets = {"/": ("index.html", "text/html; charset=utf-8"), "/index.html": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"), "/favicon.svg": ("favicon.svg", "image/svg+xml")}
        if path not in assets:
            return self.reply(404, {"error": "Sayfa bulunamadı."})
        filename, content_type = assets[path]
        return self.reply(200, (ROOT / "web" / filename).read_bytes(), content_type)

    def do_POST(self):
        if not self.safe_request(auth=True):
            self.close_connection = True
            return
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/api/settings", "/api/models/install"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096: raise ValueError("İstek boyutu geçersiz.")
                value = json.loads(self.rfile.read(length))
                if not isinstance(value, dict): raise ValueError("Ayarlar geçersiz.")
                if path == "/api/settings":
                    settings = validate_settings(value)
                    execution_plan(settings, get_hardware())
                else:
                    model_id = value.get("model")
                    backend = value.get("backend", "onnx-int8")
                    if model_id not in SPEECH_MODELS or backend not in ("mlx", "onnx", "onnx-int8"):
                        raise ValueError("Model seçimi geçersiz.")
                    if backend == "mlx":
                        import platform
                        if platform.system() != "Darwin" or platform.machine().lower() not in ("arm64", "aarch64"):
                            raise ValueError("MLX modelleri Apple Silicon gerektirir.")
            except (ValueError, TypeError) as exc:
                return self.reply(400, {"error": str(exc)})
            if not ACTIVE.acquire(blocking=False):
                return self.reply(409, {"error": "İşlem sürerken ayarlar değiştirilemez. Tamamlanmasını veya iptal edilmesini bekleyin."})
            if path == "/api/settings":
                try:
                    save_settings(settings)
                    return self.reply(200, settings_info(get_hardware()))
                finally:
                    ACTIVE.release()
            job_id = uuid.uuid4().hex
            job = {"id": job_id, "kind": "install", "status": "queued", "stage": "İndirme hazırlanıyor", "progress": 0, "segments": [], "error": "", "cancel": threading.Event(), "workdir": Path(tempfile.mkdtemp(prefix="dilce-install-")), "created": time.time()}
            with LOCK: JOBS[job_id] = job
            worker = threading.Thread(target=install_model, args=(job, model_id, backend), daemon=True)
            job["worker"] = worker
            worker.start()
            return self.reply(202, {"id": job_id})
        if path.endswith("/cancel") and path.startswith("/api/jobs/"):
            job_id = path.split("/")[-2]
            if not re.fullmatch(r"[a-f0-9]{32}", job_id):
                return self.reply(400, {"error": "Geçersiz işlem kimliği."})
            with LOCK:
                job = JOBS.get(job_id)
                if job:
                    job["cancel"].set()
                else:
                    if len(CANCELLED_IDS) > 100:
                        CANCELLED_IDS.clear()
                    CANCELLED_IDS.add(job_id)
            return self.reply(200, {"ok": True})
        if path != "/api/jobs":
            self.close_connection = True
            return self.reply(404, {"error": "İşlem bulunamadı."})
        if not binary("ffmpeg") or not binary("ffprobe"):
            self.close_connection = True
            return self.reply(503, {"error": "FFmpeg bulunamadı. README.md dosyasındaki kurulum adımlarını uygulayın."})
        if not local_ready():
            self.close_connection = True
            try:
                check_model_storage()
                message = "Yerel modeller henüz hazır değil. Baslat dosyasını açıp ilk kurulumu tamamlayın."
            except RuntimeError as exc:
                message = str(exc)
            return self.reply(503, {"error": message})
        language = self.headers.get("X-Language", "en")
        quality = self.headers.get("X-Quality", "balanced")
        if language != "en" or quality not in {"fast", "balanced", "careful"}:
            self.close_connection = True
            return self.reply(400, {"error": "Bu sürüm İngilizceden Türkçeye çeviri içindir. Geçerli bir işlem tercihi seçin."})
        name = urllib.parse.unquote(self.headers.get("X-Filename", "video.mp4"))
        if Path(name).suffix.lower() not in ALLOWED_EXTENSIONS:
            self.close_connection = True
            return self.reply(400, {"error": "Desteklenmeyen dosya türü. MP4, MOV, MKV, WebM veya bir ses dosyası seçin."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_UPLOAD:
            self.close_connection = True
            return self.reply(413, {"error": "Dosya boş veya 2 GB sınırını aşıyor."})
        job_id = self.headers.get("X-Job-ID", uuid.uuid4().hex)
        if not re.fullmatch(r"[a-f0-9]{32}", job_id):
            self.close_connection = True
            return self.reply(400, {"error": "Geçersiz işlem kimliği."})
        if not ACTIVE.acquire(blocking=False):
            self.close_connection = True
            return self.reply(409, {"error": "Başka bir işlem sürüyor. Tamamlanmasını veya iptal edilmesini bekleyin."})
        workdir = Path(tempfile.mkdtemp(prefix="turkce-video-"))
        job = {"id": job_id, "settings": load_settings(), "status": "uploading", "stage": "Dosya aktarılıyor", "progress": 0, "segments": [], "timing": "precise", "warning": "", "error": "", "cancel": threading.Event(), "workdir": workdir, "created": time.time()}
        with LOCK:
            for old_id in list(JOBS):
                if JOBS[old_id]["status"] in ("done", "error", "cancelled"):
                    del JOBS[old_id]
            if job_id in CANCELLED_IDS:
                job["cancel"].set()
                CANCELLED_IDS.discard(job_id)
            JOBS[job_id] = job
        try:
            self.connection.settimeout(120)
            with (workdir / "input.media").open("wb") as target:
                remaining = length
                while remaining:
                    check_cancel(job["cancel"])
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise AppError("Dosya aktarımı yarıda kesildi.")
                    target.write(chunk)
                    remaining -= len(chunk)
            check_cancel(job["cancel"])
            update(job, status="queued", stage="Sıraya alındı")
            worker = threading.Thread(target=process_job, args=(job, language, quality), daemon=True)
            job["worker"] = worker
            worker.start()
            self.reply(202, {"id": job_id})
        except (OSError, AppError):
            shutil.rmtree(workdir, ignore_errors=True)
            ACTIVE.release()
            update(job, status="cancelled" if job["cancel"].is_set() else "error", error="" if job["cancel"].is_set() else "Dosya aktarımı yarıda kesildi.")
            self.close_connection = True
            self.reply(400, {"error": "Dosya aktarılamadı. Yeterli disk alanı olduğunu kontrol edip yeniden deneyin."})


def open_browser(url):
    if os.name == "posix" and Path("/Applications/Google Chrome.app").exists():
        subprocess.Popen(["open", "-a", "Google Chrome", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            webbrowser.get("chrome").open(url)
        except webbrowser.Error:
            webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser(description="Türkçe Video — yerel HTML uygulaması")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        print("Bu port kullanılıyor. Başka portla açın: python3 server.py --port 8766")
        return 1
    url = "http://127.0.0.1:%d" % server.server_port
    print("\nTürkçe Video hazır: " + url + "\nProgramı kapatmak için Ctrl+C.\n", flush=True)
    if not binary("ffmpeg") or not binary("ffprobe"):
        print("FFmpeg eksik. Kurulum için README.md dosyasına bakın.", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, open_browser, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nProgram kapatılıyor.")
    finally:
        with LOCK:
            remaining_jobs = list(JOBS.values())
            for job in remaining_jobs:
                job["cancel"].set()
        for job in remaining_jobs:
            worker = job.get("worker")
            if worker:
                worker.join(timeout=1)
            shutil.rmtree(job["workdir"], ignore_errors=True)
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
