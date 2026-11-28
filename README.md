# Dilce · Videodan Türkçe altyazıya

İngilizce video veya ses dosyasını **Parakeet v3** ile yazıya döker, **OPUS-MT** ile Türkçeye çevirir. Chrome'da videoyu Türkçe altyazıyla izleyebilir, metni ve zamanları düzenleyebilir; **SRT, VTT ve TXT** indirebilirsiniz.

**Ücretsiz, yerel ve API anahtarsızdır.** İlk kurulumda paketler ve modeller internetten indirilir. Sonraki çeviriler bilgisayarınızda yapılır. Sesli dublaj üretmez.

## Codex veya Claude ile kurulum

Aşağıdaki kutunun **kopyala** düğmesine basıp metni Codex'e veya bilgisayarında komut çalıştırabilen Claude'a yapıştırın. Dosya ve terminal erişimi açık bir oturum kullanın. İsterseniz [yalnız prompt dosyasını](KURULUM-PROMPTU.txt) da paylaşabilirsiniz.

```text
Bu projeyi bu bilgisayara kur ve çalışır durumda tarayıcıda aç:
https://github.com/burhanbarakli/dilce-video-ceviri

Sadece kurulum adımlarını anlatmakla kalma; terminal ve dosya erişiminle kurulumu gerçekleştir. Kaynak kodu, README.md ve MODELS.md dosyalarını okuyup projenin mevcut başlatıcısını kullan. Terminal/bilgisayar erişimin yoksa bunu açıkça belirt; kurulum tamamlanmış gibi davranma.

1. İşletim sistemini, işlemci mimarisini, Python sürümünü, kullanılabilir GPU'yu ve boş disk alanını kontrol et. Bu depoya ait mevcut bir kopya varsa onu kullan; yerel değişiklikleri koru. Yoksa kullanıcıya ait uygun bir klasöre git clone ile indir. Aynı adlı başka klasörü silme veya üzerine yazma.

2. Python 3.10–3.13 (tercihen 3.11/3.12), FFmpeg ve ffprobe hazır olsun. Eksik olanları işletim sisteminin güvenilir paket yöneticisi veya resmi kaynağından kur. Projenin bootstrap.py dosyası özel Python ortamını ve paketleri yönetsin. Yönetici parolası veya interaktif sistem izni gerekiyorsa gerekli adımı kısa ve açık anlat; parolamı sohbetten isteme.

3. Büyük modeller için önce disk seç. Belirttiğim bir model klasörü varsa onu kullan. Yoksa bağlı, yazılabilir ve yeterli boş alanı olan tek bir uygun harici disk varsa o diskte Dilce/Modeller klasörünü kullan. Birden fazla uygun harici disk varsa yalnızca hangisini istediğimi sor. Harici disk yoksa projenin varsayılan .runtime/models klasörünü kullan. CPU kurulumu için paketlerle birlikte en az 4 GB, GPU seçeneğinde 8–10 GB alan ayır. Model yolunu --models-dir ile kaydet; var olan modelleri gereksiz yere tekrar indirme.

4. Model seçimi Parakeet v3 + OPUS-MT olsun. Apple Silicon'da --accelerator auto ile MLX kullan. Uyumlu NVIDIA kartı ve sürücüsü varsa --accelerator cuda kullan; GPU kurulumu veya çıkarımı başarısız olursa --accelerator cpu ile devam et. Intel Mac ve GPU'suz sistemlerde CPU kullan. API anahtarı, abonelik veya bulut çeviri servisi ekleme.

5. README'deki sisteme uygun Python komutuyla bootstrap.py başlatıcısını seçilen model klasörüyle önce --prepare-only kullanarak çalıştır. Parakeet, OPUS-MT ve yardımcı model dosyalarının indirilmesini ve doğrulanmasını bekle. İlk kurulum uzun sürebilir; kısa araç zaman aşımını kurulum hatası sayma. Gerçek hata varsa nedenini incele ve kurulumu tamamla. İlerlemeyi kısa mesajlarla bildir.

6. Kurulumdan sonra başlatıcıyı --no-browser ile çalıştır ve sunucuyu açık tutacak bir süreç/oturum kullan. 8765 portu başka uygulamaya aitse onu kapatma; boş bir port seçip --port parametresi ver. Açık sunucu zaten bu Dilce kurulumuna aitse mevcut sunucuyu kullan.

7. Gerçek sunucu adresinde /api/health yanıtını kontrol et: ffmpeg=true, modelsReady=true ve storageError boş olmalı. /api/settings üzerinden etkin modellerin Parakeet v3 + OPUS-MT ve seçilen model klasörünün doğru olduğunu doğrula; oturum token'ını rapora yazma. Chrome/Chromium'da http://127.0.0.1:PORT/ adresini açıp arayüzün yüklendiğini kontrol et. web/index.html dosyasını doğrudan açma. Tarayıcıya erişimin yoksa çalışır sunucunun tıklanabilir adresini ver.

8. Kullanıcı bir İngilizce video verdiyse onunla altyazı üretimini de doğrula. Video verilmediyse yaptığın kontrolün kurulum, modeller ve arayüz kontrolü olduğunu belirt. Kullanıcıya ait videoyu dışarı yükleme. Sonunda açılan adresi, proje/model klasörlerini, kullanılan CPU/GPU'yu ve sonraki açılış komutunu kısa biçimde bildir. Sunucu çalışmaya devam etsin.
```

Manuel kurulum adımları aşağıdadır.

## Gerekenler

- Windows 10/11 64 bit, macOS veya Linux.
- **Python 3.10–3.13**; 3.11 veya 3.12 önerilir. Python 3.14 bu sürümde desteklenmez.
- **FFmpeg + ffprobe** ve güncel Chrome/Chromium.
- En az 8 GB RAM; büyük GPU modelleri için 16 GB önerilir.
- CPU kurulumunda paketlerle birlikte yaklaşık **4 GB**, GPU seçeneklerinde **8–10 GB** boş alan ayırın. Modeller harici diskte durabilir.
- İlk kurulum için internet. Git kullanmak istemiyorsanız **Code → Download ZIP** ile indirebilirsiniz.

## 1. Projeyi indirin

```sh
git clone https://github.com/burhanbarakli/dilce-video-ceviri.git
cd dilce-video-ceviri
```

ZIP indirdiyseniz tamamını bir klasöre çıkarın. Komutları `bootstrap.py` ve bu README'nin bulunduğu klasörde çalıştırın.

## 2. Sisteminize göre kurun

### Windows · CPU ile hızlı başlangıç

PowerShell veya Terminal'de Python ve FFmpeg'i kurun:

```powershell
winget install -e --id Python.Python.3.11
winget install -e --id Gyan.FFmpeg
```

Terminal'i kapatıp yeniden açın. Alternatif olarak [python.org](https://www.python.org/downloads/) üzerinden Python kurarken **Add Python to PATH** seçin; [FFmpeg](https://ffmpeg.org/download.html) içindeki `bin` klasörünü PATH'e ekleyin.

Proje klasöründe `Baslat.bat` dosyasına çift tıklayın. Ya da:

```powershell
py -3.11 bootstrap.py
```

Başlatıcı özel Python ortamını oluşturur, **Parakeet CPU + OPUS-MT + küçük ses etkinliği modelini** indirir ve tarayıcıyı açar. İlk kurulum boyunca terminal açık kalsın. Sonraki açılışlarda yine `Baslat.bat` kullanın.

### Windows / Linux · NVIDIA GPU (isteğe bağlı)

Önce güncel NVIDIA sürücüsünü kurun; `nvidia-smi` komutu kartı göstermeli. Windows'ta açık Dilce sunucusunu kapatıp **GPU-Kurulum.bat** dosyasını açın. Komutla kurulum:

```powershell
py -3.11 bootstrap.py --accelerator cuda
```

Linux'ta aynı komutun başında `python3` kullanın. Başlatıcı CUDA 12.8 PyTorch ve GPU ONNX Runtime paketlerini kurar, Parakeet'in GPU dosyalarını indirir. Ayrı CUDA Toolkit normal kurulumda gerekmez; uyumlu NVIDIA sürücüsü gerekir.

Sonraki açılışlarda normal `Baslat` dosyasını kullanın. **Otomatik** ayarı kurulu ve kullanılabilir GPU'yu seçer; GPU işlemi başarısız olursa Parakeet CPU'ya döner. İlk standart Windows/Linux kurulumu CPU içindir; GPU paketleri bu ek adımla kurulur. AMD/Intel GPU hızlandırması bu sürümde sunulmaz.

CPU kurulumuna geri dönmek için:

```powershell
py -3.11 bootstrap.py --accelerator cpu
```

### Mac · Apple Silicon veya Intel

[Homebrew](https://brew.sh/) kuruluysa:

```sh
brew install python@3.11 ffmpeg
python3.11 bootstrap.py
```

Python zaten kuruluysa `python3 bootstrap.py` da kullanılabilir. Terminal'i proje klasöründe açın. Sonraki açılışlarda `Baslat.command` dosyasına çift tıklayın. Çalıştırma izni gerekirse:

```sh
chmod +x Baslat.command
./Baslat.command
```

Apple Silicon'da varsayılan kurulum **MLX ile Parakeet'i Apple GPU'da**, OPUS-MT'yi CPU'da çalıştırır. GPU paketleri ayrı bir Python ortamına kurulur. Intel Mac CPU kullanır. Sadece CPU kurmak için:

```sh
python3.11 bootstrap.py --accelerator cpu
```

### Linux · CPU

Ubuntu/Debian örneği:

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-venv ffmpeg
python3 bootstrap.py
```

Python sürümünüzü `python3 --version` ile kontrol edin. NVIDIA seçeneği yukarıdaki GPU bölümünde.

## 3. Videoyu çevirin

1. Başlatıcı hazır olduğunda Chrome'da **http://127.0.0.1:8765/** açılır.
2. İngilizce video/ses dosyasını sürükleyin veya **Video seç** düğmesini kullanın.
3. **Türkçeye çevir** düğmesine basın. Sekme ve sunucu terminali açık kalsın.
4. Sonuçtaki Türkçe satırları ve zamanları gözden geçirip düzenleyin.
5. **SRT**, **VTT** veya **Metin** dosyasını indirin.

Üstteki **Cihaz ve modeller** bölümünde **Otomatik / CPU / GPU** seçebilirsiniz. Ayarlar sonraki işlemde uygulanır; kullanılan gerçek cihaz sonuçta gösterilir. **İşlem tercihi** OPUS-MT'nin alternatif tarama sayısını değiştirir; çeviri üslubu ayarı değildir.

Altyazı önizlemede videonun üzerinde görünür. İndirilen altyazı **ayrı dosyadır**; videonun görüntüsüne kalıcı olarak yakılmaz. VLC gibi oynatıcılarda video ile birlikte açabilirsiniz. Bu sürümde doğrudan YouTube bağlantısı indirme özelliği bulunmaz; yerel dosya seçilir.

## Modelleri harici diske veya başka klasöre indirin

**İlk kurulumdan önce** `--models-dir` verin. Windows örneği:

```powershell
py -3.11 bootstrap.py --models-dir "E:/Dilce/Modeller"
```

Mac örneği (`DISK_ADI` yerine kendi diskinizin adını yazın):

```sh
python3.11 bootstrap.py --models-dir "/Volumes/DISK_ADI/Dilce/Modeller"
```

Linux örneği:

```sh
python3 bootstrap.py --models-dir "/media/kullanici/DISK/Dilce/Modeller"
```

Konum `.model-storage.json` dosyasına kaydedilir; sonraki açılışlarda tekrar yazmanız gerekmez. Program klasöründeki `.runtime` Python paketlerini, seçtiğiniz model klasörü büyük model dosyalarını tutar. Model indirme önbelleği de model diski üzerindedir.

- `--models-dir` **mevcut dosyaları taşımaz**. Önceden kurduysanız sunucuyu kapatın, model klasörünün içeriğini yeni yere kopyalayın, sonra yeni yolu bu parametreyle kaydedin. Çalıştığını doğruladıktan sonra eski kopyayı kaldırabilirsiniz.
- Harici diski kullanım boyunca bağlı tutun. Windows'ta sürücü harfi değişirse yeni yolla tekrar başlatın.
- Mac'te `/Volumes/...` diski veya Windows sürücüsü bağlı değilse başlatıcı hata verir; iç diske sessizce yeniden indirmez.
- Linux'ta harici disk bağlama noktasının doğru bağlandığını kurulum öncesi kontrol edin.
- Harici diskten ilk model açılışı daha yavaş olabilir. Modeller yüklenince RAM/GPU'da çalışır.

### İndirilen dosyalar

| Klasör | İşlev | Yaklaşık boyut |
|---|---|---:|
| `parakeet-onnx-int8/` | Parakeet v3 CPU; her kurulumda CPU yedeği | 671 MB |
| `opus-mt/` | İngilizce → Türkçe çeviri | 473 MB |
| `silero-vad/` | Uzun sesi konuşma aralarına göre bölme | 2,3 MB |
| `parakeet-mlx/` | Apple Silicon GPU; Mac otomatik kurulumunda | 2,51 GB ek |
| `parakeet-onnx/` | NVIDIA GPU; CUDA kurulumunda | 2,55 GB ek |

CPU toplamı yaklaşık **1,15 GB** modeldir. Apple/NVIDIA seçenekleri CPU yedeğini de tutar; model toplamı yaklaşık **3,7 GB** olur. Python paketleri bu rakamlara dahil değildir.

Kaynak depoları, sabit sürümler, dosya boyutları ve büyük ağırlıkların SHA-256 özetleri **[models.json](models.json)** içinde kayıtlıdır. İndirme tamamlanınca dosyalar doğrulanır ve hazır işareti yazılır. Sonraki açılışlarda hazır dosyalar yeniden indirilmez. Hesap veya Hugging Face erişim anahtarı gerekmez.

## Kullanışlı komutlar

```sh
# Sadece kur; sunucu/tarayıcı açma
python3 bootstrap.py --prepare-only

# Tarayıcıyı açmadan sunucuyu çalıştır
python3 bootstrap.py --no-browser

# Farklı port
python3 bootstrap.py --port 8766

# Kurulu model dosyalarının bütünlüğünü tekrar kontrol et
python3 bootstrap.py --prepare-only --verify-models

# Çalışma paketlerini onar; modelleri silmez
python3 bootstrap.py --repair
```

Windows'ta `python3` yerine `py -3.11` kullanın. Programı durdurmak için sunucu terminalinde **Ctrl+C** kullanın.

## Gizlilik ve sınırlar

- Sunucu yalnızca **127.0.0.1** üzerinde dinler. Buluta video, ses veya döküm gönderilmez.
- İlk kurulumda PyPI/PyTorch/Hugging Face'e paket ve model indirmek için bağlanılır. Çeviri sırasında model yükleyicileri çevrimdışı çalışır.
- Seslendirme, hesap, abonelik, API anahtarı, takip analizi veya harici çeviri servisi yoktur.
- Dosya işlem için geçici yerel klasöre alınır; tamamlanma, hata veya iptal sonrasında temizlenir. Ani kapanmada geçici dosya kalabilir.
- Sonuçlar tarayıcıda düzenlenir. **Sayfayı kapatmadan sonucu indirin**; kalıcı çalışma arşivi yoktur.
- Tek seferde bir dosya, en fazla **2 GB / 6 saat**. Uzun sesler parçalara ayrılır; ONNX motorunda konuşma araları ayrıca Silero VAD ile bölünür.
- ONNX altyazı bitişleri token başlangıçlarından tahmin edilir; arayüz bu zamanlamayı yaklaşık olarak işaretler. Zamanlar düzenlenebilir.
- Parakeet birçok dili tanıyabilir; ancak bu uygulamanın OPUS modeli **yalnız İngilizce → Türkçe** içindir. İngilizce kayıt kullanın.
- Özel ad, teknik terim, tarih ve cümle bağlamı hataları olabilir. Çeviriyi yayımlamadan önce gözden geçirin. CPU INT8 ve GPU sürümlerinin çıktıları küçük farklılıklar gösterebilir.

## Sorun çözme

| Sorun | Çözüm |
|---|---|
| `python` / `py` bulunamadı | Python 3.11 kurun, PATH seçeneğini işaretleyin ve terminali yeniden açın. |
| Python sürümü desteklenmiyor | Windows'ta `py -3.11 bootstrap.py`, Mac'te `python3.11 bootstrap.py` kullanın. |
| `No module named venv` | Ubuntu/Debian'da `sudo apt-get install python3-venv` çalıştırın. |
| FFmpeg bulunamadı | `ffmpeg -version` ve `ffprobe -version` komutlarının çalıştığını kontrol edin. İsterseniz iki çalıştırılabilir dosyayı projenin `bin/` klasörüne koyun. |
| İndirme yarıda kaldı | Aynı başlatıcıyı tekrar açın. Tamamlanan dosyalar kullanılır; eksikler yeniden indirilir. İnternet ve model diskindeki boş alanı kontrol edin. |
| Dosya bütünlüğü hatası | Sunucuyu kapatın. Hata mesajındaki modelin klasörünü model diski üzerinde kaldırıp başlatıcıyı tekrar çalıştırın. Diğer model klasörlerini koruyabilirsiniz. |
| CUDA/cuDNN/DLL hatası | NVIDIA sürücüsünü güncelleyin; sunucuyu kapatıp GPU-Kurulum.bat dosyasını açın. Gerekirse `--accelerator cuda --repair` kullanın. Otomatik modun CPU yedeği vardır. |
| Apple GPU paketi kurulamadı | `python3.11 bootstrap.py --accelerator mlx --repair` ile yeniden deneyin veya `--accelerator cpu` kullanın. |
| GPU ayarı kaydedilemiyor | GPU çalışma paketi ve uygun GPU modeli kurulmalı. Yukarıdaki ek GPU kurulumunu tamamlayın veya CPU/Otomatik seçin. |
| Harici disk bulunamadı | Diski bağlayın; sürücü harfini/adını kontrol edin. Yeni konumu `--models-dir` ile kaydedin. |
| Port kullanılıyor | Eski Dilce terminalini kapatın veya `--port 8766` kullanın. |
| HTML açılıyor, çeviri çalışmıyor | `web/index.html` dosyasını doğrudan açmayın. Başlatıcıyı kullanıp `http://127.0.0.1:8765/` adresine gidin. |
| Chrome videoyu oynatmıyor | Bazı MKV/MOV/AVI kodekleri önizlenemez. FFmpeg okuyabiliyorsa altyazı üretimi çalışabilir; önizleme için H.264/AAC MP4 kullanın. |
| Kurulum yeri taşındı | `.local-runtime.json` ve `.accelerated-runtime.json` bilgisayara özgüdür. Yeni bilgisayarda bu dosyaları taşımayın; başlatıcı ortamı yeniden oluştursun. `.model-storage.json` yolunu da yeni diske göre ayarlayın. |

## Geliştirme ve doğrulama

Arayüz düz HTML/CSS/JavaScript, sunucu Python standart kütüphanesidir. Ağır modeller ayrı işçi süreçlerde çalışır; iptal veya yerel motor çökmesi HTTP sunucusunu durdurmaz.

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_exports.cjs
```

Mantık/HTTP testleri gerçek model indirmez; sahte motor ve üretilen kısa ses kullanır. FFmpeg yoksa medya testleri atlanır. Model çıkarımı için yukarıdaki tam kurulum gerekir. GitHub Actions, her push ve pull request sonrasında Linux / Windows / macOS üzerinde bu hafif kontrolleri çalıştırır. Sonuçlar [Actions](https://github.com/burhanbarakli/dilce-video-ceviri/actions) sayfasındadır; kapsam ve elle çalıştırma [docs/CI.md](docs/CI.md) dosyasında anlatılır.

Parakeet ONNX CPU ve OPUS-MT gerçek bir dakikalık kayıtla macOS'ta denenmiştir. NVIDIA CUDA ve Windows donanımındaki gerçek çıkarım ayrıca doğrulanmalıdır; CI testleri donanım hız ölçümü değildir.

## Lisans ve paylaşma

Uygulama kodu **[MIT](LICENSE)** lisanslıdır. Model ağırlıkları ve bağımlılıklar kendi lisanslarına sahiptir; atıflar **[MODELS.md](MODELS.md)** dosyasındadır. Modeller Git deposuna gömülmez, kurulumda özgün kaynaklardan indirilir.

Projeyi forklayabilir veya ZIP olarak paylaşabilirsiniz. Video/ses dosyaları, modeller, sanal ortamlar ve bilgisayara özgü konum dosyaları `.gitignore` ile dışarıda tutulur.
