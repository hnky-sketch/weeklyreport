
import io
import re
import math
import pandas as pd
import streamlit as st
from datetime import datetime, timedelta, date
from urllib.parse import urlparse
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors

TITLE = "Haftalık Sektörel Haber Bülteni"
st.set_page_config(page_title=TITLE, page_icon="📰", layout="wide")

st.title("📰 Haftalık Sektörel Haber Bülteni (Python/Streamlit)")
st.caption("Başlıkları ve linkleri içeren CSV/Google Sheet'ten haftalık bülten üretir, PDF olarak indirmenizi sağlar.")

# ========== Helpers ==========

def normalize_title(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = s.lower()
    s = re.sub(r"[^a-zçğıöşü0-9\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def extract_domain(link: str) -> str:
    try:
        parsed = urlparse(link)
        host = parsed.netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""

def compute_popularity(df: pd.DataFrame) -> pd.DataFrame:
    # Popularity = occurrence count of normalized title + number of distinct domains
    df['__norm_title'] = df['Başlık'].apply(normalize_title)
    df['__domain'] = df['Link'].apply(extract_domain)

    counts = df.groupby('__norm_title').size().rename('__title_count')
    domain_counts = df.groupby('__norm_title')['__domain'].nunique().rename('__domain_uniq')

    df = df.merge(counts, on='__norm_title', how='left')
    df = df.merge(domain_counts, on='__norm_title', how='left')

    # Weight title count a bit higher than domain count
    df['__popularity'] = df['__title_count'] * 1.0 + df['__domain_uniq'] * 0.6

    # Optional: boost by "Önem" column if present (1-5)
    if 'Önem' in df.columns:
        try:
            df['Önem'] = pd.to_numeric(df['Önem'], errors='coerce').fillna(0)
            df['__popularity'] = df['__popularity'] + df['Önem'] * 0.8
        except Exception:
            pass

    return df

def default_commentary(title: str, summary: str) -> str:
    base = "Teknik ve hukuki değerlendirme: "
    # Simple rule-based hints
    txt = (title or "") + " " + (summary or "")
    t = txt.lower()
    hints = []
    if any(k in t for k in ["imar", "plan", "1/", "parsel", "kaks", "taks", "emsal", "rezerv", "riskli alan"]):
        hints.append("imar ve planlama mevzuatı çerçevesinde parsel bazlı etkiler ve müktesep haklar dikkate alınmalıdır")
    if any(k in t for k in ["kamulaştırma", "acele", "mer'i", "idare", "belediye"]):
        hints.append("idari işlemin sebep, konu ve maksat unsurları ile kamu yararı gerekçesinin şeffaflığı önemlidir")
    if any(k in t for k in ["çevre", "esg", "atıksu", "iklim", "sürdürülebilir"]):
        hints.append("ÇED yükümlülükleri ve sürdürülebilirlik göstergeleri proje maliyetlerine yansıtılmalıdır")
    if any(k in t for k in ["altyapı", "enerji", "iletim", "şebeke", "gis"]):
        hints.append("altyapı koordinasyonu ve CBS/veri standardizasyonu erken aşamada planlanmalıdır")
    if any(k in t for k in ["mahkeme", "yargıtay", "danıştay", "dava", "içtihat"]):
        hints.append("yargı içtihatları ve usuli süreler gözetilerek risk senaryoları oluşturulmalıdır")
    if not hints:
        hints.append("projenin arazi/koordinat verileri, mülkiyet durumu ve izin süreçleri eşgüdümlü yönetilmelidir")

    return base + "; ".join(hints) + "."

def parse_date(s: str) -> date:
    if pd.isna(s):
        return None
    if isinstance(s, (datetime, )):
        return s.date()
    try:
        return pd.to_datetime(s, dayfirst=True).date()
    except Exception:
        try:
            return pd.to_datetime(s).date()
        except Exception:
            return None

def load_csv(file) -> pd.DataFrame:
    try:
        df = pd.read_csv(file)
    except Exception:
        file.seek(0)
        df = pd.read_csv(file, sep=";")
    return df

def ensure_columns(df: pd.DataFrame) -> pd.DataFrame:
    colmap = {
        "Tarih":"Tarih",
        "Başlık":"Başlık",
        "Link":"Link",
        "Açıklama":"Açıklama",
        "Kategori":"Kategori",
        "Önem":"Önem",
        "Yorum":"Yorum"
    }
    # Standardize Turkish i/İ issues
    df = df.rename(columns={c.strip(): c.strip() for c in df.columns})
    # Minimal required
    required = ["Tarih","Başlık","Link"]
    for r in required:
        if r not in df.columns:
            df[r] = ""
    # Optional columns
    if "Açıklama" not in df.columns:
        df["Açıklama"] = ""
    if "Kategori" not in df.columns:
        df["Kategori"] = ""
    if "Önem" not in df.columns:
        df["Önem"] = ""
    if "Yorum" not in df.columns:
        df["Yorum"] = ""

    # Parse dates
    df["Tarih_parsed"] = df["Tarih"].apply(parse_date)
    return df

def week_bounds(ref: date):
    # Previous Monday to Sunday relative to "ref"
    # If today is Monday, previous week is 7-1 days before
    weekday = ref.weekday()  # Monday=0
    last_monday = ref - timedelta(days=weekday+7)
    last_sunday = last_monday + timedelta(days=6)
    return last_monday, last_sunday

def filter_week(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    mask = (df["Tarih_parsed"]>=start) & (df["Tarih_parsed"]<=end)
    return df[mask].copy()

def build_pdf(df: pd.DataFrame, header_title: str, week_range: str) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=2*cm, leftMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="NewsTitle", parent=styles['Heading3'], spaceAfter=6, leading=14))
    styles.add(ParagraphStyle(name="Small", parent=styles['BodyText'], fontSize=9, leading=12, textColor=colors.grey))
    styles.add(ParagraphStyle(name="Body", parent=styles['BodyText'], fontSize=10, leading=14))

    story = []
    story.append(Paragraph(header_title, styles['Title']))
    story.append(Paragraph(week_range, styles['Small']))
    story.append(Spacer(1, 12))

    for idx, row in df.iterrows():
        title = row.get("Başlık","").strip() or "(Başlık yok)"
        link = row.get("Link","").strip()
        aciklama = row.get("Açıklama","").strip()
        yorum = (row.get("Yorum","") or "").strip()
        if not yorum:
            yorum = default_commentary(title, aciklama)

        meta = f"{row.get('Tarih_parsed','')} • {row.get('Kategori','') or 'Genel'} • {row.get('__domain','')}"
        story.append(Paragraph(title, styles['NewsTitle']))
        story.append(Paragraph(meta, styles['Small']))
        if aciklama:
            story.append(Paragraph(aciklama, styles['Body']))
        if yorum:
            story.append(Paragraph(f"<b>Yorum:</b> {yorum}", styles['Body']))
        if link:
            story.append(Paragraph(f"<a href='{link}'>{link}</a>", styles['Small']))
        story.append(Spacer(1, 10))

    doc.build(story)
    pdf_value = buffer.getvalue()
    buffer.close()
    return pdf_value

# ========== Sidebar Inputs ==========

st.sidebar.header("🔧 Veri Kaynağı")
opt = st.sidebar.radio("Veri Girişi Yöntemi", ["CSV Yükle", "Google Sheet (CSV URL)"])

df = None

if opt == "CSV Yükle":
    f = st.sidebar.file_uploader("CSV dosyası yükle (UTF-8)", type=["csv"])
    if f is not None:
        df = load_csv(f)
else:
    url = st.sidebar.text_input("Google Sheet CSV bağlantısı (Share > Anyone with link + CSV export)")
    if url:
        try:
            df = pd.read_csv(url)
        except Exception as e:
            st.sidebar.error(f"URL okunamadı: {e}")

if df is not None:
    df = ensure_columns(df)
    st.success(f"{len(df)} satır veri yüklendi.")
    st.dataframe(df[["Tarih","Başlık","Link","Açıklama","Kategori","Önem","Yorum"]].sort_values("Tarih", ascending=False), use_container_width=True)
else:
    st.info("Örnek bir şablon için sağdaki **sample_news.csv** yapısına benzer bir CSV hazırlayabilirsiniz.")

# ========== Week Selection ==========

st.sidebar.header("🗓️ Hafta Seçimi")
today = date.today()
default_start, default_end = week_bounds(today)
col1, col2 = st.sidebar.columns(2)
start_date = col1.date_input("Başlangıç (Pazartesi)", value=default_start)
end_date = col2.date_input("Bitiş (Pazar)", value=default_end)

st.sidebar.caption(f"Varsayılan: Geçen hafta ({default_start} → {default_end})")

# ========== Generate Report ==========
st.header("📄 Bülten Oluştur")

title_input = st.text_input("Bülten Başlığı", value="Haftalık Sektörel Haber Bülteni")
sub_input = st.text_input("Alt Başlık", value=f"{start_date} – {end_date} arasındaki haberler")

if st.button("RAPOR ÜRET (PDF)"):
    if df is None or df.empty:
        st.error("Önce veri yükleyin.")
    else:
        # Filter week
        dfw = filter_week(df, start_date, end_date)
        if dfw.empty:
            st.warning("Seçili hafta için kayıt bulunamadı.")
        else:
            dfw = compute_popularity(dfw)
            # Sort by popularity desc, then date desc
            dfw = dfw.sort_values(['__popularity','Tarih_parsed'], ascending=[False, False]).reset_index(drop=True)
            pdf_bytes = build_pdf(dfw, title_input, sub_input)
            st.success(f"{len(dfw)} haber PDF'e aktarıldı.")
            st.download_button("PDF'yi indir", data=pdf_bytes, file_name=f"haftalik_bulten_{start_date}_{end_date}.pdf", mime="application/pdf")

st.markdown("---")
st.markdown("**İpucu:** Popülerlik sıralaması; aynı başlığın birden fazla kez geçmesi ve farklı kaynak alan adlarının sayısı üzerinden hesaplanan basit bir metrikle yapılır. 'Önem' sütununa (1-5) değer girerseniz sıralamayı etkiler.")
