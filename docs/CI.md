# İsteğe bağlı GitHub Actions

Uygulamanın kurulması veya çalışması için GitHub Actions gerekmez. Testleri yerelde çalıştırabilirsiniz:

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_exports.cjs
```

`ci.example.yml`, Linux / Windows / macOS üzerinde hafif Python ve JavaScript testlerini çalıştıran hazır şablondur. Model indirmez veya GPU hızını ölçmez.

Depo sahibinin GitHub hesabında Actions açıksa, GitHub web düzenleyicisinde **Add file → Create new file** seçin, dosya adını `.github/workflows/ci.yml` yapın ve `docs/ci.example.yml` içeriğini yapıştırıp kaydedin. Sonuçlar **Actions** sekmesinde görünür. Git ile yüklerken kullanılan erişim anahtarının iş akışı yazma izni de olmalıdır.

Bu depoda şablon varsayılan olarak etkin değildir. Şablonun bulunması tüm donanımlarda gerçek model çıkarımının doğrulandığı anlamına gelmez.
