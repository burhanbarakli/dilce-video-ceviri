"""Cancelable model workers, device selection and one automatic CPU retry."""
import atexit
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path
from hardware_info import get_hardware
from model_catalog import ROOT, acceleration_config, execution_plan, load_settings, model_path, translation_path, speech_ready


class WorkerFailure(Exception):
    pass


class ProcessWorker:
    def __init__(self, config, check, report):
        self.config = config
        executable = acceleration_config().get("python") if config["backend"] == "mlx" else sys.executable
        self.process = subprocess.Popen([str(executable), "-u", str(ROOT / "model_worker.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1, cwd=str(ROOT))
        self.messages = queue.Queue()
        def read():
            try:
                for line in self.process.stdout:
                    self.messages.put(json.loads(line))
            except (OSError, ValueError):
                pass
            finally:
                self.messages.put({"error": "WorkerExited"})
        threading.Thread(target=read, daemon=True).start()
        try:
            self.call({"action": "load", "config": config}, check, report)
        except BaseException:
            self.close()
            raise

    def call(self, request, check, report=lambda _: None):
        try:
            check()
            self.process.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
            self.process.stdin.flush()
            while True:
                check()
                try:
                    message = self.messages.get(timeout=.2)
                except queue.Empty:
                    continue
                if "error" in message:
                    raise WorkerFailure(message["error"])
                if "progress" in message:
                    report(message["progress"])
                else:
                    return message["result"]
        except (BrokenPipeError, OSError) as exc:
            self.close()
            raise WorkerFailure(type(exc).__name__) from exc
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(timeout=5)
        for stream in (self.process.stdin, self.process.stdout):
            try: stream.close()
            except OSError: pass


class Runtime:
    def __init__(self):
        self.workers = {}
        self.plan = None
        self.settings = None
        self.warning = ""
        self.report = lambda _: None

    def worker(self, kind, check, report):
        plan = self.plan
        if kind == "speech":
            backend = plan["speech_backend"]
            config = {"kind": kind, "model": plan["speech_model"], "backend": backend, "device": plan["speech"], "compute": plan["compute"], "path": str(model_path(plan["speech_model"], backend))}
        else:
            backend = "torch"
            config = {"kind": kind, "model": plan["translation_model"], "backend": backend, "device": plan["translation"], "path": str(translation_path(plan["translation_model"]))}
        old = self.workers.get(kind)
        if old and (old.config != config or old.process.poll() is not None):
            old.close(); self.workers.pop(kind)
        if kind not in self.workers:
            self.report("Konuşma modeli açılıyor" if kind == "speech" else "Türkçe çeviri modeli açılıyor")
            self.workers[kind] = ProcessWorker(config, check, lambda _: None)
        return self.workers[kind]

    def invoke(self, kind, request, check, report):
        from local_engine import LocalModelError
        try:
            return self.worker(kind, check, report).call(request, check, report if kind == "speech" else lambda _: None)
        except WorkerFailure as exc:
            if self.settings["device"] != "auto" or self.plan[kind] == "cpu":
                raise LocalModelError("Model çalıştırılamadı (%s). Ayarlardan CPU seçin; GPU kurulumu için GPU-Kurulum.bat kullanılabilir." % str(exc)) from exc
            if kind == "speech":
                if not speech_ready("parakeet-v3", "onnx-int8"):
                    raise LocalModelError("GPU çalışmadı ve Parakeet CPU modeli eksik. Baslat dosyasıyla kurulumu tamamlayın.") from exc
                self.plan.update(speech="cpu", speech_backend="onnx-int8", compute="int8")
            else:
                self.plan.update(translation="cpu", translation_model="opus-mt")
            self.warning = "GPU işlemi tamamlanamadı; otomatik olarak CPU'ya geçildi. Kullanılan model ve cihaz sonuçta gösterilir."
            try:
                return self.worker(kind, check, report).call(request, check, report if kind == "speech" else lambda _: None)
            except WorkerFailure as retry:
                raise LocalModelError("CPU denemesi de tamamlanamadı (%s). Daha küçük model seçin veya kurulumu yeniden açın." % str(retry)) from retry

    def transcribe(self, audio, quality, check, report):
        return self.invoke("speech", {"action": "transcribe", "audio": str(audio), "quality": quality}, check, report)

    def translate(self, rows, quality, check):
        return self.invoke("translation", {"action": "translate", "rows": rows, "quality": quality}, check, lambda _: None)

    def close(self):
        for worker in self.workers.values():
            worker.close()
        self.workers.clear()


_RUNTIME = Runtime()
atexit.register(_RUNTIME.close)


def get_runtime(check, report, settings=None):
    from local_engine import LocalModelError
    check()
    settings = settings or load_settings()
    try:
        plan = execution_plan(settings, get_hardware())
    except ValueError as exc:
        raise LocalModelError(str(exc)) from exc
    # Release both old models before loading another large model.
    if _RUNTIME.plan != plan:
        _RUNTIME.close()
    _RUNTIME.plan, _RUNTIME.settings, _RUNTIME.warning = plan, settings, ""
    _RUNTIME.report = report
    return _RUNTIME
