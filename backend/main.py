import os
import sys
import uvicorn
import io
import csv
import re
from urllib.parse import unquote, urlparse
from datetime import datetime, timedelta

# Menambahkan direktori root proyek ke sys.path agar modul backend dapat diimpor
# meskipun dijalankan dari dalam subdirektori backend/
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.append(PARENT_DIR)
if CURRENT_DIR not in sys.path:
    sys.path.append(CURRENT_DIR)

import pandas as pd
import numpy as np
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from collections import Counter
from sklearn.model_selection import train_test_split

try:
    from backend.scraper import scrape_shopee_reviews, generate_mock_reviews, extract_ids_from_url
    from backend.model_classifier import SentimentClassifierPipeline, map_rating_to_sentiment
    from backend.nlp_utils import preprocess_pipeline
except ModuleNotFoundError:
    # Jika dijalankan dari dalam folder backend, import langsung tanpa prefix backend.
    from scraper import scrape_shopee_reviews, generate_mock_reviews, extract_ids_from_url
    from model_classifier import SentimentClassifierPipeline, map_rating_to_sentiment
    from nlp_utils import preprocess_pipeline

app = FastAPI(title="Hanasui Insights API", version="1.0.0")

# Enable CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Permits all origins for easy local workspace testing
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Application State
class AppState:
    def __init__(self):
        self.reviews = []
        self.pipeline = SentimentClassifierPipeline()
        self.last_metrics = {}
        self.product_source = {}
        self.load_defaults()
        
    def load_defaults(self):
        """Loads a baseline dataset of 150 mock reviews so the app boots with data."""
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=730)
        self.reviews = generate_mock_reviews(150, is_serum=False, start_date=start_date.isoformat(), end_date=end_date.isoformat())
        self.product_source = {
            "source_type": "Dataset Default",
            "product_name": "Hanasui ToneUp Cream",
            "source_url": "",
            "shop_id": "",
            "item_id": "",
            "note": "Dataset simulasi bawaan aplikasi untuk demonstrasi analisis sentimen."
        }
        # Pre-train models on defaults
        df = self.pipeline.prepare_data(self.reviews)
        self.last_metrics = self.pipeline.train_and_evaluate(df)

state = AppState()

# Request Models
class ScrapeRequest(BaseModel):
    url: str
    limit: Optional[int] = 100
    product_hint: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None

class TrainRequest(BaseModel):
    k: Optional[int] = 5
    metric: Optional[str] = "cosine"
    weights: Optional[str] = "uniform"

class PredictRequest(BaseModel):
    text: str
    models: Optional[list[str]] = None

def normalize_uploaded_review(row: dict) -> dict:
    rating_raw = row.get("rating") or row.get("rating_star") or 3
    try:
        rating = int(float(rating_raw))
    except (TypeError, ValueError):
        raise ValueError("Rating harus berupa angka 1 sampai 5.")
    if rating < 1 or rating > 5:
        raise ValueError("Rating harus berupa angka 1 sampai 5.")

    comment = row.get("ulasan_asli") or row.get("comment") or row.get("original_text") or ""
    if not str(comment).strip():
        raise ValueError("Kolom ulasan_asli tidak boleh kosong.")

    return {
        "username": row.get("username") or "anonymous",
        "comment": str(comment).strip(),
        "rating_star": rating,
        "review_date": row.get("tanggal") or row.get("review_date") or "",
        "sentimen": row.get("sentimen") or row.get("sentiment") or row.get("sentiment_label") or None
    }

def train_active_dataset(k: int = 5, metric: str = "cosine", weights: str = "uniform") -> dict:
    if not state.reviews:
        raise HTTPException(status_code=400, detail="Dataset kosong. Silakan upload CSV atau ambil ulasan terlebih dahulu.")
    df = state.pipeline.prepare_data(state.reviews)
    metrics = state.pipeline.train_and_evaluate(df, knn_k=k, knn_metric=metric, knn_weights=weights)
    if "error" in metrics:
        raise HTTPException(status_code=400, detail=metrics["error"])
    state.last_metrics = metrics
    return metrics

def build_product_source_from_url(raw_url: str, product_hint: str = None) -> dict:
    """Extracts readable product source metadata from a Shopee URL or shopid.itemid."""
    raw_url = (raw_url or "").strip()
    shop_id, item_id = extract_ids_from_url(raw_url)
    product_name = ""

    if raw_url.startswith("http://") or raw_url.startswith("https://"):
        parsed = urlparse(raw_url)
        path = unquote(parsed.path.strip("/"))
        first_segment = path.split("/")[0] if path else ""
        first_segment = re.sub(r"-i\.\d+\.\d+$", "", first_segment)
        first_segment = re.sub(r"\.\d+\.\d+$", "", first_segment)
        product_name = re.sub(r"[-_]+", " ", first_segment).strip()

    if not product_name:
        product_name = "Produk Shopee"
    if product_hint and product_hint.lower() == "toneup" and product_name == "Produk Shopee":
        product_name = "Hanasui ToneUp Cream"

    return {
        "source_type": "Shopee",
        "product_name": product_name,
        "source_url": raw_url,
        "shop_id": shop_id or "",
        "item_id": item_id or "",
        "note": "Data ulasan diambil dari link atau ID produk Shopee yang dimasukkan user."
    }

def build_csv_source(filename: str = "") -> dict:
    return {
        "source_type": "Upload CSV",
        "product_name": "Dataset CSV User",
        "source_url": filename or "",
        "shop_id": "",
        "item_id": "",
        "note": "Data ulasan berasal dari file CSV yang diunggah user."
    }

def format_source_description(source_info: dict = None) -> str:
    source = source_info or getattr(state, "product_source", {}) or {}
    source_type = source.get("source_type") or "Dataset"
    product_name = source.get("product_name") or "produk yang dianalisis"
    source_url = source.get("source_url") or ""
    shop_id = source.get("shop_id") or ""
    item_id = source.get("item_id") or ""

    description = f"Sumber data: {source_type} untuk {product_name}"
    if shop_id and item_id:
        description += f" dari tautan Shopee yang dimasukkan user (shop_id {shop_id}, item_id {item_id})"
    elif source_url:
        description += f" dari {source_url}"
    return description + "."

def build_dataset_explanation(reviews_df, source_label: str = "scraper", source_info: dict = None) -> dict:
    """Builds a short admin-friendly explanation for the active review dataset."""
    if reviews_df.empty:
        return {
            "title": "Dataset belum tersedia",
            "summary": "Belum ada ulasan yang dapat dijelaskan. Jalankan scraper terlebih dahulu.",
            "points": []
        }

    total = len(reviews_df)
    avg_rating = round(reviews_df["rating"].mean(), 2)
    sentiment_counts = reviews_df["sentiment"].value_counts()
    rating_counts = reviews_df["rating"].value_counts()

    pos = int(sentiment_counts.get("Positif", 0))
    neu = int(sentiment_counts.get("Netral", 0))
    neg = int(sentiment_counts.get("Negatif", 0))
    dominant_sentiment = sentiment_counts.idxmax() if not sentiment_counts.empty else "Tidak diketahui"
    dominant_count = int(sentiment_counts.max()) if not sentiment_counts.empty else 0
    dominant_pct = round((dominant_count / total) * 100, 1) if total else 0

    top_rating = int(rating_counts.idxmax()) if not rating_counts.empty else 0
    top_rating_count = int(rating_counts.max()) if not rating_counts.empty else 0
    top_rating_pct = round((top_rating_count / total) * 100, 1) if total else 0

    top_words = []
    corpus = reviews_df[reviews_df["comment_clean"] != ""]["comment_clean"].tolist()
    if corpus:
        word_counts = Counter(" ".join(corpus).split())
        top_words = [word for word, _ in word_counts.most_common(5)]

    source_text = "hasil scraping Shopee" if source_label == "scraper" else "dataset aktif"
    source_description = format_source_description(source_info)
    summary = (
        f"Eksekusi selesai. Sistem memuat {total} ulasan {source_text} dengan rata-rata rating {avg_rating}. "
        f"{source_description} "
        f"Sentimen dominan adalah {dominant_sentiment} ({dominant_pct}% dari dataset), sehingga data ini dapat "
        f"dipakai untuk menjelaskan kecenderungan respons pelanggan secara ringkas."
    )

    split_summary = build_split_summary(reviews_df)
    date_summary = build_date_summary(reviews_df)

    points = [
        source_description,
        f"Distribusi sentimen: {pos} positif, {neu} netral, dan {neg} negatif.",
        f"Pembagian evaluasi: {split_summary['train_count']} data latih ({split_summary['train_pct']}%) dan {split_summary['test_count']} data uji ({split_summary['test_pct']}%).",
        f"Rating yang paling sering muncul adalah bintang {top_rating} sebanyak {top_rating_count} ulasan ({top_rating_pct}%).",
        "Model Naive Bayes dan KNN dilatih ulang menggunakan dataset terbaru agar hasil dashboard mengikuti data yang baru diproses."
    ]
    if date_summary["start_date"] and date_summary["end_date"]:
        points.insert(
            1,
            f"Periode ulasan: {date_summary['start_date']} sampai {date_summary['end_date']} ({date_summary['month_count']} bulan data terwakili)."
        )
    if top_words:
        points.append(f"Kata kunci yang sering muncul setelah preprocessing: {', '.join(top_words)}.")

    explanation_title = "Penjelasan Hasil Scraper" if source_label == "scraper" else "Penjelasan Dataset Aktif"
    return {
        "title": explanation_title,
        "summary": summary,
        "points": points
    }

def build_model_explanation(metrics: dict, source_label: str = "training", source_info: dict = None) -> dict:
    """Builds a concise interpretation for model training/evaluation output."""
    if not metrics or "nb_metrics" not in metrics or "knn_metrics" not in metrics:
        return {
            "title": "Penjelasan Evaluasi Model",
            "summary": "Model belum menghasilkan metrik evaluasi yang dapat disimpulkan.",
            "points": ["Pastikan dataset sudah tersedia dan model berhasil dilatih."]
        }

    nb = metrics["nb_metrics"]
    knn = metrics["knn_metrics"]
    comparison = metrics.get("comparison", {})
    dataset = metrics.get("dataset", {})
    best_model = comparison.get("best_model", "Tidak diketahui")
    best_f1 = nb["f1_score"] if best_model == "Naive Bayes" else knn["f1_score"]
    other_model = "KNN" if best_model == "Naive Bayes" else "Naive Bayes"
    other_f1 = knn["f1_score"] if best_model == "Naive Bayes" else nb["f1_score"]
    f1_gap = round(abs(best_f1 - other_f1), 3)
    source_text = "training ulang" if source_label == "training" else "evaluasi model"
    source_description = format_source_description(source_info)

    summary = (
        f"Hasil {source_text} menunjukkan model terbaik adalah {best_model} dengan F1-score {best_f1:.3f}. "
        f"{source_description} "
        f"Selisih F1 terhadap {other_model} adalah {f1_gap:.3f}, sehingga model ini menjadi rujukan utama "
        f"untuk membaca performa pada dataset aktif."
    )

    points = [
        source_description,
        f"Data evaluasi memakai {metrics.get('train_count', 0)} data latih dan {metrics.get('test_count', 0)} data uji.",
        f"Duplikasi yang dihapus sebelum training: {dataset.get('duplicate_count', 0)} dari {dataset.get('original_count', 0)} ulasan bersih.",
        f"Naive Bayes: akurasi {nb['accuracy']:.3f}, presisi {nb['precision']:.3f}, recall {nb['recall']:.3f}, F1 {nb['f1_score']:.3f}.",
        f"KNN: akurasi {knn['accuracy']:.3f}, presisi {knn['precision']:.3f}, recall {knn['recall']:.3f}, F1 {knn['f1_score']:.3f}.",
        "Confusion matrix dibaca dengan baris sebagai label aktual dan kolom sebagai label prediksi untuk kelas Negatif, Netral, dan Positif.",
        "Split dilakukan sebelum TF-IDF; TF-IDF hanya fit pada data latih agar evaluasi tidak bocor dari data uji."
    ]

    knn_params = metrics.get("knn_parameters", {})
    if knn_params:
        points.append(
            f"Parameter KNN aktif: K={knn_params.get('k')}, metric={knn_params.get('metric')}, weights={knn_params.get('weights')}."
        )

    return {
        "title": "Penjelasan Evaluasi Model",
        "summary": summary,
        "points": points
    }

def build_upload_explanation(total_rows: int, valid_rows: int, invalid_rows: int, metrics: dict, source_info: dict = None) -> dict:
    model_explanation = build_model_explanation(metrics, "training", source_info)
    valid_pct = round((valid_rows / total_rows) * 100, 1) if total_rows else 0
    return {
        "title": "Penjelasan Hasil Upload CSV",
        "summary": (
            f"Upload selesai. Sistem membaca {total_rows} baris CSV, memakai {valid_rows} baris valid "
            f"({valid_pct}%), dan mengabaikan {invalid_rows} baris yang tidak sesuai format. "
            f"{model_explanation['summary']}"
        ),
        "points": [
            format_source_description(source_info),
            "Baris valid harus memiliki tanggal, username, ulasan_asli, rating 1 sampai 5, dan sentimen.",
            "Dataset aktif diganti dengan isi CSV valid, lalu model dilatih ulang otomatis.",
            *model_explanation["points"]
        ]
    }

def build_preprocess_explanation(text: str, prep: dict) -> dict:
    final_terms = prep.get("final", "")
    tokens = final_terms.split() if final_terms else []
    return {
        "title": "Penjelasan Hasil Preprocessing",
        "summary": (
            f"Teks diproses dari bentuk asli menjadi {len(tokens)} kata penting yang siap masuk TF-IDF. "
            "Tahapan ini membantu model fokus pada kata bermakna dan mengurangi noise seperti simbol, slang, imbuhan, dan stopword."
        ),
        "points": [
            f"Teks asli: \"{text}\"",
            f"Hasil cleansing: {prep.get('cleaned') or '-'}",
            f"Hasil normalisasi slang: {prep.get('normalized') or '-'}",
            f"Hasil stemming: {prep.get('stemmed') or '-'}",
            f"Token akhir: {', '.join(tokens) if tokens else 'tidak ada token bermakna'}."
        ]
    }

def get_split_indices(reviews_df) -> tuple:
    """Returns train and test indices using the same 80/20 policy as model evaluation."""
    if reviews_df.empty:
        return set(), set()
    training_df, _ = SentimentClassifierPipeline.deduplicate_training_data(reviews_df)
    if len(training_df) < 5:
        return set(training_df.get("source_index", training_df.index).tolist()), set()

    y = training_df["sentiment"].tolist()
    class_counts = Counter(y)
    test_size = 0.2 if len(training_df) >= 10 else 1
    expected_test_count = int(np.ceil(len(training_df) * test_size)) if isinstance(test_size, float) else test_size
    can_stratify = (
        len(class_counts) > 1
        and len(training_df) >= 10
        and min(class_counts.values()) >= 2
        and expected_test_count >= len(class_counts)
    )

    train_idx, test_idx = train_test_split(
        training_df["source_index"].tolist(),
        test_size=test_size,
        random_state=42,
        stratify=y if can_stratify else None
    )
    return set(train_idx), set(test_idx)

def build_split_summary(reviews_df) -> dict:
    """Summarizes train/test split counts for dashboard display."""
    train_idx, test_idx = get_split_indices(reviews_df)
    _, dataset_info = SentimentClassifierPipeline.deduplicate_training_data(reviews_df)
    total = dataset_info["deduplicated_count"]
    train_count = len(train_idx)
    test_count = len(test_idx)

    return {
        "train_count": train_count,
        "test_count": test_count,
        "training_total": total,
        "original_count": dataset_info["original_count"],
        "deduplicated_count": dataset_info["deduplicated_count"],
        "duplicate_count": dataset_info["duplicate_count"],
        "train_pct": round((train_count / total) * 100, 1) if total else 0,
        "test_pct": round((test_count / total) * 100, 1) if total else 0,
        "method": "Duplikasi ulasan dihapus, lalu train-test split 80/20 dengan random_state=42"
    }

def build_date_summary(reviews_df) -> dict:
    if reviews_df.empty or "review_date" not in reviews_df:
        return {
            "start_date": "",
            "end_date": "",
            "month_count": 0,
            "year_count": 0
        }

    dates = []
    for value in reviews_df["review_date"].dropna().tolist():
        try:
            dates.append(datetime.strptime(str(value), "%Y-%m-%d").date())
        except ValueError:
            continue

    if not dates:
        return {
            "start_date": "",
            "end_date": "",
            "month_count": 0,
            "year_count": 0
        }

    months = {f"{d.year}-{d.month:02d}" for d in dates}
    years = {d.year for d in dates}
    return {
        "start_date": min(dates).isoformat(),
        "end_date": max(dates).isoformat(),
        "month_count": len(months),
        "year_count": len(years)
    }

def build_prediction_explanation(text: str, pred: dict) -> dict:
    """Explains a single text classification result in plain Indonesian."""
    nb_pred = pred.get("nb_pred", "-")
    knn_pred = pred.get("knn_pred", "-")
    prep = pred.get("preprocessed", {})
    final_terms = prep.get("final", "")
    final_count = len(final_terms.split()) if final_terms else 0

    if nb_pred == knn_pred:
        agreement = f"Kedua model sepakat bahwa ulasan ini cenderung {nb_pred}."
        confidence_note = "Kesepakatan dua model memperkuat interpretasi hasil, walaupun tetap perlu dibaca bersama konteks teks asli."
    else:
        agreement = f"Naive Bayes memprediksi {nb_pred}, sedangkan KNN memprediksi {knn_pred}."
        confidence_note = "Perbedaan hasil menandakan teks memiliki pola kata yang ambigu atau mirip dengan beberapa kelas sentimen."

    summary = (
        f"{agreement} Setelah preprocessing, sistem memakai {final_count} kata penting sebagai dasar pembobotan TF-IDF "
        f"sebelum klasifikasi."
    )

    points = [
        f"Teks asli: \"{text}\"",
        f"Kata akhir yang dianalisis: {final_terms if final_terms else 'tidak ada kata bermakna setelah preprocessing'}.",
        confidence_note,
        "Gunakan hasil ini sebagai bantuan interpretasi, bukan pengganti validasi manual untuk ulasan yang sangat pendek atau bernada campuran."
    ]

    return {
        "title": "Penjelasan Hasil Pengujian",
        "summary": summary,
        "points": points
    }

@app.get("/")
def read_root():
    return {"message": "API Hanasui Insights sedang berjalan."}

@app.get("/api/dataset")
def get_dataset():
    """Returns the raw dataset and overall summary statistics for the dashboard."""
    if not state.reviews:
        return {
            "reviews": [],
            "stats": {
                "total_reviews": 0,
                "avg_rating": 0.0,
                "sentiment_ratio": {"positive": 0, "negative": 0, "neutral": 0},
                "rating_counts": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0},
                "word_cloud": [],
                "split_summary": {
                    "train_count": 0,
                    "test_count": 0,
                    "train_pct": 0,
                    "test_pct": 0,
                    "method": "Train-test split 80/20 dengan random_state=42"
                },
                "date_summary": {
                    "start_date": "",
                    "end_date": "",
                    "month_count": 0,
                    "year_count": 0
                }
            },
            "product_source": state.product_source
        }
        
    df = state.pipeline.prepare_data(state.reviews)
    
    # Calculate stats
    total = len(df)
    avg_rating = round(df["rating"].mean(), 1)
    
    sent_counts = df["sentiment"].value_counts()
    pos = int(sent_counts.get("Positif", 0))
    neu = int(sent_counts.get("Netral", 0))
    neg = int(sent_counts.get("Negatif", 0))
    
    pos_pct = round((pos / total) * 100) if total > 0 else 0
    neu_pct = round((neu / total) * 100) if total > 0 else 0
    neg_pct = round((neg / total) * 100) if total > 0 else 0
    
    rating_counts = df["rating"].value_counts()
    rating_map = {i: int(rating_counts.get(i, 0)) for i in range(1, 6)}
    
    # Calculate top keywords (TF-IDF Key Extractors)
    from sklearn.feature_extraction.text import TfidfVectorizer
    vectorizer = TfidfVectorizer(max_features=20)
    corpus = df[df["comment_clean"] != ""]["comment_clean"].tolist()
    
    word_cloud = []
    if corpus:
        try:
            tfidf = vectorizer.fit_transform(corpus)
            feature_names = vectorizer.get_feature_names_out()
            scores = tfidf.sum(axis=0).A1
            word_cloud = [{"text": word, "score": float(score)} for word, score in zip(feature_names, scores)]
            # Sort by score descending
            word_cloud = sorted(word_cloud, key=lambda x: x["score"], reverse=True)
        except Exception:
            # Fallback if corpus contains only empty or invalid terms
            from collections import Counter
            all_words = " ".join(corpus).split()
            counter = Counter(all_words)
            word_cloud = [{"text": word, "score": float(count)} for word, count in counter.most_common(20)]
            
    train_idx, test_idx = get_split_indices(df)

    # Serialize reviews list
    reviews_list = []
    for idx, row in df.iterrows():
        if idx in test_idx:
            subset = "Data Uji"
        elif idx in train_idx:
            subset = "Data Latih"
        else:
            subset = "Duplikat"
        review_date = row.get("review_date", "")
        review_month = ""
        review_year = ""
        if review_date:
            try:
                parsed_date = datetime.strptime(str(review_date), "%Y-%m-%d")
                review_month = f"{parsed_date.month:02d}"
                review_year = str(parsed_date.year)
            except ValueError:
                pass

        reviews_list.append({
            "id": idx,
            "username": row["username"],
            "comment_raw": row["comment_raw"],
            "comment_clean": row["comment_clean"],
            "rating": row["rating"],
            "sentiment": row["sentiment"],
            "prediksi_naive_bayes": row["sentiment"],
            "prediksi_knn": row["sentiment"],
            "review_date": review_date,
            "review_month": review_month,
            "review_year": review_year,
            "subset": subset
        })
        
    return {
        "reviews": reviews_list,
        "stats": {
            "total_reviews": total,
            "avg_rating": avg_rating,
            "sentiment_ratio": {
                "positive": pos_pct,
                "neutral": neu_pct,
                "negative": neg_pct
            },
            "rating_counts": rating_map,
            "word_cloud": word_cloud,
            "split_summary": build_split_summary(df),
            "date_summary": build_date_summary(df)
        },
        "product_source": state.product_source
    }

@app.post("/api/scrape")
def scrape_reviews(req: ScrapeRequest):
    """Triggers scraping of Shopee product reviews and appends/replaces in state."""
    state.product_source = build_product_source_from_url(req.url, req.product_hint)
    new_reviews = scrape_shopee_reviews(
        req.url,
        req.limit,
        product_hint=req.product_hint,
        start_date=req.start_date,
        end_date=req.end_date
    )
    if not new_reviews:
        raise HTTPException(status_code=400, detail="Gagal mengambil ulasan. Silakan periksa URL Shopee Anda.")
        
    # Replace the current dataset with the scraped subset
    state.reviews = new_reviews
    
    # Retrain pipeline on new dataset
    df = state.pipeline.prepare_data(state.reviews)
    state.last_metrics = state.pipeline.train_and_evaluate(df)
    state.last_metrics["explanation"] = build_model_explanation(state.last_metrics, "training", state.product_source)
    explanation = build_dataset_explanation(df, "scraper", state.product_source)
    
    return {
        "message": f"Berhasil mengambil {len(new_reviews)} ulasan dari Shopee.",
        "total_reviews": len(state.reviews),
        "product_source": state.product_source,
        "metrics": state.last_metrics,
        "explanation": explanation
    }

@app.post("/api/train")
def train_models(req: TrainRequest):
    """Triggers model training and returns the NB and KNN comparison metrics."""
    df = state.pipeline.prepare_data(state.reviews)
    metrics = train_active_dataset(req.k, req.metric, req.weights)
    metrics["product_source"] = state.product_source
    metrics["dataset_explanation"] = build_dataset_explanation(df, "dataset aktif", state.product_source)
    metrics["explanation"] = build_model_explanation(metrics, "training", state.product_source)
    return metrics

@app.post("/api/predict")
def predict_sentiment(req: PredictRequest):
    """Classifies a new user comment's sentiment using the active classifiers."""
    pred = state.pipeline.predict_sentiment(req.text)
    if "error" in pred:
        raise HTTPException(status_code=400, detail=pred["error"])
    pred["explanation"] = build_prediction_explanation(req.text, pred)
    return pred

@app.post("/api/clear")
def clear_dataset():
    """Clears the dataset and resets to empty state."""
    state.reviews = []
    state.pipeline = SentimentClassifierPipeline()
    state.last_metrics = {}
    state.product_source = {}
    return {
        "message": "Dataset berhasil dikosongkan.",
        "explanation": {
            "title": "Penjelasan Reset Dataset",
            "summary": "Dataset aktif sudah kosong, sehingga dashboard, training, evaluasi, dan prediksi membutuhkan data baru sebelum dapat menghasilkan hasil analisis.",
            "points": [
                "Upload CSV atau jalankan scraper untuk mengisi ulang dataset.",
                "Model lama direset agar tidak memakai hasil training dari dataset sebelumnya."
            ]
        }
    }

@app.post("/api/reset")
def reset_to_defaults():
    """Resets the dataset to default ToneUp Cream reviews."""
    state.load_defaults()
    df = state.pipeline.prepare_data(state.reviews)
    state.last_metrics["product_source"] = state.product_source
    state.last_metrics["explanation"] = build_model_explanation(state.last_metrics, "training", state.product_source)
    return {
        "message": "Dataset berhasil di-reset ke ulasan default ToneUp Cream.",
        "product_source": state.product_source,
        "explanation": build_dataset_explanation(df, "dataset aktif", state.product_source),
        "metrics": state.last_metrics
    }

@app.post("/api/dataset/upload")
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="File harus berformat CSV.")

    raw = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"CSV tidak dapat dibaca: {exc}")

    required = {"tanggal", "username", "ulasan_asli", "rating", "sentimen"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise HTTPException(status_code=400, detail=f"Kolom wajib tidak ditemukan: {', '.join(missing)}")

    valid_rows = []
    invalid_rows = 0
    for _, row in df.iterrows():
        try:
            valid_rows.append(normalize_uploaded_review(row.to_dict()))
        except ValueError:
            invalid_rows += 1

    if len(valid_rows) < 5:
        raise HTTPException(status_code=400, detail="Dataset valid minimal 5 baris.")

    state.reviews = valid_rows
    state.product_source = build_csv_source(file.filename)
    metrics = train_active_dataset()
    metrics["product_source"] = state.product_source
    metrics["explanation"] = build_model_explanation(metrics, "training", state.product_source)
    return {
        "status": "success",
        "total_rows": int(len(df)),
        "valid_rows": len(valid_rows),
        "invalid_rows": invalid_rows,
        "product_source": state.product_source,
        "metrics": metrics,
        "explanation": build_upload_explanation(int(len(df)), len(valid_rows), invalid_rows, metrics, state.product_source)
    }

@app.delete("/api/dataset/reset")
def reset_dataset_api():
    state.reviews = []
    state.pipeline = SentimentClassifierPipeline()
    state.last_metrics = {}
    state.product_source = {}
    return {
        "status": "success",
        "message": "Dataset berhasil dikosongkan.",
        "explanation": {
            "title": "Penjelasan Reset Dataset",
            "summary": "Dataset aktif sudah dikosongkan melalui endpoint PRD. Sistem siap menerima data baru dari scraper atau upload CSV.",
            "points": [
                "Training dan evaluasi akan gagal sampai ada minimal 5 ulasan valid dengan lebih dari satu kelas sentimen.",
                "State model ikut direset agar hasil berikutnya murni berasal dari dataset baru."
            ]
        }
    }

@app.post("/api/scrape/shopee")
def scrape_reviews_prd(req: ScrapeRequest):
    return scrape_reviews(req)

@app.post("/api/model/train")
def train_models_prd(req: TrainRequest):
    return train_models(req)

@app.post("/api/model/evaluate")
def evaluate_models_prd():
    metrics = train_active_dataset()
    return {
        "naive_bayes_metrics": metrics["nb_metrics"],
        "knn_metrics": metrics["knn_metrics"],
        "confusion_matrix_naive_bayes": metrics["nb_metrics"]["confusion_matrix"],
        "confusion_matrix_knn": metrics["knn_metrics"]["confusion_matrix"],
        "train_count": metrics["train_count"],
        "test_count": metrics["test_count"],
        "dataset": metrics.get("dataset", {}),
        "product_source": state.product_source,
        "evaluation_proof": metrics.get("evaluation_proof", {}),
        "best_model": metrics["comparison"]["best_model"],
        "explanation": build_model_explanation(metrics, "evaluasi", state.product_source)
    }

@app.post("/api/model/predict")
def predict_sentiment_prd(req: PredictRequest):
    return predict_sentiment(req)

@app.post("/api/preprocess/text")
def preprocess_text(req: PredictRequest):
    prep = preprocess_pipeline(req.text)
    return {
        "original_text": prep["raw"],
        "cleaned_text": prep["final"],
        "tokens": prep["final"].split(),
        "stemmed_text": prep["stemmed"],
        "explanation": build_preprocess_explanation(req.text, prep)
    }

@app.get("/api/export/csv")
def export_csv_api():
    df = state.pipeline.prepare_data(state.reviews) if state.reviews else pd.DataFrame()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["tanggal", "username", "ulasan_asli", "ulasan_bersih", "rating", "sentimen"])
    for _, row in df.iterrows():
        writer.writerow([
            row.get("review_date", ""),
            row.get("username", ""),
            row.get("comment_raw", ""),
            row.get("comment_clean", ""),
            row.get("rating", ""),
            row.get("sentiment", "")
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=dataset_hanasui_toneup_analisis.csv"}
    )

@app.get("/api/export/report")
def export_report_api():
    df = state.pipeline.prepare_data(state.reviews) if state.reviews else pd.DataFrame()
    metrics = state.last_metrics if state.last_metrics else {}
    lines = [
        "Laporan Analisis Sentimen Ulasan Produk Hanasui ToneUp Cream Shopee",
        format_source_description(state.product_source),
        f"Jumlah dataset: {len(df)}",
        f"Jumlah data unik untuk training: {metrics.get('dataset', {}).get('deduplicated_count', '-')}",
        f"Duplikasi ulasan yang dihapus sebelum training: {metrics.get('dataset', {}).get('duplicate_count', '-')}",
        f"Jumlah data latih: {metrics.get('train_count', '-')}",
        f"Jumlah data uji: {metrics.get('test_count', '-')}",
        f"Algoritma terbaik: {metrics.get('comparison', {}).get('best_model', '-')}",
        "Metode: preprocessing Bahasa Indonesia, hapus duplikasi, train-test split 80/20, TF-IDF fit pada data latih, Multinomial Naive Bayes, dan KNN.",
    ]
    if metrics and "nb_metrics" in metrics:
        explanation = build_model_explanation(metrics, "evaluasi", state.product_source)
        lines.append(f"Kesimpulan: {explanation['summary']}")
        lines.append(f"Naive Bayes accuracy: {metrics['nb_metrics']['accuracy']}")
        lines.append(f"KNN accuracy: {metrics['knn_metrics']['accuracy']}")
        lines.append(f"Confusion matrix Naive Bayes (baris aktual Negatif/Netral/Positif, kolom prediksi Negatif/Netral/Positif): {metrics['nb_metrics']['confusion_matrix']}")
        lines.append(f"Confusion matrix KNN (baris aktual Negatif/Netral/Positif, kolom prediksi Negatif/Netral/Positif): {metrics['knn_metrics']['confusion_matrix']}")
    return StreamingResponse(
        iter(["\n".join(lines)]),
        media_type="text/plain",
        headers={"Content-Disposition": "attachment; filename=laporan_hanasui_toneup.txt"}
    )

if __name__ == "__main__":
    # Menyesuaikan nama modul uvicorn secara dinamis bergantung pada folder pemanggilan
    current_path = os.getcwd()
    if os.path.basename(current_path) == "backend":
        uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
    else:
        uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
