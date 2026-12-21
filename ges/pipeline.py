"""Prompt Chaining: üç adımlı GES boyutlandırma zinciri.

    Kullanıcı metni
      → Adım 1 ÇIKARIM  (Structured Output; zero-shot / few-shot sürümleri)
      → [kontrol: konu dışı mı? şehir ve tüketim var mı?]
      → Adım 2 HESAP    (Tool Calling; sayıları Python araçları üretir)
      → Adım 3 RAPOR    (Role + biçim örneği + "yalnızca verilen sayılar" kuralı)

Her adımın çıktısı bir sonrakinin girdisidir. Ara çıktılar arayüzde gösterilir ve
değerlendirme betiği tarafından ayrı ayrı ölçülür.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from google.genai import types
from pydantic import ValidationError

from . import config
from .llm import prompt_oku, uret
from .schemas import KullaniciIhtiyaci
from .tools import ARACLAR, araci_calistir

MAKS_ARAC_TURU = 8


# ---------------------------------------------------------------------------
# Adım 1: Çıkarım
# ---------------------------------------------------------------------------
@dataclass
class CikarimSonucu:
    ihtiyac: KullaniciIhtiyaci | None
    ham_cikti: str
    dogrudan_json: bool          # cevap hiçbir temizlik yapılmadan json.loads ile okunabildi mi
    hata: str | None = None


def _json_ayikla(metin: str) -> tuple[dict | None, bool]:
    """Önce olduğu gibi dener; olmazsa ```json ... ``` bloğunu veya ilk {...} kısmını alır."""
    try:
        return json.loads(metin), True
    except (json.JSONDecodeError, TypeError):
        pass
    m = re.search(r"\{.*\}", metin or "", re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0)), False
        except json.JSONDecodeError:
            pass
    return None, False


def cikarim(metin: str, surum: str = config.AKTIF_SURUM["cikarim"]) -> CikarimSonucu:
    sistem = prompt_oku("cikarim", surum)
    kullanici = f"Müşteri metni:\n<<<\n{metin}\n>>>"
    if surum == "v1":
        # v1: şema yalnızca prompt metninde; model serbest metin döndürebilir
        cfg = types.GenerateContentConfig(system_instruction=sistem, temperature=config.TEMPERATURE)
    else:
        # v2+: Structured Output, şema API düzeyinde zorlanır
        cfg = types.GenerateContentConfig(
            system_instruction=sistem,
            temperature=config.TEMPERATURE,
            response_mime_type="application/json",
            response_schema=KullaniciIhtiyaci,
        )
    cevap = uret(kullanici, cfg)
    ham = cevap.text or ""
    veri, dogrudan = _json_ayikla(ham)
    if veri is None:
        return CikarimSonucu(None, ham, False, "JSON ayrıştırılamadı")
    try:
        return CikarimSonucu(KullaniciIhtiyaci.model_validate(veri), ham, dogrudan)
    except ValidationError as e:
        return CikarimSonucu(None, ham, dogrudan, f"Şemaya uymuyor: {e.error_count()} hata")


# ---------------------------------------------------------------------------
# Adım 2: Hesap (Tool Calling)
# ---------------------------------------------------------------------------
@dataclass
class AracCagrisi:
    ad: str
    argumanlar: dict
    sonuc: dict


@dataclass
class HesapSonucu:
    cagrilar: list[AracCagrisi]
    sonuclar: dict[str, dict]     # her aracın son başarılı çıktısı
    notlar: str
    hata: str | None = None


def varsayilan_varsayimlar() -> dict:
    return {
        "birim_fiyat_tl_kwh": config.VARSAYILAN_BIRIM_FIYAT_TL_KWH,
        "kurulum_maliyeti_tl_kwp": config.VARSAYILAN_KURULUM_TL_KWP,
    }


def hesap(
    ihtiyac: KullaniciIhtiyaci,
    varsayimlar: dict,
    surum: str = config.AKTIF_SURUM["hesap"],
) -> HesapSonucu:
    girdi = {
        "ihtiyac": ihtiyac.model_dump(exclude={"eksik_bilgiler", "konu_disi"}),
        "varsayimlar": varsayimlar,
    }
    contents: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=json.dumps(girdi, ensure_ascii=False))])
    ]
    cfg = types.GenerateContentConfig(
        system_instruction=prompt_oku("hesap", surum),
        temperature=config.TEMPERATURE,
        tools=ARACLAR,
        # Otomatik çağırmayı kapatıyoruz: döngüyü kendimiz yönetip her çağrıyı kaydediyoruz
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    cagrilar: list[AracCagrisi] = []
    sonuclar: dict[str, dict] = {}
    notlar = ""
    for _ in range(MAKS_ARAC_TURU):
        cevap = uret(contents, cfg)
        istekler = cevap.function_calls or []
        if not istekler:
            notlar = (cevap.text or "").strip()
            break
        # modelin çağrı isteğini geçmişe ekle, araçları çalıştır, sonuçları geri gönder
        contents.append(cevap.candidates[0].content)
        parcalar = []
        for istek in istekler:
            args = dict(istek.args or {})
            sonuc = araci_calistir(istek.name, args)
            cagrilar.append(AracCagrisi(istek.name, args, sonuc))
            if "hata" not in sonuc:
                sonuclar[istek.name] = sonuc
            parcalar.append(
                types.Part.from_function_response(name=istek.name, response={"result": sonuc}, id=istek.id)
            )
        contents.append(types.Content(role="user", parts=parcalar))
    else:
        return HesapSonucu(cagrilar, sonuclar, notlar, "Araç turu sınırı aşıldı")

    eksik = [a for a in ("sistem_boyutlandir", "finansal_analiz") if a not in sonuclar]
    hata = f"Tamamlanmayan hesap: {', '.join(eksik)}" if eksik else None
    return HesapSonucu(cagrilar, sonuclar, notlar, hata)


# ---------------------------------------------------------------------------
# Adım 3: Rapor
# ---------------------------------------------------------------------------
def rapor(
    ihtiyac: KullaniciIhtiyaci,
    hesap_sonucu: HesapSonucu,
    varsayimlar: dict,
    surum: str = config.AKTIF_SURUM["rapor"],
) -> str:
    girdi = {
        "ihtiyac": ihtiyac.model_dump(exclude={"eksik_bilgiler", "konu_disi"}, exclude_none=True),
        "hesap": hesap_sonucu.sonuclar,
        "varsayimlar": varsayimlar,
        "notlar": hesap_sonucu.notlar,
    }
    cfg = types.GenerateContentConfig(system_instruction=prompt_oku("rapor", surum), temperature=config.TEMPERATURE)
    return (uret(json.dumps(girdi, ensure_ascii=False, indent=1), cfg).text or "").strip()


# ---------------------------------------------------------------------------
# Zincirin tamamı
# ---------------------------------------------------------------------------
EKSIK_SORULARI = {
    "sehir": "Hangi ildesiniz? (Üretim, şehrin güneşlenmesine göre hesaplanıyor.)",
    "tuketim": "Aylık ortalama elektrik faturanız (TL) veya tüketiminiz (kWh) ne kadar?",
}
KONU_DISI_MESAJI = (
    "Ben yalnızca çatı/arazi güneş enerjisi sistemi (GES) ön boyutlandırması yapabiliyorum. "
    "Şehrinizi ve aylık elektrik faturanızı veya tüketiminizi yazarsanız hesaplayabilirim."
)


@dataclass
class ZincirSonucu:
    durum: str                                  # tamam | konu_disi | eksik_bilgi | hata
    mesaj: str = ""                             # kullanıcıya gösterilecek ana metin
    cikarim: CikarimSonucu | None = None
    hesap: HesapSonucu | None = None
    varsayimlar: dict = field(default_factory=dict)


def calistir(metin: str, varsayimlar: dict | None = None, surumler: dict | None = None) -> ZincirSonucu:
    varsayimlar = varsayimlar or varsayilan_varsayimlar()
    surumler = {**config.AKTIF_SURUM, **(surumler or {})}

    c = cikarim(metin, surumler["cikarim"])
    if c.ihtiyac is None:
        return ZincirSonucu("hata", f"Talep anlaşılamadı ({c.hata}). Lütfen tekrar yazın.", c, None, varsayimlar)
    if c.ihtiyac.konu_disi:
        return ZincirSonucu("konu_disi", KONU_DISI_MESAJI, c, None, varsayimlar)

    # Modelin eksik listesine ek olarak koddan da kontrol (savunma katmanı)
    eksikler = sorted(set(c.ihtiyac.eksik_bilgiler) | set(c.ihtiyac.kritik_eksikler()))
    eksikler = [e for e in eksikler if e in EKSIK_SORULARI]
    if eksikler:
        sorular = "\n".join(f"- {EKSIK_SORULARI[e]}" for e in eksikler)
        return ZincirSonucu("eksik_bilgi", f"Hesap için birkaç bilgiye ihtiyacım var:\n{sorular}", c, None, varsayimlar)

    h = hesap(c.ihtiyac, varsayimlar, surumler["hesap"])
    if h.hata:
        return ZincirSonucu("hata", f"Hesap tamamlanamadı: {h.hata}", c, h, varsayimlar)

    r = rapor(c.ihtiyac, h, varsayimlar, surumler["rapor"])
    return ZincirSonucu("tamam", r, c, h, varsayimlar)
