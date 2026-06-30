import re
import string
from Sastrawi.Stemmer.StemmerFactory import StemmerFactory

# 1. Initialize Sastrawi Stemmer
try:
    factory = StemmerFactory()
    stemmer = factory.create_stemmer()
except Exception as e:
    # Fallback in case of initialization error
    stemmer = None
    print(f"Warning: Sastrawi Stemmer could not be initialized: {e}")

# Global cache to speed up Sastrawi stemming
STEM_CACHE = {}

# 2. Slang Mapping Dictionary (Indonesian slang / abbreviations to formal words)
SLANG_DICT = {
    "bgt": "banget",
    "yg": "yang",
    "ga": "tidak",
    "gak": "tidak",
    "gpp": "tidak apa-apa",
    "dgn": "dengan",
    "utk": "untuk",
    "kalo": "kalau",
    "bikin": "membuat",
    "murmer": "murah meriah",
    "jd": "jadi",
    "jg": "juga",
    "tp": "tapi",
    "karna": "karena",
    "bgtu": "begitu",
    "sdh": "sudah",
    "udah": "sudah",
    "dah": "sudah",
    "dpt": "dapat",
    "blm": "belum",
    "brg": "barang",
    "pake": "pakai",
    "pakek": "pakai",
    "aja": "saja",
    "aj": "saja",
    "cepet": "cepat",
    "cpt": "cepat",
    "ilang": "hilang",
    "gaada": "tidak ada",
    "gda": "tidak ada",
    "skali": "sekali",
    "bener": "benar",
    "bnr": "benar",
    "mantul": "mantap betul",
    "glowing": "bersinar",
    "daily": "harian",
    "use": "pakai",
    "soft": "lembut",
    "packaging": "kemasan",
    "seller": "penjual",
    "fast": "cepat",
    "slow": "lambat",
    "respon": "tanggapan",
    "original": "asli",
    "ori": "asli",
    "muka": "wajah",
    "nyesel": "menyesal",
    "bruntusan": "beruntusan",
    "beruntusan": "beruntusan"
}

# 3. Custom Indonesian Stopwords (Curation: Sentiment negations such as "tidak", "kurang", "belum", "bukan" are EXCLUDED)
STOPWORDS = {
    "dan", "di", "ke", "dari", "untuk", "pada", "yang", "ini", "itu", "dengan", 
    "adalah", "yaitu", "bahwa", "oleh", "juga", "saya", "aku", "kami", "kita", 
    "mereka", "dia", "ia", "kamu", "anda", "akan", "telah", "sudah", "sedang", 
    "setelah", "sebelum", "atau", "tetapi", "namun", "karena", "sehingga", 
    "jika", "kalau", "apabila", "hanya", "saja", "sangat", "amat", "paling", 
    "terlalu", "seperti", "bagai", "bagaimana", "sebagai", "secara", "dalam", 
    "luar", "atas", "bawah", "antara", "tentang", "terhadap", "melalui", 
    "melainkan"
}

def clean_text(text: str) -> str:
    """Performs case folding and cleans URLs, tags, numbers, and punctuation."""
    if not text:
        return ""
    
    # Lowercase (case folding)
    text = text.lower()
    
    # Remove URL
    text = re.sub(r'https?://\S+|www\.\S+', '', text)
    
    # Remove user tags/mentions (e.g. @username)
    text = re.sub(r'@\w+', '', text)
    
    # Remove hashtags (e.g. #hanasui)
    text = re.sub(r'#\w+', '', text)
    
    # Remove punctuation & numbers, keep only letters and spaces
    # We replace punctuation with spaces to avoid joining words incorrectly
    text = re.sub(r'[^a-z\s]', ' ', text)
    
    # Replace multiple whitespaces with a single space
    text = re.sub(r'\s+', ' ', text)
    
    return text.strip()

def normalize_slang(text: str) -> str:
    """Maps Indonesian slang/abbreviations to formal words using dictionary."""
    if not text:
        return ""
        
    tokens = text.split()
    normalized_tokens = [SLANG_DICT.get(token, token) for token in tokens]
    return " ".join(normalized_tokens)

def stem_text(text: str) -> str:
    """Stems Indonesian words to their root forms using Sastrawi (utilizing in-memory caching)."""
    if not text or not stemmer:
        return text
        
    tokens = text.split()
    stemmed_tokens = []
    
    for token in tokens:
        # Check cache first to optimize performance
        if token in STEM_CACHE:
            stemmed_tokens.append(STEM_CACHE[token])
        else:
            # Stem word and save to cache
            stemmed_word = stemmer.stem(token)
            STEM_CACHE[token] = stemmed_word
            stemmed_tokens.append(stemmed_word)
            
    return " ".join(stemmed_tokens)

def remove_stopwords(text: str) -> str:
    """Removes non-sentiment Indonesian stopwords from token list."""
    if not text:
        return ""
        
    tokens = text.split()
    filtered_tokens = [token for token in tokens if token not in STOPWORDS]
    return " ".join(filtered_tokens)

def preprocess_pipeline(text: str) -> dict:
    """
    Executes the full text preprocessing pipeline step-by-step.
    Returns a dictionary showing the output at each stage.
    """
    cleaned = clean_text(text)
    normalized = normalize_slang(cleaned)
    stemmed = stem_text(normalized)
    final = remove_stopwords(stemmed)
    
    return {
        "raw": text,
        "cleaned": cleaned,
        "normalized": normalized,
        "stemmed": stemmed,
        "final": final
    }
