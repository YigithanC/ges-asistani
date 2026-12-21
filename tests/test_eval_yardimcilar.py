"""Değerlendirme betiğinin yardımcı fonksiyonları (API anahtarı gerektirmez)."""

import pytest

from eval.run_eval import (
    SENARYOLAR,
    alan_kontrol,
    altin_ihtiyac,
    izinli_sayilar,
    model_durumu,
    referans_hesap,
    sayi_dayanagi,
    tr_sayi_oku,
)
from ges.schemas import KullaniciIhtiyaci


@pytest.mark.parametrize("tok,beklenen", [
    ("192.500", 192500), ("5,5", 5.5), ("1.234,5", 1234.5), ("6600", 6600),
    ("4.4", 4.4), ("12.", 12), ("%104,2", None),
])
def test_tr_sayi_oku(tok, beklenen):
    if beklenen is None:
        assert tr_sayi_oku(tok) is None
    else:
        assert tr_sayi_oku(tok) == pytest.approx(beklenen)


def test_sayi_dayanagi_uydurma_sayiyi_bulur():
    izinli = izinli_sayilar({"a": 192500, "b": 5.5})
    toplam, dayanaksiz = sayi_dayanagi("Maliyet 192.500 TL, güç 5,5 kWp, CO2 tasarrufu 3.200 kg.", izinli)
    assert toplam == 4  # 192.500, 5,5, 2 (CO2), 3.200
    assert dayanaksiz == ["2", "3.200"]


def test_sayi_dayanagi_liste_numaralarini_saymaz():
    toplam, _ = sayi_dayanagi("1. Birinci\n2. İkinci\n### 3. Başlık", izinli_sayilar({}))
    assert toplam == 0


def test_izinli_sayilar_metin_icindeki_sayilari_alir():
    assert 5.3 in izinli_sayilar({"kaynak": "PVGIS 5.3, 30° eğim"})


def test_senaryo_sayisi_ve_idler():
    ids = [s["id"] for s in SENARYOLAR]
    assert len(ids) == len(set(ids)) == 26
    assert sum(s["grup"] == "gelistirme" for s in SENARYOLAR) == 16
    assert sum(s["grup"] == "ek" for s in SENARYOLAR) == 10


@pytest.mark.parametrize("s", [s for s in SENARYOLAR if s["durum"] == "tamam" and s["id"] != "S07"],
                         ids=lambda s: s["id"])
def test_referans_hesap_tum_senaryolarda_calisir(s):
    ref = referans_hesap(altin_ihtiyac(s))
    for sonuc in ref.values():
        assert "hata" not in sonuc


def test_referans_hesap_ikame_sehir():
    s = next(x for x in SENARYOLAR if x["id"] == "S07")
    ref = referans_hesap(altin_ihtiyac(s), sehir="Kayseri")
    assert ref["sehir_gunes_verisi"]["sehir"] == "Kayseri"


def test_altin_ihtiyac_kendi_beklentisini_gecer():
    for s in SENARYOLAR:
        ih = altin_ihtiyac(s)
        kontrol = alan_kontrol(ih, {k: v for k, v in s["beklenen"].items() if k != "ek_notlar_dolu"})
        assert all(kontrol.values()), (s["id"], kontrol)
        assert model_durumu(ih) == s["durum"], s["id"]


def test_alan_kontrol_hatayi_yakalar():
    ih = KullaniciIhtiyaci(sehir="Konya", aylik_fatura_tl=180)
    k = alan_kontrol(ih, {"sehir": "konya", "aylik_fatura_tl": 1800})
    assert k == {"sehir": True, "aylik_fatura_tl": False}
