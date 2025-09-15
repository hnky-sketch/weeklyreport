import re
from datetime import date, timedelta
from urllib.parse import urlparse
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Haftalık Sektörel Haber Bülteni", page_icon="📰", layout="wide")
st.title("📰 Haftalık Sektörel Haber Bülteni (HTML çıktı, ek paket yok)")
st.caption("CSV/Google Sheet'ten haftalık bülten üretir, HTML indirtiyor (tarayıcıdan PDF'e yazdırabilirsiniz).")

# ---------- helpers ----------
def normalize_title(s):
    if not isinstance(s, str): return ""
    s = s.lower()
    s = re.sub(r"[^a-zçğıöşü0-9\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def extract_domain(link):
    try:
        host = urlparse(link).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""

def default_commentary(title, summary):
    base = "Teknik ve hukuki değerlendirme: "
    t = ((title or "") + " " + (summary or "")).lower()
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
    try:
        return pd.to_datetime(s, dayfirst=True).date()
    except Exception:
        try:
            return pd.to_datetime(s).date()
        except Exception:
            return None

def ensure_columns(df):
    for col in ["Tarih","Başlık","Link"]:
        if col not in df.columns: df[col] = ""
    for col in ["Açıklama","Kategori","Önem","Yorum"]:
        if col not in df.columns: df[col] = ""
    df["Tarih_parsed"] = df["Tarih"].apply(parse_date)
    return df

def compute_popularity(df):
    df["__norm_title"] = df["Başlık"].apply(normalize_title)
    df["__domain"] = df["Link"].apply(extract_domain)
    counts = df.groupby("__norm_title").size().rename("__title_count")
    domain_counts = df.groupby("__norm_title")["__domain"].nunique().rename("__domain_uniq")
    df = df.merge(counts, on="__norm_title", how="left")
    df = df.merge(domain_counts, on="__norm_title", how="left")
    df["__popularity"] = df["__title_count"]*1.0 + df["__domain_uniq"]*0.6
    if "Önem" in df.columns:
        df["Önem"] = pd.to_numeric(df["Önem"], errors="coerce").fillna(0)
        df["__popularity"] += df["Önem"]*0.8
    return df

def html_report(rows, title, subtitle):
    css = """
    <style>
    body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; }
    .wrap { max-width: 900px; margin: 0 auto; }
    h1 { margin: 0 0 4px 0; }
    .sub { color: #666; margin-bottom: 16px; }
    .item { padding: 14px 16px; border: 1px solid #eee; border-radius: 12px; margin-bottom: 12px; background: #fff; }
    .title { font-weight: 700; font-size: 18px; margin-bottom: 4px; }
    .meta { color: #888; font-size: 12px; margin-bottom: 8px; }
    .desc { margin-bottom: 6px; }
    .comment { font-style: italic; }
    a { color: #175cd3; text-decoration: none; }
    .hdr { border-bottom: 1px solid #eee; padding-bottom: 10px; margin-bottom: 14px; }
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
          <div class="title">{r['Başlık']}</div>
          <div class="meta">{r['Tarih']} • {r.get('Kategori','Genel')} • {r.get('__domain','')}</div>
          {f"<div class='desc'>{r['Açıklama']}</div>" if r.get("Açıklama") else ""}
          {f"<div class='comment'><b>Yorum:</b> {r['Yorum']}</div>" if r.get("Yorum") else ""}
          {f"<div><a href='{r['Link']}' target='_blank'>{r['Link']}</a></div>" if r.get("Link") else ""}
        </div>
        """)
    tail = "</div>"
    return "<!doctype html><html><head><meta charset='utf-8'>"+css+"</head><body>"+head+"".join(items)+tail+"</body></html>"

# ---------- data input ----------
st.sidebar.header("🔧 Veri Kaynağı")
mode = st.sidebar.radio("Veri Girişi", ["CSV Yükle", "Google Sheet (CSV URL)"])
df = None
if mode == "CSV Yükle":
    f = st.sidebar.file_uploader("CSV dosyası (UTF-8)", type=["csv"])
    if f is not None:
        try:
            df = pd.read_csv(f)
        except Exception:
            f.seek(0)
            df = pd.read_csv(f, sep=";")
else:
    url = st.sidebar.text_input("Google Sheet CSV bağlantısı")
    if url:
        try:
            df = pd.read_csv(url)
        except Exception as e:
            st.sidebar.error(f"URL okunamadı: {e}")

if df is not None:
    df = ensure_columns(df)
    st.success(f"{len(df)} satır yüklendi.")
    st.dataframe(df[["Tarih","Başlık","Link","Açıklama","Kategori","Önem","Yorum"]].sort_values("Tarih", ascending=False), use_container_width=True)
else:
    st.info("Zorunlu sütunlar: Tarih, Başlık, Link. (Opsiyonel: Açıklama, Kategori, Önem, Yorum)")

# ---------- week selection ----------
st.sidebar.header("🗓️ Hafta Seçimi")
today = date.today()
weekday = today.weekday()
default_start = today - timedelta(days=weekday+7)
default_end = default_start + timedelta(days=6)
c1, c2 = st.sidebar.columns(2)
start_date = c1.date_input("Başlangıç (Pzt)", value=default_start)
end_date = c2.date_input("Bitiş (Paz)", value=default_end)

# ---------- generate ----------
st.header("📄 Bülten Oluştur")
title_input = st.text_input("Bülten Başlığı", value="Haftalık Sektörel Haber Bülteni")
sub_input = st.text_input("Alt Başlık", value=f"{start_date} – {end_date} arasındaki haberler")

if st.button("RAPOR ÜRET (HTML İndir)"):
    if df is None or df.empty:
        st.error("Önce veri yükleyin.")
    else:
        mask = (df["Tarih_parsed"]>=start_date) & (df["Tarih_parsed"]<=end_date)
        dfw = df[mask].copy()
        if dfw.empty:
            st.warning("Seçili hafta için kayıt bulunamadı.")
        else:
            dfw = compute_popularity(dfw)
            dfw["Yorum"] = dfw.apply(lambda r: (r.get("Yorum") or "").strip() or
                                     default_commentary(r.get("Başlık",""), r.get("Açıklama","")),
                                     axis=1)
            dfw = dfw.sort_values(["__popularity","Tarih_parsed"], ascending=[False, False])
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
st.markdown("**PDF ipucu:** İndirdiğiniz HTML dosyasını açın → Ctrl/Cmd+P → **PDF olarak yazdır**.")
