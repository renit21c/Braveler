# Braveler

Temukan destinasi dan susun rencana wisata di Bandung Raya sesuai minat, waktu, dan bujetmu.

**[Buka Braveler](https://braveler.streamlit.app/)**

## Fitur utama

- Rekomendasi wisata berdasarkan lokasi, kategori, minat, dan harga tiket.
- Katalog 62 destinasi di Kota Bandung, Kabupaten Bandung, Kabupaten Bandung Barat, dan Kota Cimahi.
- Itinerary satu hari dengan estimasi waktu kunjungan, transportasi, dan biaya.
- Revisi itinerary saat cuaca, waktu, atau anggaran berubah, dengan mempertahankan kunjungan yang sudah selesai.
- Percakapan kontekstual dan jawaban lokal ketika Gemini tidak tersedia.

## Teknologi

Python, Streamlit, Gemini API, LangChain, scikit-learn (TF-IDF), RAG, dan function calling. Perencana menggunakan beam search untuk mencari rute yang memenuhi batas waktu dan anggaran.

## Menjalankan secara lokal

Gunakan Python 3.12. Di PowerShell, jalankan perintah berikut dari folder proyek.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Untuk mengaktifkan Gemini, salin `.streamlit/secrets.toml.example` ke `.streamlit/secrets.toml` dan isi konfigurasi berikut.

```toml
GEMINI_API_KEY = "YOUR_API_KEY"
GEMINI_MODEL = "gemini-3.1-flash-lite"
```

Atur API key melalui Secrets pada Streamlit Community Cloud. Simpan kunci secara privat. Aplikasi juga dapat berjalan dalam mode katalog lokal.

## Struktur proyek

| Path | Fungsi |
| --- | --- |
| `app.py` | Antarmuka dan sesi percakapan |
| `core/` | Retrieval, chatbot, perencana dan revisi itinerary |
| `data/` | Katalog wisata dan estimasi transportasi |
| `components/` dan `assets/` | Komponen UI dan aset desain |
| `tests/` | Pengujian otomatis |

## Pengujian

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Harga dan jam buka mengikuti data katalog. Waktu dan biaya transportasi berupa estimasi. Cuaca berasal dari laporan pengguna, dan informasi aktual perlu dicek melalui pengelola destinasi. Saat Gemini aktif, pertanyaan dan konteks yang relevan dikirim ke layanan Google.
