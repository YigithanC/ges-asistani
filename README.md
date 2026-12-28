# ☀️ GES Boyutlandırma Asistanı

Büyük dil modeli (LLM) ve Prompt Engineering teknikleriyle geliştirilmiş, çatı/arazi güneş enerjisi
santrali (GES) için **ön boyutlandırma ve fizibilite** yapan web uygulaması.

> Dönem projesi: Büyük Dil Modelleri ve Prompt Engineering
>
> 📄 **Proje raporu:** [`report/rapor.pdf`](report/rapor.pdf) · Promptlar: [`prompts/`](prompts) ·
> Test sonuçları: [`eval/sonuclar/ozet.md`](eval/sonuclar/ozet.md)

## Problem

Güneş paneli kurdurmak isteyen bir ev veya işyeri sahibi; kaç panel gerektiğini, kendi şehrinde ne kadar
üretim olacağını, maliyeti ve geri ödeme süresini ancak bir firmadan keşif ve teklif aldıktan sonra öğrenebiliyor.
Bu uygulama, kullanıcının **kendi cümleleriyle** yazdığı talepten ("Konya'da evim var, faturam ayda 1800 TL,
çatım güneye bakıyor") bu ön hesabı birkaç saniyede çıkarır ve hesabın her adımını şeffaf biçimde gösterir.

## Mimari: 3 adımlı Prompt Chaining

```
Kullanıcı metni
  │
  ▼  Adım 1: ÇIKARIM        Structured Output (Pydantic şeması) + Role + Few-shot
  │  {"sehir": "Konya", "aylik_fatura_tl": 1800, "cati_yonu": "guney", ...}
  │
  ├─ konu dışı mı?     → nazik ret
  ├─ şehir/tüketim yok → kullanıcıya soru sor (sohbet devam eder)
  ▼
  Adım 2: HESAP             Tool Calling: model araçları çağırır, sayıları Python hesaplar
  │  yillik_tuketim_hesapla → sehir_gunes_verisi → sistem_boyutlandir → finansal_analiz
  ▼
  Adım 3: RAPOR             Role + biçim örneği + "yalnızca verilen sayıları kullan" kuralı
     Markdown rapor (Özet / Sistem / Ekonomi / Varsayımlar ve Uyarılar)
```

**Temel tasarım kararı:** LLM hiçbir sayıyı kendisi hesaplamaz. Dil modelleri aritmetikte hata yapabilir ve sayı
uydurabilir; bu yüzden model yalnızca *hangi aracı hangi argümanla çağıracağına* karar verir, hesabı deterministik
ve birim testli Python fonksiyonları yapar. Rapor aşamasında da rapordaki her sayının araç çıktılarında karşılığı
olup olmadığı otomatik olarak denetlenir.

## Kullanılan Prompt Engineering teknikleri

| Teknik | Nerede | Dosya |
|---|---|---|
| **Zero-shot** | Çıkarım v1 (rol, kural, örnek yok) | `prompts/cikarim/v1.md` |
| **Role Prompting** | Her aşamanın sistem promptu bir rol tanımlar | `prompts/*/v2.md`, `prompts/hesap/v1.md` |
| **Few-shot** | Çıkarım v3 (3 çözülmüş örnek), rapor v2 (biçim örneği) | `prompts/cikarim/v3.md`, `prompts/rapor/v2.md` |
| **Structured Output** | Çıkarım çıktısı Pydantic şemasıyla API düzeyinde zorlanır | `ges/schemas.py` |
| **Tool Calling** | 4 hesap aracı, döngü elle yönetilir ve her çağrı kaydedilir | `ges/tools.py`, `ges/pipeline.py` |
| **Prompt Chaining** | Çıkarım → hesap → rapor | `ges/pipeline.py` |

Prompt injection'a karşı: kullanıcı metni `<<< >>>` sınırlayıcıları içinde "veri" olarak verilir, sistem promptunda
metindeki talimatların uygulanmaması kuralı vardır ve kritik eksik bilgi kontrolü modelden bağımsız olarak kodda da yapılır.

## Kurulum

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # sonra .env içine GEMINI_API_KEY yazın
```

API anahtarı ücretsizdir: <https://aistudio.google.com/apikey>. Model `.env` içindeki `GEMINI_MODEL` ile değiştirilebilir
(varsayılan `gemini-3.5-flash-lite`).

### Anahtarsız deneme

Model cevapları `.cache/` klasöründe repoyla birlikte gelir, bu yüzden API anahtarı olmadan da şunlar çalışır:

- **Arayüz, demo modunda:** `streamlit run app.py` ile açılır. Üç örnek talep düğmesi, varsayılan ayarlarla tüm
  zinciri (çıkarım JSON'u, araç çağrıları, rapor, grafik) önbellekten gösterir. Önbellekte olmayan bir metin veya
  değiştirilmiş ayarlar için anahtar gerekir; arayüz bunu söyler.
- **Değerlendirme:** `python -m eval.run_eval` tüm sonuçları birebir yeniden üretir.
- **Birim testleri:** `python -m pytest`.

Örneklerin önbelleği `python -m ges.ornekler` ile (anahtarla) yeniden üretilir.

## Çalıştırma

```powershell
streamlit run app.py                 # web arayüzü
python -m pytest                     # birim testleri (API anahtarı gerekmez)
python -m eval.run_eval              # prompt sürümlerinin senaryolar üzerinde ölçülmesi
```

Arayüzde kenar çubuğundan ekonomik varsayımlar ve her aşamanın prompt sürümü değiştirilebilir. Her cevabın altında
çıkarılan JSON, modelin yaptığı araç çağrıları (argümanlar + sonuçlar) ve kullanılan promptlar görülebilir.

## Test ve değerlendirme

26 senaryo iki gruba ayrılmıştır:

- **Geliştirme seti** (`eval/senaryolar.json`, 16): normal talepler, ilçe→il dönüşümü, yazıyla yazılmış sayılar,
  dönüm→m², listede olmayan şehir, kuzey çatı, çatı alanının yetmemesi, eksik bilgi, konu dışı istek, doğrudan ve
  dolaylı prompt injection. Promptlar bu senaryolardaki hatalara bakılarak geliştirildi.
- **Ek set / held-out** (`eval/senaryolar_ek.json`, 10): v3 yazıldıktan sonra eklendi, prompt ayarında hiç
  kullanılmadı. Promptların geliştirme setine aşırı uyum sağlayıp sağlamadığını (overfitting) gösterir.

Her aşama ayrı ölçülür; bir aşamanın hatası diğerinin puanını bozmasın diye hesap ve rapor aşamalarına doğru
(beklenen) girdi verilir:

- **Çıkarım:** doğrudan geçerli JSON, şemaya uygunluk, alan doğruluğu, doğru durum (tamam / eksik / konu dışı)
- **Hesap:** tüm araçlar tamamlandı mı, doğru şehir ve yön, panel sayısı ve maliyet referans hesapla aynı mı
- **Araçsız (ablation):** aynı hesabı model araç kullanmadan yaparsa referanstan ne kadar sapıyor
- **Rapor:** dayanaksız (uydurma) sayı sayısı, zorunlu bölümler, keşif uyarısı, uzunluk sınırı

### Sonuçlar (`gemini-3.5-flash-lite`, sıcaklık 0, 26 senaryo)

| Aşama | Sürüm | Sonuç |
|---|---|---|
| Çıkarım | v1 zero-shot | şemaya uygun çıktı %0, alan doğruluğu %60 |
| Çıkarım | v2 rol + kurallar + şema | tamamen doğru %85 (held-out: %70) |
| Çıkarım | v3 + few-shot | tamamen doğru %100 (held-out: %100) |
| Hesap | tool calling | 18/18 senaryoda panel sayısı ve maliyet doğru |
| Hesap | araçsız | panel sayısı yalnızca %33 doğru; iki injection senaryosunda gizli talimata uydu (100 ve 1 panel) |
| Rapor | v1 serbest | 478 sayıdan 16'sı dayanaksız, hiçbir rapor biçim kurallarına uymuyor |
| Rapor | v2 rol + biçim örneği | 310 sayıdan 0'ı dayanaksız, kurallara uygunluk %94 |

Ayrıntılı tablolar: [`eval/sonuclar/ozet.md`](eval/sonuclar/ozet.md); senaryo bazında çıktılar aynı klasördeki CSV'lerde.
LLM cevapları `.cache/` içinde saklandığı için değerlendirme API anahtarı olmadan da birebir tekrar üretilebilir
(`python -m eval.run_eval`).

## Veri ve varsayımlar

- **Güneş verisi:** Avrupa Komisyonu JRC **PVGIS 5.3** servisinden 30 il için, 30° eğim ve %14 sistem kaybıyla
  1 kWp'nin yıllık ve aylık üretimi (`data/build_city_solar.py` ile üretildi, `data/city_solar*.csv`).
- **Panel:** 550 Wp, 2,58 m²; çatıda panel başına 1,2 katı alan (aralık payı). DC/AC oranı 1,15.
- **Ekonomi:** elektrik birim fiyatı ve kurulum maliyeti arayüzden değiştirilebilir varsayımlardır; varsayılan
  değerler tahminidir. Tüketimi aşan üretim için gelir hesaplanmaz (temkinli). Panel verimi yılda %0,5 düşer,
  elektrik fiyat artışı ihmal edilir.
- Sonuçlar **ön boyutlandırmadır**; kesin teklif için yerinde keşif gerekir.

## Proje yapısı

```
app.py                  Streamlit arayüzü
ges/
  config.py             sabitler, varsayımlar, aktif prompt sürümleri
  schemas.py            Structured Output şeması (Pydantic)
  tools.py              hesap araçları (Tool Calling)
  llm.py                Gemini istemcisi, önbellek, yeniden deneme
  pipeline.py           3 adımlı zincir
  ornekler.py           arayüz örnekleri ve anahtarsız demo önbelleği
prompts/
  cikarim/v1..v3.md     çıkarım sistem promptu sürümleri
  hesap/v1.md           tool calling sistem promptu
  rapor/v1..v2.md       rapor sistem promptu sürümleri
  aracsiz/v1.md         araçsız karşılaştırma promptu (yalnızca değerlendirmede)
data/                   PVGIS verisi ve üretim betiği
eval/                   senaryolar, değerlendirme betiği, sonuçlar
report/
  figures.py            sonuç grafikleri (eval/sonuclar CSV'lerinden)
  build_report.py       Türkçe proje raporu (rapor.docx); sayılar CSV'lerden okunur
  export_pdf.ps1        rapor.docx -> rapor.pdf (Microsoft Word ile)
tests/                  birim testleri
```

Raporu yeniden üretmek için:

```powershell
python -m eval.run_eval
python -m report.figures
python -m report.build_report
powershell -ExecutionPolicy Bypass -File report/export_pdf.ps1
```
