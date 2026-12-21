"""Structured Output şemaları.

Adım 1'in (çıkarım) çıktısı bu Pydantic modeline uymak zorundadır.
v2 ve v3 promptlarında şema Gemini'ye `response_schema` olarak verilir; böylece
model şema dışı JSON üretemez. v1'de şema yalnızca prompt metninde anlatılır.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

CatiYonu = Literal["guney", "guneydogu", "guneybati", "dogu", "bati", "kuzey", "duz", "bilinmiyor"]
TesisTipi = Literal["mesken", "ticari", "tarimsal", "bilinmiyor"]


class KullaniciIhtiyaci(BaseModel):
    """Kullanıcının serbest metninden çıkarılan, GES boyutlandırması için gereken bilgiler."""

    sehir: str | None = Field(None, description="İl adı. Belirtilmemişse null.")
    yillik_tuketim_kwh: float | None = Field(None, description="Yıllık tüketim, kWh.")
    aylik_tuketim_kwh: float | None = Field(None, description="Ortalama aylık tüketim, kWh.")
    aylik_fatura_tl: float | None = Field(None, description="Ortalama aylık fatura, TL.")
    cati_alani_m2: float | None = Field(None, description="Kullanılabilir çatı/arazi alanı, m².")
    cati_yonu: CatiYonu = Field("bilinmiyor", description="Çatının baktığı yön.")
    butce_tl: float | None = Field(None, description="Belirtilen bütçe, TL.")
    tesis_tipi: TesisTipi = Field("bilinmiyor", description="Kullanım tipi.")
    ek_notlar: str | None = Field(None, description="Boyutlandırmayı etkileyebilecek diğer bilgiler.")
    eksik_bilgiler: list[str] = Field(
        default_factory=list,
        description="Hesap için eksik olan kritik bilgiler: 'sehir' ve/veya 'tuketim'.",
    )
    konu_disi: bool = Field(False, description="İstek GES/güneş enerjisiyle ilgisizse true.")

    def tuketim_var_mi(self) -> bool:
        return any(
            v is not None and v > 0
            for v in (self.yillik_tuketim_kwh, self.aylik_tuketim_kwh, self.aylik_fatura_tl)
        )

    def kritik_eksikler(self) -> list[str]:
        """Model ne derse desin, eksikleri koddan da kontrol ederiz (savunma katmanı)."""
        eksik = []
        if not self.sehir:
            eksik.append("sehir")
        if not self.tuketim_var_mi():
            eksik.append("tuketim")
        return eksik
