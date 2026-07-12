# PII Shield — Yerel, Geri Alınabilir PII Anonimleştirici

> Hassas verileri yapay zekâ (AI) servislerine göndermeden önce anonimleştiren,
> AI yanıtını geri aldığınızda orijinal verileri geri yükleyen yerel bir masaüstü uygulaması.

## Portfolio snapshot

- **Problem:** AI destekli iş akışlarında TCKN, IBAN, telefon, e-posta ve kart
  verisinin kurum dışına çıkma riskini azaltmak.
- **Solution:** Tamamen yerel çalışan, bellek içi vault kullanan ve anonimleştirme
  işlemini geri alabilen masaüstü uygulaması.
- **Engineering:** Biçime özel CSV/JSON/XLSX işleme, Türkçe ve İngilizce NER,
  deterministik doğrulayıcılar ve round-trip testleri.
- **Business value:** Banka ve benzeri regüle ortamlarda üretken yapay zekâdan
  yararlanırken veri minimizasyonu ve insan denetimini desteklemek.

## Nedir bu?

PII Shield, banka ortamı gibi kısıtlı makinelerde çalışmak üzere tasarlanmış,
tamamen yerel bir PII (Kişisel Tanımlanabilir Bilgi) anonimleştiricidir.
İki çalışma modu vardır:

1. **Serbest metin akışı:** Hassas metni yapıştırın → uygulama kişi isimleri,
   TCKN, IBAN, telefon, e-posta, kredi kartı gibi PII'leri `[PERSON_f5e4]`
   benzeri opak yer tutucularla değiştirir → anonim metni kopyalayıp AI'ye
   gönderin → AI yanıtını geri yapıştırın → uygulama tüm yer tutucuları
   orijinal değerleriyle geri yükler.

2. **Dosya akışı:** CSV / JSON / XLSX dosyası yükleyin → anonim dosya oluşsun
   → dış AI iş akışınızda kullanın → AI çıktısını geri yükleyin → orijinal
   değerler yerine konur, eşleşmeyen token'lar raporlanır.

**Eşleme tablosu (Vault) ASLA makineden çıkmaz.** Oturum boyunca yalnızca
bellekte (RAM) tutulur; uygulama kapatıldığında silinir.

## Özellikler

- **Serbest metin akışı:** Hassas metin → anonim yer tutucular (`[PERSON_f5e4]` gibi) → AI'ye gönder → geri yapıştır → otomatik geri yükleme.
- **Dosya akışı:** CSV / JSON / XLSX dosyası → anonim dosya → dış AI iş akışınız → geri dosya → otomatik geri yükleme.
- **Türkçe PII desteği:** TCKN (MOD10 doğrulamalı), IBAN-TR (ISO 7064 mod-97), TR telefon, e-posta, kredi kartı (Luhn), IP.
- **Türkçe + İngilizce NER:** spaCy `tr_core_news_lg` + `en_core_web_sm` ile kişi/kuruluş/konum tanıma.
- **Oturum bazlı ephemeral vault:** Eşleme tablosu yalnızca bellekte; uygulama kapandığında silinir.
- **Eşleşmeyen yer tutucu paneli:** AI bir token'ı değiştirir veya bozarsa, uygulama sizi uyarır ve listeler.
- **Anahtar/kolon başlıkları ANONİMİZE EDİLMEZ:** Yalnızca hücre değerleri anonimleştirilir.
- **5 MB dosya sınırı:** Büyük dosyalar için "parçalara bölün" uyarısı verilir.
- **Formül hücreleri Excel'de korunur:** Formül içeren hücreler anonimleştirilmez.
- **Çoklu sheet desteği:** Excel dosyalarında tüm sayfalar işlenir.

## Hızlı Başlangıç (Geliştirici)

```bash
uv sync
uv run pytest                                  # 47 test, hepsi geçmeli
$env:PYTHONPATH = "."; uv run python -m pii_shield.gui    # GUI'yi çalıştır
```

Tüm smoke testleri:

```bash
$env:PYTHONPATH = "."
uv run python scripts/p0_smoke1_recognizers.py
uv run python scripts/p0_smoke2_ner_gate.py
uv run python scripts/p2_smoke_gui.py
uv run python scripts/p3_smoke_fileio.py
uv run python scripts/p4_smoke_xlsx.py
```

## Uygulamayı Paketleme (Windows .exe)

```bash
uv run pyinstaller pii_shield.spec --noconfirm
```

Çıktı: `dist/pii_shield/pii_shield.exe`

Notlar:
- Paket boyutu yaklaşık **200 MB** (`tr_core_news_lg` spaCy modeli dahil; `en_core_web_sm` kullanılarak ~370 MB tasarruf sağlandı).
- Antivirüs **false positive** riski — onedir yapısı onefile'a göre daha az tetiklenir.
  Banka makinesinde AV istisnası eklenmesi gerekebilir.
- Hedef makinede **VC++ Redistributable** (Visual C++ 2015–2022) kurulu olmalıdır.
- `runtime_hook.py`, spaCy'nin kendi iç veri dosyaları (vocab, stop words vb.) için yol yönlendirmesi yapar. Model paketinin (`tr_core_news_lg`) kendisi `importlib` ile yüklenir, bu yüzden hook Model paketi için gerekli değildir — yalnızca spaCy iç verileri için defensive amaçlıdır.
  Eğer `.exe` açıldığında model yüklenemezse, bu dosyanın proje kökünde olduğundan ve
  `pii_shield.spec` içinde `runtime_hooks` satırında referans verildiğinden emin olun.

## Güvenlik Uyarıları ve Sınırlar

### Vault / Bellek
- Vault **ephemeral** (geçici): Eşleme tablosu yalnızca RAM'de tutulur, uygulama
  kapatıldığında `Vault.clear()` ile üzerine yazılıp silinir.
- **Swap/pagefile riski:** Windows, bellek yetersiz kaldığında RAM içeriğini diske
  (pagefile.sys) yazabilir. Hassas verilerin pagefile'a sızmasını önlemek için
  Windows pagefile'ı devre dışı bırakmanız veya uygulama sonrası pagefile'ı
  temizlemeniz önerilir.
- **Eşleme tablosu ASLA diske yazılmaz.** v1'de şifreli export özelliği yoktur
  (ephemeral garantiyi bozacağı için bilinçli olarak çıkarılmıştır).

### NER (Named Entity Recognition) Sınırları
- spaCy `tr_core_news_lg` modelinin F1 skoru yaklaşık **0.889**'dir. Bu,
  **yapısal olmayan kişi ve kuruluş isimlerinin yaklaşık %11'inin kaçabileceği**
  anlamına gelir. Manuel inceleme paneline (GUI'de "Eşleşmeyenler" sekmesi)
  mutlaka göz atın.
- **Türkçe ORG NER zayıf:** Örneğin "İş Bankası" model tarafından `WORK_OF_ART`
  olarak etiketlenir, `ORG` olarak değil. Regex ile yakalanan yapısal PII
  (TCKN, IBAN, telefon, e-posta, kredi kartı) çok daha güvenilirdir.
- **Boşluklu TR telefon:** `0530 123 45 67` gibi boşluklu yazılan numaralar
  NER tarafından `DATE_TIME` + `LOCATION` olarak bölünebilir ve `PHONE` olarak
  yakalanamaz. Mümkünse telefon numaralarını bitişik yazın.

### AI Kaynaklı Riskler
- **Token değişimi/silinmesi:** AI, `[PERSON_f5e4]` gibi bir token'ı değiştirir
  veya silerse, geri yükleme başarısız olur. Eşleşmeyen token'lar GUI'de
  raporlanır. AI prompt template'ini kullanmanız (GUI > "Prompt Şablonu")
  token'ların korunma olasılığını artırır. Opak `[TYPE_hex]` token'lar genelde
  AI tarafından korunur.
- Bu yaklaşım **çeviri, açıklama, formatlama, soru-cevap** görevleri için
  uygundur. **Özetleme** görevlerinde bahsi geçen kişiler AI tarafından
  çıkarılabileceğinden token'lar tamamen kaybolabilir.

### Dosya İşleme Sınırları
- **5 MB üst sınır:** Daha büyük dosyalar kabul edilmez; "parçalara bölün" uyarısı
  alırsınız.
- **dtype kaybı:** Anonimleştirilmiş CSV/Excel hücreleri string olur (token string
  olarak yazılır). AI döngüsünden sonra sayısal kolonlar otomatik olarak eski
  tiplerine geri dönmez — tüm değerler string kalır.
- **Excel formül hücreleri anonimleştirilmez.** Formül içinde PII varsa sızar
  (nadir bir durumdur).
- **Kolon başlıkları / JSON anahtarları anonimleştirilmez.** Yalnızca hücre
  değerleri ve JSON value'ları işlenir.

### Diğer
- **Antivirüs false positive:** Paketlenmiş `.exe`, özellikle onefile modunda
  AV yazılımları tarafından yanlışlıkla zararlı olarak işaretlenebilir. onedir
  modu bu riski azaltır. Hedef makinede istisna eklenmesi gerekebilir.
- **VC++ Redistributable:** Paketlenmiş uygulamanın çalışması için hedef makinede
  Visual C++ 2015–2022 Redistributable kurulu olmalıdır.
- **Paket boyutu ~200 MB:** spaCy `tr_core_news_lg` modeli (~300 MB) ve
  diğer bağımlılıklar dahildir.
- **Python sürüm kısıtı:** Presidio bağımlılığı nedeniyle Python ≥3.12, <3.14
  gereklidir. Python 3.13+ şu anda desteklenmez.

## Mimari

```
pii_shield/
  core/               # P1 — kilitli dosyalar (oracle onayı olmadan değiştirilmemeli)
    engine.py         # Anonymizer sınıfı: anonymize(text, vault) / deanonymize(text, vault)
    vault.py          # Bellek içi çift yönlü token<->değer eşleme tablosu
    tokens.py         # Token formatı ([TYPE_hex]), tolerant_pattern, bulma regex'i
    recognizers.py    # TR tanıyıcılar: TCKN, IBAN-TR, TR telefon
    prompt.py         # AI prompt şablonu
  fileio/             # P3–P4 — format modülleri
    __init__.py       # anonymize_file / deanonymize_file dağıtıcıları
    _common.py        # Ortak yardımcılar (5MB sınır kontrolü)
    csv_handler.py    # CSV anonimleştirme (DictReader/Writer)
    json_handler.py   # JSON anonimleştirme (rekürsif walk)
    excel_handler.py  # XLSX anonimleştirme (openpyxl, hücre bazlı)
  gui.py              # P2 — Tkinter GUI (ana pencere, iki panel, menü)
tests/                # 47 test (P1 birim + P3 fileio + P4 excel)
scripts/              # Smoke testleri (p0_smoke1, p0_smoke2, p2_smoke_gui, p3_smoke_fileio, p4_smoke_xlsx)
```

**Veri akışı:**
1. Girdi (metin/CSV/JSON/XLSX) → Presidio analiz → PII span'leri tespit edilir.
2. `engine.anonymize()` → her PII span'i `[TYPE_hex]` token'ı ile değiştirilir,
   eşleme Vault'a yazılır.
3. Kullanıcı anonim metni/dosyayı AI'ye gönderir → AI yanıtını geri alır.
4. `engine.deanonymize()` → `tolerant_pattern` regex ile token'lar bulunur,
   Vault'tan karşılıkları aranır → metin geri yüklenir → eşleşmeyen token'lar
   raporlanır.

**Anonimleştirme yönü:** Format spesifiktir (CSV DictReader, JSON rekürsif walk, Excel openpyxl hücre walk).
**Geri alma yönü:** CSV/JSON/TXT için format-bağımsız metin seviyesinde; XLSX için hücre seviyesinde.

## Testler

```bash
uv run pytest                # 47 tests: P1 birim (engine, tokens, vault, recognizers, deanonymize robustness) + P3 fileio + P4 excel
```

47 testin tamamı geçmelidir. Testler şunları kapsar:
- TCKN MOD10 doğrulama, IBAN mod-97, telefon regex'leri
- Anonimleştirme + geri alma gidiş-dönüş (round-trip) aslına uygunluğu
- Eşleşmeyen token raporlaması
- Kısmi hex eşleşme (token sınır koruması)
- Regex özel karakterli değerler
- Bitişik PII span'leri
- CSV/JSON/Excel format testleri
- Büyük dosya reddi (5MB sınır)
- Formül hücre atlama

Smoke testleri:

```bash
$env:PYTHONPATH = "."
uv run python scripts/p0_smoke1_recognizers.py   # TR tanıyıcı çalışıyor mu?
uv run python scripts/p0_smoke2_ner_gate.py      # spaCy TR NER çalışıyor mu?
uv run python scripts/p2_smoke_gui.py            # GUI widget round-trip
uv run python scripts/p3_smoke_fileio.py         # CSV/JSON dosya işlemleri
uv run python scripts/p4_smoke_xlsx.py           # Excel dosya işlemleri
```

## Kararlar ve Geçmiş

Proje **P0–P5** aşamalarıyla geliştirilmiştir. Her aşama oracle kod incelemesinden
geçmiştir. Tam tasarım geçmişi ve kararlar için `.slim/deepwork/pii-anonymizer.md`
dosyasına bakın.

Öne çıkan kararlar:
- **Token formatı:** `[TYPE_hex]` — hex = `secrets.token_hex(2)` (4 hex karakter).
  Her farklı değer için rastgele; indeks değil → token'dan count sızıntısı olmaz.
- **Vault:** Bellek içi, çift yönlü, ephemeral. `Vault.clear()` üzerine yazıp siler.
- **GUI:** Tkinter (stdlib) — banka makinesinde ek kurulum gerektirmez, PyInstaller
  ile paketlemesi kolay.
- **Presidio built-in `encrypt` operatörü KULLANILMAMIŞTIR** — değişken uzunluklu
  base64 blob'ları üretir, AI tarafından bozulabilir.
- **PDF desteği yok** — PDF→metin dönüşümü kayıplıdır, gidiş-dönüş garanti
  edilemez.
- **CLI yok** — v1 için GUI yeterlidir.
- **Dosya I/O:** Her format modülü tek bir fonksiyon sunar, ABC/base class yok
  (oracle'ın YAGNI kısıtı).

## Known Issues / Future Work

- **Türkçe ORG NER tuning:** Model eğitimi veya özel pattern tanıyıcı ile
  kuruluş ismi yakalama oranı artırılabilir.
- **Boşluklu telefon deseni:** `0530 123 45 67` formatı yakalanamıyor.
- **Python 3.13+ desteği:** Presidio `<3.14` kısıtı nedeniyle şu anda yok.
- **Batch dosya işleme:** v1'de tek dosya; gelecekte toplu işleme eklenebilir.
- **Paket boyutu küçültme:** `tr_core_news_lg` → `md`/`sm` geçişi (NER F1 düşer
  ama paket ~400MB'den ~200MB'ye iner). `en_core_web_sm` zaten kullanılıyor.
- **Şifreli vault export:** v1'de bilinçli olarak çıkarıldı (ephemeral garantiyi
  bozuyor). Gelecekte isteğe bağlı olarak eklenebilir.

---

## For maintainers (English)

### Architecture decisions (locked by oracle review)
- **Token format:** `[TYPE_hex]` where hex = `secrets.token_hex(2)` (4 hex chars,
  random per distinct value). NOT an index → no count leak.
- **Anonymize direction:** Format-specific (CSV DictReader, JSON json.load walk,
  Excel openpyxl walk).
- **Deanonymize direction:** Format-agnostic text-level for csv/json/txt (regex
  tolerant_pattern → vault lookup → unmatched reporting); cell-level for xlsx.
- **Engine API (P1-locked, do NOT modify without re-review):**
  - `Anonymizer.anonymize(text, vault) -> AnonymizeResult(text, replaced, entities)`
  - `Anonymizer.deanonymize(text, vault) -> DeanonymizeResult(text, replaced, unmatched)`
  - `Vault` class: in-memory bi-directional token<->value mapping; `.clear()`
    overwrites then clears.
- **Files that are LOCKED (require new oracle review to modify):**
  - `pii_shield/{tokens.py, vault.py, recognizers.py, engine.py, prompt.py}`
- **Files that are GUI-stable (designer-driven changes only):**
  - `pii_shield/gui.py`
- **File I/O pattern:** Each format-specific module exposes one function; no ABC
  or base class (oracle's YAGNI constraint).

### Re-package checklist (after spaCy / Presidio version bump)
1. `uv sync` then `uv run pytest` (all 47 pass).
2. Run all smoke scripts (`scripts/p*_smoke*.py`) with `PYTHONPATH=.`.
3. `uv run pyinstaller pii_shield.spec --noconfirm`.
4. Manually launch `dist/pii_shield/pii_shield.exe`, paste sample TR text with
   TCKN, verify model loads (status label updates), verify round-trip.
5. If model load fails in the .exe, the runtime hook didn't redirect spaCy data
   path — verify `runtime_hook.py` is in the project root and referenced in
   `pii_shield.spec`.

### Reducing package size (future)
- Re-bundle `tr_core_news_lg` using trf→lg→md→sm trade-off (NER F1 drops but
  bundle shrinks from ~400MB to ~200MB).
- Consider `presidio-analyzer` slim build (already excludes en_core_web_lg in
  favor of `en_core_web_sm`).

### License
TBD — internal tool, not for distribution.
