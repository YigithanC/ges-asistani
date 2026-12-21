"""PVGIS'ten şehir bazlı güneş üretim verisini çeker ve CSV olarak kaydeder.

Kaynak: Avrupa Komisyonu JRC, PVGIS 5.3 "PVcalc" servisi (anahtarsız, ücretsiz)
https://re.jrc.ec.europa.eu/api/v5_3/PVcalc

Her şehir için 1 kWp kurulu güçte, 30° eğimli, %14 sistem kayıplı, kristal silikon
panelin yıllık üretimi (kWh/kWp, "özgül verim") beş çatı yönü için alınır.
Güney yönü için ayrıca aylık üretim kaydedilir (arayüzdeki grafik için).

Çalıştırma (bir kez yeterli, sonuç repoda):
    python data/build_city_solar.py
"""

from __future__ import annotations

import csv
import time
from pathlib import Path

import requests

API = "https://re.jrc.ec.europa.eu/api/v5_3/PVcalc"
TILT_DEG = 30
LOSS_PCT = 14

# PVGIS azimut kuralı: 0 = güney, -90 = doğu, 90 = batı
ASPECTS = {
    "guney": 0,
    "guneydogu": -45,
    "guneybati": 45,
    "dogu": -90,
    "bati": 90,
}

# İl merkezlerinin yaklaşık koordinatları (enlem, boylam)
CITIES = {
    "Adana": (37.00, 35.32),
    "Ankara": (39.93, 32.86),
    "Antalya": (36.89, 30.71),
    "Aydın": (37.85, 27.84),
    "Balıkesir": (39.65, 27.88),
    "Bursa": (40.19, 29.06),
    "Denizli": (37.78, 29.09),
    "Diyarbakır": (37.91, 40.24),
    "Edirne": (41.68, 26.56),
    "Erzurum": (39.90, 41.27),
    "Eskişehir": (39.78, 30.52),
    "Gaziantep": (37.07, 37.38),
    "Hatay": (36.20, 36.16),
    "Isparta": (37.76, 30.55),
    "İstanbul": (41.01, 28.98),
    "İzmir": (38.42, 27.14),
    "Kahramanmaraş": (37.58, 36.94),
    "Kayseri": (38.73, 35.49),
    "Kocaeli": (40.77, 29.92),
    "Konya": (37.87, 32.48),
    "Malatya": (38.35, 38.31),
    "Manisa": (38.61, 27.43),
    "Mersin": (36.81, 34.64),
    "Muğla": (37.22, 28.36),
    "Sakarya": (40.78, 30.40),
    "Samsun": (41.29, 36.33),
    "Şanlıurfa": (37.16, 38.79),
    "Tekirdağ": (40.98, 27.51),
    "Trabzon": (41.00, 39.72),
    "Van": (38.49, 43.38),
}

OUT_DIR = Path(__file__).resolve().parent


def pvcalc(lat: float, lon: float, aspect: int) -> dict:
    params = {
        "lat": lat,
        "lon": lon,
        "peakpower": 1,
        "loss": LOSS_PCT,
        "angle": TILT_DEG,
        "aspect": aspect,
        "outputformat": "json",
    }
    for attempt in range(4):
        r = requests.get(API, params=params, timeout=60)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 * (attempt + 1))
    r.raise_for_status()
    raise RuntimeError("unreachable")


def main() -> None:
    yearly_rows = []
    monthly_rows = []
    for city, (lat, lon) in CITIES.items():
        row = {"sehir": city, "enlem": lat, "boylam": lon}
        for name, aspect in ASPECTS.items():
            data = pvcalc(lat, lon, aspect)
            row[f"kwh_kwp_{name}"] = round(data["outputs"]["totals"]["fixed"]["E_y"], 1)
            if name == "guney":
                for m in data["outputs"]["monthly"]["fixed"]:
                    monthly_rows.append(
                        {"sehir": city, "ay": m["month"], "kwh_kwp": round(m["E_m"], 1)}
                    )
            time.sleep(0.2)
        yearly_rows.append(row)
        print(f"{city:15s} güney: {row['kwh_kwp_guney']} kWh/kWp")

    with open(OUT_DIR / "city_solar.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(yearly_rows[0].keys()))
        w.writeheader()
        w.writerows(yearly_rows)
    with open(OUT_DIR / "city_solar_monthly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["sehir", "ay", "kwh_kwp"])
        w.writeheader()
        w.writerows(monthly_rows)
    print(f"Yazıldı: {len(yearly_rows)} şehir")


if __name__ == "__main__":
    main()
