"""Proje genelindeki sabitler ve kullanıcının değiştirebileceği varsayılan varsayımlar."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PROMPT_DIR = ROOT / "prompts"
CACHE_DIR = ROOT / ".cache"

load_dotenv(ROOT / ".env")

# Model ayarları (.env ile değiştirilebilir)
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
TEMPERATURE = 0.0  # tekrarlanabilir test sonuçları için

# Aktif prompt sürümleri (optimizasyon sonunda seçilen en iyi sürümler)
AKTIF_SURUM = {
    "cikarim": "v3",
    "hesap": "v1",
    "rapor": "v2",
}

# --- Varsayılan ekonomik varsayımlar -------------------------------------
# Bu değerler zamanla değişir; arayüzde kullanıcı kendi faturasına göre günceller.
# Kaynak: kullanıcının kendi faturası / dağıtım şirketi tarifesi ve güncel kurulum teklifleri.
VARSAYILAN_BIRIM_FIYAT_TL_KWH = 3.50   # vergiler dahil ortalama, mesken (tahmini)
VARSAYILAN_KURULUM_TL_KWP = 35_000.0   # anahtar teslim çatı GES, KDV dahil (tahmini)

# --- Teknik varsayımlar ------------------------------------------------------
PANEL_GUCU_WP = 550            # yaygın monokristal panel
PANEL_ALANI_M2 = 2.58          # 2278 x 1134 mm
CATI_ALAN_KATSAYISI = 1.2      # panel aralığı ve kenar boşlukları için pay
YILLIK_DEGRADASYON = 0.005     # panel verimi yılda %0,5 düşer
EKONOMIK_OMUR_YIL = 25
DC_AC_ORANI = 1.15             # panel gücü / inverter gücü
STANDART_INVERTER_KW = [3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100]
