#!/usr/bin/env python3
"""Price Watcher — daily paired full-page screenshots of GOAT and StockX listings.

Usage:
  python3 capture.py --warmup      # first run: open browser, browse a bit, close
  python3 capture.py               # capture every item in config.json
  python3 capture.py --item NAME   # capture a single item by name (test runs)

Headed mode is on purpose: GOAT/StockX bot detection blocks headless sessions.
The browser uses a persistent Chrome profile in ./browser-profile so cookies
and session state carry over between daily runs.

Filename convention (do not change): <site>_<item-name>_<YYYY-MM-DD_HHMM>.png
Block pages get a _BLOCKED suffix. History is appended to capture.log.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import re
import sys
from datetime import datetime
from pathlib import Path

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

BASE_DIR = Path(__file__).resolve().parent
PROFILE_DIR = BASE_DIR / "browser-profile"
CONFIG_PATH = BASE_DIR / "config.json"
LOG_PATH = BASE_DIR / "capture.log"

# Order matters for filenames only; both sites are visited for every item.
SITES = (("goat", "goat_url"), ("stockx", "stockx_url"))

# Phrases that indicate the site served a bot-block/challenge page instead of
# the listing (GOAT and StockX both use PerimeterX-style challenges).
BLOCK_MARKERS = (
    "press & hold",
    "press and hold",
    "access to this page has been denied",
    "access denied",
    "verify you are human",
    "are you a human",
    "captcha",
    "just a moment",
)

log = logging.getLogger("pricewatcher")


def setup_logging() -> None:
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for handler in (logging.FileHandler(LOG_PATH), logging.StreamHandler(sys.stdout)):
        handler.setFormatter(fmt)
        log.addHandler(handler)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        sys.exit(f"config.json not found at {CONFIG_PATH} — copy the example entry and add real URLs.")
    with open(CONFIG_PATH) as f:
        config = json.load(f)
    items = config.get("items", [])
    if not items:
        sys.exit("config.json has no items — add at least one with name, goat_url, stockx_url.")
    for item in items:
        missing = [k for k in ("name", "goat_url", "stockx_url") if not item.get(k)]
        if missing:
            sys.exit(f"config.json item {item.get('name', '?')!r} is missing: {', '.join(missing)}")
    return config


async def human_pause(low: float, high: float) -> None:
    await asyncio.sleep(random.uniform(low, high))


async def launch_browser(pw):
    # channel="chrome" uses the installed Google Chrome (not bundled Chromium),
    # so no `playwright install` download is needed.
    return await pw.chromium.launch_persistent_context(
        str(PROFILE_DIR),
        channel="chrome",
        headless=False,
        viewport={"width": 1440, "height": 900},
    )


async def looks_blocked(page) -> bool:
    try:
        title = await page.title() or ""
        body = await page.evaluate("() => document.body ? document.body.innerText : ''")
    except PlaywrightError:
        return True
    haystack = f"{title}\n{body[:8000]}".lower()
    return any(marker in haystack for marker in BLOCK_MARKERS)


async def capture_page(page, site: str, item_name: str, url: str, run_stamp: str, shots_dir: Path) -> str:
    """Visit one listing and save a full-page screenshot. Returns 'ok', 'blocked', or 'failed'."""
    log.info("visiting %s: %s", site, url)
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=90_000)
    except PlaywrightError as e:
        log.error("failed to load %s %s: %s", site, url, e)
        return "failed"

    # Let the page settle, then scroll gently to trigger lazy-loaded content.
    await human_pause(6, 12)
    for _ in range(random.randint(2, 4)):
        await page.mouse.wheel(0, random.randint(500, 1200))
        await human_pause(1.5, 3.5)
    await page.evaluate("window.scrollTo(0, 0)")
    await human_pause(1, 2)

    blocked = await looks_blocked(page)
    suffix = "_BLOCKED" if blocked else ""
    filename = f"{site}_{slugify(item_name)}_{run_stamp}{suffix}.png"
    try:
        await page.screenshot(path=str(shots_dir / filename), full_page=True)
    except PlaywrightError as e:
        log.error("screenshot failed for %s %s: %s", site, item_name, e)
        return "failed"

    if blocked:
        log.warning("BLOCKED: %s served a challenge page -> %s", site, filename)
        return "blocked"
    log.info("saved %s", filename)
    return "ok"


async def run_captures(only_item: str | None) -> int:
    config = load_config()
    items = config["items"]
    if only_item:
        items = [i for i in items if i["name"] == only_item]
        if not items:
            sys.exit(f"no item named {only_item!r} in config.json")

    shots_dir = BASE_DIR / config.get("screenshot_dir", "screenshots")
    shots_dir.mkdir(parents=True, exist_ok=True)
    run_stamp = datetime.now().strftime("%Y-%m-%d_%H%M")

    results = {"ok": 0, "blocked": 0, "failed": 0}
    async with async_playwright() as pw:
        context = await launch_browser(pw)
        page = context.pages[0] if context.pages else await context.new_page()
        first = True
        for item in items:
            for site, url_key in SITES:
                if not first:
                    # Slow, human-like pacing between page visits — this runs
                    # once daily; there is no reason to hurry.
                    await human_pause(20, 45)
                first = False
                status = await capture_page(page, site, item["name"], item[url_key], run_stamp, shots_dir)
                results[status] += 1
        await context.close()

    log.info(
        "run complete: %d ok, %d blocked, %d failed (%d pages)",
        results["ok"], results["blocked"], results["failed"], sum(results.values()),
    )
    return 1 if results["failed"] else 0


async def warmup() -> None:
    print("Opening GOAT and StockX with the persistent profile.")
    print("Browse around like a human: view a product, complete any Press & Hold")
    print("challenge, accept cookie banners, optionally log in.")
    async with async_playwright() as pw:
        context = await launch_browser(pw)
        goat = context.pages[0] if context.pages else await context.new_page()
        await goat.goto("https://www.goat.com", wait_until="domcontentloaded")
        stockx = await context.new_page()
        await stockx.goto("https://stockx.com", wait_until="domcontentloaded")
        await asyncio.to_thread(input, "\nPress Enter here when done to close the browser... ")
        await context.close()
    log.info("warmup complete — profile saved to %s", PROFILE_DIR)


def main() -> None:
    parser = argparse.ArgumentParser(description="Paired GOAT/StockX listing screenshots.")
    parser.add_argument("--warmup", action="store_true", help="open the browser to establish the profile, no captures")
    parser.add_argument("--item", metavar="NAME", help="capture only the config item with this name")
    args = parser.parse_args()

    setup_logging()
    if args.warmup:
        asyncio.run(warmup())
    else:
        sys.exit(asyncio.run(run_captures(args.item)))


if __name__ == "__main__":
    main()
