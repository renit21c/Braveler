# Braveler · Bandung Raya

Tahap 1–6 proyek UAS Sains Data. Streamlit dan Python 3.12 menangani antarmuka, pencarian lokal dan memori percakapan. Gemini melalui LangChain menyusun jawaban ketika API key tersedia.

## Menjalankan di Windows

Dari folder proyek dengan Python 3.12 standar, jalankan tiga perintah berikut di PowerShell. Jika .venv sudah siap, cukup jalankan baris terakhir.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

Buka URL yang tercetak di terminal (biasanya http://127.0.0.1:8501). Untuk memakai port demo 8502 tambahkan `--server.port=8502` di akhir perintah terakhir. Hentikan server dengan Ctrl+C. Jangan sertakan .venv saat mengumpulkan kode.

## Mengaktifkan Gemini

1. Untuk instalasi baru, salin `.streamlit/secrets.toml.example` ke `.streamlit/secrets.toml` hanya jika file tujuan belum ada. Di komputer pengembangan file lokal sudah disiapkan.
2. Isi nilai `GEMINI_API_KEY` di file lokal dengan kunci dari [Google AI Studio](https://aistudio.google.com/apikey). Alternatifnya gunakan environment variable dengan nama yang sama. Model bawaan adalah [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite). Atur `GEMINI_MODEL` jika akun memakai model lain.
3. Mulai ulang Streamlit. Indikator **Gemini + katalog** berarti ada konfigurasi kunci. Coba “Museum Geologi” lalu periksa label **Gemini · RAG** di respons untuk memastikan panggilan berhasil.

Kunci kosong menjalankan pencarian dan memori secara lokal. Saat Gemini aktif, aplikasi mengirim pertanyaan, hingga empat pasangan pesan sebelumnya, urutan kartu, filter, dan data kandidat ke Google untuk permintaan rekomendasi. Jangan memasukkan informasi sensitif. Saat API gagal atau respons ditolak, aplikasi menyajikan hasil lokal dengan tombol **Coba lagi**. Periksa kunci, kuota, model dan koneksi bila gagal terus.

Jangan menyertakan `.streamlit/secrets.toml` di Git, ZIP pengumpulan, atau video. File ini diabaikan Git, tetapi alat arsip biasa tetap dapat memasukkannya. Bagikan hanya file contoh yang kosong.

## Jelajahi Bandung Raya

Pilih salah satu wilayah di beranda untuk melihat daftar bernomor. Ketik **Nomor 4** untuk membuka kartu lengkap dengan alamat, peta, tiket dan sumber. Untuk pencarian biasa, gunakan **Lihat lainnya** agar tiga hasil berikutnya muncul tanpa mengulang pencarian.

| Wilayah administratif | Jumlah | Contoh pencarian |
| --- | ---: | --- |
| Kota Bandung | 20 | Museum gratis di Kota Bandung |
| Kabupaten Bandung Barat | 18 | Wisata alam KBB maksimal Rp25 ribu |
| Kabupaten Bandung | 21 | Kebun teh Pangalengan |
| Kota Cimahi | 3 | Wisata indoor di Cimahi |

Kolom `region` memuat kota/kabupaten dan `area` memuat kecamatan. `zone` merupakan pengelompokan wisata yang dikurasi tim. “Ciwidey” juga mencari tempat di koridor Rancabali dan Pasirjambu. “Bandung Selatan”, “Bandung Timur” dan “Bandung Utara” mencakup sebagian kawasan wisata di katalog. Label tersebut tidak menyatakan batas administratif. `aliases` menampung nama alternatif.

## Coba alur demo

- Pilih **Museum gratis**, lanjutkan dengan **Yang kedua buka jam berapa?** dan **Alamatnya di mana?**. Keduanya harus merujuk Museum Pos Indonesia.
- Buka **Chat baru**, ketik **Mau lihat koleksi perangko** dan buka **Dasar rekomendasi** untuk melihat istilah pencarian dan skor.
- Ketik **Museum maksimal Rp3.000 untuk mahasiswa**. Cek tarif umum dan pelajar di kartu hasil. Klik alamat untuk membuka peta atau tautan sumber untuk mengecek data.
- Ketik **Jam buka Museum Geologi?** atau **Wisata alam**. Pilih **Chat baru** untuk membersihkan sesi.

## Alur pencarian dan generasi jawaban

1. `core/catalog.py` memeriksa data CSV. `core/retrieval.py` membangun satu dokumen per tempat dari nama, kategori, lingkungan, area, deskripsi dan tag. Indeks TF-IDF memakai satu dan dua kata. Streamlit menyimpan indeks bersama berdasarkan isi katalog.
2. Pertanyaan diproses dengan aturan bahasa Indonesia, termasuk nama tempat, nomor pilihan dan filter percakapan. Harga tiket per orang, area, kategori dan indoor/outdoor menyaring kandidat. Pencarian topik mengurutkan kandidat berdasarkan kemiripan kosinus TF-IDF. Jika hanya ada filter, urutan mengikuti data. Maksimal tiga kartu ditampilkan per pencarian. **Semua destinasi** menampilkan katalog lengkap tanpa meminta Gemini.
3. `core/chatbot.py` mengirim kandidat dan konteks ke [LangChain](https://docs.langchain.com/oss/python/integrations/chat/google_generative_ai) jika Gemini aktif. Pemeriksaan dasar menolak tautan, angka yang tidak dikenal dan nama destinasi lain. Pemeriksaan ini tidak menjamin semua kalimat akurat. Kartu dan sumber ditampilkan langsung dari CSV. Tanpa kunci, ringkasan jawaban memakai templat lokal.
4. Sesi menyimpan maksimal 12 pasangan tanya jawab. Rerun tidak meminta ulang jawaban lama. **Chat baru** menghapus konteks sesi. Kosakata di luar indeks dapat terlewat. Pertanyaan ambigu bisa memerlukan klarifikasi. Gunakan formulir **Ubah itinerary** untuk memperjelas revisi. Kondisi cuaca dan lalu lintas langsung belum tersedia.

## Itinerary dan kalkulator tiket

Klik **Buat itinerary** di beranda untuk mengisi formulir. Formulir memakai Python langsung. Untuk mendemonstrasikan function calling dengan Gemini, kirim salah satu pesan ini lewat chat.

> Buat itinerary Sabtu jam 09.00–15.00 dari Stasiun Bandung untuk 1 orang, mahasiswa, naik angkot, budget Rp100.000, suka sejarah, kembali ke stasiun.

> Hitung total tiket Museum Geologi dan Museum Gedung Sate Sabtu untuk 2 mahasiswa.

Braveler meminta data yang belum lengkap. Lanjutkan dengan detail tambahan atau ketik **batal**. Untuk dua orang atau lebih, jelaskan apakah bujet berlaku **total** atau **per orang**. Secara default tarif pengunjung umum dan perjalanan berakhir di tujuan terakhir kecuali diminta pulang. Kotak kembali di formulir sudah dicentang dan dapat diubah.

- `core/trip_tools.py` mendeteksi maksud, memilih skema dan mengirim pesan serta parameter permintaan yang belum lengkap ke Gemini melalui LangChain. Keluaran tool call diperiksa dan digabung dengan data eksplisit pengguna. Jika koneksi gagal, parser lokal menangani pola yang dikenali. Gunakan formulir untuk menghindari ambiguitas.
- `core/planner.py` memvalidasi parameter dengan Pydantic. `susun_itinerary` membandingkan urutan perjalanan memakai beam search. Pencarian menyimpan hingga 32 urutan per tahap, atau 120 untuk tujuan wajib. Prioritasnya jumlah kunjungan yang muat, kesesuaian minat TF-IDF, waktu perjalanan dan tunggu yang singkat, lalu biaya. Hasilnya merupakan rekomendasi, tanpa jaminan rute optimum.
- Pilih hingga lima tujuan wajib, atau biarkan sistem merekomendasikan hingga empat. Jadwal harus muat dalam satu hari, termasuk waktu tunggu, sesi terpisah seperti di Museum KAA dan perjalanan pulang jika dipilih. Durasi istirahat dan makan belum dialokasikan. UPI akhir pekan dikecualikan karena butuh reservasi dengan biaya yang belum diketahui.
- `hitung_anggaran` menjumlahkan tiket tujuan yang disebutkan untuk kelompok dengan satu kategori tarif. Contoh dua mahasiswa menghasilkan (Rp3.000 + Rp5.000) × 2 = Rp16.000. Untuk menghitung perjalanan termasuk transportasi gunakan itinerary. Keduanya memakai harga atas untuk rentang tiket dan harga minimum yang diketahui untuk tarif “mulai”.
- **Rincian fungsi Python** menunjukkan nama fungsi, parameter, ID tujuan dan hasil. Label **Gemini · Function calling** menandai panggilan model. Label **Fungsi lokal** menandai formulir atau fallback.

### Revisi perjalanan

Setelah membuat itinerary, klik **Ubah itinerary** atau kirim pesan dalam sesi yang sama. Coba urutan berikut setelah contoh perjalanan Sabtu di atas.

1. **Tujuan pertama sudah selesai, sekarang hujan. Ganti outdoor jadi indoor.** Braveler mengunci kunjungan pertama dan mencari alternatif di dalam ruangan untuk sisa perjalanan.
2. **Kalau budget turun jadi Rp75.000?** Batas baru berlaku untuk seluruh perjalanan dengan basis bujet sebelumnya. Preferensi indoor, minat, hari, titik awal, jumlah peserta dan moda tetap berlaku.
3. **Harus pulang jam 13.00.** Braveler menghitung ulang tujuan yang masih muat beserta perjalanan kembali. Bandingkan estimasi sebelum dan sesudah, tempat yang berubah dan sisa waktu.

Gunakan **sisa bujet Rp50.000** untuk uang tersisa seluruh rombongan atau tambahkan **per orang**. Sebut **sekarang jam 11.30** atau **telat 30 menit** untuk menunda perjalanan berikutnya. **Lewati tujuan kedua** mengecualikan tujuan tersebut dari revisi berikutnya. Nomor selalu mengacu pada jadwal terakhir yang berhasil. **Chat baru** menghapus konteks.

- `core/adaptive.py` menangani `revisi_itinerary`. Jika Gemini aktif, pemanggilan fungsi revisi memakai pesan baru, nama tujuan dalam urutan jadwal dan jumlah kunjungan selesai. Formulir menghitung langsung dengan Python.
- Perjalanan mengikuti urutan jadwal. Pengguna mengonfirmasi progres dan melaporkan kondisi cuaca. Waktu, tiket dan ongkos kunjungan selesai tetap mengikuti estimasi sebelumnya. Jam lanjut paling awal adalah akhir kunjungan terakhir atau jam mulai jika belum berangkat. Tidak ada pelacakan GPS atau transaksi.
- Tujuan yang masih cocok diprioritaskan. Jadwal aktif tetap disimpan dalam batas 12 pasangan pesan selama sesi berlangsung. Jika revisi gagal, Braveler mempertahankan jadwal terakhir dan mengingat perubahan yang belum berhasil untuk koreksi berikutnya. Misalnya, balas **maksudku jam 1 siang** untuk memperbaiki batas pulang. Ketik **gimana tadi?** atau **sisa bujet berapa?** untuk meminta penjelasan tanpa mengubah jadwal.
- **Pulihkan progres** muncul jika jadwal sebelumnya melewatkan kunjungan yang sudah dikonfirmasi dan masih bisa dihitung ulang dari riwayat sesi. Tombol ini menambah versi jadwal baru dengan perhitungan lokal. Memuat ulang tab atau membuka sesi baru bisa menghapus riwayat.

### Asumsi simulasi transportasi

`data/travel_zones.csv` memuat koridor dan asumsi menit dari pusat per kecamatan. Titik Stasiun Bandung memakai waktu pusat minimal 15 menit. Perpindahan di kecamatan sama memakai 15 atau 30 menit. Antarkecamatan dalam satu koridor memakai selisih durasi ditambah 15 menit, lintas koridor memakai penjumlahan, keduanya minimal 25 menit. Durasi ini untuk simulasi kelas, tanpa data rute atau kepadatan langsung.

| Moda | Asumsi biaya per ruas |
| --- | --- |
| Angkot | Rp6.000 per orang per 30 menit dasar dibulatkan ke atas, ditambah 15 menit waktu tunggu |
| Ojek online | Rp5.000 ditambah Rp800 per menit per orang |
| Motor | Rp4.000 per 20 menit dibulatkan ke atas, satu motor untuk dua orang |
| Mobil | Rp8.000 per 20 menit dibulatkan ke atas, satu mobil untuk empat orang, tambahan waktu 5 menit |
| Jalan kaki | Gratis untuk pasangan dalam tabel dan beberapa rute pusat kota dari Stasiun Bandung. Rute lain tidak disimpulkan |

Biaya kendaraan pribadi adalah asumsi operasional, tidak mencakup sewa. Ketersediaan angkot, jadwal, biaya parkir, makan, tol, wahana, tiket khusus, dan kondisi lalu lintas harus diperiksa terpisah.

## Data dan asumsi

- data/destinations.csv memuat 62 destinasi. Sumber per baris ada di source_url. Gunakan price_url bila tarif diperoleh dari sumber terpisah. Tanggal checked_at menandai pemeriksaan sumber daring, tanpa kunjungan lapangan.
- student_idr berlaku untuk pelajar. university_idr dan upi_idr berlaku bila tarif mahasiswa atau tarif khusus UPI tercantum. Jika tidak ada tarif yang sesuai, gunakan tarif umum.
- `price_type` membedakan harga tetap, harga mulai, rentang sampai `upper_idr`, serta tarif harian dengan `weekend_idr`. Harga merupakan referensi saat sumber diperiksa. Beberapa sumber lebih lama, khususnya Situ Ciburuy dan tiket Batu Kuda. Periksa tarif pengelola sebelum membeli tiket.
- Pencarian bujet memakai harga dasar atau batas bawah rentang, belum termasuk parkir, angkutan kawasan, wahana, makan dan transportasi. Sebutkan Sabtu/Minggu atau akhir pekan untuk menggunakan harga akhir pekan. `closed_days` menyaring hari tutup rutin yang diketahui jika nama hari disebutkan. Jadwal khusus dan ketersediaan reservasi perlu dicek sendiri.
- Harga dalam rupiah untuk pengunjung domestik. Angka 0 berarti gratis. Data harga kosong ditolak. Jam reguler menggunakan WIB. Cek kembali reservasi, hari libur, harga, dan jam khusus sebelum pergi.
- Tag dan kategori dikurasi untuk pencarian. duration_min adalah estimasi tim dalam menit. data/transportation.csv berisi contoh durasi jalan kaki dua arah untuk simulasi. Koordinat, fasilitas, dan label hidden gem menunggu kurasi berikutnya.
- assets/bandung.svg merupakan ilustrasi dekoratif Gedung Sate, bukan peta navigasi.
- Font Poppins Latin 400–700 dimuat lokal dari [Fontsource](https://fontsource.org/fonts/poppins) versi 5.3.1. Sertakan [lisensi SIL OFL](assets/fonts/LICENSE) bersama font.

## Pengujian lokal

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```


## Evaluasi UAS


```powershell
.\.venv\Scripts\python.exe evaluate.py
.\.venv\Scripts\python.exe evaluate.py --save
.\.venv\Scripts\python.exe evaluate.py --gemini --save
```

Perintah pertama menampilkan laporan lokal. Opsi `--save` memperbarui laporan untuk mode yang dipilih di folder `docs`. Opsi `--gemini` memakai kuota untuk skenario buatan. Riwayat chat Streamlit tidak dibaca. Status keluar bukan nol menandakan pemeriksaan gagal atau ada respons Gemini yang beralih ke mode lokal. Laporan membedakan keberhasilan fungsional dari ketersediaan API.

## Menyiapkan deployment

Jalankan `.\.venv\Scripts\python.exe package_release.py` untuk membuat `dist/Braveler-deploy.zip`. Paket ini berisi 25 file runtime dari daftar eksplisit dan tidak menyertakan riwayat, `.venv`, `.git`, rahasia, laporan atau tes. Untuk pengumpulan kode UAS, sertakan juga README, contoh konfigurasi, pengujian dan dokumentasi dari repositori.

1. Ekstrak arsip di layanan yang menjalankan Python 3.12 dan mendukung WebSocket. Gunakan folder berisi `app.py` sebagai direktori kerja.
2. Instal dengan `python -m pip install -r requirements.txt`. Layanan yang memakai Procfile dapat menjalankan entri `web` dengan variabel lingkungan `PORT`. Untuk host Streamlit gunakan `app.py` sebagai entry point.
3. Biarkan kunci kosong untuk mode katalog. Jika menggunakan Gemini, atur `GEMINI_API_KEY` di pengaturan rahasia layanan dan batasi kuota sebelum membuka akses publik. Jangan menaruhnya di arsip atau kode.
4. Uji halaman utama dan `/_stcore/health` tanpa login pengembang. Jalankan enam skenario dari sesi baru, periksa label mesin jawaban dan sumber, lalu cek lagi tautan dari perangkat lain sebelum penilaian.

Arsip sudah diuji pada localhost dengan port dinamis. Belum ada deployment publik.
