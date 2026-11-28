# Modeller ve atıflar

Uygulama kaynak kodunun MIT lisansı aşağıdaki model lisanslarının yerine geçmez. Ağırlıklar GitHub deposunda dağıtılmaz; indirici `models.json` içindeki sabit commitlerden özgün dosyaları indirir. Uygulama ağırlıkları yeniden eğitmez veya değiştirmez.

| Bileşen | Kaynak ve üretici | Lisans |
|---|---|---|
| Parakeet TDT 0.6B v3 | [NVIDIA](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Parakeet ONNX dönüşümü | [Ivan Stupakov / istupakov](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx) | CC BY 4.0; özgün NVIDIA modelinden dönüştürülmüş sürüm |
| Parakeet MLX dönüşümü | [MLX Community](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v3) | CC BY 4.0; özgün NVIDIA modelinin MLX sürümü |
| OPUS-MT TC Big EN–TR | [Helsinki-NLP](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-en-tr) | CC BY 4.0 |
| Silero VAD | [Silero Team](https://github.com/snakers4/silero-vad), [ONNX dağıtımı](https://huggingface.co/istupakov/silero-vad-onnx) | MIT |

CPU'daki Parakeet INT8 dosyaları, ONNX dönüşüm deposunun yayımladığı nicemlenmiş sürümdür. NVIDIA GPU için aynı depodaki float32 sürüm kullanılır. Sonuçlar ve bellek kullanımı motorlar arasında farklılaşabilir.

OPUS-MT atıfları:

- Tiedemann, J. and Thottingal, S. (2020). **OPUS-MT – Building open translation services for the World.** [EAMT 2020](https://aclanthology.org/2020.eamt-1.61/).
- Tiedemann, J. (2020). **The Tatoeba Translation Challenge – Realistic Data Sets for Low Resource and Multilingual MT.** [WMT 2020](https://aclanthology.org/2020.wmt-1.139/).

Temel çalışma kütüphaneleri:

- [onnx-asr](https://github.com/istupakov/onnx-asr): MIT.
- [ONNX Runtime](https://github.com/microsoft/onnxruntime): MIT.
- [Parakeet-MLX](https://github.com/senstella/parakeet-mlx), [MLX](https://github.com/ml-explore/mlx): MIT.
- [Transformers](https://github.com/huggingface/transformers): Apache 2.0.
- [PyTorch](https://github.com/pytorch/pytorch): BSD tarzı lisans.
- [SentencePiece](https://github.com/google/sentencepiece): Apache 2.0.
- [FFmpeg](https://ffmpeg.org/legal.html): kullanıcının kurduğu derlemenin LGPL/GPL koşulları geçerlidir; bu depoda FFmpeg ikili dosyası yoktur.

Hak sahiplerinin bu uygulamayı onayladığı ima edilmez. Model kartlarındaki koşullar, sınırlamalar ve kullanım bilgileri geçerlidir.
