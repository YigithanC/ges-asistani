# Değerlendirme Özeti

Model: `gemini-3.5-flash-lite`, sıcaklık 0.0. Geliştirme seti promptları ayarlamak için kullanıldı; ek set (held-out) v3 yazıldıktan sonra eklendi ve prompt ayarında hiç kullanılmadı.

## Aşama 1: Çıkarım

| Sürüm | Senaryolar | Doğrudan JSON | Şemaya uygun | Alan doğruluğu | Durum doğru | Tamamen doğru |
|---|---|---|---|---|---|---|
| v1 | geliştirme (16) | %0 | %0 | %63 | %25 | %0 |
| v1 | ek (held-out) (10) | %0 | %0 | %55 | %30 | %0 |
| v1 | **tümü (26)** | %0 | %0 | %60 | %27 | %0 |
| v2 | geliştirme (16) | %100 | %100 | %97 | %94 | %94 |
| v2 | ek (held-out) (10) | %100 | %100 | %94 | %100 | %70 |
| v2 | **tümü (26)** | %100 | %100 | %96 | %96 | %85 |
| v3 | geliştirme (16) | %100 | %100 | %100 | %100 | %100 |
| v3 | ek (held-out) (10) | %100 | %100 | %100 | %100 | %100 |
| v3 | **tümü (26)** | %100 | %100 | %100 | %100 | %100 |

## Aşama 2: Hesap / Tool Calling

| Sürüm | Senaryolar | Tamamlandı | Doğru şehir | Doğru yön | Boyut doğru | Finans doğru | Tamamen doğru | Ort. çağrı |
|---|---|---|---|---|---|---|---|---|
| v1 | geliştirme (11) | %100 | %100 | %100 | %100 | %100 | %100 | 4.1 |
| v1 | ek (held-out) (7) | %100 | %100 | %100 | %100 | %100 | %100 | 4.0 |
| v1 | **tümü (18)** | %100 | %100 | %100 | %100 | %100 | %100 | 4.1 |

## Ablation: araçsız hesap (model her şeyi kendisi hesaplar)

Hata = modelin değeri ile Python referans hesabı arasındaki mutlak yüzde fark.

| Sürüm | Senaryolar | Panel sayısı doğru | Tüm alanlar ±%2 içinde | Ort. özgül verim hatası | Ort. yatırım maliyeti hatası | Ort. geri ödeme hatası | Ort. en büyük hata |
|---|---|---|---|---|---|---|---|
| v1 | geliştirme (11) | %27 | %9 | %3.4 | %182.1 | %215.9 | %232.9 |
| v1 | ek (held-out) (7) | %43 | %14 | %5.2 | %15.3 | %39.8 | %52.6 |
| v1 | **tümü (18)** | %33 | %11 | %4.1 | %117.2 | %147.4 | %162.8 |

## Aşama 3: Rapor

| Sürüm | Senaryolar | Dayanaksız sayı (toplam) | Dayanaksız sayısız rapor | Bölümler tam | Keşif uyarısı | Ort. kelime | Tüm kurallara uygun |
|---|---|---|---|---|---|---|---|
| v1 | geliştirme (11) | 10 / 293 | %36 | %0 | %27 | 296 | %0 |
| v1 | ek (held-out) (7) | 6 / 185 | %43 | %0 | %29 | 315 | %0 |
| v1 | **tümü (18)** | 16 / 478 | %39 | %0 | %28 | 304 | %0 |
| v2 | geliştirme (11) | 0 / 192 | %100 | %91 | %100 | 123 | %91 |
| v2 | ek (held-out) (7) | 0 / 118 | %100 | %100 | %100 | 123 | %100 |
| v2 | **tümü (18)** | 0 / 310 | %100 | %94 | %100 | 123 | %94 |
