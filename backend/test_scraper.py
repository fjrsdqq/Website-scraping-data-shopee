import sys
import os

# Adjust path to import backend modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.scraper import scrape_shopee_reviews
from backend.model_classifier import SentimentClassifierPipeline

def test_scraper():
    print("=== TESTING SCRAPER ===")
    test_urls = [
        "https://shopee.co.id/product/80775223/740957681",
        "https://shopee.co.id/Hanasui-Flawless-Glow-i.80775223.740957681",
        "80775223.740957681",
        "https://shopee.co.id/invalid-url-format"
    ]
    
    for url in test_urls:
        print(f"\nTesting URL/ID: {url}")
        try:
            reviews = scrape_shopee_reviews(url, limit=5, use_mock_fallback=True)
            print(f"Success! Fetched {len(reviews)} reviews.")
            if reviews:
                print(f"Sample review: {reviews[0]}")
            else:
                print("Returned empty reviews list.")
        except Exception as e:
            print(f"Error during scrape: {e}")
            import traceback
            traceback.print_exc()

def test_pipeline():
    print("\n=== TESTING PIPELINE ===")
    try:
        pipeline = SentimentClassifierPipeline()
        mock_reviews = [
            {"username": "user1", "comment": "produk sangat bagus sekali asli cocok di wajah saya", "rating_star": 5},
            {"username": "user2", "comment": "biasa saja lengket kurang suka", "rating_star": 3},
            {"username": "user3", "comment": "kecewa banget barang tumpah pecah rusak parah", "rating_star": 1},
            {"username": "user4", "comment": "tidak cocok malah beruntusan gatal gatal", "rating_star": 1},
            {"username": "user5", "comment": "bagus cepat meresap mantap", "rating_star": 5},
        ]
        print("Preparing data...")
        df = pipeline.prepare_data(mock_reviews)
        print("DataFrame head:")
        print(df[["username", "comment_clean", "rating", "sentiment"]])
        
        print("Training models...")
        report = pipeline.train_and_evaluate(df)
        print("Training report:")
        print(report)
        
        print("Predicting custom review...")
        pred = pipeline.predict_sentiment("barang jelek sekali kecewa")
        print("Prediction result:", pred)
    except Exception as e:
        print(f"Error in pipeline: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_scraper()
    test_pipeline()
