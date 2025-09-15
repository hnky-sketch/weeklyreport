QUICK START (Streamlit Community Cloud - Free)
=============================================
1) Bu klasörü bir GitHub repo'ya yükleyin. (streamlit_app.py, requirements.txt, sample_news.csv)
2) https://streamlit.io/cloud adresinden "New app" deyip repo'yu seçin, main file olarak streamlit_app.py'yi gösterin.
3) Uygulama açılınca CSV yükleyin veya Google Sheet CSV linkini girin.
   - Google Sheet için: File > Share > Anyone with the link, sonra
     CSV export URL (örnek): https://docs.google.com/spreadsheets/d/<SHEET_ID>/export?format=csv
4) "Hafta Seçimi" kısmından geçen haftayı (varsayılan) bırakıp "RAPOR ÜRET (PDF)" butonuna basın.
5) Oluşan PDF'yi indirin.

CSV Sütunları
-------------
Zorunlu: Tarih, Başlık, Link
Opsiyonel: Açıklama, Kategori, Önem (1-5), Yorum

Popülerlik Sıralaması
---------------------
- Aynı/benzer başlığı taşıyan kayıt sayısı
- Farklı kaynak alan adı sayısı
- (Varsa) Önem sütunu
Bu basit metrik Google'daki görünürlüğü doğrudan ölçmez; pratik bir proxy'dir.

Öneriler
--------
- Haftalık düzenli kullanım için veriyi Google Sheet'te tutup Streamlit'e URL ile okutun.
- Daha gelişmiş popülerlik için (opsiyonel) Google Custom Search API / News API eklenebilir.
