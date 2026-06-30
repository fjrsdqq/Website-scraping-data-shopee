# Hanasui Insights - Analisis Sentimen & Perbandingan Algoritma (Data Shopee)

Aplikasi Web untuk Analisis Sentimen Ulasan Pelanggan Shopee pada produk **Hanasui ToneUp Cream**. Proyek ini membandingkan akurasi dan performa algoritma **Naive Bayes** dan **K-Nearest Neighbors (KNN)** menggunakan pembobotan kata **TF-IDF** serta pipa pemrosesan bahasa alami (NLP) bahasa Indonesia.

Aplikasi ini dirancang sebagai prototipe siap pakai untuk proyek tugas akhir (Skripsi) Anda, dengan antarmuka bento-grid glassmorphism modern, visualisasi interaktif, dan backend pembelajaran mesin (machine learning) yang berfungsi penuh.

---

## Struktur Proyek

```text
├── backend/
│   ├── main.py             # Server API Web FastAPI
│   ├── scraper.py          # Scraper Ulasan Shopee (dengan fallback generator simulasi)
│   ├── nlp_utils.py        # Pipa NLP Bahasa Indonesia (Pembersihan, Normalisasi Slang, Stemming Sastrawi Berbasis Cache)
│   ├── model_classifier.py # Klasifikasi ML, evaluasi, dan endpoint prediksi
│   └── requirements.txt    # Dependensi Python Backend
│
├── frontend/
│   ├── index.html          # Antarmuka SPA Web Terpadu (Halaman Utama, Dasbor, Perbandingan, Dataset, Penguji)
│   └── app.js              # Manajemen state, integrasi API, dan grafik animasi Chart.js
│
└── README.md               # Dokumentasi & Petunjuk Penggunaan
```

---

## Fitur Utama

1. **Halaman Utama Tugas Akhir**: Memperkenalkan konteks penelitian (Naive Bayes vs KNN dengan TF-IDF) dan kontrol navigasi.
2. **Dasbor Sentimen Interaktif**: Grid Bento yang menampilkan total ulasan, rata-rata rating, rasio positif/negatif, grafik distribusi ulasan, dan Word Cloud kata kunci teratas berdasarkan skor TF-IDF.
3. **Perbandingan Performa Model**: Kartu metrik berdampingan (Akurasi, Presisi, Recall, F1-Score), Confusion Matrix aktual vs prediksi untuk kedua model, serta perbandingan latensi pelatihan dan inferensi.
4. **Tabel Dataset Interaktif**: Tabel ulasan lengkap berisi nama pengguna, komentar asli, rating bintang, dan tag sentimen prediksi dengan filter pencarian dan navigasi halaman.
5. **Scraper dan Upload Dataset CSV**: Memungkinkan input tautan produk Shopee untuk mengambil ulasan langsung, atau upload CSV dengan kolom `tanggal`, `username`, `ulasan_asli`, `rating`, dan `sentimen`.
6. **Visualisator NLP Langsung**: Masukkan teks ulasan khusus dalam bahasa Indonesia dan saksikan transformasi langkah demi langkah melalui pipa NLP (Cleansing -> Slang Mapping -> Stemming -> Stopword Filtering) beserta prediksi dari kedua model.
7. **Laporan dan Ekspor**: Menyediakan ringkasan hasil penelitian, metrik evaluasi, algoritma terbaik, export CSV, dan tampilan cetak/simpan PDF dari browser.

---

## Cara Instalasi & Menjalankan Aplikasi

Ikuti langkah-langkah berikut untuk menjalankan aplikasi ini di sistem Windows Anda:

### Prasyarat
Pastikan Anda telah menginstal **Python 3.8 atau versi lebih baru** di komputer Anda.

### Cara Cepat Menjalankan Dashboard
Setelah dependensi backend terinstal, Anda dapat menjalankan backend dan frontend sekaligus dari direktori utama proyek:

```bash
npm run dev
```

Perintah ini akan menjalankan API FastAPI di `http://127.0.0.1:8000`, menyajikan frontend di `http://127.0.0.1:3000`, lalu membuka browser secara otomatis.

### 1. Instal Dependensi Backend
Buka Command Prompt (CMD) atau PowerShell, masuk ke direktori proyek, lalu jalankan perintah:
```bash
pip install -r backend/requirements.txt
```

*Catatan: Library Sastrawi akan diunduh secara otomatis untuk menangani stemming bahasa Indonesia. Hasil stemming disimpan dalam cache memori global di `nlp_utils.py` untuk mengoptimalkan kecepatan pelatihan dan prediksi model.*

### 2. Mulai Server Backend FastAPI
Jalankan server lokal Uvicorn pada port 8000:
```bash
python -m uvicorn backend.main:app --reload
```
Server backend akan berjalan di `http://127.0.0.1:8000`. Anda dapat mengakses Swagger UI di `http://127.0.0.1:8000/docs` untuk menguji endpoint API secara interaktif.

### 3. Buka Antarmuka Frontend
Frontend aplikasi ini berupa Single-Page Application (SPA) yang sangat ringan dan responsif. Anda **tidak perlu** menjalankan server node/npm!
* Cukup klik dua kali atau buka file `frontend/index.html` langsung di browser Chrome, Edge, atau browser modern lainnya.
* Frontend akan otomatis terhubung ke server API lokal Anda di `http://127.0.0.1:8000`.

---

## Detail Teknis Machine Learning

* **Ekstraksi Fitur**: TF-IDF Vectorizer (`max_features=2500`).
* **Naive Bayes**: Menggunakan `MultinomialNB()` dari library scikit-learn.
* **K-Nearest Neighbors (KNN)**: Menggunakan `KNeighborsClassifier()` dengan metrik Cosine Similarity (jarak tetangga dekat K dan metrik jarak dapat dikonfigurasi melalui slider di dasbor).
* **Tahapan Preprocessing Teks**:
  1. **Cleansing (Pembersihan)**: Mengubah huruf kecil (case folding), menghapus tautan, angka, simbol ulasan, emoji, dan menyisakan huruf serta spasi.
  2. **Slang Mapping (Normalisasi)**: Memetakan singkatan bahasa Indonesia atau bahasa gaul (seperti *bgt*, *yg*, *ga*, *murmer*) ke kata baku formalnya.
  3. **Stemming (Akar Kata)**: Stemmer Sastrawi menghapus awalan dan akhiran kata. Proses ini dioptimalkan dengan cache memori global agar berjalan sangat cepat.
  4. **Stopwords Removal (Filter Kata)**: Menghapus kata umum bahasa Indonesia yang tidak mempengaruhi sentimen ulasan.
