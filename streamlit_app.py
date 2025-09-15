import re
from datetime import datetime, timedelta, date
from urllib.parse import urlparse

import pandas as pd
import streamlit as st
from fpdf import FPDF

TITLE = "Haftalık Sektörel Haber Bülteni"
st.set_page_config(page_title=TITLE, page_icon="📰", layout="wide")

st.title("📰 Haftalık Sektörel Haber Bülteni (FPDF sürümü)")
st.caption("Başlık ve link içeren CSV/Google Sheet'ten haftalık bülten üretir; bağımlılıkları hafifletilmiş PDF üretimi.")

# ---------- Helpers ----------
def normalize_title(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = s.lower()
    s = re.sub(r"[^a-zçğıöşü0-9\s]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def extract_domain(link: str) -> str:
    try:
        host = urlparse(link).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""

def default_commentary(title: str, summary: str) -> str:
    base = "Teknik ve hukuki değerlendirme: "
    t = ((title or "") + " " + (summary or "")).lower()
    hints = []
    if any(k in t for k in ["imar", "plan", "1/", "parsel", "kaks", "taks", "emsal", "rezerv", "riskli alan"]):
        hints.append("imar ve planlama mevzuatı çerçevesinde parsel bazlı etkiler ve müktesep haklar dikkate alınmalıdır")
    if any(k in t for k in ["kamulaştırma", "acele", "idare", "belediye"]):
        hints.append("idari işlemin sebep, konu ve maksat unsurları ile kamu yararı gerekçesinin şeffaflığı önemlidir")
    if any(k in t for k in ["çevre", "esg", "atıksu", "iklim", "sürdürülebilir"]):
        hints.append("ÇED yükümlülükleri ve sürdürülebilirlik göstergeleri proje maliyetlerine yansıtılmalıdır")
    if any(k in t for k in ["altyapı", "enerji", "iletim", "şebeke", "gis"]):
        hints.append("altyapı koordinasyonu ve CBS/veri standardizasyonu erken aşamada planlanmalıdır")
    if any(k in t for k in ["mahkeme", "yargıtay", "danıştay", "dava", "içtihat"]):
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

def ensure_columns(df: pd.DataFrame) -> pd.DataFrame:
    required = ["Tarih","Başlık","Link"]
    for r in required:
        if r not in df.columns:
            df[r] = ""
    if "Açıklama" not in df.columns: df["Açıklama"] = ""
    if "Kategori" not in df.columns: df["Kategori"] = ""
    if "Önem" not in df.columns: df["Önem"] = ""
    if "Yorum" not in df.columns: df["Yorum"] = ""
    df["Tarih_parsed"] = df["Tarih"].apply(parse_date)
    return df

def week_bounds(ref: date):
    weekday = ref.weekday()
    last_monday = ref - timedelta(days=weekday+7)
    last_sunday = last_monday + timedelta(days=6)
    return last_monday, last_sunday

def compute_popularity(df: pd.DataFrame) -> pd.DataFrame:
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

class PDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 16)
        self.cell(0, 10, self.title, ln=True)
        self.set_font("Helvetica", "", 10)
        if hasattr(self, "subtitle") and self.subtitle:
            self.cell(0, 6, self.subtitle, ln=True)
        self.ln(4)
        self.set_draw_color(200,200,200)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Sayfa {self.page_no()}", align="C")

def build_pdf(df: pd.DataFrame, title: str, subtitle: str) -> bytes:
    pdf = PDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.title = title
    pdf.subtitle = subtitle
    pdf.set_font("Helvetica", size=11)

    for _, row in df.iterrows():
        baslik = (row.get("Başlık") or "").strip() or "(Başlık yok)"
        link = (row.get("Link") or "").strip()
        acik = (row.get("Açıklama") or "").strip()
        yorum = (row.get("Yorum") or "").strip() or default_commentary(baslik, acik)
        meta = f"{row.get('Tarih_parsed','')} • {(row.get('Kategori') or 'Genel')} • {row.get('__domain','')}"

        pdf.set_font("Helvetica", "B", 12)
        pdf.multi_cell(0, 7, baslik)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 5, meta)
        if acik:
            pdf.set_font("Helvetica", "", 11)
            pdf.multi_cell(0, 6, acik)
        if yorum:
            pdf.set_font("Helvetica", "I", 11)
            pdf.multi_cell(0, 6, "Yorum: " + yorum)
        if link:
            pdf.set_text_color(0, 0, 200)
            pdf.set_font("Helvetica", "U", 10)
            pdf.multi_cell(0, 5, link)
            pdf.set_text_color(0, 0, 0)
        pdf.ln(2)

    return bytes(pdf.output(dest="S").encode("latin1"))

# ---------- Sidebar inputs ----------
st.sidebar.header("🔧 Veri Kaynağı")
opt = st.sidebar.radio("Veri Girişi Yöntemi", ["CSV Yükle", "Google Sheet (CSV URL)"])

df = None
if opt == "CSV Yükle":
    f = st.sidebar.file_uploader("CSV dosyası yükle (UTF-8)", type=["csv"])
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
    st.info("Örnek şablon için 'Tarih,Başlık,Link,Açıklama,Kategori,Önem,Yorum' sütunlarını içeren bir CSV kullanın.")

st.sidebar.header("🗓️ Hafta Seçimi")
today = date.today()
weekday = today.weekday()
default_start = today - timedelta(days=weekday+7)
default_end = default_start + timedelta(days=6)
c1, c2 = st.sidebar.columns(2)
start_date = c1.date_input("Başlangıç (Pzt)", value=default_start)
end_date = c2.date_input("Bitiş (Paz)", value=default_end)

st.header("📄 Bülten Oluştur")
title_input = st.text_input("Bülten Başlığı", value="Haftalık Sektörel Haber Bülteni")
sub_input = st.text_input("Alt Başlık", value=f"{start_date} – {end_date} arasındaki haberler")

if st.button("RAPOR ÜRET (PDF)"):
    if df is None or df.empty:
        st.error("Önce veri yükleyin.")
    else:
        dfw = df[(df["Tarih_parsed"]>=start_date) & (df["Tarih_parsed"]<=end_date)].copy()
        if dfw.empty:
            st.warning("Seçili hafta için kayıt bulunamadı.")
        else:
            dfw = compute_popularity(dfw)
            dfw = dfw.sort_values(["__popularity","Tarih_parsed"], ascending=[False, False]).reset_index(drop=True)
            pdf_bytes = build_pdf(dfw, title_input, sub_input)
            st.success(f"{len(dfw)} haber PDF'e aktarıldı.")
            st.download_button(
                "PDF'yi indir",
                data=pdf_bytes,
                file_name=f"haftalik_bulten_{start_date}_{end_date}.pdf",
                mime="application/pdf",
            )

st.markdown("---")
st.markdown("**Not:** Bu sürüm `reportlab` yerine **fpdf2** kullanır; Streamlit Cloud'da daha hızlı ve sorunsuz deploy için önerilir.")
