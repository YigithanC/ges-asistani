"""Gemini bağlantısı: istemci, disk önbelleği ve kota (429) hatalarında yeniden deneme.

Önbellek: aynı model + aynı prompt + aynı ayarlarla yapılan çağrının cevabı .cache/
klasörüne yazılır. Değerlendirme betiği tekrar çalıştırıldığında ücretsiz katmanın
günlük kotası harcanmaz ve sonuçlar birebir tekrarlanabilir olur.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from functools import lru_cache

from google import genai
from google.genai import errors, types

from . import config


class AnahtarYokHatasi(RuntimeError):
    pass


# Bu çalıştırmada okunan/yazılan önbellek dosyaları (eski, artık kullanılmayanları temizlemek için)
KULLANILAN_ONBELLEK: set[str] = set()


def anahtar_var() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))


@lru_cache(maxsize=1)
def istemci() -> genai.Client:
    anahtar = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not anahtar:
        raise AnahtarYokHatasi(
            "GEMINI_API_KEY bulunamadı. Proje klasöründe .env dosyası oluşturup "
            "GEMINI_API_KEY=... satırını ekleyin (.env.example dosyasına bakın)."
        )
    return genai.Client(api_key=anahtar)


def _anahtar(model: str, contents, cfg: types.GenerateContentConfig) -> str:
    def dump(x):
        if hasattr(x, "model_dump"):
            return x.model_dump(mode="json", exclude_none=True)
        if isinstance(x, list):
            return [dump(i) for i in x]
        return x

    cfg_dict = cfg.model_dump(mode="json", exclude_none=True, exclude={"tools", "response_schema"})
    # araçlar ve şema Python nesneleri olabilir; adlarıyla temsil edilir
    cfg_dict["_tools"] = [getattr(t, "__name__", str(t)) for t in (cfg.tools or [])]
    cfg_dict["_schema"] = getattr(cfg.response_schema, "__name__", None)
    blob = json.dumps({"m": model, "c": dump(contents), "cfg": cfg_dict}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]


def _bekleme_suresi(hata: errors.APIError, deneme: int) -> float:
    m = re.search(r"retry in ([\d.]+)s", str(hata)) or re.search(r"'retryDelay': '(\d+)s'", str(hata))
    return float(m.group(1)) + 1 if m else min(60, 5 * 2**deneme)


def uret(
    contents,
    cfg: types.GenerateContentConfig,
    model: str | None = None,
    onbellek: bool = True,
    max_deneme: int = 5,
) -> types.GenerateContentResponse:
    """generate_content sarmalayıcısı: önbellek + 429/503 için yeniden deneme."""
    model = model or config.MODEL
    yol = config.CACHE_DIR / f"{_anahtar(model, contents, cfg)}.json"
    KULLANILAN_ONBELLEK.add(yol.name)
    if onbellek and yol.exists():
        return types.GenerateContentResponse.model_validate_json(yol.read_text(encoding="utf-8"))

    for deneme in range(max_deneme):
        try:
            cevap = istemci().models.generate_content(model=model, contents=contents, config=cfg)
            break
        except errors.APIError as e:
            if e.code in (429, 500, 503) and deneme < max_deneme - 1:
                time.sleep(_bekleme_suresi(e, deneme))
                continue
            raise

    if onbellek:
        config.CACHE_DIR.mkdir(exist_ok=True)
        yol.write_text(cevap.model_dump_json(exclude_none=True), encoding="utf-8")
    return cevap


def prompt_oku(asama: str, surum: str) -> str:
    """prompts/<asama>/<surum>.md dosyasını okur."""
    return (config.PROMPT_DIR / asama / f"{surum}.md").read_text(encoding="utf-8").strip()


def prompt_surumleri(asama: str) -> list[str]:
    return sorted(p.stem for p in (config.PROMPT_DIR / asama).glob("v*.md"))
