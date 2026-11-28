"""Entirely local speech recognition and English-to-Turkish translation."""
import os
from runtime_config import models_ready

# These are set before importing either model library. Inference must not phone home.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"


class LocalModelError(Exception):
    pass


class LocalEngine:
    def __init__(self):
        self.speech = None
        self.tokenizer = None
        self.translation = None
        self.torch = None

    def load(self, check, report, device="cpu"):
        if not models_ready():
            raise LocalModelError("Yerel dil modelleri eksik. Baslat dosyasını çalıştırıp ilk kurulumu tamamlayın.")
        from model_catalog import translation_path
        base = translation_path()
        try:
            if self.translation is None:
                report("Türkçe çeviri modeli açılıyor")
                check()
                import torch
                from transformers import MarianTokenizer, MarianMTModel
                torch.set_num_threads(min(6, os.cpu_count() or 2))
                self.torch = torch
                self.tokenizer = MarianTokenizer.from_pretrained(str(base), local_files_only=True)
                self.translation = MarianMTModel.from_pretrained(str(base), local_files_only=True, use_safetensors=False).to(device)
                self.translation.eval()
            check()
        except (ImportError, OSError) as exc:
            raise LocalModelError("Yerel çeviri kurulumu açılamadı. Baslat dosyasını yeniden çalıştırın. (%s)" % type(exc).__name__) from exc

    def transcribe(self, audio, quality, check, report):
        check()
        segments, _ = self.speech.transcribe(str(audio))
        group = []
        for segment in segments:
            check()
            text = segment.text.strip()
            if not text or (segment.no_speech_prob > .85 and segment.avg_logprob < -1):
                continue
            report(segment.end)
            # Use word boundaries for readable captions instead of a full 30 s monologue.
            words = list(segment.words or [])
            if not words:
                if group:
                    yield {"start": group[0].start, "end": group[-1].end, "text": "".join(w.word for w in group).strip()}
                    group = []
                yield {"start": segment.start, "end": segment.end, "text": text}
                continue
            for word in words:
                if group and (word.end - group[0].start > 11 or word.start - group[-1].end > 1.8 or len("".join(w.word for w in group) + word.word) > 180):
                    yield {"start": group[0].start, "end": group[-1].end, "text": "".join(w.word for w in group).strip()}
                    group = []
                group.append(word)
                if len(group) >= 4 and word.word.rstrip().endswith((".", "?", "!")):
                    yield {"start": group[0].start, "end": group[-1].end, "text": "".join(w.word for w in group).strip()}
                    group = []
        if group:
            yield {"start": group[0].start, "end": group[-1].end, "text": "".join(w.word for w in group).strip()}

    def translate(self, rows, quality, check):
        if not rows:
            return []
        check()
        texts = [row["original"] for row in rows]
        # Speech groups are short; reject overflow instead of silently dropping speech.
        encoded = self.tokenizer(texts, return_tensors="pt", padding=True, truncation=False)
        encoded = encoded.to(self.translation.device)
        if encoded["input_ids"].shape[1] > 500:
            raise LocalModelError("Bir altyazı satırı çok uzun. Videoyu daha kısa bölümlere ayırın.")
        with self.torch.inference_mode():
            output = self.translation.generate(**encoded, num_beams={"fast": 1, "balanced": 4, "careful": 6}[quality], max_new_tokens=240, renormalize_logits=True)
        check()
        translations = self.tokenizer.batch_decode(output, skip_special_tokens=True)
        if len(translations) != len(rows) or any(not t.strip() for t in translations):
            raise LocalModelError("Yerel çeviri modeli boş bir sonuç üretti. Daha dikkatli seçeneğiyle yeniden deneyin.")
        return [dict(row, tr=text.strip()) for row, text in zip(rows, translations)]


def get_engine(check, report, settings=None):
    # Native GPU errors are isolated from the HTTP process; cancel kills the worker.
    from engine_runtime import get_runtime
    return get_runtime(check, report, settings)
