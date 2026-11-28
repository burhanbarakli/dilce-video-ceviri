# Otomatik testler

GitHub Actions `.github/workflows/ci.yml` dosyasıyla etkindir. Her push ve pull request sonrasında Linux, Windows ve macOS üzerinde hafif Python/HTTP testleri ve JavaScript altyazı dışa aktarma kontrolleri çalışır.

[Sonuçları Actions sayfasında açın.](https://github.com/burhanbarakli/dilce-video-ceviri/actions)

Elle çalıştırmak için **Actions → Kontroller → Run workflow** yolunu kullanın. Kurulumu veya uygulamayı kullanmak için Actions gerekmez; yerel test komutları:

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_exports.cjs
```

Bu kontroller büyük modelleri indirmez, gerçek model doğruluğunu veya GPU hızını ölçmez. Linux işinde FFmpeg kurulur; FFmpeg bulunmayan diğer ortamlarda medya testleri açıkça atlanır. NVIDIA GPU ile gerçek çıkarım ayrıca test edilmelidir.

`docs/ci.example.yml`, etkin dosyanın paylaşılabilir kopyasıdır. İş akışını değiştirmek için kullanılan Git erişim anahtarının workflow yazma izni gerekir; depo sahibi GitHub web düzenleyicisini de kullanabilir.
