const test = require('node:test');
const assert = require('node:assert/strict');
const {timecode, wrap, exportText, captionText} = require('../web/app.js');

test('millisecond rounding carries into minutes and hours', () => {
  assert.equal(timecode(59.9996), '00:01:00,000');
  assert.equal(timecode(3599.9996,'.'), '01:00:00.000');
  assert.equal(timecode(-1), '00:00:00,000');
});
test('SRT and VTT retain timestamps and edited Turkish text', () => {
  const rows = [{start:1.25,end:4.75,tr:'Merhaba dünya. İyi günler!'}];
  assert.equal(exportText(rows,'srt'), '1\n00:00:01,250 --> 00:00:04,750\nMerhaba dünya. İyi günler!\n');
  assert.equal(exportText(rows,'vtt'), 'WEBVTT\n\n1\n00:00:01.250 --> 00:00:04.750\nMerhaba dünya. İyi günler!\n');
  rows[0].tr = 'Düzenlenmiş çeviri.';
  assert.equal(exportText(rows,'txt'), 'Düzenlenmiş çeviri.\n');
});
test('caption markup cannot inject cue tags or extra cue blocks', () => {
  assert.equal(captionText('<script>x</script> & test\n\nmetin'), '&lt;script&gt;x&lt;/script&gt; &amp; test\nmetin');
  const output = exportText([{start:0,end:2,tr:'<b>Türkçe</b>\n\n00:00:00 --> 00:00:01'}],'vtt');
  assert.ok(!output.includes('<b>'));
  assert.ok(!output.includes('\n\n00:00:00 -->'));
});
test('wrap preserves Turkish words and never splits a word', () => {
  const text = 'Merakını koru. Her zaman keşfedecek daha çok şey var.';
  assert.equal(wrap(text,20).replace(/\n/g,' '), text);
  assert.ok(wrap(text,20).split('\n').every(line => line.length <= 20));
});
