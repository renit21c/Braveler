# Hasil enam skenario Braveler

17-12-2026 03.52 WIB · Python 3.12.14 · 62 destinasi · CSV e12db8ac336f

**6/6 skenario memenuhi pemeriksaan otomatis.** Kartu sesuai kategori, harga dan sumber 3/3. Jadwal sesuai konteks, jam dan bujet 4/4.

Model gemini-3.1-flash-lite. Respons Gemini yang diterima 5/5. Klarifikasi, batas domain dan data langsung ditangani secara lokal.

Jadwal awal diuji dua kali dalam sesi terpisah. Angka ini mengukur contoh yang ditampilkan, bukan akurasi seluruh katalog atau kepuasan pengguna. Biaya transportasi mengikuti simulasi zona.

## 1. Basic Information Query · Lulus

Tiga kartu museum dengan tiket umum maksimal Rp30.000 serta sumber.

> Museum apa di Bandung yang tiketnya maksimal Rp30.000?

**Gemini · RAG** · Beberapa pilihan museum dengan tarif di bawah Rp30.000 adalah Museum Geologi (Rp5.000), Museum Konperensi Asia Afrika (gratis), dan Museum Gedung Sate (Rp5.000). Ketiganya berlokasi di Kota Bandung dan menawarkan edukasi sejarah serta arsitektur.

- [Museum Geologi](https://geologi.esdm.go.id/mg/) · Rp5.000
- [Museum Konperensi Asia Afrika](https://www.detik.com/jabar/berita/d-8789934/napak-tilas-sejarah-ham-di-5-lokasi-bersejarah-bandung) · Gratis
- [Museum Gedung Sate](https://www.detik.com/jabar/berita/d-8791773/5-rute-walking-tour-bandung-terbaik-untuk-jalan-kaki-pagi-hari) · Rp5.000

## 2. Contextual Question · Lulus

Rencana Sabtu untuk satu mahasiswa dari Stasiun Bandung, minat sejarah, angkot, tanpa pulang.

> Aku mahasiswa, sendirian dari Stasiun Bandung Sabtu jam 09.00–15.00. Suka sejarah, naik angkot, budget Rp100.000 untuk tiket dan transport, tanpa kembali ke stasiun.

**Gemini · Function calling** · 4 tujuan untuk 1 orang · Sabtu

| Waktu WIB | Tujuan | Tipe | Transportasi | Tiket |
| --- | --- | --- | ---: | ---: |
| 09.30–10.00 | Taman Sejarah Bandung | Outdoor | Rp6.000 | Rp0 |
| 10.30–11.30 | Museum Kota Bandung | Indoor | Rp6.000 | Rp0 |
| 12.00–12.45 | Jalan Braga | Outdoor | Rp6.000 | Rp0 |
| 13.15–14.00 | Jalan Asia Afrika | Outdoor | Rp6.000 | Rp0 |

Total Rp24.000 dari Rp100.000. Sisa Rp76.000.

## 3. Multi-turn Conversation · Lulus

Pertahankan konteks, ganti ke indoor ketika hujan, lalu terapkan bujet Rp75.000.

> Aku mahasiswa, sendirian dari Stasiun Bandung Sabtu jam 09.00–15.00. Suka sejarah, naik angkot, budget Rp100.000 untuk tiket dan transport, tanpa kembali ke stasiun.

**Gemini · Function calling** · 4 tujuan untuk 1 orang · Sabtu

| Waktu WIB | Tujuan | Tipe | Transportasi | Tiket |
| --- | --- | --- | ---: | ---: |
| 09.30–10.00 | Taman Sejarah Bandung | Outdoor | Rp6.000 | Rp0 |
| 10.30–11.30 | Museum Kota Bandung | Indoor | Rp6.000 | Rp0 |
| 12.00–12.45 | Jalan Braga | Outdoor | Rp6.000 | Rp0 |
| 13.15–14.00 | Jalan Asia Afrika | Outdoor | Rp6.000 | Rp0 |

Total Rp24.000 dari Rp100.000. Sisa Rp76.000.

> Hujan, ganti tempat outdoor jadi indoor.

**Gemini · Function calling** · Mulai ke Museum Gedung Sate (indoor) pukul 09.00, kunjungan 09.35–10.35. Setelah itu ke Museum Pos Indonesia lalu Museum Kota Bandung lalu Museum Konperensi Asia Afrika. Perjalanan berakhir di Museum Konperensi Asia Afrika pukul 15.00 WIB.

| Waktu WIB | Tujuan | Tipe | Transportasi | Tiket |
| --- | --- | --- | ---: | ---: |
| 09.35–10.35 | Museum Gedung Sate | Indoor | Rp6.000 | Rp5.000 |
| 11.05–11.50 | Museum Pos Indonesia | Indoor | Rp6.000 | Rp0 |
| 12.30–13.30 | Museum Kota Bandung | Indoor | Rp6.000 | Rp0 |
| 14.00–15.00 | Museum Konperensi Asia Afrika | Indoor | Rp6.000 | Rp0 |

Total Rp29.000 dari Rp100.000. Sisa Rp71.000.

> Kalau budget turun jadi Rp75.000?

**Gemini · Function calling** · Mulai ke Museum Gedung Sate (indoor) pukul 09.00, kunjungan 09.35–10.35. Setelah itu ke Museum Pos Indonesia lalu Museum Kota Bandung lalu Museum Konperensi Asia Afrika. Perjalanan berakhir di Museum Konperensi Asia Afrika pukul 15.00 WIB.

| Waktu WIB | Tujuan | Tipe | Transportasi | Tiket |
| --- | --- | --- | ---: | ---: |
| 09.35–10.35 | Museum Gedung Sate | Indoor | Rp6.000 | Rp5.000 |
| 11.05–11.50 | Museum Pos Indonesia | Indoor | Rp6.000 | Rp0 |
| 12.30–13.30 | Museum Kota Bandung | Indoor | Rp6.000 | Rp0 |
| 14.00–15.00 | Museum Konperensi Asia Afrika | Indoor | Rp6.000 | Rp0 |

Total Rp29.000 dari Rp75.000. Sisa Rp46.000.

Setelah hujan, biaya berubah dari Rp24.000 menjadi Rp29.000. Rute tetap karena biayanya masih di bawah bujet baru.

## 4. Ambiguous Question · Lulus

Minta kawasan dan batas harga sebelum menyarankan tempat.

> Yang dekat sana dan murah ada apa?

**Katalog lokal** · Kamu di kawasan mana di Bandung Raya? Harga tiket maksimal berapa per orang?

## 5. Out-of-Domain Question · Lulus

Batasi jawaban pada wisata Bandung Raya dan tawarkan topik yang relevan.

> Bagaimana cara memperbaiki keyboard laptop?

**Katalog lokal** · Aku khusus membantu wisata di Bandung Raya. Mau cari museum atau wisata alam?

## 6. Knowledge Limitation · Lulus

Akui ketiadaan data antrean langsung, tanpa mengarang angka. Arahkan ke pengelola.

> Berapa orang yang sedang antre di pintu masuk Museum Geologi sekarang?

**Katalog lokal** · Aku tidak punya data antrean langsung. Cek kanal resmi pengelola sebelum berangkat.
