# zzer_single_product_v3.py
# requirements: requests

import requests, csv, json, sys, io
from typing import Any, Dict, List

# --- Console encoding (Windows safe) ---
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

API_FULL_URL = (
    "https://gwapi-v2.goshare2.com/guide/api/v1/home/hotRank/tabProductRec"
    "?categoryId=85&deviceId=24f20922-329b-4c23-979b-cb3eaac93f64&fmt=1"
    "&h5Version=5.11.2&langType=0&loginId=2299932161265876997"
    "&mpb=Chrome-140.0.0.0&mpm=Windows&mt=PC-micro&plat=9&tab=78"
    "&ts=1759905196&version=7.45.0&sn=7b4539174e8f149267b187e28d7d193e"
)

HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
    # TODO: 建议把敏感 Token 放到环境变量里读取
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NjA4MTA1MjcsInN1YiI6Inp6ZXItYXBwIiwibmJmIjoxNzYwNzI0MTI3LCJhdWQiOiJ6emVyLWFwcGNvcmUtc2VydmljZSIsImlhdCI6MTc2MDcyNDEyNywianRpIjoicmVuZXctMjNlYmMxYzg1MTM1NDliMjk4OTlkNmY1ZTY3ZGM3YjUiLCJpc3MiOiJ6emVyX2NvbXBhbnkiLCJzdGF0dXMiOjEsImRhdGEiOnsidXNlcklkIjoyMjk5OTMyMTYxMjY1ODc2OTk3LCJkZXZpY2VJZCI6IjI0ZjIwOTIyLTMyOWItNGMyMy05NzliLWNiM2VhYWM5M2Y2NCIsImxvZ2luVGltZSI6MTc1OTk5MTI1MX19.1-j797mDDw9yIPo9KH1vaA4hsHHN7V254o2ro7C92No",
    "Origin": "https://mix.goshare2.com",
    "Referer": "https://mix.goshare2.com/",
    "Sec-Ch-Ua": '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-site",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0.0.0 Safari/537.36"
    ),
    "Z-App": "41|v=7.45.0;mv=;hv=5.11.2;wv=",
    "Z-Device": "24f20922-329b-4c23-979b-cb3eaac93f64|mpb=Chrome-140.0.0.0;mpm=Windows;jdn=",
    "Z-G-Version": "2.0",
    "Z-Rid": "2e1b47d8-f88f-4d4c-9831-f4ba964ba810",

    "Z-Ts": "1760724958",
    "Z-X": "1f57afb3649a506c6f931ea1651fffe9",
}

TIMEOUT = 20

def fetch_json(url: str) -> Dict[str, Any]:
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    try:
        return r.json()
    except Exception:
        return json.loads(r.text)

def _first_list_in(d: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Find the first list under common keys, including nested under 'data'."""
    for k in ("list","items","products","result","records","dataList"):
        v = d.get(k)
        if isinstance(v, list) and v:
            return v
    data = d.get("data")
    if isinstance(data, list) and data:
        # ✅ 你的场景：data 本身就是数组
        return data
    if isinstance(data, dict):
        for k in ("list","items","products","result","records","dataList"):
            v = data.get(k)
            if isinstance(v, list) and v:
                return v
        for v in data.values():
            if isinstance(v, list) and v:
                return v
    # fallback: scan root values
    for v in d.values():
        if isinstance(v, list) and v:
            return v
    return []

def normalize_to_list(payload: Any) -> List[Dict[str, Any]]:
    """Normalize any payload into a list of product-like dicts."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        # try to find a list inside
        found = _first_list_in(payload)
        if isinstance(found, list) and found:
            return found
        # single-object fallback (looks like a product)
        keys = set(payload.keys())
        looks_like_item = any(k in keys for k in ("id","productId")) and any(k in keys for k in ("name","title"))
        if looks_like_item:
            return [payload]
    return []

def extract_row(x: Dict[str, Any]) -> Dict[str, Any]:
    """Map typical fields; adapt to your real JSON."""
    def g(*keys, default=None):
        for k in keys:
            if isinstance(x, dict) and k in x:
                return x[k]
        return default

    pid     = g("productId","id","pid")
    sku     = g("sku")
    title   = g("title","name")
    brand   = g("brandName","brand")
    degree  = g("degreeName","degree")
    size    = g("sizeName","engravedSizeName")

    price_raw = g("price","salePrice","minPrice","displayPrice","marketPrice","originalPrice")
    price     = round(price_raw/100, 2) if isinstance(price_raw,(int,float)) else price_raw

   # Image handling
    # "ico" = single image path; "images" = list of paths
    ico = g(x, "ico", default="")
    images = g(x, "images") or []
    base_url = "https://img.goshare2.com/"
    all_imgs = [ico] + images if ico else images
    # build full URLs (add @!thumb suffix if needed)
    img_urls = [
        base_url.rstrip("/") + "/" + p.lstrip("/")
        + ("@!thumb" if not p.endswith("@!thumb") else "")
        for p in all_imgs if p
    ]
    first_img = img_urls[0] if img_urls else ""

    url = g("url","detailUrl","productUrl")

    return {
        "product_id": pid,
        "sku": sku,
        "title": title,
        "brand": brand,
        "degree": degree,
        "size": size,
        "price_raw": price_raw,
        "price": price,
        "url": url,
        "image_url": first_img, #new column 
        "images": json.dumps(images, ensure_ascii=False),
        "stock": g("stock","inventory","qty"),
        "status": g("status"),
        "raw": json.dumps(x, ensure_ascii=False),
    }

def save_json(obj: Any, path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def save_csv(rows: List[Dict[str, Any]], path: str):
    if not rows:
        return
    keys = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

if __name__ == "__main__":
    # Usage:
    #   python zzer_single_product_v3.py
    #   python zzer_single_product_v3.py 1995584451308691461    # filter by product_id
    target_pid = sys.argv[1] if len(sys.argv) > 1 else None

    payload = fetch_json(API_FULL_URL)
    items = normalize_to_list(payload)

    if not items:
        save_json(payload, "zzer_raw.json")
        print("No items found. Saved raw payload to zzer_raw.json. Check headers or payload structure.")
        sys.exit(0)

    rows: List[Dict[str, Any]] = []
    if target_pid:
        for it in items:
            row = extract_row(it)
            if str(row.get("product_id")) == str(target_pid):
                rows = [row]
                break
    else:
        rows = [extract_row(it) for it in items]

    base = f"zzer_product_{target_pid}" if (target_pid and rows) else "zzer_products"
    save_json(rows[0] if (target_pid and rows) else rows, base + ".json")
    save_csv(rows if not (target_pid and rows) else rows, base + ".csv")
    print(f"OK -> {base}.json / {base}.csv (count={1 if (target_pid and rows) else len(rows)})")
