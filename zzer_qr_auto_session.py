# zzer_qr_auto_session.py
# Based on original zzer_qr_email.py (see file reference). :contentReference[oaicite:1]{index=1}
# requirements: selenium, webdriver-manager, requests

import os
import sys
import io
import time
import json
import csv
import ssl
import smtplib
import requests
from email.message import EmailMessage
from typing import Optional
from urllib.parse import urljoin
import re
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.desired_capabilities import DesiredCapabilities
# Windows console UTF-8 safety (keep from original)
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# -------------------------
# Helper to read envs
# -------------------------
def _get_env(name: str, default: Optional[str] = None) -> Optional[str]:
    v = os.environ.get(name)
    return v if v is not None and v != "" else default

# -------------------------
# QR capture (modified to keep browser session live)
# -------------------------
def capture_zzer_qr_keep_session(driver, output_path: str = "zzer_qr.png", wait_seconds: int = 25) -> str:
    """
    Open zzer.com login page and capture QR code area as an image (adapted from zzer_qr_email.py).
    Returns saved image path. (Does NOT quit driver!)
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    # Try a few common selectors in sequence to be resilient to minor DOM changes
    selectors = [
        (By.CSS_SELECTOR, "img[alt*='QR'], img[src*='qr'], img[class*='qr']"),
        (By.CSS_SELECTOR, "canvas[class*='qr'], canvas[aria-label*='QR']"),
        (By.XPATH, "//img[contains(@src, 'qr') or contains(translate(@alt,'QR','qr'),'qr')]")
    ]

    elem = None
    deadline = time.time() + wait_seconds
    for by, sel in selectors:
        remaining = max(1, int(deadline - time.time()))
        if remaining <= 0:
            break
        try:
            elem = WebDriverWait(driver, remaining).until(
                EC.presence_of_element_located((by, sel))
            )
            # Ensure it's rendered
            WebDriverWait(driver, 5).until(EC.visibility_of(elem))
            break
        except Exception:
            continue

    if elem is None:
        # Fallback: full page screenshot to help debugging
        driver.save_screenshot(output_path)
        return output_path

    # Scroll into view and capture element screenshot if supported
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", elem)
    except Exception:
        pass

    # Prefer element screenshot if available (Selenium 4+)
    try:
        elem.screenshot(output_path)
        return output_path
    except Exception:
        # Fallback to full page screenshot
        driver.save_screenshot(output_path)
        return output_path

# -------------------------
# Create Selenium driver (headless by default to run on server)
# CDP (Chrome DevTools Protocol) enabled for network monitoring and cookie access
# -------------------------
def make_driver(headless=True, window_size=(1200, 1800)):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from webdriver_manager.chrome import ChromeDriverManager
    from selenium.webdriver.chrome.service import Service

    chrome_options = ChromeOptions()
    if headless:
        chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument(f"--window-size={window_size[0]},{window_size[1]}")
    chrome_options.add_argument("--force-device-scale-factor=1")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")

    # Enable performance logging for CDP network monitoring (Selenium 4.x way)
    chrome_options.set_capability("goog:loggingPrefs", {"performance": "ALL"})

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    # Enable CDP Network domain for cookie access and network monitoring
    try:
        driver.execute_cdp_cmd("Network.enable", {})
    except Exception:
        pass  # CDP may not be available in all Chrome versions, but continue anyway
    
    return driver

# -------------------------
# Send email (kept from original)
# -------------------------
def send_email_with_attachment(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_pass: str,
    sender: str,
    recipient: str,
    subject: str,
    body: str,
    attachment_path: Optional[str] = None,
):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    if attachment_path and os.path.exists(attachment_path):
        with open(attachment_path, "rb") as f:
            data = f.read()
        filename = os.path.basename(attachment_path)
        msg.add_attachment(data, maintype="image", subtype="png", filename=filename)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context) as server:
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)




# ========= Utilities =========
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")

def _extract_token_from_obj(obj):
    """
    Try best-effort extraction of tokens from dict/list/str:
      - 'Authorization: Bearer ...'
      - JSON fields like token/access_token/jwt/id_token
      - any raw JWT-like string (three base64url segments)
    Returns 'Bearer ...' or None.
    """
    if not obj:
        return None
    keys = ("authorization","access_token","token","jwt","id_token")

    if isinstance(obj, dict):
        v = obj.get("authorization") or obj.get("Authorization")
        if isinstance(v, str) and v.lower().startswith("bearer "):
            return v
        for k in keys:
            v = obj.get(k)
            if isinstance(v, str) and v:
                if v.lower().startswith("bearer "):
                    return v
                if JWT_RE.search(v):
                    return f"Bearer {v}"
        for v in obj.values():
            if isinstance(v, (dict, list)):
                t = _extract_token_from_obj(v)
                if t:
                    return t
            elif isinstance(v, str) and JWT_RE.search(v):
                return f"Bearer {v}"

    if isinstance(obj, list):
        for v in obj:
            t = _extract_token_from_obj(v)
            if t:
                return t

    if isinstance(obj, str):
        if obj.lower().startswith("bearer "):
            return obj
        if JWT_RE.search(obj):
            return f"Bearer {obj}"
    return None

def _get_all_cookies_via_cdp(driver):
    """
    Use CDP Network.getAllCookies to fetch ALL browser cookies, regardless of current origin.
    """
    try:
        out = driver.execute_cdp_cmd("Network.getAllCookies", {})
        return out.get("cookies", []) or []
    except Exception:
        return []

def _dump_storage(driver):
    """
    Dump localStorage and sessionStorage for the CURRENT origin (tab’s URL).
    """
    try:
        ls = driver.execute_script("""
            const out = {};
            for (let i=0;i<localStorage.length;i++){
              const k = localStorage.key(i);
              out[k] = localStorage.getItem(k);
            }
            return out;
        """) or {}
    except Exception:
        ls = {}
    try:
        ss = driver.execute_script("""
            const out = {};
            for (let i=0;i<sessionStorage.length;i++){
              const k = sessionStorage.key(i);
              out[k] = sessionStorage.getItem(k);
            }
            return out;
        """) or {}
    except Exception:
        ss = {}
    return ls, ss

def _cookies_have_auth(cookies):
    """
    Heuristic: if any cookie name indicates auth/session.
    """
    names = { (c.get("name") or "").lower() for c in cookies }
    return any(n in names for n in ("session","sessionid","sid","token","auth","access_token","ssotoken","jwt"))

def _perf_logs_grab_tokens(driver):
    """
    Parse performance logs (Network.* events) to detect:
      - Authorization header (Bearer ...)
      - response Set-Cookie presence (boolean signal only)
    Note: For response body parsing, you could extend with Network.getResponseBody for requestIds.
    """
    token = None
    set_cookie_seen = False
    try:
        logs = driver.get_log("performance")
    except Exception:
        return None, False

    for entry in logs:
        try:
            msg = json.loads(entry["message"])["message"]
        except Exception:
            continue
        method = msg.get("method", "")
        params = msg.get("params", {})

        if method == "Network.requestWillBeSent":
            hdrs = params.get("request", {}).get("headers", {}) or {}
            t = _extract_token_from_obj(hdrs)
            if t:
                token = t

        elif method == "Network.responseReceived":
            hdrs = params.get("response", {}).get("headers", {}) or {}
            if any(h.lower() == "set-cookie" for h in hdrs.keys()):
                set_cookie_seen = True

    return token, set_cookie_seen

# ========= The replacement function =========
def wait_for_login(
    driver,
    timeout=300,
    poll_interval=3,
    # 注意：去掉了 "/portal"
    logged_in_path_hints=("/#/home", "/home", "/dashboard", "/user", "/account"),
    # 这些可以保留，表示“登录后主页上才有的内容”，但要配合“未登录标记”一起用
    portal_text_markers=("新人专属福利", "透明仓", "寄卖", "我的"),
    cookie_domain_hints=("zzer.com", "goshare2.com", "mix.goshare2.com"),
    # 新增：明确表示“当前还在登录/扫码状态”的文案
    not_logged_in_markers=(
        "微信扫码登录",
        "Scan to log in with WeChat",
        "其他方式登录",
        "立即登录",
        "登录后立即享受新人专属福利",
        "登录/注册",
    ),
):
    """
    只负责“等待登录成功”，不抓 token、不抓 storage。

    Strategy:
      - 如果页面上还存在明显的“未登录”文案（如 微信扫码登录），则一定视为未登录。
      - 在未登录文案消失后，再根据 URL / 页面文本 / cookies 判断是否已登录。

    Returns:
      True  -> looks logged in
      False -> timeout
    """
    start = time.time()

    def _page_looks_logged_in(html_cached=None):
        try:
            html = html_cached if html_cached is not None else (driver.page_source or "")

            # 1) 如果还有“未登录”文案，直接视为未登录
            if any(marker in html for marker in not_logged_in_markers):
                return False

            # 2) 未登录文案消失后，再看 URL / 正向标记
            url = (driver.current_url or "").lower()
            if any(h in url for h in logged_in_path_hints):
                return True

            if html and any(marker in html for marker in portal_text_markers):
                return True
        except Exception:
            pass
        return False

    while time.time() - start < timeout:
        try:
            html = driver.page_source or ""
        except Exception:
            html = ""

        # 先用“未登录标记 + 正向标记”判断
        if _page_looks_logged_in(html_cached=html):
            return True

        # Cookies hint（可选增强）
        try:
            if "_get_all_cookies_via_cdp" in globals():
                all_cookies = _get_all_cookies_via_cdp(driver)
            else:
                all_cookies = driver.get_cookies()
        except Exception:
            all_cookies = []

        filtered_cookies = [
            c for c in all_cookies
            if any((c.get("domain") or "").endswith(d) for d in cookie_domain_hints)
        ]

        try:
            cookies_look_auth = False
            if "_cookies_have_auth" in globals():
                cookies_look_auth = _cookies_have_auth(filtered_cookies)
        except Exception:
            cookies_look_auth = False

        # 如果 cookie 明显已经有登录态，也可以直接认为登录成功
        if filtered_cookies and cookies_look_auth:
            # 但最好也确认一下“未登录文案”已经不在了
            if not any(m in html for m in not_logged_in_markers):
                return True

        time.sleep(poll_interval)

    return False



def _capture_authorization_from_perf_logs(driver, sniff_timeout=20):
    """
    从 Chrome performance log 中抓 Authorization 头。

    需要在启动 ChromeDriver 时打开 performance logging，例如：
        options.set_capability(
            "goog:loggingPrefs", {"performance": "ALL", "browser": "ALL"}
        )

    We scan Network.requestWillBeSent entries and look for 'Authorization' headers.
    """
    end = time.time() + sniff_timeout
    best_auth = None

    while time.time() < end:
        try:
            logs = driver.get_log("performance")
        except Exception:
            break

        for entry in logs:
            try:
                msg = json.loads(entry.get("message", "{}")).get("message", {})
                if msg.get("method") != "Network.requestWillBeSent":
                    continue
                params = msg.get("params", {})
                req = params.get("request", {})
                headers = req.get("headers", {}) or {}
                # headers keys may be 'Authorization' or 'authorization'
                auth = (
                    headers.get("Authorization")
                    or headers.get("authorization")
                    or headers.get("AUTHORIZATION")
                )
                if auth:
                    best_auth = auth
                    # 一旦抓到就直接返回，避免抓太多日志
                    return best_auth
            except Exception:
                continue

        time.sleep(1)

    return best_auth


def capture_session_after_login(
    driver,
    partner_url="https://mix.goshare2.com/",
    cookie_domain_hints=("zzer.com", "goshare2.com", "mix.goshare2.com"),
    sniff_timeout=20,
):
    """
    在已经登录成功的前提下，采集：
      - Authorization 头（从 performance logs 抓）
      - cookies（通过 _get_all_cookies_via_cdp 或 driver.get_cookies）
      - 各 tab 的 localStorage / sessionStorage（用于调试）

    返回结构：
      {
        "authorization": "Bearer ... 或原始 token",
        "cookies": [...],
        "by_tab": {
          handle: { "url": ..., "localStorage": {...}, "sessionStorage": {...} },
          ...
        },
        "captured_at": <unix_ts>,
      }
    """
    snapshot_by_tab = {}

    # 1) 打开 partner tab（如果需要 mix.goshare2.com 的 cookie）
    if partner_url:
        try:
            driver.execute_script(f"window.open('{partner_url}', '_blank');")
            time.sleep(3)
        except Exception:
            pass

    # 2) 把所有 tab 的 storage dump 一遍（方便你检查它到底存没存 token）
    def _dump_tab_storage():
        """尝试用你自己的 _dump_storage，如果没有就用 JS 兜底。"""
        try:
            if "_dump_storage" in globals():
                return _dump_storage(driver)
        except Exception:
            pass

        # fallback: JS dump
        js = """
        (function () {
            function dumpStore(store) {
                var out = {};
                if (!store) return out;
                for (var i = 0; i < store.length; i++) {
                    var key = store.key(i);
                    try { out[key] = store.getItem(key); }
                    catch (e) { out[key] = null; }
                }
                return out;
            }
            return {
                ls: dumpStore(window.localStorage),
                ss: dumpStore(window.sessionStorage)
            };
        })();
        """
        try:
            data = driver.execute_script(js)
            return data.get("ls") or {}, data.get("ss") or {}
        except Exception:
            return {}, {}

    for handle in driver.window_handles:
        try:
            driver.switch_to.window(handle)
            try:
                url_now = driver.current_url
            except Exception:
                url_now = ""
            ls, ss = _dump_tab_storage()
            snapshot_by_tab[handle] = {
                "url": url_now,
                "localStorage": ls,
                "sessionStorage": ss,
            }
        except Exception:
            continue

    # 3) 抓 Authorization（关键步骤）
    #    为了确保有新的请求触发，可以刷新一下当前 portal 页：
    try:
        driver.switch_to.window(driver.window_handles[0])
        driver.refresh()
        time.sleep(3)
    except Exception:
        pass

    auth = _capture_authorization_from_perf_logs(driver, sniff_timeout=sniff_timeout)

    # 4) 抓 cookies
    try:
        if "_get_all_cookies_via_cdp" in globals():
            all_cookies = _get_all_cookies_via_cdp(driver)
        else:
            all_cookies = driver.get_cookies()
    except Exception:
        all_cookies = []

    filtered_cookies = [
        c for c in all_cookies
        if any((c.get("domain") or "").endswith(d) for d in cookie_domain_hints)
    ]

    # 5) 规范化 Authorization：补上 Bearer 前缀（如果缺）
    final_auth = auth
    if final_auth and isinstance(final_auth, str):
        if not final_auth.lower().startswith("bearer "):
            final_auth = f"Bearer {final_auth}"

    return {
        "authorization": final_auth,
        "cookies": filtered_cookies,
        "by_tab": snapshot_by_tab,
        "captured_at": int(time.time()),
    }


# ========= Normalize & persist (optional helper) =========
def normalize_and_save(session_payload, path="zzer_session.json"):
    """
    Convert the captured session into a flattened shape that is convenient for requests:
      - merge storages from both tabs (prefer mix domain keys)
      - keep cookies as-is (already filtered)
    """
    if not session_payload:
        return
    tabs = list(session_payload.get("by_tab", {}).values())
    # prefer the mix/app tab when merging storages
    tabs_sorted = sorted(tabs, key=lambda t: ("mix.goshare2.com" in (t.get("url") or ""), ), reverse=True)
    ls_flat, ss_flat = {}, {}
    for t in tabs_sorted:
        ls_flat.update(t.get("localStorage") or {})
        ss_flat.update(t.get("sessionStorage") or {})

    normalized = {
        "cookies": session_payload.get("cookies", []),
        "localStorage": ls_flat,
        "sessionStorage": ss_flat,
        "authorization": session_payload.get("authorization"),
        "captured_at": session_payload.get("captured_at"),
        "meta": {"saved_at": datetime.utcnow().isoformat()+"Z"},
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(normalized, f, ensure_ascii=False, indent=2)
    return normalized



# -------------------------
# Persist session to disk
# -------------------------
def save_session(payload, path="zzer_session.json"):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path

# -------------------------
# Build requests.Session from saved session
# -------------------------
def build_requests_session_from_saved(path="zzer_session.json"):
    s = requests.Session()
    if not os.path.exists(path):
        return s, {}
    with open(path, "r", encoding="utf-8") as f:
        sess = json.load(f)

    # restore cookies
    for c in sess.get("cookies", []):
        # domain might be like .goshare2.com or gwapi-v2.goshare2.com; requests will send cookies per domain rules
        try:
            s.cookies.set(name=c.get("name"), value=c.get("value"), domain=c.get("domain"), path=c.get("path", "/"))
        except Exception:
            # ignore malformed cookie
            s.cookies.set(c.get("name"), c.get("value"))

    headers = {
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://mix.goshare2.com/",
        "Origin": "https://mix.goshare2.com",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36",
    }

    auth = sess.get("authorization")
    if auth:
        # if it's stored without 'Bearer', add
        if auth.lower().startswith("bearer "):
            headers["Authorization"] = auth
        else:
            headers["Authorization"] = "Bearer " + auth

    # Also check localStorage for tokens
    ls = sess.get("localStorage", {}) or {}
    for k in ("accessToken", "access_token", "token", "auth", "id_token"):
        if ls.get(k):
            v = ls.get(k)
            if isinstance(v, str):
                headers["Authorization"] = v if v.lower().startswith("bearer ") else "Bearer " + v
                break

    s.headers.update(headers)
    return s, sess

# -------------------------
# Extract mapping (use your provided mapping + image_url)
# -------------------------
def extract_row(x: dict) -> dict:
    # Map product JSON to flat row with image_url
    def g(obj, *keys, default=None):
        for k in keys:
            if isinstance(obj, dict) and k in obj:
                return obj[k]
        return default

    pid = g(x, "id")
    sku = g(x, "sku")
    name = g(x, "name")
    brand = g(x, "brandName")
    condition = g(x, "degreeName")
    size = g(x, "sizeName")
    price = g(x, "price")
    market_price = g(x, "marketPrice")
    original_price = g(x, "originalPrice")
    discount = g(x, "discount")
    coupon = g(x, "couponAmount")
    category_id = g(x, "firstCategoryId")
    stock = g(x, "stock")
    shelf_text = g(x, "storeProductPositionTextEn") or g(x, "storeProductPositionText")
    is_new_buyer = g(x, "isNewBuyerLabel")

    ico = g(x, "ico", default="")
    images = g(x, "images") or []
    base_url = "https://img.goshare2.com/"
    all_imgs = [ico] + images if ico else images
    img_urls = [
        base_url.rstrip("/") + "/" + p.lstrip("/") + ("@!thumb" if not p.endswith("@!thumb") else "")
        for p in all_imgs if p
    ]
    first_img = img_urls[0] if img_urls else ""

    row = {
        "product_id": pid,
        "sku": sku,
        "title": name,
        "brand": brand,
        "condition": condition,
        "size": size,
        "price": price,
        "market_price": market_price,
        "original_price": original_price,
        "discount": discount,
        "coupon_amount": coupon,
        "category_id": category_id,
        "stock": stock,
        "shelf_text": shelf_text,
        "is_new_buyer_label": is_new_buyer,
        "image_url": first_img,
        "images": json.dumps(img_urls, ensure_ascii=True),
        "raw": json.dumps(x, ensure_ascii=True),
    }
    return row


# -------------------------
# Fetch product list and save
# -------------------------
def fetch_product_list_and_save(session: requests.Session, api_url: str, out_base="zzer_products"):
    r = session.get(api_url, timeout=15)
    try:
        r.raise_for_status()
    except Exception as e:
        print("Request failed:", e)
        print("Response:", r.status_code, r.text[:400])
        return False

    try:
        j = r.json()
    except Exception:
        print("Invalid JSON response")
        return False

    # ------- 关键修改：更聪明地找 items -------
    items = []

    if isinstance(j, dict):
        data = j.get("data")

        # ① zzer 这种：data 本身就是一个 list
        if isinstance(data, list):
            items = data

        # ② data 是 dict，里面再包 list（兼容别的接口）
        elif isinstance(data, dict):
            for key in ("list", "items", "products", "result"):
                v = data.get(key)
                if isinstance(v, list):
                    items = v
                    break

        # ③ 兜底：顶层直接有 list 字段
        if not items:
            for key in ("data", "list", "items", "products", "result"):
                v = j.get(key)
                if isinstance(v, list):
                    items = v
                    break

    # ④ 再兜底：整个响应本身就是 list
    elif isinstance(j, list):
        items = j

    # 如果 code 不等于成功，也提示一下
    if not items:
        print("No items found in API response. Raw response saved to zzer_api_raw.json")
        with open("zzer_api_raw.json", "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False, indent=2)
        return False

    # ------- 后面保持不变：映射 + 保存 -------
    rows = [extract_row(it) for it in items]

    # save JSON
    with open(out_base + ".json", "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    # save CSV (utf-8-sig for Excel)
    if rows:
        keys = list(rows[0].keys())
        with open(out_base + ".csv", "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(rows)

    print(f"Saved {len(rows)} items to {out_base}.json / {out_base}.csv")
    return True


# -------------------------
# Main orchestration
# -------------------------
def main():
    # Inputs: recipient and optional output path via argv; SMTP via envs
    if len(sys.argv) < 2:
        print("Usage: python zzer_qr_auto_session.py <recipient_email> [output_path] [api_url]", file=sys.stderr)
        sys.exit(2)

    recipient = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) >= 3 else "zzer_qr.png"
    api_url = sys.argv[3] if len(sys.argv) >= 4 else None

    smtp_host = _get_env("SMTP_HOST") or "smtp.gmail.com"
    smtp_port = int(_get_env("SMTP_PORT", "465"))
    smtp_user = _get_env("SMTP_USER") or _get_env("SMTP_USERNAME") or _get_env("SMTP_EMAIL") or "ruijin339@gmail.com"
    smtp_pass = _get_env("SMTP_PASS") or _get_env("SMTP_PASSWORD") or _get_env("SMTP_APP_PASS") or "gpik aqov pkqz wrtq"
    sender = _get_env("SMTP_SENDER") or smtp_user or "ruijin339@gmail.com"

    if not smtp_user or not smtp_pass or not sender:
        print("Missing SMTP credentials. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_SENDER.", file=sys.stderr)
        sys.exit(3)

    # 1) Launch driver and open login page
    driver = make_driver(headless=False)
    try:
        driver.get("https://zzer.com/portal/")  # or "https://zzer.com/login" - choose the page that issues QR

        # # 2) capture QR and keep session alive
        # saved_qr = capture_zzer_qr_keep_session(driver, output_path=output_path)
        # # 3) send email with attachment
        # subject = "ZZER Login QR Code"
        # body = "Attached is the latest ZZER login QR code. Please scan it with your phone to login."
        # send_email_with_attachment(
        #     smtp_host=smtp_host,
        #     smtp_port=smtp_port,
        #     smtp_user=smtp_user,
        #     smtp_pass=smtp_pass,
        #     sender=sender,
        #     recipient=recipient,
        #     subject=subject,
        #     body=body,
        #     attachment_path=saved_qr,
        # )
        # print(f"Sent QR code to {recipient}: {saved_qr}")

        # 4) wait for login (只判断是否登录成功，不抓 token)
        print("Waiting for login (scan the QR with your phone)...")
        login_ok = wait_for_login(driver, timeout=300, poll_interval=2)

        if not login_ok:
            # timed out - save screenshot for debugging and exit
            driver.save_screenshot("zzer_qr_failed.png")
            print("Login not detected within timeout. Screenshot saved to zzer_qr_failed.png")
            sys.exit(4)

        print("Login detected, capturing session info (authorization / cookies / storage)...")

        # 5) capture session AFTER login
        session_payload = capture_session_after_login(
            driver,
            partner_url="https://mix.goshare2.com/",   # 和你原来的一样
        )

        print("session_payload:", session_payload)

        if not session_payload or not session_payload.get("authorization"):
            # 如果还是没拿到 authorization，根据你需求决定是退出还是继续只用 cookie
            driver.save_screenshot("zzer_session_no_auth.png")
            print("Session captured but no authorization token found. Screenshot saved to zzer_session_no_auth.png")
            # 这里你也可以选择 sys.exit(5) 或者继续后面逻辑
            # sys.exit(5)

        # 6) persist session
        save_path = save_session(session_payload, path="zzer_session.json")
        print("Session saved to", save_path)

    finally:
        try:
            driver.quit()
        except Exception:
            pass

    # 6) build requests session and fetch list
    s, sess_meta = build_requests_session_from_saved("zzer_session.json")
    if not api_url:
        # default example API - replace or provide as argv
        api_url = (
            "https://gwapi-v2.goshare2.com/guide/api/v1/home/hotRank/tabProductRec"
            "?categoryId=87&deviceId=24f20922-329b-4c23-979b-cb3eaac93f64&fmt=1&h5Version=5.11.2"
            "&langType=0&loginId=2299932161265876997&mpb=Chrome-140.0.0.0&mpm=Windows&mt=PC-micro&plat=9"
            "&tab=78&ts=1759991268&version=7.45.0&sn=7143761f36478ff6403e76f4ab4de8aa"
        )
    print("Fetching API:", api_url)
    ok = fetch_product_list_and_save(s, api_url, out_base="zzer_products")
    if not ok:
        print("Fetch failed. If you see '非法请求' or 401, you may need to refresh session and try again.")

if __name__ == "__main__":
    main()
