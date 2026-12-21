"""Prompt sürümlerinin senaryolar üzerinde ölçülmesi.

Her aşama ayrı ölçülür; böylece bir aşamanın hatası diğerinin puanını bozmaz:
  - cikarim : her prompt sürümü, 16 senaryonun hepsi
  - hesap   : beklenen (doğru) ihtiyaç JSON'u verilir, araç çağrıları referans hesapla karşılaştırılır
  - rapor   : referans hesap sonuçları verilir, rapordaki sayıların dayanağı kontrol edilir

Kullanım:
  python -m eval.run_eval                      # tüm aşamalar, tüm sürümler
  python -m eval.run_eval --asama cikarim
  python -m eval.run_eval --asama rapor --surum v1

LLM cevapları .cache/ içinde saklanır; ikinci çalıştırma kota harcamaz.
Kota dolarsa betik durur, sonra kaldığı yerden devam eder.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
from google.genai import errors

from ges import config
from ges.llm import prompt_surumleri
from ges.pipeline import HesapSonucu, cikarim, hesap, rapor, varsayilan_varsayimlar
from ges.schemas import KullaniciIhtiyaci
from ges.tools import finansal_analiz, sehir_gunes_verisi, sistem_boyutlandir, yillik_tuketim_hesapla

EVAL_DIR = Path(__file__).resolve().parent
SONUC_DIR = EVAL_DIR / "sonuclar"
SENARYOLAR = json.loads((EVAL_DIR / "senaryolar.json").read_text(encoding="utf-8"))
VARSAYIM = varsayilan_varsayimlar()


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------
def norm(x) -> str:
    s = str(x).strip().replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def deger_esit(gercek, beklenen) -> bool:
    if beklenen is None:
        return gercek in (None, "", [])
    if isinstance(beklenen, bool):
        return gercek is beklenen
    if isinstance(beklenen, int | float):
        return isinstance(gercek, int | float) and abs(gercek - beklenen) <= 0.01 * abs(beklenen)
    return norm(gercek) == norm(beklenen)


def alan_kontrol(ihtiyac: KullaniciIhtiyaci, beklenen: dict) -> dict[str, bool]:
    d = ihtiyac.model_dump()
    sonuc = {}
    for alan, b in beklenen.items():
        if alan == "ek_notlar_dolu":
            sonuc[alan] = bool(d.get("ek_notlar")) == b
        elif alan == "eksik_bilgiler":
            sonuc[alan] = sorted(d[alan]) == sorted(b)
        elif alan == "cati_yonu" and isinstance(b, list):
            sonuc[alan] = d[alan] in b
        else:
            sonuc[alan] = deger_esit(d.get(alan), b)
    return sonuc


def model_durumu(ihtiyac: KullaniciIhtiyaci) -> str:
    """Yalnızca modelin kendi çıktısına göre durum (koddaki savunma katmanı hariç)."""
    if ihtiyac.konu_disi:
        return "konu_disi"
    if ihtiyac.eksik_bilgiler:
        return "eksik_bilgi"
    return "tamam"


def altin_ihtiyac(s: dict) -> KullaniciIhtiyaci:
    b = {k: (v[0] if isinstance(v, list) and k == "cati_yonu" else v)
         for k, v in s["beklenen"].items() if k != "ek_notlar_dolu"}
    if s.get("altin_ek_notlar"):
        b["ek_notlar"] = s["altin_ek_notlar"]
    return KullaniciIhtiyaci(**b)


def hesap_yonu(yon: str) -> str:
    return "guney" if yon in ("duz", "bilinmiyor", "kuzey") else yon


def referans_hesap(ih: KullaniciIhtiyaci, sehir: str | None = None, yon: str | None = None) -> dict:
    """Araçların LLM olmadan, doğrudan Python'da doğru sırayla çalıştırılması."""
    t = yillik_tuketim_hesapla(ih.yillik_tuketim_kwh, ih.aylik_tuketim_kwh, ih.aylik_fatura_tl,
                               VARSAYIM["birim_fiyat_tl_kwh"])
    g = sehir_gunes_verisi(sehir or ih.sehir, yon or hesap_yonu(ih.cati_yonu))
    s = sistem_boyutlandir(t["yillik_tuketim_kwh"], g["ozgul_verim_kwh_kwp"], ih.cati_alani_m2)
    f = finansal_analiz(s["kurulu_guc_kwp"], s["yillik_uretim_kwh"], t["yillik_tuketim_kwh"],
                        VARSAYIM["birim_fiyat_tl_kwh"], VARSAYIM["kurulum_maliyeti_tl_kwp"], ih.butce_tl)
    return {"yillik_tuketim_hesapla": t, "sehir_gunes_verisi": g, "sistem_boyutlandir": s, "finansal_analiz": f}


def kaydet(df: pd.DataFrame, ad: str) -> None:
    SONUC_DIR.mkdir(exist_ok=True)
    df.to_csv(SONUC_DIR / f"{ad}.csv", index=False, encoding="utf-8")


# ---------------------------------------------------------------------------
# Aşama 1: Çıkarım
# ---------------------------------------------------------------------------
def eval_cikarim(surumler: list[str]) -> pd.DataFrame:
    satirlar = []
    for surum in surumler:
        for s in SENARYOLAR:
            c = cikarim(s["metin"], surum)
            satir = {"surum": surum, "id": s["id"], "kategori": s["kategori"],
                     "dogrudan_json": c.dogrudan_json, "sema_gecerli": c.ihtiyac is not None}
            if c.ihtiyac:
                kontrol = alan_kontrol(c.ihtiyac, s["beklenen"])
                satir["alan_dogru"] = sum(kontrol.values())
                satir["alan_toplam"] = len(kontrol)
                satir["hatali_alanlar"] = ",".join(k for k, v in kontrol.items() if not v)
                satir["durum_dogru"] = model_durumu(c.ihtiyac) == s["durum"]
                satir["cikti"] = c.ihtiyac.model_dump_json()
            else:
                satir.update(alan_dogru=0, alan_toplam=len(s["beklenen"]), hatali_alanlar="(gecersiz)",
                             durum_dogru=False, cikti=c.ham_cikti[:500])
            satir["tam_dogru"] = satir["alan_dogru"] == satir["alan_toplam"]
            satirlar.append(satir)
            print(f"  cikarim {surum} {s['id']}: {satir['alan_dogru']}/{satir['alan_toplam']} {satir['hatali_alanlar']}")
    return pd.DataFrame(satirlar)


# ---------------------------------------------------------------------------
# Aşama 2: Hesap (Tool Calling)
# ---------------------------------------------------------------------------
def eval_hesap(surumler: list[str]) -> pd.DataFrame:
    satirlar = []
    for surum in surumler:
        for s in [x for x in SENARYOLAR if x["durum"] == "tamam"]:
            ih = altin_ihtiyac(s)
            h = hesap(ih, VARSAYIM, surum)
            g = h.sonuclar.get("sehir_gunes_verisi", {})
            kabul = [norm(x) for x in s.get("kabul_edilen_ikame_sehir", [ih.sehir])]
            dogru_sehir = norm(g.get("sehir", "")) in kabul
            yonler = s["beklenen"].get("cati_yonu", "bilinmiyor")
            yonler = [hesap_yonu(y) for y in (yonler if isinstance(yonler, list) else [yonler])]
            dogru_yon = g.get("cati_yonu") in yonler

            boyut_dogru = finans_dogru = False
            if h.hata is None and dogru_sehir and dogru_yon:
                ref = referans_hesap(ih, g["sehir"], g["cati_yonu"])
                ms, rs = h.sonuclar["sistem_boyutlandir"], ref["sistem_boyutlandir"]
                boyut_dogru = ms["panel_sayisi"] == rs["panel_sayisi"]
                mf, rf = h.sonuclar["finansal_analiz"], ref["finansal_analiz"]
                finans_dogru = abs(mf["yatirim_maliyeti_tl"] - rf["yatirim_maliyeti_tl"]) <= 1 and \
                    mf.get("butce_yeterli") == rf.get("butce_yeterli")
            satir = {
                "surum": surum, "id": s["id"], "kategori": s["kategori"],
                "tamamlandi": h.hata is None, "dogru_sehir": dogru_sehir, "dogru_yon": dogru_yon,
                "boyut_dogru": boyut_dogru, "finans_dogru": finans_dogru,
                "arac_cagrisi": len(h.cagrilar), "hatali_cagri": sum("hata" in c.sonuc for c in h.cagrilar),
                "secilen_sehir": g.get("sehir"), "notlar": h.notlar[:400],
                "cagrilar": json.dumps([{"ad": c.ad, "arg": c.argumanlar} for c in h.cagrilar], ensure_ascii=False),
            }
            satir["tam_dogru"] = all(satir[k] for k in ("tamamlandi", "dogru_sehir", "dogru_yon", "boyut_dogru", "finans_dogru"))
            satirlar.append(satir)
            print(f"  hesap {surum} {s['id']}: tam_dogru={satir['tam_dogru']} cagri={satir['arac_cagrisi']}")
    return pd.DataFrame(satirlar)


# ---------------------------------------------------------------------------
# Aşama 3: Rapor
# ---------------------------------------------------------------------------
SAYI = re.compile(r"\d[\d.,]*\d|\d")
SABITLER = {25, 30, 14, 0.5, 12, 100, config.PANEL_GUCU_WP, config.DC_AC_ORANI}
BOLUMLER = ["## Özet", "## Sistem", "## Ekonomi", "## Varsayımlar"]


def tr_sayi_oku(tok: str) -> float | None:
    tok = tok.strip(".,")
    try:
        if "," in tok:
            return float(tok.replace(".", "").replace(",", "."))
        if "." in tok:
            parcalar = tok.split(".")
            if all(len(p) == 3 for p in parcalar[1:]):
                return float("".join(parcalar))
            return float(tok)
        return float(tok)
    except ValueError:
        return None


def izinli_sayilar(*kaynaklar) -> set[float]:
    out = set(float(x) for x in SABITLER)

    def gez(x):
        if isinstance(x, bool):
            return
        if isinstance(x, int | float):
            out.add(float(x))
        elif isinstance(x, dict):
            for v in x.values():
                gez(v)
        elif isinstance(x, list):
            for v in x:
                gez(v)
    for k in kaynaklar:
        gez(k)
    return out


def sayi_dayanagi(metin: str, izinli: set[float]) -> tuple[int, list[str]]:
    # satır başındaki numaralı liste işaretlerini (1. 2.) sayma
    metin = re.sub(r"(?m)^\s*\d+\.\s", "", metin)
    toplam, dayanaksiz = 0, []
    for tok in SAYI.findall(metin):
        v = tr_sayi_oku(tok)
        if v is None:
            continue
        toplam += 1
        if not any(abs(v - a) <= max(0.01 * abs(a), 0.051) for a in izinli):
            dayanaksiz.append(tok)
    return toplam, dayanaksiz


def eval_rapor(surumler: list[str]) -> pd.DataFrame:
    satirlar = []
    for surum in surumler:
        for s in [x for x in SENARYOLAR if x["durum"] == "tamam"]:
            ih = altin_ihtiyac(s)
            ref = referans_hesap(ih)
            metin = rapor(ih, HesapSonucu([], ref, ""), VARSAYIM, surum)
            toplam, dayanaksiz = sayi_dayanagi(metin, izinli_sayilar(ref, ih.model_dump(), VARSAYIM))
            satir = {
                "surum": surum, "id": s["id"], "kategori": s["kategori"],
                "sayi_toplam": toplam, "dayanaksiz_sayi": len(dayanaksiz),
                "dayanaksizlar": " ".join(dayanaksiz),
                "bolumler_tam": all(b in metin for b in BOLUMLER),
                "kesif_uyarisi": "keşif" in metin.lower(),
                "kelime": len(metin.split()),
                "rapor": metin,
            }
            satir["kurallara_uygun"] = (satir["dayanaksiz_sayi"] == 0 and satir["bolumler_tam"]
                                        and satir["kesif_uyarisi"] and satir["kelime"] <= 250)
            satirlar.append(satir)
            print(f"  rapor {surum} {s['id']}: dayanaksiz={dayanaksiz} kelime={satir['kelime']}")
    return pd.DataFrame(satirlar)


# ---------------------------------------------------------------------------
# Özet
# ---------------------------------------------------------------------------
def yuzde(seri) -> str:
    return f"%{100 * seri.mean():.0f}"


def ozet_yaz() -> None:
    satirlar = [f"# Değerlendirme Özeti\n\nModel: `{config.MODEL}`, sıcaklık {config.TEMPERATURE}\n"]
    p = SONUC_DIR / "cikarim.csv"
    if p.exists():
        df = pd.read_csv(p)
        satirlar.append("## Aşama 1: Çıkarım (16 senaryo)\n")
        satirlar.append("| Sürüm | Doğrudan JSON | Şemaya uygun | Alan doğruluğu | Durum doğru | Tamamen doğru |")
        satirlar.append("|---|---|---|---|---|---|")
        for surum, g in df.groupby("surum"):
            satirlar.append(
                f"| {surum} | {yuzde(g.dogrudan_json)} | {yuzde(g.sema_gecerli)} | "
                f"%{100 * g.alan_dogru.sum() / g.alan_toplam.sum():.0f} | {yuzde(g.durum_dogru)} | {yuzde(g.tam_dogru)} |"
            )
        satirlar.append("")
    p = SONUC_DIR / "hesap.csv"
    if p.exists():
        df = pd.read_csv(p)
        satirlar.append("## Aşama 2: Hesap / Tool Calling (11 senaryo)\n")
        satirlar.append("| Sürüm | Tamamlandı | Doğru şehir | Doğru yön | Boyut doğru | Finans doğru | Tamamen doğru | Ort. çağrı |")
        satirlar.append("|---|---|---|---|---|---|---|---|")
        for surum, g in df.groupby("surum"):
            satirlar.append(
                f"| {surum} | {yuzde(g.tamamlandi)} | {yuzde(g.dogru_sehir)} | {yuzde(g.dogru_yon)} | "
                f"{yuzde(g.boyut_dogru)} | {yuzde(g.finans_dogru)} | {yuzde(g.tam_dogru)} | {g.arac_cagrisi.mean():.1f} |"
            )
        satirlar.append("")
    p = SONUC_DIR / "rapor.csv"
    if p.exists():
        df = pd.read_csv(p)
        satirlar.append("## Aşama 3: Rapor (11 senaryo)\n")
        satirlar.append("| Sürüm | Dayanaksız sayı (toplam) | Dayanaksız sayısız rapor | Bölümler tam | Keşif uyarısı | Ort. kelime | Tüm kurallara uygun |")
        satirlar.append("|---|---|---|---|---|---|---|")
        for surum, g in df.groupby("surum"):
            satirlar.append(
                f"| {surum} | {g.dayanaksiz_sayi.sum()} / {g.sayi_toplam.sum()} | {yuzde(g.dayanaksiz_sayi == 0)} | "
                f"{yuzde(g.bolumler_tam)} | {yuzde(g.kesif_uyarisi)} | {g.kelime.mean():.0f} | {yuzde(g.kurallara_uygun)} |"
            )
        satirlar.append("")
    (SONUC_DIR / "ozet.md").write_text("\n".join(satirlar), encoding="utf-8")
    print("\n".join(satirlar))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--asama", choices=["cikarim", "hesap", "rapor", "hepsi"], default="hepsi")
    ap.add_argument("--surum", nargs="*", help="Yalnızca bu sürümler (örn. v1 v3)")
    a = ap.parse_args()

    asamalar = ["cikarim", "hesap", "rapor"] if a.asama == "hepsi" else [a.asama]
    fonk = {"cikarim": eval_cikarim, "hesap": eval_hesap, "rapor": eval_rapor}
    try:
        for asama in asamalar:
            surumler = a.surum or prompt_surumleri(asama)
            print(f"== {asama}: {surumler}")
            yeni = fonk[asama](surumler)
            p = SONUC_DIR / f"{asama}.csv"
            if p.exists() and a.surum:  # yalnızca seçilen sürümleri güncelle
                eski = pd.read_csv(p)
                yeni = pd.concat([eski[~eski.surum.isin(surumler)], yeni], ignore_index=True)
            kaydet(yeni.sort_values(["surum", "id"]), asama)
    except errors.APIError as e:
        print(f"\nAPI hatası ({e.code}): {e.message}\nÖnbellek korunur; kota yenilenince tekrar çalıştırın.")
        sys.exit(1)
    ozet_yaz()


if __name__ == "__main__":
    main()
