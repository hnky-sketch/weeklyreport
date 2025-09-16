import io
import csv
import re
from datetime import date, timedelta
from urllib.parse import urlparse

import pandas as pd
import streamlit as st

# ===================== PAGE CONFIG =====================
st.set_page_config(page_title="Haftalık Sektörel Haber Bülteni", page_icon="📰", layout="wide")
st.title("📰 Haftalık Sektörel Haber Bülteni (HTML çıktı, ek paket yok)")
st.caption("CSV/Google Sheet'ten haftalık bülten üretir, HTML indirir; tarayıcıdan PDF'e yazdırabilirsiniz.")

# ===================== HELPERS =====================

def normalize_title(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = s.lower()
    s = re.sub(r"[^a-zçğıöşü0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def extract_domain(link: str) -> str:
    try:
        host = urlparse(str(link)).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""

def default_commentary(title: str, summary: str) -> str:
    base = "Teknik ve hukuki değerlendirme: "
    t = (str(title or "") + " " + str(summary or "")).lower()
    hints = []
    if any(k in t for k in ["imar","plan","1/","parsel","kaks","taks","emsal","rezerv","riskli alan"]):
        hints.append("imar ve planlama mevzuatı çerçevesinde parsel bazlı etkiler ve müktesep haklar dikkate alınmalıdır")
    if any(k in t for k in ["kamulaştırma","acele","idare","belediye"]):
        hints.append("idari işlemin sebep, konu ve maksat unsurları ile kamu yararı gerekçesinin şeffaflığı önemlidir")
    if any(k in t for k in ["çevre","esg","atıksu","iklim","sürdürülebilir"]):
        hints.append("ÇED yükümlülükleri ve sürdürülebilirlik göstergeleri proje maliyetlerine yansıtılmalıdır")
    if any(k in t for k in ["altyapı","enerji","iletim","şebeke","gis"]):
        hints.append("altyapı koordinasyonu ve CBS/veri standardizasyonu erken aşamada planlanmalıdır")
    if any(k in t for k in ["mahkeme","yargıtay","danıştay","dava","içtihat"]):
        hints.append("yargı içtihatları ve usuli süreler gözetilerek risk senaryoları oluşturulmalıdır")
    if not hints:
        hints.append("arazi/koordinat verileri, mülkiyet ve izin süreçleri eşgüdümlü yönetilmelidir")
    return base + "; ".join(hints) + "."

def parse_date(s):
    # Çok gevşek tarih ayrıştırma
    try:
        return pd.to_datetime(s, dayfirst=True, errors="coerce").date()
    except Exception:
        return None

def ensure_columns(df: pd.DataFrame) -> pd.DataFrame:
    # Zorunlu
    for col in ["Tarih","Başlık","Link"]:
        if col not in df.columns:
            df[col] = ""
    # Opsiyonel
    for col in ["Açıklama","Kategori","Önem","Yorum"]:
        if col not in df.columns:
            df[col] = ""
    # Tür/NaN düzeltmeleri
    df["Tarih_parsed"] = df["Tarih"].apply(parse_date)
    for c in ["Başlık","Açıklama","Kategori","Yorum","Link"]:
        df[c] = df[c].fillna("").astype(str)
    if "Önem" in df.columns:
        df["Önem"] = pd.to_numeric(df["Önem"], errors="coerce").fillna(0)
    return df

def compute_popularity(df: pd.DataFrame) -> pd.DataFrame:
    df["__norm_title"] = df["Başlık"].apply(normalize_title)
    df["__domain"] = df["Link"].apply(extract_domain)

    counts = df.groupby("__norm_title").size().rename("__title_count")
    domain_counts = df.groupby("__norm_title")["__domain"].nunique().rename("__domain_uniq")
    df = df.merge(counts, on="__norm_title", how="left")
    df = df.merge(domain_counts, on="__norm_title", how="left")

    df["__popularity"] = df["__title_count"]*1.0 + df["__domain_uniq"]*0.6
    if "Önem" in df.columns:
        df["__popularity"] = df["__popularity"] + df["Önem"]*0.8
    return df

def safe(row, col):
    # Series/Row güvenli erişim
    try:
        v = row[col]
        if isinstance(v, str):
            return v
        return "" if pd.isna(v) else str(v)
    except Exception:
        return ""

def make_comment(row):
    y = safe(row, "Yorum").strip()
    if y:
        return y
    return default_commentary(safe(row, "Başlık"), safe(row, "Açıklama"))

def html_report(rows, title, subtitle):
    css = """
    <style>
    body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color:#222; }
    .wrap { max-width: 900px; margin: 0 auto; }
    .hdr { border-bottom: 1px solid #eee; padding-bottom: 10px; margin-bottom: 14px; }
    h1 { margin: 0 0 4px 0; }
    .sub { color: #666; margin-bottom: 16px; }
    .item { padding: 14px 16px; border: 1px solid #eee; border-radius: 12px; margin-bottom: 12px; background: #fff; }
    .title { font-weight: 700; font-size: 18px; margin-bottom: 4px; }
    .meta { color: #888; font-size: 12px; margin-bottom: 8px; }
    .desc { margin-bottom: 6px; }
    .comment { font-style: italic; }
    a { color: #175cd3; text-decoration: none; }
    </style>
    """
    head = f"""
    <div class="wrap">
      <div class="hdr">
        <h1>{title}</h1>
        <div class="sub">{subtitle}</div>
      </div>
    """
    items = []
    for r in rows:
        items.append(f"""
        <div class="item">
          <div class="title">{r.get('Başlık','(Başlık yok)')}</div>
          <div class="meta">{r.get('Tarih','')} • {r.get('Kategori','Genel')} • {r.get('__domain','')}</div>
          {f"<div class='desc'>{r.get('Açıklama','')}</div>" if r.get("Açıklama") else ""}
          {f"<div class='comment'><b>Yorum:</b> {r.get('Yorum','')}</div>" if r.get("Yorum") else ""}
          {f"<div><a href='{r.get('Link','')}' target='_blank'>{r.get('Link','')}</a></div>" if r.get("Link") else ""}
        </div>
        """)
    tail = "</div>"
    return "<!doctype html><html><head><meta charset='utf-8'>"+css+"</head><body>"+head+"".join(items)+tail+"</body></html>"

# ---------------- Robust CSV Loader ----------------
def robust_read_csv(obj):
    """
    CSV'yi mümkün olduğunca dayanıklı okur:
    - UTF-8-SIG
    - engine='python' + sep=None (Sniffer)
    - Fallback: [',',';','|','\\t'] + on_bad_lines='skip'
    obj: file-like veya URL string
    """
    # 1) Basit deneme
    try:
        return pd.read_csv(obj, encoding="utf-8-sig")
    except Exception:
        pass

    # 2) Sniffer ile dene
    try:
        return pd.read_csv(obj, engine="python", sep=None, encoding="utf-8-sig")
    except Exception:
        pass

    # 3) Yaygın ayraçlar
    seps = [",",";","|","\t"]
    is_filelike = hasattr(obj, "read")
    for sep in seps:
        try:
            if is_filelike and hasattr(obj, "seek"):
                obj.seek(0)
            return pd.read_csv(obj, engine="python", sep=sep, encoding="utf-8-sig",
                               quoting=csv.QUOTE_MINIMAL, on_bad_lines="skip")
        except Exception:
            continue

    # 4) Olmadıysa hata ver
    raise RuntimeError("CSV okunamadı; lütfen ayraç (delimiter) ve tırnaklamayı kontrol edin.")

# ===================== SIDEBAR: DATA INPUT =====================
st.sidebar.header("🔧 Veri Kaynağı")
mode = st.sidebar.radio("Veri Girişi", ["CSV Yükle", "Google Sheet (CSV URL)"])

df = None
if mode == "CSV Yükle":
    f = st.sidebar.file_uploader("CSV dosyası (UTF-8)", type=["csv"])
    if f is not None:
        df = robust_read_csv(f)
else:
    url = st.sidebar.text_input("Google Sheet CSV bağlantısı (…/export?format=csv)")
    if url:
        # URL string'ine de robust okuyucu uygula (seek yok; yine de farklı modları dener)
        try:
            df = robust_read_csv(url)
        except Exception as e:
            st.sidebar.error(f"URL okunamadı: {e}")

# ===================== SIDEBAR: CACHE CLEAN =====================
st.sidebar.markdown("### 🚿 Önbellek")
if st.sidebar.button("Önbelleği temizle ve yeniden başlat"):
    try:
        st.cache_data.clear()
    except Exception:
        pass
    try:
        st.cache_resource.clear()
    except Exception:
        pass
    st.success("Önbellek temizlendi. Uygulama yeniden başlatılıyor…")
    st.experimental_rerun()

# ===================== MAIN: DATA TABLE =====================
if df is not None:
    df = ensure_columns(df)
    st.success(f"{len(df)} satır yüklendi.")
    st.dataframe(
        df[["Tarih","Başlık","Link","Açıklama","Kategori","Önem","Yorum"]]
        .sort_values("Tarih", ascending=False),
        use_container_width=True
    )
else:
    st.info("Zorunlu sütunlar: Tarih, Başlık, Link. (Opsiyonel: Açıklama, Kategori, Önem, Yorum)")

# ===================== WEEK SELECTION =====================
st.sidebar.header("🗓️ Hafta Seçimi")
today = date.today()
weekday = today.weekday()  # Pazartesi=0
default_start = today - timedelta(days=weekday+7)
default_end = default_start + timedelta(days=6)
c1, c2 = st.sidebar.columns(2)
start_date = c1.date_input("Başlangıç (Pzt)", value=default_start)
end_date = c2.date_input("Bitiş (Paz)", value=default_end)
st.sidebar.caption(f"Varsayılan: Geçen hafta ({default_start} → {default_end})")

# ===================== GENERATE =====================
st.header("📄 Bülten Oluştur")
title_input = st.text_input("Bülten Başlığı", value="Haftalık Sektörel Haber Bülteni")
sub_input = st.text_input("Alt Başlık", value=f"{start_date} – {end_date} arasındaki haberler")

if st.button("RAPOR ÜRET (HTML İndir)"):
    if df is None or df.empty:
        st.error("Önce veri yükleyin.")
    else:
        mask = (df["Tarih_parsed"]>=start_date) & (df["Tarih_parsed"]<=end_date)
        dfw = df.loc[mask].copy()

        if dfw.empty:
            st.warning("Seçili hafta için kayıt bulunamadı.")
        else:
            # Popülerlik + alanların güvenli set edilmesi
            dfw = compute_popularity(dfw)
            for col in ["Yorum","Başlık","Açıklama","Kategori","Link"]:
                if col not in dfw.columns:
                    dfw[col] = ""
                dfw[col] = dfw[col].fillna("").astype(str)

            # Yorumları üret (güvenli)
            dfw["Yorum"] = dfw.apply(make_comment, axis=1)

            # Sırala
            dfw = dfw.sort_values(["__popularity","Tarih_parsed"], ascending=[False, False])

            # Rapor HTML
            dfw["Tarih"] = dfw["Tarih_parsed"].astype(str)
            rows = dfw.to_dict(orient="records")
            html = html_report(rows, title_input, sub_input)

            st.success(f"{len(dfw)} haber rapora aktarıldı.")
            st.download_button(
                "HTML'yi indir",
                data=html.encode("utf-8"),
                file_name=f"haftalik_bulten_{start_date}_{end_date}.html",
                mime="text/html",
            )

st.markdown("---")
st.markdown("**PDF ipucu:** İndirilen HTML dosyasını açın → Ctrl/Cmd+P → **PDF olarak yazdır**.")
