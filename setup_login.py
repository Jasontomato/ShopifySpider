# setup_login.py
# Run this once to perform manual login (scan QR). It saves cookies/localStorage in PROFILE_DIR.
from playwright.sync_api import sync_playwright
import time
import os

PROFILE_DIR = os.path.join(os.path.expanduser("~"), ".zzer_profile")  # change if you want

def run():
    print("Starting browser with persistent profile:", PROFILE_DIR)
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            headless=False,  # must be visible so you can scan QR
            viewport={"width": 1200, "height": 900},
        )
        page = browser.new_page()
        # page.goto("https://mix.goshare2.com/")  # entry that triggers login/QR
        page.goto("https://zzer.com/")  # entry that triggers login/QR
        print("Please complete login (scan QR if needed). Waiting for you...")
        # Wait until some known element that indicates logged-in (adjust selector)
        try:
            # Example: wait for user menu or portal link to appear
            page.wait_for_selector("a[href*='/portal']", timeout=300000)  # 5 minutes
            print("Login detected. Session saved to profile.")
        except Exception as e:
            print("Timeout waiting for login. Still keep profile but you may need to retry.", e)
        # Give some time for JS to store tokens
        time.sleep(2)
        browser.close()

if __name__ == "__main__":
    run()
