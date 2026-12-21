"""Hesap araçlarının birim testleri (API anahtarı gerektirmez)."""

import math

import pytest

from ges import config
from ges.tools import (
    araci_calistir,
    aylik_uretim_profili,
    finansal_analiz,
    mevcut_sehirler,
    sehir_gunes_verisi,
    sistem_boyutlandir,
    yillik_tuketim_hesapla,
)


# --- yillik_tuketim_hesapla ----------------------------------------------------
def test_tuketim_oncelik_yillik():
    r = yillik_tuketim_hesapla(yillik_tuketim_kwh=4000, aylik_tuketim_kwh=100)
    assert r == {"yillik_tuketim_kwh": 4000, "yontem": "yillik_kwh"}


def test_tuketim_aylik_x12():
    assert yillik_tuketim_hesapla(aylik_tuketim_kwh=250)["yillik_tuketim_kwh"] == 3000


def test_tuketim_faturadan():
    r = yillik_tuketim_hesapla(aylik_fatura_tl=700, birim_fiyat_tl_kwh=3.5)
    assert r["aylik_tuketim_kwh"] == 200
    assert r["yillik_tuketim_kwh"] == 2400


def test_tuketim_fatura_birim_fiyatsiz_hata():
    assert "hata" in yillik_tuketim_hesapla(aylik_fatura_tl=700)


def test_tuketim_bilgi_yok_hata():
    assert "hata" in yillik_tuketim_hesapla()


# --- sehir_gunes_verisi ------------------------------------------------------
def test_sehir_sayisi():
    assert len(mevcut_sehirler()) == 30


@pytest.mark.parametrize("yazim", ["Şanlıurfa", "sanliurfa", "ŞANLIURFA", " şanlıurfa "])
def test_sehir_turkce_karakter_normalizasyonu(yazim):
    assert sehir_gunes_verisi(yazim)["sehir"] == "Şanlıurfa"


@pytest.mark.parametrize("yazim", ["İstanbul", "istanbul", "ISTANBUL", "Istanbul"])
def test_istanbul_yazimlari(yazim):
    assert sehir_gunes_verisi(yazim)["sehir"] == "İstanbul"


def test_guney_en_verimli_yon():
    for sehir in mevcut_sehirler():
        guney = sehir_gunes_verisi(sehir, "guney")["ozgul_verim_kwh_kwp"]
        for yon in ["dogu", "bati"]:
            assert sehir_gunes_verisi(sehir, yon)["ozgul_verim_kwh_kwp"] < guney


def test_verim_makul_aralikta():
    # Türkiye'de 30° eğimli güney panel: ~1000-1800 kWh/kWp
    for sehir in mevcut_sehirler():
        v = sehir_gunes_verisi(sehir)["ozgul_verim_kwh_kwp"]
        assert 1000 < v < 1800, sehir


def test_bilinmeyen_sehir_liste_doner():
    r = sehir_gunes_verisi("Nevşehir")
    assert "hata" in r and "Kayseri" in r["mevcut_sehirler"]


def test_kuzey_yonu_hata():
    assert "hata" in sehir_gunes_verisi("Konya", "kuzey")


def test_aylik_veri_toplami_yillik_veriyle_tutarli():
    # PVGIS'in aylık değerlerinin toplamı yıllık değere eşit olmalı (veri dosyaları tutarlı mı?)
    from ges.tools import _aylik_tablo, _normalize
    for sehir in mevcut_sehirler():
        yillik = sehir_gunes_verisi(sehir)["ozgul_verim_kwh_kwp"]
        assert sum(_aylik_tablo()[_normalize(sehir)]) == pytest.approx(yillik, rel=0.01), sehir


def test_aylik_profil_yillik_uretime_olceklenir():
    aylik = aylik_uretim_profili("Konya", 5000)
    assert len(aylik) == 12
    assert sum(aylik) == pytest.approx(5000, rel=0.001)
    assert max(aylik) == aylik[6] or max(aylik) == aylik[7]  # en yüksek üretim Temmuz/Ağustos


# --- sistem_boyutlandir ------------------------------------------------------
def test_boyutlandirma_tuketimi_karsilar():
    r = sistem_boyutlandir(yillik_tuketim_kwh=6000, ozgul_verim_kwh_kwp=1500)
    # 6000/1500 = 4 kWp -> 4000/550 = 7,27 -> 8 panel
    assert r["panel_sayisi"] == 8
    assert r["kurulu_guc_kwp"] == 4.4
    assert r["yillik_uretim_kwh"] == 6600
    assert r["tuketim_karsilama_yuzde"] >= 100
    assert r["inverter_gucu_kw"] == 4  # 4,4 / 1,15 = 3,83 -> 4 kW
    assert r["cati_alani_sinirliyor"] is False


def test_boyutlandirma_cati_sinirlar():
    r = sistem_boyutlandir(yillik_tuketim_kwh=12000, ozgul_verim_kwh_kwp=1500, cati_alani_m2=20)
    panel_alani = config.PANEL_ALANI_M2 * config.CATI_ALAN_KATSAYISI
    assert r["cati_alani_sinirliyor"] is True
    assert r["panel_sayisi"] == math.floor(20 / panel_alani)
    assert r["tuketim_karsilama_yuzde"] < 100


def test_boyutlandirma_cati_cok_kucuk():
    assert "hata" in sistem_boyutlandir(5000, 1500, cati_alani_m2=2)


def test_boyutlandirma_kismi_karsilama():
    tam = sistem_boyutlandir(6000, 1500)
    yarim = sistem_boyutlandir(6000, 1500, hedef_karsilama_orani=0.5)
    assert yarim["panel_sayisi"] < tam["panel_sayisi"]


# --- finansal_analiz -----------------------------------------------------------
def test_finans_temel():
    r = finansal_analiz(4.0, 6000, 6000, 3.0, 30000)
    assert r["yatirim_maliyeti_tl"] == 120000
    assert r["ilk_yil_tasarruf_tl"] == 18000
    assert r["basit_geri_odeme_yil"] == pytest.approx(6.7, abs=0.05)
    # degradasyon yüzünden 25 yıllık tasarruf 25 x ilk yıldan az
    assert r["toplam_tasarruf_25_yil_tl"] < 25 * 18000


def test_finans_fazla_uretim_gelir_sayilmaz():
    r = finansal_analiz(5.0, 8000, 6000, 3.0, 30000)
    assert r["ilk_yil_tasarruf_tl"] == 6000 * 3.0
    assert r["degerlendirilmeyen_fazla_uretim_kwh"] == 2000


def test_finans_butce():
    r = finansal_analiz(4.0, 6000, 6000, 3.0, 30000, butce_tl=90000)
    assert r["butce_yeterli"] is False
    assert r["butceyle_alinabilecek_kwp"] == 3.0


def test_finans_negatif_hata():
    assert "hata" in finansal_analiz(0, 6000, 6000, 3.0, 30000)


# --- araci_calistir ----------------------------------------------------------
def test_arac_calistir_bilinmeyen():
    assert "hata" in araci_calistir("roket_firlat", {})


def test_arac_calistir_yanlis_arguman():
    assert "hata" in araci_calistir("sehir_gunes_verisi", {"il": "Konya"})


def test_arac_calistir_dogru():
    assert araci_calistir("sehir_gunes_verisi", {"sehir": "Konya"})["sehir"] == "Konya"
