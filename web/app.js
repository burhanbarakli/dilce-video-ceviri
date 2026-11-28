/* Dilce: local, dependency-free interface. No secrets in browser storage. */
(() => {
  'use strict';
  const timecode = (seconds, separator = ',') => {
    const ms = Math.round(Math.max(0, Number(seconds) || 0) * 1000);
    return `${String(Math.floor(ms / 3600000)).padStart(2, '0')}:${String(Math.floor(ms / 60000) % 60).padStart(2, '0')}:${String(Math.floor(ms / 1000) % 60).padStart(2, '0')}${separator}${String(ms % 1000).padStart(3, '0')}`;
  };
  const shortTime = seconds => timecode(seconds, '.').slice(0, 8);
  const cleanText = text => String(text).replace(/\r\n?/g, '\n').trim();
  const captionText = text => cleanText(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n{2,}/g, '\n');
  function wrap(text, width = 42) {
    const result = [];
    let line = '';
    for (const word of cleanText(text).split(/\s+/)) {
      if (line && (line + ' ' + word).length > width) { result.push(line); line = word; }
      else line += (line ? ' ' : '') + word;
    }
    if (line) result.push(line);
    return result.join('\n');
  }
  function exportText(segments, format) {
    if (format === 'txt') return segments.map(s => cleanText(s.tr)).join('\n\n') + '\n';
    const sep = format === 'vtt' ? '.' : ',';
    return (format === 'vtt' ? 'WEBVTT\n\n' : '') + segments.map((s, i) => `${i + 1}\n${timecode(s.start, sep)} --> ${timecode(s.end, sep)}\n${captionText(wrap(s.tr))}\n`).join('\n');
  }
  const Core = { timecode, shortTime, wrap, exportText, captionText };
  if (typeof module !== 'undefined' && module.exports) module.exports = Core;
  if (typeof document === 'undefined') return;

  const $ = id => document.getElementById(id);
  const state = { file: null, url: null, health: null, segments: [], demo: false, busy: false, dirty: false, jobId: null, pollTimer: null, xhr: null, track: null, active: -1, pollFailures: 0, toastTimer: null, duration: null, cancelRequested: false };
  const DEMO = [
    {start:0,end:4.2,original:'Every great idea starts with a simple question.',tr:'Her büyük fikir, basit bir soruyla başlar.'},
    {start:4.2,end:8.8,original:'What if we could understand each other a little better?',tr:'Birbirimizi biraz daha iyi anlayabilsek nasıl olurdu?'},
    {start:8.8,end:13.4,original:'Language should open doors and bring people together.',tr:'Dil, kapılar açmalı ve insanları bir araya getirmeli.'},
    {start:13.4,end:18.2,original:'With the right words, a new world comes into focus.',tr:'Doğru kelimelerle yeni bir dünya belirginleşir.'},
    {start:18.2,end:23,original:'Keep your curiosity. There is always more to discover.',tr:'Merakını koru. Her zaman keşfedecek daha çok şey var.'}
  ];

  function notify(text, success = false) {
    $('notice').textContent = text;
    $('notice').classList.toggle('success', success);
    $('notice').hidden = !text;
  }
  function toast(text) {
    clearTimeout(state.toastTimer);
    $('toast').textContent = text; $('toast').hidden = false;
    state.toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4500);
  }
  function steps(current) {
    [1,2,3].forEach(n => { $('step' + n).classList.toggle('current', n === current); $('step' + n).classList.toggle('complete', n < current); });
  }
  function setBusy(busy) {
    state.busy = busy;
    for (const id of ['translateButton','chooseButton','changeButton','demoButton','language','style','fileInput','settingsButton']) $(id).disabled = busy;
    $('progressCard').hidden = !busy;
    if (!busy) { $('cancelButton').disabled = false; $('cancelButton').textContent = 'İptal et'; }
  }
  function progress(percent, title, detail) {
    const p = Math.min(100, Math.max(0, percent));
    $('progressFill').style.width = p + '%';
    $('progressTrack').setAttribute('aria-valuenow', String(p));
    $('progressTitle').textContent = title;
    $('progressDetail').textContent = detail || 'Uzun videoların işlenmesi birkaç dakika sürebilir. Bu sekmeyi açık tut.';
  }
  async function health() {
    try {
      const response = await fetch('/api/health', {cache:'no-store', signal:AbortSignal.timeout(5000)});
      if (!response.ok) throw new Error();
      state.health = await response.json();
      $('connectionStatus').textContent = state.health.storageError || (!state.health.ffmpeg ? 'FFmpeg eksik · Kurulum için “Nasıl kullanılır?”' : state.health.modelsReady ? 'Yerel modeller hazır · Ücretsiz · Çevrimdışı çalışır' : 'Modeller eksik · Baslat dosyasıyla ilk kurulumu tamamla');
      $('connectionStatus').classList.toggle('offline', !state.health.ffmpeg || !state.health.modelsReady);
    } catch (_) {
      state.health = null;
      $('connectionStatus').textContent = 'Çeviri için Baslat dosyasını aç · Örnek çalışma kullanılabilir';
      $('connectionStatus').classList.add('offline');
    }
  }
  async function request(path, options = {}) {
    if (!state.health) throw new Error('Yerel program çalışmıyor. Baslat dosyasını açıp bu sayfayı yenile.');
    const response = await fetch(path, {...options, headers:{'X-App-Token':state.health.token, ...(options.headers || {})}, signal:AbortSignal.timeout(path === '/api/settings' ? 45000 : 15000)});
    const data = await response.json();
    if (!response.ok) { const error = new Error(data.error || 'İşlem gerçekleştirilemedi.'); error.status = response.status; throw error; }
    return data;
  }
  const deviceName = value => ({cpu:'CPU',cuda:'NVIDIA GPU',mlx:'Apple GPU'}[value] || value);
  function planText(plan) {
    if (!plan) return '';
    const speech = state.settingsData?.models.find(m => m.id === plan.speech_model)?.label || plan.speech_model;
    return `${speech} (${deviceName(plan.speech)}) · OPUS-MT (${deviceName(plan.translation)})`;
  }
  function selectedSettings() { return {device:$('deviceSelect').value, speech_model:$('speechSelect').value, translation_model:$('translationSelect').value}; }
  function modelNote() {
    const data = state.settingsData;
    if (!data) return;
    const model = data.models.find(m => m.id === $('speechSelect').value);
    const cpu = $('deviceSelect').value === 'cpu';
    const installed = model && (cpu ? model.cpuInstalled : model.installed);
    $('speechModelNote').textContent = model ? `${model.size} · ${installed ? 'Yüklü' : 'Bu cihaz tercihi için indirme gerekiyor'} · ${model.note}` : 'Parakeet v3 kurulumda otomatik indirilir.';
    $('downloadSpeech').hidden = !model || installed || !model.available;
  }
  function showSettingsData(data, preserve = false) {
    const pending = preserve ? selectedSettings() : data.settings;
    state.settingsData = data;
    const hw = data.hardware;
    $('modelStorageNote').textContent = 'Model klasörü: '+data.modelDirectory+' · Harici disk kullanılıyorsa işlem boyunca bağlı kalmalı.';
    $('hardwareSummary').textContent = `${hw.os === 'Darwin' ? 'macOS' : hw.os} · ${hw.cpu} · ${hw.ram_gb} GB RAM${hw.gpus.length ? ' · '+hw.gpus.map(g => `${g.name} (${g.vram_gb} GB)`).join(', ') : ''}. ${hw.note}`;
    $('speechSelect').replaceChildren(new Option('Otomatik · Parakeet v3', 'auto'));
    data.models.forEach(m => { const option = new Option(`${m.label} · ${m.size}${m.installed ? ' · Yüklü' : ''}`, m.id); option.disabled = !m.available; $('speechSelect').append(option); });
    $('deviceSelect').value = pending.device; $('speechSelect').value = pending.speech_model; $('translationSelect').value = pending.translation_model;
    $('engineSummary').textContent = data.error || planText(data.effective);
    modelNote();
  }
  async function openSettings() {
    $('settingsDialog').showModal(); $('saveSettings').disabled = true;
    $('settingsMessage').textContent = 'Donanım ve yüklü modeller kontrol ediliyor…';
    try {
      if (!state.health) await health();
      const data = await request('/api/settings'); showSettingsData(data);
      $('settingsMessage').textContent = data.error || 'Seçiminiz sonraki videoda uygulanır. GPU kurulumu eksikse Windows paketindeki GPU-Kurulum.bat dosyasını açabilirsiniz.';
      $('saveSettings').disabled = false;
    } catch (e) { $('settingsMessage').textContent = e.message; }
  }
  async function saveSettings() {
    $('saveSettings').disabled = true;
    try {
      const data = await request('/api/settings', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(selectedSettings())});
      showSettingsData(data); $('settingsDialog').close(); toast('Cihaz ve model seçimi kaydedildi.');
    } catch (e) { $('settingsMessage').textContent = e.message; }
    finally { $('saveSettings').disabled = false; }
  }
  function installControls(busy) {
    ['deviceSelect','speechSelect','translationSelect','downloadSpeech','saveSettings'].forEach(id => { $(id).disabled = busy; });
    $('cancelInstall').hidden = !busy;
    $('settingsDialog').querySelector('.close-dialog').disabled = busy;
  }
  async function installModel(model, backend) {
    installControls(true); setBusy(true);
    try {
      const data = await request('/api/models/install', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model,backend})});
      state.installJob = data.id; pollInstall();
    } catch (e) { installControls(false); setBusy(false); $('settingsMessage').textContent = e.message; }
  }
  async function pollInstall() {
    try {
      const data = await request(`/api/jobs/${state.installJob}`);
      $('settingsMessage').textContent = data.error || data.stage; progress(data.progress, data.stage);
      if (['done','error','cancelled'].includes(data.status)) {
        state.installJob = null; setBusy(false); installControls(false);
        try { showSettingsData(await request('/api/settings'), true); await health(); }
        catch (e) { $('settingsMessage').textContent += ' '+e.message; }
        return;
      }
    } catch (e) { $('settingsMessage').textContent = 'Bağlantı yeniden deneniyor. '+e.message; }
    setTimeout(pollInstall, 2000);
  }
  function confirmReplace() {
    if (!state.segments.length) return Promise.resolve(true);
    return new Promise(resolve => {
      const dialog = $('replaceDialog');
      const finish = value => { dialog.close(); $('keepCurrent').onclick = null; $('replaceCurrent').onclick = null; dialog.oncancel = null; resolve(value); };
      $('keepCurrent').onclick = () => finish(false);
      $('replaceCurrent').onclick = () => finish(true);
      dialog.oncancel = event => { event.preventDefault(); finish(false); };
      dialog.showModal();
    });
  }
  function clearTrack() {
    if (state.track) {
      for (const cue of Array.from(state.track.cues || [])) state.track.removeCue(cue);
      state.track.mode = 'hidden';
    }
  }
  function refreshTrack() {
    clearTrack();
    if (!state.segments.length || state.demo) return;
    if (!state.track) state.track = $('video').addTextTrack('subtitles', 'Türkçe', 'tr');
    for (const row of state.segments) {
      if (row.end > row.start && row.tr.trim()) state.track.addCue(new VTTCue(row.start, row.end, captionText(wrap(row.tr))));
    }
    state.track.mode = 'showing';
  }
  function resetResults() {
    state.segments = []; state.dirty = false; state.active = -1; state.duration = null;
    clearTrack(); $('subtitleList').replaceChildren(); $('subtitleList').hidden = true;
    $('resultTools').hidden = true; $('emptyResults').hidden = false; $('resultsFooter').hidden = true;
    $('noMatches').hidden = true; $('searchInput').value = '';
    $('resultsMeta').textContent = 'Çeviriden sonra metni burada gözden geçirip düzenleyebilirsin.';
    document.querySelectorAll('.export-button').forEach(b => { b.disabled = true; });
  }
  function revokeMedia() {
    $('video').pause(); $('video').removeAttribute('src'); $('video').load();
    if (state.url) { URL.revokeObjectURL(state.url); state.url = null; }
  }
  async function selectFile(file) {
    if (!file || state.busy) return;
    const ext = (file.name.match(/\.([^.]+)$/) || [,''])[1].toLowerCase();
    if (!['mp4','mov','mkv','webm','avi','m4v','mp3','wav','m4a','ogg','flac'].includes(ext)) return notify('MP4, MOV, MKV, WebM veya MP3 gibi desteklenen bir video/ses dosyası seç.');
    if (!file.size || file.size > 2 * 1024 ** 3) return notify('Dosya boş veya 2 GB sınırını aşıyor. Daha küçük bir dosya seç.');
    if (!await confirmReplace()) return;
    resetResults(); revokeMedia(); notify(''); state.demo = false; state.file = file;
    $('demoScreen').hidden = true; $('dropZone').hidden = true; $('mediaFallback').hidden = true;
    $('video').hidden = false; state.url = URL.createObjectURL(file); $('video').src = state.url;
    $('fileName').textContent = file.name;
    $('fileMeta').textContent = `${(file.size / 1024 ** 2).toLocaleString('tr-TR', {maximumFractionDigits:1})} MB · Yerel dosya`;
    $('previewBadge').textContent = 'Önizleme'; $('changeButton').hidden = false;
    steps(2);
  }
  async function openDemo() {
    if (state.busy || !await confirmReplace()) return;
    resetResults(); revokeMedia(); state.file = null; state.demo = true;
    $('dropZone').hidden = true; $('video').hidden = true; $('mediaFallback').hidden = true; $('demoScreen').hidden = false;
    $('fileName').textContent = 'Birbirimizi anlamak · örnek çalışma';
    $('fileMeta').textContent = 'Hazır örnek metin · Çeviri işlemi çalıştırılmaz';
    $('previewBadge').textContent = 'Örnek · video dosyası içermez'; $('changeButton').hidden = false;
    $('demoCaption').textContent = 'Örnek altyazılar aşağıda. Bir zaman etiketine dokun.';
    state.segments = DEMO.map(row => ({...row})); state.duration = 23;
    renderResults('Örnek çalışma · 5 altyazı · Metinleri düzenleyebilirsin.');
    notify('Bu, hazır metinlerden oluşan bir arayüz örneği. Kendi videonu çevirmek için bir dosya seçip Türkçeye çevir düğmesine bas.', true);
    steps(3);
  }
  function upload(file, jobId) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest(); state.xhr = xhr;
      xhr.open('POST', '/api/jobs'); xhr.timeout = 30 * 60 * 1000;
      const headers = {'X-App-Token':state.health.token, 'X-Filename':encodeURIComponent(file.name), 'X-Language':$('language').value, 'X-Quality':$('style').value, 'X-Job-ID':jobId, 'Content-Type':'application/octet-stream'};
      Object.entries(headers).forEach(([name, value]) => xhr.setRequestHeader(name, value));
      xhr.upload.onprogress = event => { if (event.lengthComputable) progress(Math.round(4 * event.loaded / event.total), 'Video yerel programa aktarılıyor', `%${Math.round(100 * event.loaded / event.total)} · Dosya yalnızca bilgisayarına aktarılır.`); };
      xhr.onload = () => {
        state.xhr = null;
        try { const data = JSON.parse(xhr.responseText); if (xhr.status >= 200 && xhr.status < 300) resolve(data); else reject(new Error(data.error || 'Dosya aktarılamadı.')); }
        catch (_) { reject(new Error('Yerel programdan geçersiz bir yanıt geldi. Programı yeniden başlat.')); }
      };
      xhr.onerror = () => { state.xhr = null; reject(new Error('Yerel programa ulaşılamadı. Baslat dosyasının açık olduğunu kontrol et.')); };
      xhr.ontimeout = () => { state.xhr = null; reject(new Error('Dosya aktarımı zaman aşımına uğradı.')); };
      xhr.onabort = () => { state.xhr = null; reject(new Error('Dosya aktarımı iptal edildi.')); };
      xhr.send(file);
    });
  }
  async function startTranslation() {
    if (state.busy) return;
    if (!state.file) { notify('Önce çevirmek istediğin videoyu seç.'); $('chooseButton').focus(); return; }
    if (!state.health) await health();
    if (state.health?.storageError) { notify(state.health.storageError); return; }
    if (!state.health || !state.health.ffmpeg || !state.health.modelsReady) { notify('Yerel program, FFmpeg ve dil modelleri gerekli. Baslat dosyasını çalıştırıp ilk kurulumu tamamla.'); $('helpDialog').showModal(); return; }
    if (!await confirmReplace()) return;
    resetResults(); notify(''); setBusy(true); steps(2);
    state.cancelRequested = false; state.pollFailures = 0;
    state.jobId = crypto.randomUUID().replace(/-/g,'');
    progress(0, 'Video hazırlanıyor');
    try {
      const data = await upload(state.file, state.jobId);
      state.jobId = data.id;
      if (state.cancelRequested) await request(`/api/jobs/${state.jobId}/cancel`, {method:'POST'});
      poll();
    } catch (error) {
      if (state.cancelRequested) {
        // Keep polling until the server confirms cleanup before accepting a new job.
        try { await request(`/api/jobs/${state.jobId}/cancel`, {method:'POST'}); } catch (_) {}
        poll();
      } else { setBusy(false); notify(error.message); }
    }
  }
  async function poll() {
    if (!state.busy || !state.jobId) return;
    try {
      const data = await request(`/api/jobs/${state.jobId}`);
      state.pollFailures = 0;
      progress(data.progress, state.cancelRequested ? 'İptal ediliyor…' : data.stage, state.cancelRequested ? 'Devam eden yerel adım bitince geçici dosyalar temizlenir.' : undefined);
      if (data.warning) notify(data.warning);
      if (['done','error','cancelled'].includes(data.status)) {
        setBusy(false); state.jobId = null;
        state.segments = data.segments || []; state.duration = data.duration || null;
        if (state.segments.length) {
          state.dirty = true; renderResults(`${state.segments.length} altyazı · ${data.status === 'done' ? 'Çeviri tamamlandı' : 'Kısmi sonuç'}${data.elapsedSeconds ? ' · '+data.elapsedSeconds+' sn' : ''}${data.execution ? ' · '+planText(data.execution) : ''}${data.timing === 'approximate' ? ' · Yaklaşık zamanlama' : ''}`); refreshTrack(); steps(3);
        }
        if (data.status === 'done') {
          if (!data.warning) notify('Türkçe altyazın hazır. Metni kontrol edebilir, düzenleyebilir ve indirebilirsin.', true);
          toast('Çeviri tamamlandı.');
          $('results').scrollIntoView({behavior:'smooth', block:'start'});
        } else notify(data.error || 'İşlem iptal edildi. Tamamlanan satırlar varsa aşağıdan indirebilirsin.');
        return;
      }
    } catch (error) {
      state.pollFailures++;
      if (error.status === 404) {
        setBusy(false); state.jobId = null;
        notify(state.cancelRequested ? 'İşlem iptal edildi.' : error.message); return;
      }
      if (state.pollFailures >= 3) notify('Yerel programa bağlantı kesildi. Programı açık tut; bağlantıyı yeniden deniyoruz. Sayfayı yenileme.');
    }
    state.pollTimer = setTimeout(poll, state.pollFailures ? 4000 : 1200);
  }
  async function cancelJob() {
    if (state.installJob) { $('cancelInstall').click(); return; }
    if (!state.busy || state.cancelRequested) return;
    state.cancelRequested = true; $('cancelButton').disabled = true; $('cancelButton').textContent = 'İptal ediliyor…';
    if (state.xhr) state.xhr.abort();
    progress(Number($('progressTrack').getAttribute('aria-valuenow')), 'İptal ediliyor…', 'Devam eden yerel adım bitince geçici dosyalar temizlenir. Bu biraz sürebilir.');
    try { await request(`/api/jobs/${state.jobId}/cancel`, {method:'POST'}); }
    catch (error) { notify(error.message); $('cancelButton').disabled = false; state.cancelRequested = false; }
  }
  function make(tag, className, text) {
    const el = document.createElement(tag); if (className) el.className = className; if (text !== undefined) el.textContent = text; return el;
  }
  function renderResults(meta) {
    $('emptyResults').hidden = true; $('resultTools').hidden = false; $('subtitleList').hidden = false; $('resultsFooter').hidden = false;
    $('resultsMeta').textContent = meta;
    document.querySelectorAll('.export-button').forEach(b => { b.disabled = false; });
    const fragment = document.createDocumentFragment();
    state.segments.forEach((row, index) => {
      const article = make('article', 'subtitle-row'); article.dataset.index = index;
      const side = make('div', 'cue-side'); side.append(make('span','cue-index',`ALTYAZI ${String(index + 1).padStart(2,'0')}`));
      const seek = make('button','cue-time',`${shortTime(row.start)} – ${shortTime(row.end)}`);
      seek.title = 'Videoda bu ana git'; seek.setAttribute('aria-label', `${index + 1}. altyazının başlangıcına git: ${shortTime(row.start)}`);
      seek.onclick = () => { if (state.demo) { $('demoCaption').textContent = row.tr; highlight(index); } else { $('video').currentTime = row.start; $('video').focus(); } };
      side.append(seek);
      const timing = make('details','timing-details'); timing.append(make('summary',null,'Zamanı düzenle'));
      const fields = make('div','timing-inputs');
      [['Başlangıç','start'],['Bitiş','end']].forEach(([name,prop]) => {
        const label = make('label',null,name); const input = make('input'); input.type = 'number'; input.min = '0'; input.step = '0.1'; input.value = row[prop]; input.setAttribute('aria-label', `${index + 1}. altyazı ${name.toLocaleLowerCase('tr-TR')} saniyesi`);
        input.onchange = () => {
          const value = Number(input.value);
          if (!input.value || !Number.isFinite(value) || value < 0 || (prop === 'start' && value >= row.end) || (prop === 'end' && value <= row.start) || (state.duration && value > state.duration + 0.01)) { input.value = row[prop]; toast('Başlangıç bitişten önce ve video süresi içinde olmalı.'); return; }
          row[prop] = Math.round(value * 1000) / 1000; state.dirty = true; seek.textContent = `${shortTime(row.start)} – ${shortTime(row.end)}`; refreshTrack();
        };
        label.append(input); fields.append(label);
      });
      timing.append(fields); side.append(timing);
      const content = make('div','cue-content'); const original = make('p','original-text',row.original); original.hidden = !$('showOriginal').checked;
      const translation = make('textarea','translation-text'); translation.value = row.tr; translation.rows = 2; translation.spellcheck = true; translation.lang = 'tr'; translation.setAttribute('aria-label',`${index + 1}. altyazı Türkçe çevirisi`);
      translation.oninput = () => { row.tr = translation.value; state.dirty = true; refreshTrack(); if (state.demo && state.active === index) $('demoCaption').textContent = row.tr; };
      content.append(original, translation); article.append(side, content); fragment.append(article);
    });
    $('subtitleList').replaceChildren(fragment); applySearch();
  }
  function highlight(index) {
    if (state.active === index) return;
    if (state.active >= 0) $('subtitleList').querySelector(`[data-index="${state.active}"]`)?.classList.remove('active');
    state.active = index;
    if (index >= 0) $('subtitleList').querySelector(`[data-index="${index}"]`)?.classList.add('active');
  }
  function applySearch() {
    const query = $('searchInput').value.trim().toLocaleLowerCase('tr-TR'); let count = 0;
    $('subtitleList').querySelectorAll('.subtitle-row').forEach(el => { const row = state.segments[Number(el.dataset.index)]; const visible = !query || `${row.original} ${row.tr}`.toLocaleLowerCase('tr-TR').includes(query); el.hidden = !visible; if (visible) count++; });
    $('noMatches').hidden = count > 0 || !state.segments.length;
  }
  function download(format) {
    if (!state.segments.length) return;
    if (state.segments.some(row => !row.tr.trim())) { notify('İndirmeden önce boş kalan Türkçe altyazı satırını doldur.'); return; }
    const sorted = state.segments.slice().sort((a,b) => a.start - b.start);
    const mime = format === 'vtt' ? 'text/vtt;charset=utf-8' : 'text/plain;charset=utf-8';
    const blob = new Blob([format === 'vtt' ? '' : '\uFEFF', exportText(sorted,format)], {type:mime});
    const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url;
    const base = (state.file?.name || 'dilce-ornek').replace(/\.[^.]+$/,'').replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').slice(0,150);
    a.download = `${base}.tr.${format}`; a.click(); setTimeout(() => URL.revokeObjectURL(url), 3000); state.dirty = false;
    toast(`${format.toUpperCase()} dosyan indirildi.`);
  }
  $('chooseButton').onclick = $('changeButton').onclick = () => { $('fileInput').value = ''; $('fileInput').click(); };
  $('settingsButton').onclick = openSettings;
  $('saveSettings').onclick = saveSettings;
  ['deviceSelect','speechSelect','translationSelect'].forEach(id => { $(id).onchange = modelNote; });
  $('downloadSpeech').onclick = () => {
    const model = $('speechSelect').value;
    installModel(model, 'onnx-int8');
  };
  $('cancelInstall').onclick = () => request(`/api/jobs/${state.installJob}/cancel`, {method:'POST'}).catch(e => { $('settingsMessage').textContent = e.message; });
  $('settingsDialog').addEventListener('cancel', e => { if (state.installJob) e.preventDefault(); });
  $('fileInput').onchange = () => selectFile($('fileInput').files[0]);
  const drop = $('screen');
  ['dragenter','dragover'].forEach(name => drop.addEventListener(name, event => { event.preventDefault(); if (!state.busy) $('dropZone').classList.add('dragging'); }));
  ['dragleave','drop'].forEach(name => drop.addEventListener(name, event => { event.preventDefault(); $('dropZone').classList.remove('dragging'); }));
  drop.addEventListener('drop', event => { if (!state.busy) selectFile(event.dataTransfer.files[0]); });
  window.addEventListener('dragover', event => event.preventDefault());
  window.addEventListener('drop', event => event.preventDefault());
  $('video').onerror = () => { if (!state.file) return; $('video').hidden = true; $('mediaFallback').hidden = false; $('previewBadge').textContent = 'Önizleme desteklenmiyor'; };
  $('video').onloadedmetadata = () => { const d = $('video').duration; if (Number.isFinite(d)) { state.duration = d; $('fileMeta').textContent += ` · ${shortTime(d)}`; } };
  $('video').ontimeupdate = () => { const t = $('video').currentTime; highlight(state.segments.findIndex(row => t >= row.start && t < row.end)); };
  $('translateButton').onclick = startTranslation; $('cancelButton').onclick = cancelJob; $('demoButton').onclick = openDemo;
  $('helpButton').onclick = () => $('helpDialog').showModal(); $('privacyButton').onclick = () => $('privacyDialog').showModal();
  document.querySelectorAll('.close-dialog').forEach(button => { button.onclick = () => button.closest('dialog').close(); });
  document.querySelectorAll('.export-button').forEach(button => { button.onclick = () => download(button.dataset.format); });
  $('showOriginal').onchange = () => { document.querySelectorAll('.original-text').forEach(el => { el.hidden = !$('showOriginal').checked; }); };
  $('searchInput').oninput = applySearch;
  $('copyButton').onclick = async () => { try { await navigator.clipboard.writeText(exportText(state.segments,'txt')); toast('Türkçe metin kopyalandı.'); } catch (_) { toast('Kopyalama izni yok. Metin düğmesiyle TXT dosyası indirebilirsin.'); } };
  window.addEventListener('beforeunload', event => { if (state.busy || state.dirty) { event.preventDefault(); event.returnValue = ''; } });
  health();
})();
