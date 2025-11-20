# -------------------------
# Phase A: download detail JSON for each product_id
# -------------------------

import os
import sys
import io
import time
import json
import csv
import ssl
import smtplib
import requests
def _load_device_id_from_session(session_path="zzer_session.json", fallback=None) -> str:
    """
    Try to read zzer-deviceId from zzer_session.json (if it exists).
    If not found, fall back to the given fallback value.
    """
    if fallback is None:
        # 你现在在 detail URL 里用的是这一串，如果找不到 session 就用它
        fallback = "24f20922-329b-4c23-979b-cb3eaac93f64"

    try:
        with open(session_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return fallback

    try:
        by_tab = data.get("by_tab", {}) or {}
        for tab_info in by_tab.values():
            ls = (tab_info or {}).get("localStorage") or {}
            dev = ls.get("zzer-deviceId")
            if dev:
                return dev
    except Exception:
        pass

    return fallback


def _load_product_ids_from_csv(csv_path="zzer_products.csv"):
    """
    Read zzer_products.csv and return a list of product_id (as strings).
    """
    product_ids = []
    if not os.path.exists(csv_path):
        print(f"[Phase A] CSV file not found: {csv_path}")
        return product_ids

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = row.get("product_id") or row.get("id")
            if not pid:
                continue
            # 确保是字符串，避免长整型被科学计数法
            product_ids.append(str(pid).strip())

    # 去重，保持顺序
    seen = set()
    unique_ids = []
    for pid in product_ids:
        if pid and pid not in seen:
            seen.add(pid)
            unique_ids.append(pid)
    return unique_ids


def download_detail_jsons_for_products(
    session: requests.Session,
    csv_path: str = "zzer_products.csv",
    out_dir: str = "zzer_detail_raw",
    detail_base_url: str = "https://gwapi-v2.goshare2.com/product/api/v1/product/detail",
):
    """
    Phase A:
      - Read product_id list from zzer_products.csv
      - For each product_id, call detail API
      - Save raw JSON to out_dir/{product_id}.json

    This function does NOT parse or flatten the JSON; it only downloads.
    """
    os.makedirs(out_dir, exist_ok=True)

    product_ids = _load_product_ids_from_csv(csv_path)
    if not product_ids:
        print("[Phase A] No product_id found in CSV, skip detail download.")
        return 0

    device_id = _load_device_id_from_session(
        session_path="zzer_session.json",
        fallback="24f20922-329b-4c23-979b-cb3eaac93f64",
    )
    print(f"[Phase A] Using deviceId = {device_id}")

    # 这些参数来自你已经验证过可用的精简 URL
    base_params = {
        "deviceId": device_id,
        "fmt": "1",
        "h5Version": "5.14.11",
        "langType": "0",
        "mpb": "Chrome-142.0.0.0",
        "mpm": "Windows",
        "mt": "PC-micro",
        "plat": "9",
        "version": "7.45.0",
    }

    success_count = 0
    total = len(product_ids)

    for idx, pid in enumerate(product_ids, start=1):
        out_path = os.path.join(out_dir, f"{pid}.json")
        if os.path.exists(out_path):
            # 已经下载过就跳过，方便断点续跑
            print(f"[Phase A] [{idx}/{total}] {pid} already exists, skip.")
            success_count += 1
            continue

        params = dict(base_params)
        params["id"] = pid

        try:
            print(f"[Phase A] [{idx}/{total}] Fetching detail for product_id={pid} ...")
            resp = session.get(detail_base_url, params=params, timeout=15)
        except Exception as e:
            print(f"[Phase A]   -> Request error for {pid}: {e}")
            continue

        if resp.status_code != 200:
            print(f"[Phase A]   -> HTTP {resp.status_code} for {pid}, body: {resp.text[:200]}")
            continue

        try:
            j = resp.json()
        except Exception as e:
            print(f"[Phase A]   -> Invalid JSON for {pid}: {e}")
            continue

        # 简单检查一下业务 code
        code = j.get("code")
        if code not in ("100000", 100000, 0, "0"):
            print(f"[Phase A]   -> Unexpected code={code} for {pid}, msg={j.get('msg')}")
            # 仍然保存，方便后面排查
        else:
            success_count += 1

        try:
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(j, f, ensure_ascii=False, indent=2)
            print(f"[Phase A]   -> Saved to {out_path}")
        except Exception as e:
            print(f"[Phase A]   -> Failed to write file for {pid}: {e}")

        # 控制一下节奏，先保守点
        time.sleep(0.5)

    print(f"[Phase A] Done. Successfully fetched {success_count}/{total} product details.")
    return success_count

if __name__ == "__main__":
    s = requests.Session()
    download_detail_jsons_for_products(s)
