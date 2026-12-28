"""Arayüzdeki örnek talepler ve anahtarsız demo için önbellekleri.

Örneklerin model cevapları .cache/ içinde repoda durur. Böylece API anahtarı olmadan da
arayüz açılıp örnek düğmeleriyle tüm zincir (çıkarım, araç çağrıları, rapor) denenebilir.
Anahtar yalnızca yeni (önbellekte olmayan) bir talep için gerekir.

Önbelleği üretmek veya kontrol etmek için:  python -m ges.ornekler
"""

from __future__ import annotations

ORNEKLER = [
    "Konya'da müstakil evde oturuyorum, aylık faturam 1800 TL civarı. Çatım güneye bakıyor, yaklaşık 40 m².",
    "İzmir Bornova'da 3 katlı apartmanın teras çatısı var, 90 metrekare. Ortak alan için ayda 600 kWh harcıyoruz.",
    "Antalya'da bir pansiyonumuz var, yılda 24 bin kWh tüketiyoruz, bütçemiz 500 bin TL.",
]


def ornekleri_calistir() -> list[tuple[str, str]]:
    """Örnekleri arayüzün varsayılan ayarlarıyla (varsayılan varsayımlar, aktif prompt sürümleri)
    çalıştırır. Önbellekte varsa API'ye gidilmez. (örnek, durum) listesi döner."""
    from .pipeline import calistir

    return [(o, calistir(o).durum) for o in ORNEKLER]


if __name__ == "__main__":
    for ornek, durum in ornekleri_calistir():
        print(f"{durum:12} {ornek}")
