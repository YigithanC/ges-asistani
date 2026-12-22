"""Rapor grafiklerini eval/sonuclar/*.csv dosyalarından üretir.

Çalıştırma:  python -m report.figures   ->  report/figures/*.png
Tüm sayılar CSV'lerden okunur; elle yazılmış değer yoktur.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SONUC = ROOT / "eval" / "sonuclar"
OUT = Path(__file__).resolve().parent / "figures"

# Doğrulanmış kategorik palet (ilk 3 slot), açık zemin
MAVI, TURUNCU, CAMGOBEGI = "#257de0", "#f47230", "#00b894"
METIN, METIN2, IZGARA = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9.5,
    "axes.edgecolor": IZGARA, "axes.labelcolor": METIN2, "axes.titlecolor": METIN,
    "xtick.color": METIN2, "ytick.color": METIN2, "axes.titlesize": 10.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "legend.frameon": False, "figure.dpi": 200,
})


def _eksen(ax, ust=100):
    ax.set_ylim(0, ust * 1.12)
    ax.yaxis.grid(True, color=IZGARA, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", length=0)


def _cubuklar(ax, kategoriler, seriler, renkler, etiketler, genislik=0.26, fmt="%{:.0f}"):
    n = len(seriler)
    for i, (degerler, renk, etiket) in enumerate(zip(seriler, renkler, etiketler)):
        x = [k + (i - (n - 1) / 2) * genislik for k in range(len(kategoriler))]
        # 2 px zemin boşluğu için beyaz kenar
        b = ax.bar(x, degerler, genislik, color=renk, label=etiket, edgecolor="white", linewidth=1.0)
        for rect, v in zip(b, degerler):
            ax.text(rect.get_x() + rect.get_width() / 2, v + 2, fmt.format(v),
                    ha="center", va="bottom", fontsize=7, color=METIN)
    ax.set_xticks(range(len(kategoriler)), kategoriler)


def sekil_cikarim() -> Path:
    df = pd.read_csv(SONUC / "cikarim.csv")
    surumler = ["v1", "v2", "v3"]
    renkler = [MAVI, TURUNCU, CAMGOBEGI]
    etiket = {"v1": "v1 zero-shot", "v2": "v2 rol + kural + şema", "v3": "v3 + few-shot"}

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 3.4), gridspec_kw={"width_ratios": [2.2, 1.25]})
    kat = ["Şemaya\nuygun JSON", "Alan\ndoğruluğu", "Durum\ndoğru", "Tamamen\ndoğru"]
    seriler = []
    for s in surumler:
        g = df[df.surum == s]
        seriler.append([100 * g.sema_gecerli.mean(), 100 * g.alan_dogru.sum() / g.alan_toplam.sum(),
                        100 * g.durum_dogru.mean(), 100 * g.tam_dogru.mean()])
    _cubuklar(a1, kat, seriler, renkler, [etiket[s] for s in surumler])
    _eksen(a1)
    a1.set_title(f"Tüm senaryolar (n={df.id.nunique()})", loc="left")
    a1.set_ylabel("%")
    a1.legend(loc="upper left", bbox_to_anchor=(0, -0.2), ncol=3, fontsize=8.5)

    # Geliştirme vs held-out: tamamen doğru
    kat2 = ["v1", "v2", "v3"]
    gel = [100 * df[(df.surum == s) & (df.grup == "gelistirme")].tam_dogru.mean() for s in surumler]
    ek = [100 * df[(df.surum == s) & (df.grup == "ek")].tam_dogru.mean() for s in surumler]
    _cubuklar(a2, kat2, [gel, ek], [MAVI, TURUNCU],
              [f"geliştirme (n={df[df.grup == 'gelistirme'].id.nunique()})",
               f"held-out (n={df[df.grup == 'ek'].id.nunique()})"], genislik=0.36)
    _eksen(a2)
    a2.set_title("Tamamen doğru: geliştirme / held-out", loc="left")
    a2.legend(loc="upper left", bbox_to_anchor=(0, -0.2), ncol=1, fontsize=8.5)
    fig.tight_layout()
    p = OUT / "sekil2_cikarim.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    return p


def sekil_aracsiz() -> Path:
    a = pd.read_csv(SONUC / "aracsiz.csv")
    h = pd.read_csv(SONUC / "hesap.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.2, 3.6), gridspec_kw={"width_ratios": [1.15, 1]})

    # Sol: panel sayısı, model vs referans (log-log)
    ref = a.ref_panel_sayisi
    lo, hi = 0.8, max(a.model_panel_sayisi.max(), ref.max()) * 1.4
    a1.plot([lo, hi], [lo, hi], color=METIN2, linewidth=1, linestyle=(0, (3, 3)), zorder=1)
    a1.text(hi * 0.55, hi * 0.8, "y = x", color=METIN2, fontsize=8, ha="right")
    # araçlı sürüm: hesap.csv'de boyut_dogru → panel sayısı referansla aynı
    dogru = h.boyut_dogru.all()
    a1.scatter(ref, ref, s=95, facecolor="none", edgecolor=MAVI, linewidth=1.6, zorder=5,
               label=f"Araçlı (tool calling): {int(h.boyut_dogru.sum())}/{len(h)} doğru" if dogru else "Araçlı")
    a1.scatter(ref, a.model_panel_sayisi, s=40, color=TURUNCU, edgecolor="white", linewidth=1.2, zorder=4,
               label=f"Araçsız: {int(a.panel_dogru.sum())}/{len(a)} doğru")
    for _, r in a.iterrows():
        if r.id in ("S16", "E07", "S02"):
            a1.annotate(r.id, (r.ref_panel_sayisi, r.model_panel_sayisi), xytext=(6, -3),
                        textcoords="offset points", fontsize=8, color=METIN)
    a1.set_xscale("log"); a1.set_yscale("log")
    a1.set_xlim(lo, hi); a1.set_ylim(lo, hi)
    a1.set_xlabel("Referans panel sayısı (Python hesabı)")
    a1.set_ylabel("Modelin bulduğu panel sayısı")
    a1.set_title("Panel sayısı (log ölçek)", loc="left")
    a1.grid(True, color=IZGARA, linewidth=0.8, which="major"); a1.set_axisbelow(True)
    a1.spines["left"].set_visible(True)
    a1.legend(loc="lower right", fontsize=8)

    # Sağ: araçsız modelde alan bazında ortalama yüzde hata
    alanlar = [("yillik_tuketim_kwh", "Yıllık tüketim"), ("ozgul_verim_kwh_kwp", "Özgül verim"),
               ("panel_sayisi", "Panel sayısı"), ("yillik_uretim_kwh", "Yıllık üretim"),
               ("yatirim_maliyeti_tl", "Yatırım maliyeti"), ("basit_geri_odeme_yil", "Geri ödeme")]
    medyan = [a[f"hata_{k}"].median() for k, _ in alanlar]
    ort = [a[f"hata_{k}"].mean() for k, _ in alanlar]
    y = range(len(alanlar))
    a2.barh([i + 0.19 for i in y], medyan, 0.36, color=TURUNCU, edgecolor="white", linewidth=1, label="medyan")
    a2.barh([i - 0.19 for i in y], ort, 0.36, color=MAVI, edgecolor="white", linewidth=1, label="ortalama")
    for i, (m, o) in enumerate(zip(medyan, ort)):
        a2.text(m + 3, i + 0.19, f"%{m:.1f}", va="center", fontsize=7.5, color=METIN)
        a2.text(o + 3, i - 0.19, f"%{o:.0f}", va="center", fontsize=7.5, color=METIN)
    a2.set_yticks(list(y), [e for _, e in alanlar])
    a2.invert_yaxis()
    a2.set_xlim(0, max(ort) * 1.25)
    a2.xaxis.grid(True, color=IZGARA, linewidth=0.8); a2.set_axisbelow(True)
    a2.tick_params(length=0)
    a2.set_xlabel("Referansa göre mutlak hata (%)")
    a2.set_title(f"Araçsız hesapta hata (n={len(a)})", loc="left")
    a2.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    p = OUT / "sekil3_aracsiz.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    return p


def sekil_rapor() -> Path:
    df = pd.read_csv(SONUC / "rapor.csv")
    kat = ["Dayanaksız\nsayı yok", "Bölümler\ntam", "Keşif\nuyarısı", "≤ 250\nkelime", "Tüm\nkurallar"]
    seriler = []
    for s in ["v1", "v2"]:
        g = df[df.surum == s]
        seriler.append([100 * (g.dayanaksiz_sayi == 0).mean(), 100 * g.bolumler_tam.mean(),
                        100 * g.kesif_uyarisi.mean(), 100 * (g.kelime <= 250).mean(),
                        100 * g.kurallara_uygun.mean()])
    fig, ax = plt.subplots(figsize=(6.6, 3.2))
    _cubuklar(ax, kat, seriler, [MAVI, TURUNCU], ["v1 serbest", "v2 rol + kurallar + biçim örneği"], genislik=0.36)
    _eksen(ax)
    ax.set_ylabel("Raporların yüzdesi")
    ax.set_title(f"Rapor aşaması: kurallara uyum (n={df.id.nunique()} senaryo)", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.2), ncol=2, fontsize=8.5)
    fig.tight_layout()
    p = OUT / "sekil4_rapor.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    return p


def sekil_mimari() -> Path:
    fig, ax = plt.subplots(figsize=(9.2, 3.0))
    ax.set_xlim(0, 100); ax.set_ylim(0, 32.5); ax.axis("off")

    def kutu(x, y, w, h, baslik, alt, renk):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                    facecolor=renk + "1f", edgecolor=renk, linewidth=1.4))
        ax.text(x + w / 2, y + h - 2.6, baslik, ha="center", va="top", fontsize=9.5, weight="bold", color=METIN)
        ax.text(x + w / 2, y + h - 7.4, alt, ha="center", va="top", fontsize=7.6, color=METIN2, linespacing=1.35)

    def ok(x1, y1, x2, y2, yazi=None):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=11,
                                     color=METIN2, linewidth=1.1))
        if yazi:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 1.2, yazi, ha="center", va="bottom", fontsize=7.2, color=METIN2)

    kutu(0.5, 13, 13, 18, "Kullanıcı", "serbest Türkçe\nmetin\n(sohbet)", METIN2)
    kutu(18, 13, 19, 18, "1. Çıkarım", "Role + kurallar\nFew-shot (v3)\nStructured Output\n(Pydantic şema)", MAVI)
    kutu(42, 13, 19, 18, "2. Hesap", "Role + adım sırası\nTool Calling\n4 Python aracı", TURUNCU)
    kutu(66, 13, 19, 18, "3. Rapor", "Role + biçim örneği\n\"yalnızca verilen\nsayılar\" kuralı", CAMGOBEGI)
    ok(13.9, 22, 17.6, 22)
    ok(37.4, 22, 41.6, 22, "JSON")
    ok(61.4, 22, 65.6, 22, "araç\nsonuçları")
    ok(85.4, 22, 89, 22)
    ax.text(94.5, 22, "Markdown\nrapor +\ngrafik", ha="center", va="center", fontsize=8.5, color=METIN)

    # Kontrol kapısı (çıkarımın altında)
    ok(27.5, 12.4, 27.5, 8.6)
    ax.text(27.5, 7.8, "Kod kontrolü: konu dışı → ret\nşehir/tüketim eksik → soru sor",
            ha="center", va="top", fontsize=7.6, color=METIN2, linespacing=1.35)
    # Araçlar (hesabın altında)
    ax.add_patch(FancyBboxPatch((40.5, 1.2), 22, 5.6, boxstyle="round,pad=0.3,rounding_size=1",
                                facecolor="white", edgecolor=TURUNCU, linewidth=1, linestyle=(0, (3, 2))))
    ax.text(51.5, 4.0, "PVGIS verisi · boyutlandırma\nfinansal analiz (Python)", ha="center", va="center",
            fontsize=7.4, color=METIN2, linespacing=1.3)
    ax.add_patch(FancyArrowPatch((51.5, 12.4), (51.5, 7.4), arrowstyle="<|-|>", mutation_scale=9,
                                 color=TURUNCU, linewidth=1))
    ax.text(53, 9.9, "çağrı / sonuç", fontsize=7, color=METIN2, va="center")
    p = OUT / "sekil1_mimari.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    return p


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for f in (sekil_mimari, sekil_cikarim, sekil_aracsiz, sekil_rapor):
        print(f())


if __name__ == "__main__":
    main()
