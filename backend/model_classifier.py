import time
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix

try:
    from backend.nlp_utils import preprocess_pipeline
except ModuleNotFoundError:
    from nlp_utils import preprocess_pipeline

def map_rating_to_sentiment(rating: int) -> str:
    """Maps numerical star rating to 3-class sentiment label in Indonesian."""
    if rating >= 4:
        return "Positif"
    elif rating == 3:
        return "Netral"
    else:
        return "Negatif"

def normalize_sentiment_label(value, rating: int = None) -> str:
    """Normalizes manual CSV labels into the 3 labels used by the app."""
    if value is not None and not pd.isna(value):
        label = str(value).strip().lower()
        mapping = {
            "positif": "Positif",
            "positive": "Positif",
            "pos": "Positif",
            "negatif": "Negatif",
            "negative": "Negatif",
            "neg": "Negatif",
            "netral": "Netral",
            "neutral": "Netral",
            "neu": "Netral",
        }
        if label in mapping:
            return mapping[label]
    if rating is None:
        return "Netral"
    return map_rating_to_sentiment(int(rating))

class SentimentClassifierPipeline:
    def __init__(self):
        self.vectorizer = TfidfVectorizer(max_features=2500)
        self.nb_model = MultinomialNB()
        self.knn_model = KNeighborsClassifier(n_neighbors=5, metric='cosine')
        self.is_trained = False
        self.classes_ = ["Negatif", "Netral", "Positif"]

    @staticmethod
    def deduplicate_training_data(reviews_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
        """Removes duplicate review texts before train/test split to avoid evaluation leakage."""
        if reviews_df.empty:
            return reviews_df.copy(), {
                "original_count": 0,
                "deduplicated_count": 0,
                "duplicate_count": 0
            }

        df = reviews_df.copy()
        df["comment_clean"] = df["comment_clean"].fillna("").astype(str).str.strip()
        df = df[df["comment_clean"] != ""]
        original_count = len(df)
        df = df.drop_duplicates(subset=["comment_clean"], keep="first")
        df = df.reset_index(drop=False).rename(columns={"index": "source_index"})

        return df, {
            "original_count": original_count,
            "deduplicated_count": len(df),
            "duplicate_count": original_count - len(df)
        }
        
    def prepare_data(self, raw_reviews: list) -> pd.DataFrame:
        """Cleans, preprocesses, and labels reviews list into a DataFrame."""
        processed_data = []
        for r in raw_reviews:
            raw_text = r.get("comment") or r.get("ulasan_asli") or r.get("original_text") or ""
            rating = int(r.get("rating_star") or r.get("rating") or 3)
            manual_label = r.get("sentimen") or r.get("sentiment") or r.get("sentiment_label")
            prep = preprocess_pipeline(raw_text)
            processed_data.append({
                "username": r.get("username", "anonymous"),
                "comment_raw": raw_text,
                "comment_clean": prep["final"],
                "rating": rating,
                "sentiment": normalize_sentiment_label(manual_label, rating),
                "review_date": r.get("review_date") or r.get("tanggal") or ""
            })
        return pd.DataFrame(processed_data)
        
    def train_and_evaluate(self, reviews_df: pd.DataFrame, knn_k: int = 5, knn_metric: str = 'cosine', knn_weights: str = 'uniform') -> dict:
        """
        Trains both models (Naive Bayes & KNN) and returns performance metrics
        and confusion matrix details.
        """
        training_df, dataset_info = self.deduplicate_training_data(reviews_df)

        # Ensure we have enough unique data points to train/test
        if len(training_df) < 5:
            return {"error": "Ukuran dataset kurang (minimal diperlukan 5 item)."}
            
        # Extract features and targets after duplicate removal, before TF-IDF.
        X = training_df["comment_clean"].tolist()
        y = training_df["sentiment"].tolist()
        
        class_counts = pd.Series(y).value_counts()
        if len(class_counts) < 2:
            return {"error": "Dataset minimal harus memiliki lebih dari satu kelas sentimen."}

        test_size = 0.2 if len(training_df) >= 10 else 1
        expected_test_count = int(np.ceil(len(training_df) * test_size)) if isinstance(test_size, float) else test_size
        can_stratify = len(training_df) >= 10 and class_counts.min() >= 2 and expected_test_count >= len(class_counts)
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=42, stratify=y if can_stratify else None
        )

        if knn_k < 1 or knn_k % 2 == 0:
            return {"error": "Nilai K harus berupa angka ganjil positif."}
        if knn_k > len(X_train):
            return {"error": f"Nilai K tidak boleh lebih besar dari jumlah data latih ({len(X_train)})."}
        if knn_weights not in {"uniform", "distance"}:
            return {"error": "Pembobotan KNN harus uniform atau distance."}
        
        # Fit TF-IDF only on training data. Test data must only be transformed.
        self.vectorizer = TfidfVectorizer(max_features=2500)
        X_train_vec = self.vectorizer.fit_transform(X_train)
        X_test_vec = self.vectorizer.transform(X_test)
        
        # 1. Train Naive Bayes
        t0 = time.time()
        self.nb_model.fit(X_train_vec, y_train)
        nb_train_time = (time.time() - t0) * 1000
        
        t0 = time.time()
        nb_preds = self.nb_model.predict(X_test_vec)
        nb_inf_time = ((time.time() - t0) / len(X_test)) * 1000 if len(X_test) > 0 else 0
        
        nb_acc = accuracy_score(y_test, nb_preds)
        nb_prec, nb_rec, nb_f1, _ = precision_recall_fscore_support(y_test, nb_preds, average='weighted', zero_division=0)
        nb_cm = confusion_matrix(y_test, nb_preds, labels=self.classes_)
        
        # 2. Train K-Nearest Neighbors
        self.knn_model = KNeighborsClassifier(n_neighbors=knn_k, metric=knn_metric, weights=knn_weights)
        t0 = time.time()
        self.knn_model.fit(X_train_vec, y_train)
        knn_train_time = (time.time() - t0) * 1000
        
        t0 = time.time()
        knn_preds = self.knn_model.predict(X_test_vec)
        knn_inf_time = ((time.time() - t0) / len(X_test)) * 1000 if len(X_test) > 0 else 0
        
        knn_acc = accuracy_score(y_test, knn_preds)
        knn_prec, knn_rec, knn_f1, _ = precision_recall_fscore_support(y_test, knn_preds, average='weighted', zero_division=0)
        knn_cm = confusion_matrix(y_test, knn_preds, labels=self.classes_)
        
        self.is_trained = True
        
        # Convert confusion matrices to list lists for JSON serialization
        nb_cm_list = nb_cm.tolist()
        knn_cm_list = knn_cm.tolist()
        
        return {
            "nb_metrics": {
                "accuracy": round(nb_acc, 3),
                "precision": round(nb_prec, 3),
                "recall": round(nb_rec, 3),
                "f1_score": round(nb_f1, 3),
                "train_time_ms": round(nb_train_time, 2),
                "inference_time_ms": round(nb_inf_time, 3),
                "confusion_matrix": nb_cm_list
            },
            "knn_metrics": {
                "accuracy": round(knn_acc, 3),
                "precision": round(knn_prec, 3),
                "recall": round(knn_rec, 3),
                "f1_score": round(knn_f1, 3),
                "train_time_ms": round(knn_train_time, 2),
                "inference_time_ms": round(knn_inf_time, 3),
                "confusion_matrix": knn_cm_list
            },
            "comparison": {
                "accuracy_delta": round(nb_acc - knn_acc, 3),
                "precision_delta": round(nb_prec - knn_prec, 3),
                "recall_delta": round(nb_rec - knn_rec, 3),
                "f1_delta": round(nb_f1 - knn_f1, 3),
                "best_model": "Naive Bayes" if nb_f1 >= knn_f1 else "KNN"
            },
            "classes": self.classes_,
            "train_count": len(X_train),
            "test_count": len(X_test),
            "dataset": dataset_info,
            "evaluation_proof": {
                "split_order": "train_test_split sebelum TF-IDF",
                "tfidf_train": "TfidfVectorizer.fit_transform(X_train)",
                "tfidf_test": "TfidfVectorizer.transform(X_test)",
                "confusion_matrix": "confusion_matrix(y_test, y_pred)",
                "y_test": list(y_test),
                "naive_bayes_pred": nb_preds.tolist(),
                "knn_pred": knn_preds.tolist()
            },
            "tfidf": {
                "vocabulary_size": len(self.vectorizer.vocabulary_),
                "max_features": self.vectorizer.max_features
            },
            "knn_parameters": {
                "k": knn_k,
                "metric": knn_metric,
                "weights": knn_weights
            }
        }
        
    def predict_sentiment(self, text: str) -> dict:
        """Classifies a new review's sentiment using both trained models."""
        if not self.is_trained:
            return {"error": "Model belum dilatih."}
            
        prep = preprocess_pipeline(text)
        clean_text = prep["final"]
        
        if not clean_text:
            return {
                "nb_pred": "Netral",
                "knn_pred": "Netral",
                "preprocessed": prep
            }
            
        vec = self.vectorizer.transform([clean_text])
        
        nb_pred = self.nb_model.predict(vec)[0]
        knn_pred = self.knn_model.predict(vec)[0]
        nb_probability = {}
        if hasattr(self.nb_model, "predict_proba"):
            probabilities = self.nb_model.predict_proba(vec)[0]
            nb_probability = {
                label: round(float(prob), 4)
                for label, prob in zip(self.nb_model.classes_, probabilities)
            }

        knn_neighbors = []
        try:
            distances, indices = self.knn_model.kneighbors(vec)
            knn_neighbors = [
                {"index": int(idx), "distance": round(float(dist), 4)}
                for idx, dist in zip(indices[0], distances[0])
            ]
        except Exception:
            knn_neighbors = []
        
        return {
            "nb_pred": nb_pred,
            "nb_probability": nb_probability,
            "knn_pred": knn_pred,
            "knn_neighbors": knn_neighbors,
            "final_conclusion": nb_pred if nb_pred == knn_pred else f"Berbeda: NB {nb_pred}, KNN {knn_pred}",
            "preprocessed": prep
        }
