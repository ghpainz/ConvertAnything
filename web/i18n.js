// Metinler. Varsayılan dil İngilizce; seçim tarayıcıda saklanır.
const T = {
  en: {
    title: 'ConvertAnything, file converter', src: 'Source format', dst: 'Target format', dstHint: 'Target format. Press Enter for the full list', all: 'All formats', quality: 'Quality',
    high: 'Best', balanced: 'Balanced', small: 'Small', files: 'Files', kinds: 'File type', add: 'Add files', motion: 'Animations', motionOn: 'Animations on', motionOff: 'Animations off', langTo: 'Türkçeye geç',
    choose: 'Choose or drop files', convert: 'Convert', convertN: n => `Convert ${n} files`, stop: 'Stop', dl: 'Download', dlAll: 'Download all', dlOne: n => `Download ${n}`,
    letGo: 'Let it go', converting: 'Converting', ofFiles: (a, b) => `${a} of ${b} files`, adding: n => n > 1 ? `Adding ${n} files` : 'Adding file', ready: n => n > 1 ? `${n} files ready` : 'Your file is ready', failed: 'Conversion failed', trouble: n => n > 1 ? `${n} files had a problem` : '1 file had a problem',
    up: p => `Adding, ${p}%`, check: 'Checking', queued: 'Waiting', running: p => `Converting, ${p}%`, pct: p => `${p}%`, pages: n => n > 1 ? `${n} pages` : '1 page', sec: 's', change: f => `Target ${f}, change`, remove: 'Remove', retry: 'Try again',
    none: 'No conversions available for this file.', offline: 'Cannot reach the server. Is the program running?', offlineShort: 'Cannot reach the server', lost: 'Lost connection to the server.', noReply: 'The server did not respond.', other: 'Other',
    video: 'Video', audio: 'Audio', image: 'Image', document: 'Docs', data: 'Data', subtitle: 'Subs', archive: 'Archive', font: 'Font', anim: 'Animated',
    g_document: 'Document', g_data: 'Tables and data', g_subtitle: 'Subtitles',
  },
  tr: {
    title: 'ConvertAnything, dosya dönüştürücü', src: 'Kaynak format', dst: 'Hedef format', dstHint: 'Hedef format. Tüm liste için Enter', all: 'Tüm formatlar', quality: 'Kalite',
    high: 'En iyi', balanced: 'Dengeli', small: 'Küçük', files: 'Dosyalar', kinds: 'Dosya türü', add: 'Dosya ekle', motion: 'Animasyonlar', motionOn: 'Animasyonlar açık', motionOff: 'Animasyonlar kapalı', langTo: 'Switch to English',
    choose: 'Dosya seç ya da bırak', convert: 'Dönüştür', convertN: n => `${n} dosyayı dönüştür`, stop: 'Durdur', dl: 'İndir', dlAll: 'Hepsini indir', dlOne: n => `${n} dosyasını indir`,
    letGo: 'Bırak gitsin', converting: 'Dönüştürülüyor', ofFiles: (a, b) => `${a}/${b} dosya`, adding: n => n > 1 ? `${n} dosya ekleniyor` : 'Dosya ekleniyor', ready: n => n > 1 ? `${n} dosya hazır` : 'Dosyan hazır', failed: 'Dönüştürülemedi', trouble: n => `${n} dosyada sorun var`,
    up: p => `Ekleniyor, %${p}`, check: 'İnceleniyor', queued: 'Sırada', running: p => `Dönüştürülüyor, %${p}`, pct: p => `%${p}`, pages: n => `${n} sayfa`, sec: 'sn', change: f => `Hedef ${f}, değiştir`, remove: 'Listeden kaldır', retry: 'Tekrar dene',
    none: 'Bu dosya için dönüşüm yok.', offline: 'Sunucuya ulaşılamadı. Program açık mı?', offlineShort: 'Sunucuya ulaşılamadı', lost: 'Sunucuyla bağlantı koptu.', noReply: 'Sunucudan yanıt alınamadı.', other: 'Diğer',
    video: 'Video', audio: 'Ses', image: 'Görsel', document: 'Belge', data: 'Tablo', subtitle: 'Altyazı', archive: 'Arşiv', font: 'Font', anim: 'Hareketli',
    g_document: 'Belge', g_data: 'Tablo ve veri', g_subtitle: 'Altyazı',
  },
};
export const lang = { now: localStorage.getItem('ca-lang') === 'tr' ? 'tr' : 'en' };
export const t = (k, ...a) => { const v = T[lang.now][k]; return typeof v === 'function' ? v(...a) : v; };
export const group = k => T[lang.now][`g_${k}`] || t(k);
// Hata: arayüz anahtarı ya da sunucudan gelen {tr, en}
export const say = e => !e ? '' : typeof e === 'string' ? t(e) || e : e[lang.now];
export function setLang(l) { lang.now = l; localStorage.setItem('ca-lang', l); applyStatic(); }
export function applyStatic() {
  document.documentElement.lang = lang.now;
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t);
  for (const el of document.querySelectorAll('[data-a]')) el.setAttribute('aria-label', t(el.dataset.a));
}
