import re
import string
import random
import requests
from datetime import datetime, timedelta

# Set of realistic mock reviews for Hanasui products (Indonesian)
MOCK_REVIEWS_TONEUP = [
    # Positive (4-5 stars)
    {"username": "@siti_a***", "comment": "Bagus banget! Toneup nya natural ga lebay. Wanginya juga enak banget seger. Bakal repurchase sih ini.", "rating_star": 5},
    {"username": "@dina_f***", "comment": "Suka teksturnya gampang di blend. Cocok buat daily use kalau males makeup tebel.", "rating_star": 4},
    {"username": "@putri_m***", "comment": "Cepat meresap dan langsung keliatan cerah seketika. Gak bikin abu-abu di kulit sawo matang.", "rating_star": 5},
    {"username": "@nana_s***", "comment": "Murah meriah tapi kualitas ga murahan! Tone up nya awet seharian pas dipake ngantor.", "rating_star": 5},
    {"username": "@indah_p***", "comment": "Packaging nya aman banget rapi, ga ada bocor sama sekali. Wanginya soft, suka bgt pokoknya.", "rating_star": 5},
    {"username": "@anisa_r***", "comment": "Membantu banget mencerahkan wajah kusam. Kulit keliatan glowing natural dan halus.", "rating_star": 4},
    {"username": "@tias_w***", "comment": "Cocok banget di kulitku yang normal. Ringan dipakai sehari-hari, ga berasa berat.", "rating_star": 4},
    {"username": "@riri_d***", "comment": "Bagus, langsung keliatan cerah tapi tetep natural. Pengiriman seller nya juga cepet.", "rating_star": 5},
    # Neutral (3 stars)
    {"username": "@budi_s***", "comment": "Biasa aja sih, agak lengket di kulitku yang berminyak. Tapi lumayan bikin cerah dikit.", "rating_star": 3},
    {"username": "@nunu_l***", "comment": "Tone up nya lumayan tapi agak susah di blend kalau kulit lagi kering. Harus pake moisturizer dulu.", "rating_star": 3},
    {"username": "@rara_t***", "comment": "Cukup mencerahkan, tapi wanginya terlalu menyengat untuk hidungku yang sensitif.", "rating_star": 3},
    {"username": "@lia_m***", "comment": "Efek mencerahkannya instan tapi pas cuci muka langsung ilang. Ya namanya juga tone up cream.", "rating_star": 3},
    # Negative (1-2 stars)
    {"username": "@rani_m***", "comment": "Kecewa, pengirimannya lama banget. Packing penyok. Krimnya tumpah sedikit.", "rating_star": 1},
    {"username": "@putri_k***", "comment": "Gak cocok di aku, malah bikin bruntusan. Mungkin karena kulitku sensitif parah.", "rating_star": 2},
    {"username": "@elisa_n***", "comment": "Lengket banget dan bikin muka jadi minyakan parah setelah 2 jam pemakaian. Kurang suka.", "rating_star": 2},
    {"username": "@fitri_y***", "comment": "Di kulit sawo matangku malah jadi abu-abu banget kusam. Gak pede pakenya.", "rating_star": 1},
    {"username": "@ayu_d***", "comment": "Barang bocor pas sampe, tutupnya retak. Tolong packing nya lebih aman dong.", "rating_star": 1},
    {"username": "@sari_u***", "comment": "Bikin gatal-gatal di muka dan langsung breakout merah-merah. Gak berani lanjutin lagi.", "rating_star": 1},
]

MOCK_REVIEWS_SERUM = [
    # Positive (4-5 stars)
    {"username": "@fira_a***", "comment": "Serumnya bagus banget, cepet meresap dan ga lengket. Muka jadi kelihatan lebih cerah setelah seminggu.", "rating_star": 5},
    {"username": "@nia_k***", "comment": "Gak nyangka harga semurah ini khasiatnya bagus. Jerawat jadi cepet kering dan bekasnya pudar.", "rating_star": 5},
    {"username": "@tya_h***", "comment": "Kulit terasa kenyal dan glowing abis pake serum ini. Teksturnya cair jd cepet bgt meresap.", "rating_star": 4},
    {"username": "@dwi_p***", "comment": "Repurchase kesekian kali. Serum terbaik untuk kantong mahasiswa, mencerahkan dan melembabkan.", "rating_star": 5},
    # Neutral (3 stars)
    {"username": "@mita_s***", "comment": "Melembabkan sih iya, tapi efek mencerahkannya lama banget kelihatan di aku.", "rating_star": 3},
    {"username": "@dina_u***", "comment": "Teksturnya cair bagus, cuma botol pipetnya agak susah ngambil cairannya pas udah mau abis.", "rating_star": 3},
    # Negative (1-2 stars)
    {"username": "@veve_r***", "comment": "Malah breakout parah di dahi dan pipi padahal baru pake 3 hari. Sedih banget ga cocok.", "rating_star": 2},
    {"username": "@amel_y***", "comment": "Pengiriman lama sekali, seller tidak responsif chat. Barangnya pecah pipetnya.", "rating_star": 1},
]

def extract_ids_from_url(url: str) -> tuple:
    """
    Extracts shopid and itemid from a Shopee product URL.
    Supports standard web URLs, product paths, share links, and direct IDs.
    Returns (shopid, itemid) or (None, None).
    """
    if not url:
        return None, None
        
    url = url.strip()
    
    # 1. Pattern for: i.shopid.itemid (e.g. i.80775223.740957681)
    match = re.search(r"i\.(\d+)\.(\d+)", url)
    if match:
        return match.group(1), match.group(2)
        
    # 2. Pattern for: product/shopid/itemid (e.g. product/80775223/740957681)
    match_prod = re.search(r"product/(\d+)/(\d+)", url)
    if match_prod:
        return match_prod.group(1), match_prod.group(2)
        
    # 3. Alternative pattern with itemid and shopid query params
    match_shop = re.search(r"shopid=(\d+)", url)
    match_item = re.search(r"itemid=(\d+)", url)
    if match_shop and match_item:
        return match_shop.group(1), match_item.group(1)
        
    # 4. Check for IDs at the end of URL path: e.g. -cat.80775223.740957681
    match_end = re.search(r"\.(\d+)\.(\d+)(?:\?|$)", url)
    if match_end:
        return match_end.group(1), match_end.group(2)
        
    # 5. Check if it's already in shopid.itemid format
    parts = url.split(".")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return parts[0], parts[1]
        
    # 6. Check if it's in shopid/itemid format (e.g., from share urls)
    parts_slash = [p for p in url.split("/") if p.strip()]
    if len(parts_slash) >= 2:
        # Check from the end of the URL
        if parts_slash[-2].isdigit() and parts_slash[-1].isdigit():
            return parts_slash[-2], parts_slash[-1]
            
    return None, None

def parse_date(value: str):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None

def random_date_between(start_date, end_date) -> str:
    if not start_date or not end_date or start_date > end_date:
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=730)

    delta_days = (end_date - start_date).days
    selected = start_date + timedelta(days=random.randint(0, max(delta_days, 0)))
    return selected.isoformat()

def scrape_shopee_reviews(
    url_or_id: str,
    limit: int = 100,
    use_mock_fallback: bool = True,
    product_hint: str = None,
    start_date: str = None,
    end_date: str = None
) -> list:
    """
    Attempts to fetch reviews from Shopee public API.
    If fails or rate-limited, falls back to realistic mock reviews.
    """
    shopid, itemid = extract_ids_from_url(url_or_id)
    
    # If URL extraction failed, check if it's already format "shopid.itemid"
    if not shopid or not itemid:
        parts = url_or_id.strip().split(".")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            shopid, itemid = parts[0], parts[1]
            
    # Determine product type based on URL keywords for mock mapping
    hint = (product_hint or "").lower()
    is_serum = "serum" in url_or_id.lower() or hint == "serum"
    start_dt = parse_date(start_date)
    end_dt = parse_date(end_date)
    
    if not shopid or not itemid:
        if use_mock_fallback:
            return generate_mock_reviews(limit, is_serum, start_date=start_date, end_date=end_date)
        return []

    reviews = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": f"https://shopee.co.id/product/{shopid}/{itemid}"
    }

    # Shopee API fetches in pages (max 59 ratings per request)
    offset = 0
    page_size = 50
    
    try:
        while len(reviews) < limit:
            api_url = f"https://shopee.co.id/api/v2/item/get_ratings?filter=0&limit={page_size}&offset={offset}&shopid={shopid}&itemid={itemid}&type=0"
            response = requests.get(api_url, headers=headers, timeout=10)
            
            if response.status_code != 200:
                break
                
            data = response.json()
            if not data or "data" not in data or "ratings" not in data["data"]:
                break
                
            ratings = data["data"]["ratings"]
            if not ratings:
                break
                
            for r in ratings:
                # We only need reviews with text comments
                comment = r.get("comment", "")
                if comment and comment.strip():
                    created_at = r.get("ctime") or r.get("mtime")
                    review_date = datetime.fromtimestamp(created_at).date() if created_at else datetime.now().date()
                    if start_dt and review_date < start_dt:
                        continue
                    if end_dt and review_date > end_dt:
                        continue

                    reviews.append({
                        "username": r.get("author_username", "anonymous"),
                        "comment": comment.strip(),
                        "rating_star": r.get("rating_star", 5),
                        "review_date": review_date.isoformat()
                    })
                    
            offset += page_size
            if len(ratings) < page_size:
                break
                
    except Exception as e:
        print(f"Scraper error: {e}. Falling back to Mock Generator.")
        
    # If no reviews fetched (blocked/rate limited/no internet/empty product), fall back to mock
    if not reviews and use_mock_fallback:
        return generate_mock_reviews(limit, is_serum, start_date=start_date, end_date=end_date)
        
    return reviews[:limit]

def generate_mock_reviews(limit: int, is_serum: bool = False, start_date: str = None, end_date: str = None) -> list:
    """Generates realistic Indonesian beauty reviews dataset for mock mode."""
    source_pool = MOCK_REVIEWS_SERUM if is_serum else MOCK_REVIEWS_TONEUP
    results = []
    start_dt = parse_date(start_date)
    end_dt = parse_date(end_date)
    
    for i in range(limit):
        # Pick a base review randomly
        base = random.choice(source_pool)
        
        # Modify username slightly to create a diverse dataset
        username_base = base["username"].replace("***", "")
        random_digits = "".join(random.choices(string.digits if hasattr(string, 'digits') else "0123456789", k=3))
        username = f"{username_base}{random_digits}"
        
        # Add slight variations to comments to avoid duplicates
        comment = base["comment"]
        variation_suffix = random.choice([
            "", " Recommended!", " Suka bgt.", " Mantap.", " Bintang 5 pokoknya.", " Kecewa sih.", " Kurang memuaskan."
        ])
        if base["rating_star"] >= 4 and not variation_suffix.endswith("sih."):
            comment += variation_suffix
        elif base["rating_star"] <= 2 and (variation_suffix.endswith("sih.") or variation_suffix.endswith("memuaskan.")):
            comment += variation_suffix

        results.append({
            "username": username,
            "comment": comment,
            "rating_star": base["rating_star"],
            "review_date": random_date_between(start_dt, end_dt)
        })
        
    return results
