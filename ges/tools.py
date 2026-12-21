"""Hesap araçları (Tool Calling).

LLM bu fonksiyonları doğrudan çalıştırmaz: hangi aracı hangi argümanlarla
çağırmak istediğini söyler, fonksiyonu pipeline çalıştırır ve sonucu modele geri verir.
Böylece tüm sayısal hesaplar deterministik Python kodunda yapılır; model sayı uydurmaz.

Fonksiyonların docstring'leri ve tip ipuçları Gemini'ye araç açıklaması olarak gönderilir,
yani bunlar da prompt tasarımının bir parçasıdır.
"""

from __future__ import annotations

import csv
import math
import unicodedata
from functools import lru_cache

from . import config

YONLER = ["guney", "guneydogu", "guneybati", "dogu", "bati"]


def _normalize(text: str) -> str:
    """'İstanbul', 'istanbul', 'ISTANBUL' -> 'istanbul'; 'Şanlıurfa' -> 'sanliurfa'."""
    text = text.strip().replace("İ", "i").replace("I", "ı").lower()
    text = text.replace("ı", "i")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


@lru_cache(maxsize=1)
def _sehir_tablosu() -> dict[str, dict]:
    with open(config.DATA_DIR / "city_solar.csv", encoding="utf-8") as f:
        return {_normalize(r["sehir"]): r for r in csv.DictReader(f)}


@lru_cache(maxsize=1)
def _aylik_tablo() -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    with open(config.DATA_DIR / "city_solar_monthly.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.setdefault(_normalize(r["sehir"]), []).append(float(r["kwh_kwp"]))
    return out


def mevcut_sehirler() -> list[str]:
    return [r["sehir"] for r in _sehir_tablosu().values()]


def aylik_uretim_profili(sehir: str, yillik_uretim_kwh: float) -> list[float] | None:
    """Arayüz grafiği için 12 aylık üretim (kWh). Araç değildir.

    Aylık dağılımın şekli şehrin güney cephe profilinden alınır ve toplamı hesaplanan
    yıllık üretime eşit olacak şekilde ölçeklenir (çatı yönü farkı yıllık toplamda zaten var).
    """
    profil = _aylik_tablo().get(_normalize(sehir))
    if profil is None:
        return None
    toplam = sum(profil)
    return [round(v / toplam * yillik_uretim_kwh, 1) for v in profil]


# ---------------------------------------------------------------------------
# Araç 1
# ---------------------------------------------------------------------------
def yillik_tuketim_hesapla(
    yillik_tuketim_kwh: float | None = None,
    aylik_tuketim_kwh: float | None = None,
    aylik_fatura_tl: float | None = None,
    birim_fiyat_tl_kwh: float | None = None,
) -> dict:
    """Kullanıcının yıllık elektrik tüketimini (kWh) hesaplar.

    Kullanıcının verdiği bilgilerden yalnızca birini doldur. Öncelik sırası:
    yıllık kWh > aylık kWh > aylık fatura (TL). Fatura verildiyse birim_fiyat_tl_kwh
    (vergiler dahil TL/kWh) da verilmelidir; tüketim = fatura / birim fiyat.

    Args:
        yillik_tuketim_kwh: Yıllık tüketim, kWh.
        aylik_tuketim_kwh: Ortalama aylık tüketim, kWh.
        aylik_fatura_tl: Ortalama aylık elektrik faturası, TL.
        birim_fiyat_tl_kwh: Vergiler dahil ortalama elektrik birim fiyatı, TL/kWh.
    """
    if yillik_tuketim_kwh and yillik_tuketim_kwh > 0:
        return {"yillik_tuketim_kwh": round(yillik_tuketim_kwh, 1), "yontem": "yillik_kwh"}
    if aylik_tuketim_kwh and aylik_tuketim_kwh > 0:
        return {"yillik_tuketim_kwh": round(aylik_tuketim_kwh * 12, 1), "yontem": "aylik_kwh_x12"}
    if aylik_fatura_tl and aylik_fatura_tl > 0:
        if not birim_fiyat_tl_kwh or birim_fiyat_tl_kwh <= 0:
            return {"hata": "Fatura verildiğinde birim_fiyat_tl_kwh gerekli."}
        aylik_kwh = aylik_fatura_tl / birim_fiyat_tl_kwh
        return {
            "yillik_tuketim_kwh": round(aylik_kwh * 12, 1),
            "aylik_tuketim_kwh": round(aylik_kwh, 1),
            "yontem": "fatura_bolu_birim_fiyat_x12",
        }
    return {"hata": "Tüketim için yıllık kWh, aylık kWh veya aylık fatura değerlerinden biri gerekli."}


# ---------------------------------------------------------------------------
# Araç 2
# ---------------------------------------------------------------------------
def sehir_gunes_verisi(sehir: str, cati_yonu: str = "guney") -> dict:
    """Bir şehirde 1 kWp panelin yıllık üretimini (özgül verim, kWh/kWp) döndürür.

    Veri PVGIS'ten alınmıştır (30° eğim, %14 sistem kaybı). Şehir listede yoksa
    hata ve mevcut şehirlerin listesi döner; o durumda iklimi en yakın şehri seçip
    tekrar çağır ve bunu kullanıcıya belirt.

    Args:
        sehir: İl adı, örn. "Konya".
        cati_yonu: Çatının baktığı yön: guney, guneydogu, guneybati, dogu, bati.
    """
    yon = _normalize(cati_yonu).replace(" ", "").replace("-", "")
    if yon not in YONLER:
        return {
            "hata": f"'{cati_yonu}' yönü için veri yok. Geçerli yönler: {', '.join(YONLER)}. "
            "Kuzey cephe GES için önerilmez; düz çatıda panel güneye yönlendirilir (guney)."
        }
    satir = _sehir_tablosu().get(_normalize(sehir))
    if satir is None:
        return {"hata": f"'{sehir}' için veri yok.", "mevcut_sehirler": mevcut_sehirler()}
    return {
        "sehir": satir["sehir"],
        "cati_yonu": yon,
        "ozgul_verim_kwh_kwp": float(satir[f"kwh_kwp_{yon}"]),
        "kaynak": "PVGIS 5.3, 30° eğim, %14 kayıp",
    }


# ---------------------------------------------------------------------------
# Araç 3
# ---------------------------------------------------------------------------
def sistem_boyutlandir(
    yillik_tuketim_kwh: float,
    ozgul_verim_kwh_kwp: float,
    cati_alani_m2: float | None = None,
    hedef_karsilama_orani: float = 1.0,
) -> dict:
    """Tüketimi karşılayacak GES kurulu gücünü, panel sayısını ve inverter gücünü hesaplar.

    Çatı alanı verilirse sığabilecek panel sayısıyla sınırlar.

    Args:
        yillik_tuketim_kwh: Yıllık tüketim, kWh (yillik_tuketim_hesapla çıktısı).
        ozgul_verim_kwh_kwp: 1 kWp'nin yıllık üretimi (sehir_gunes_verisi çıktısı).
        cati_alani_m2: Kullanılabilir çatı alanı, m². Bilinmiyorsa boş bırak.
        hedef_karsilama_orani: Tüketimin ne kadarının karşılanacağı, 0-1 arası (varsayılan 1.0).
    """
    if yillik_tuketim_kwh <= 0 or ozgul_verim_kwh_kwp <= 0:
        return {"hata": "Tüketim ve özgül verim pozitif olmalı."}
    oran = min(max(hedef_karsilama_orani, 0.1), 1.0)

    hedef_kwp = yillik_tuketim_kwh * oran / ozgul_verim_kwh_kwp
    gereken_panel = math.ceil(hedef_kwp * 1000 / config.PANEL_GUCU_WP)
    panel_basina_alan = config.PANEL_ALANI_M2 * config.CATI_ALAN_KATSAYISI

    cati_sinirli = False
    sigan_panel = None
    if cati_alani_m2 and cati_alani_m2 > 0:
        sigan_panel = int(cati_alani_m2 // panel_basina_alan)
        if sigan_panel < gereken_panel:
            cati_sinirli = True
    panel_sayisi = min(gereken_panel, sigan_panel) if cati_sinirli else gereken_panel
    if panel_sayisi < 1:
        return {
            "hata": "Çatı alanı tek panel için bile yetersiz.",
            "panel_basina_gereken_alan_m2": round(panel_basina_alan, 2),
        }

    kurulu_kwp = panel_sayisi * config.PANEL_GUCU_WP / 1000
    yillik_uretim = kurulu_kwp * ozgul_verim_kwh_kwp
    inverter_ihtiyac = kurulu_kwp / config.DC_AC_ORANI
    inverter_kw = next(
        (s for s in config.STANDART_INVERTER_KW if s >= inverter_ihtiyac),
        math.ceil(inverter_ihtiyac),
    )
    return {
        "panel_gucu_wp": config.PANEL_GUCU_WP,
        "panel_sayisi": panel_sayisi,
        "kurulu_guc_kwp": round(kurulu_kwp, 2),
        "inverter_gucu_kw": inverter_kw,
        "yillik_uretim_kwh": round(yillik_uretim),
        "tuketim_karsilama_yuzde": round(100 * yillik_uretim / yillik_tuketim_kwh, 1),
        "gereken_cati_alani_m2": round(panel_sayisi * panel_basina_alan, 1),
        "cati_alani_sinirliyor": cati_sinirli,
        "tuketim_icin_gereken_panel": gereken_panel,
    }


# ---------------------------------------------------------------------------
# Araç 4
# ---------------------------------------------------------------------------
def finansal_analiz(
    kurulu_guc_kwp: float,
    yillik_uretim_kwh: float,
    yillik_tuketim_kwh: float,
    birim_fiyat_tl_kwh: float,
    kurulum_maliyeti_tl_kwp: float,
    butce_tl: float | None = None,
) -> dict:
    """Yatırım maliyeti, yıllık tasarruf, basit geri ödeme süresi ve 25 yıllık kazancı hesaplar.

    Varsayım: üretimin tüketimi aşan kısmı için gelir hesaplanmaz (temkinli yaklaşım).
    Panel verimi yılda %0,5 düşer; elektrik fiyat artışı hesaba katılmaz.

    Args:
        kurulu_guc_kwp: Sistem gücü, kWp (sistem_boyutlandir çıktısı).
        yillik_uretim_kwh: İlk yıl üretimi, kWh (sistem_boyutlandir çıktısı).
        yillik_tuketim_kwh: Yıllık tüketim, kWh.
        birim_fiyat_tl_kwh: Vergiler dahil elektrik birim fiyatı, TL/kWh.
        kurulum_maliyeti_tl_kwp: Anahtar teslim kurulum maliyeti, TL/kWp.
        butce_tl: Kullanıcının belirttiği bütçe, TL. Yoksa boş bırak.
    """
    if min(kurulu_guc_kwp, yillik_uretim_kwh, yillik_tuketim_kwh,
           birim_fiyat_tl_kwh, kurulum_maliyeti_tl_kwp) <= 0:
        return {"hata": "Tüm değerler pozitif olmalı."}

    maliyet = kurulu_guc_kwp * kurulum_maliyeti_tl_kwp
    ilk_yil_oz_tuketim = min(yillik_uretim_kwh, yillik_tuketim_kwh)
    ilk_yil_tasarruf = ilk_yil_oz_tuketim * birim_fiyat_tl_kwh

    toplam_tasarruf = 0.0
    for yil in range(config.EKONOMIK_OMUR_YIL):
        uretim = yillik_uretim_kwh * (1 - config.YILLIK_DEGRADASYON) ** yil
        toplam_tasarruf += min(uretim, yillik_tuketim_kwh) * birim_fiyat_tl_kwh

    sonuc = {
        "yatirim_maliyeti_tl": round(maliyet),
        "ilk_yil_tasarruf_tl": round(ilk_yil_tasarruf),
        "basit_geri_odeme_yil": round(maliyet / ilk_yil_tasarruf, 1),
        "toplam_tasarruf_25_yil_tl": round(toplam_tasarruf),
        "net_kazanc_25_yil_tl": round(toplam_tasarruf - maliyet),
        "degerlendirilmeyen_fazla_uretim_kwh": round(max(0.0, yillik_uretim_kwh - yillik_tuketim_kwh)),
    }
    if butce_tl and butce_tl > 0:
        sonuc["butce_tl"] = round(butce_tl)
        sonuc["butce_yeterli"] = butce_tl >= maliyet
        sonuc["butceyle_alinabilecek_kwp"] = round(butce_tl / kurulum_maliyeti_tl_kwp, 2)
    return sonuc


ARACLAR = [yillik_tuketim_hesapla, sehir_gunes_verisi, sistem_boyutlandir, finansal_analiz]
ARAC_TABLOSU = {f.__name__: f for f in ARACLAR}


def araci_calistir(ad: str, argumanlar: dict) -> dict:
    """Modelin istediği aracı güvenli biçimde çalıştırır; hata olursa modele hata mesajı döner."""
    fonk = ARAC_TABLOSU.get(ad)
    if fonk is None:
        return {"hata": f"Bilinmeyen araç: {ad}"}
    try:
        return fonk(**argumanlar)
    except TypeError as e:
        return {"hata": f"Geçersiz argüman: {e}"}
