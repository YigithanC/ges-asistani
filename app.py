"""GES Boyutlandırma Asistanı: Streamlit web arayüzü.

Çalıştırma:  streamlit run app.py
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from ges import config
from ges.llm import AnahtarYokHatasi, anahtar_var, prompt_oku, prompt_surumleri
from ges.ornekler import ORNEKLER
from ges.pipeline import ZincirSonucu, calistir
from ges.tools import aylik_uretim_profili, mevcut_sehirler

AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
ANAHTARSIZ_NOT = (
    "**API anahtarı bulunamadı: demo modu.** Aşağıdaki örnek talepler, varsayılan ayarlarla "
    "önbellekteki model cevaplarından çalışır. Kendi metninizi denemek veya ayarları değiştirmek için "
    "ücretsiz bir Gemini anahtarı alıp `.env` dosyasına `GEMINI_API_KEY=...` yazın (README › Kurulum)."
)


def tr_sayi(x: float, ondalik: int = 0) -> str:
    s = f"{x:,.{ondalik}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


st.set_page_config(page_title="GES Boyutlandırma Asistanı", page_icon="☀️", layout="wide")

# --- Kenar çubuğu: varsayımlar ve prompt sürümleri ----------------------------
with st.sidebar:
    st.header("Varsayımlar")
    st.caption("Kendi faturanıza ve aldığınız tekliflere göre güncelleyin.")
    birim_fiyat = st.number_input(
        "Elektrik birim fiyatı (TL/kWh, vergiler dahil)",
        min_value=0.5, max_value=50.0, value=config.VARSAYILAN_BIRIM_FIYAT_TL_KWH, step=0.1,
    )
    kurulum = st.number_input(
        "Kurulum maliyeti (TL/kWp, anahtar teslim)",
        min_value=5_000.0, max_value=200_000.0, value=config.VARSAYILAN_KURULUM_TL_KWP, step=1_000.0,
    )
    st.divider()
    st.header("Prompt sürümleri")
    st.caption("Optimizasyon sürecindeki sürümleri karşılaştırmak için.")
    surumler = {}
    for asama, etiket in [("cikarim", "1. Çıkarım"), ("hesap", "2. Hesap"), ("rapor", "3. Rapor")]:
        secenekler = prompt_surumleri(asama)
        surumler[asama] = st.selectbox(
            etiket, secenekler, index=secenekler.index(config.AKTIF_SURUM[asama])
        )
    st.divider()
    st.caption(f"Model: `{config.MODEL}`")
    st.caption(f"Güneş verisi: PVGIS 5.3, {len(mevcut_sehirler())} il")
    if st.button("Sohbeti temizle", use_container_width=True):
        st.session_state.mesajlar = []
        st.rerun()

varsayimlar = {"birim_fiyat_tl_kwh": birim_fiyat, "kurulum_maliyeti_tl_kwp": kurulum}

# --- Başlık -----------------------------------------------------------------------
st.title("☀️ GES Boyutlandırma Asistanı")
st.write(
    "Evinizi veya işyerinizi kendi cümlelerinizle anlatın: **şehir**, **aylık fatura veya tüketim**, "
    "varsa **çatı alanı, yönü ve bütçe**. Asistan güneş enerjisi sisteminizi ön boyutlandırır."
)

if not anahtar_var():
    st.info(ANAHTARSIZ_NOT)

if "mesajlar" not in st.session_state:
    st.session_state.mesajlar = []


def detaylari_goster(sonuc: ZincirSonucu, surumler: dict) -> None:
    """Zincirin ara adımlarını şeffaf biçimde gösterir."""
    sekmeler = st.tabs(["📊 Özet", "1️⃣ Çıkarım (JSON)", "2️⃣ Araç çağrıları", "3️⃣ Promptlar"])

    with sekmeler[0]:
        if sonuc.hesap and "sistem_boyutlandir" in sonuc.hesap.sonuclar:
            s = sonuc.hesap.sonuclar["sistem_boyutlandir"]
            f = sonuc.hesap.sonuclar.get("finansal_analiz", {})
            k = st.columns(4)
            k[0].metric("Kurulu güç", f"{tr_sayi(s['kurulu_guc_kwp'], 2)} kWp")
            k[1].metric("Panel", f"{s['panel_sayisi']} × {s['panel_gucu_wp']} Wp")
            k[2].metric("Yıllık üretim", f"{tr_sayi(s['yillik_uretim_kwh'])} kWh")
            if f:
                k[3].metric("Geri ödeme", f"{tr_sayi(f['basit_geri_odeme_yil'], 1)} yıl")
            gunes = sonuc.hesap.sonuclar.get("sehir_gunes_verisi", {})
            profil = aylik_uretim_profili(gunes.get("sehir", ""), s["yillik_uretim_kwh"])
            if profil:
                st.caption(f"Aylık üretim tahmini, {gunes['sehir']} (kWh; toplam = yıllık üretim, "
                           "aylık dağılım PVGIS profilinden)")
                st.bar_chart(pd.DataFrame({"Üretim (kWh)": profil}, index=pd.Index(AYLAR, name="Ay")),
                             sort=False)
        else:
            st.info("Bu adımda hesap yapılmadı.")

    with sekmeler[1]:
        c = sonuc.cikarim
        if c:
            st.caption(f"Prompt sürümü: {surumler['cikarim']} · Doğrudan geçerli JSON: {'evet' if c.dogrudan_json else 'hayır'}")
            if c.ihtiyac:
                st.json(c.ihtiyac.model_dump())
            else:
                st.error(c.hata)
                st.code(c.ham_cikti)

    with sekmeler[2]:
        if sonuc.hesap:
            for i, cg in enumerate(sonuc.hesap.cagrilar, 1):
                hata = "hata" in cg.sonuc
                with st.expander(f"{i}. `{cg.ad}` {'⚠️' if hata else '✅'}", expanded=False):
                    st.write("**Model'in gönderdiği argümanlar**")
                    st.json(cg.argumanlar)
                    st.write("**Python aracının döndürdüğü sonuç**")
                    st.json(cg.sonuc)
            if sonuc.hesap.notlar:
                st.write("**Hesap aşamasının notları**")
                st.markdown(sonuc.hesap.notlar)
        else:
            st.info("Araç çağrısı yapılmadı.")

    with sekmeler[3]:
        for asama in ("cikarim", "hesap", "rapor"):
            with st.expander(f"{asama} / {surumler[asama]}"):
                st.code(prompt_oku(asama, surumler[asama]), language="markdown")


# --- Sohbet geçmişi ---------------------------------------------------------------
for m in st.session_state.mesajlar:
    with st.chat_message(m["rol"]):
        st.markdown(m["metin"])
        if m.get("sonuc"):
            detaylari_goster(m["sonuc"], m["surumler"])

# --- Yeni girdi ---------------------------------------------------------------------
girdi = st.chat_input("Örn: Kayseri'de evim var, faturam ayda 1500 TL...") or st.session_state.pop("bekleyen", None)

# Örnek butonları yalnızca boş sohbette (ve bu çalıştırmada girdi yokken) gösterilir
if not st.session_state.mesajlar and not girdi:
    st.caption("Örnekler:")
    for i, ornek in enumerate(ORNEKLER):
        if st.button(ornek, key=f"ornek{i}"):
            st.session_state.bekleyen = ornek
            st.rerun()

if girdi:
    st.session_state.mesajlar.append({"rol": "user", "metin": girdi})
    with st.chat_message("user"):
        st.markdown(girdi)

    # Eksik bilgi sorulduysa kullanıcının tüm mesajları birlikte değerlendirilir
    talep = "\n".join(m["metin"] for m in st.session_state.mesajlar if m["rol"] == "user")
    with st.chat_message("assistant"):
        try:
            with st.status("Hesaplanıyor...", expanded=False) as durum:
                st.write("1. Talep JSON'a çevriliyor...")
                sonuc = calistir(talep, varsayimlar, surumler)
                durum.update(label="Tamamlandı", state="complete")
        except AnahtarYokHatasi as e:
            st.session_state.mesajlar.pop()  # başarısız mesaj geçmişte kalmasın
            st.error(
                "Bu talep önbellekte yok ve API anahtarı bulunamadı. Anahtarsız yalnızca örnek talepler "
                "varsayılan ayarlarla çalışır.\n\n" + str(e)
            )
            st.stop()
        except Exception as e:  # noqa: BLE001 — kullanıcıya anlaşılır hata göster
            st.session_state.mesajlar.pop()
            st.error(f"Model çağrısında hata: {e}")
            st.stop()

        st.markdown(sonuc.mesaj)
        detaylari_goster(sonuc, surumler)
    st.session_state.mesajlar.append(
        {"rol": "assistant", "metin": sonuc.mesaj, "sonuc": sonuc, "surumler": dict(surumler)}
    )
