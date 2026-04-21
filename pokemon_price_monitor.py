"""
ポケモンカード 買取価格監視スクリプト
対象: カードラッシュ / 遊々亭 / Clove / 買取ホムラ / おたちゅー
出力: CSV保存 + Discord通知 (10%以上変動時)
"""

import os
import csv
import time
import logging
import requests
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
DATA_DIR = Path("data")
CURRENT_CSV = DATA_DIR / "prices_current.csv"
PREVIOUS_CSV = DATA_DIR / "prices_previous.csv"
CHANGE_THRESHOLD = 0.10

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def get_soup(url, retries=3):
    for i in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            r.encoding = r.apparent_encoding
            return BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            log.warning(f"[{i+1}/{retries}] {url} -> {e}")
            time.sleep(3)
    return None


def parse_price(text):
    try:
        return int("".join(filter(str.isdigit, text)))
    except Exception:
        return None


def scrape_cardrush():
    site = "カードラッシュ"
    results = []
    soup = get_soup("https://www.cardrush-pokemon.jp/page/buy-list")
    if not soup:
        return results
    for row in soup.select("table.buy-list-table tr"):
        cols = row.select("td")
        if len(cols) < 3:
            continue
        name = cols[0].get_text(strip=True)
        price = parse_price(cols[2].get_text(strip=True))
        if name and price:
            results.append({"site": site, "card_name": name, "buy_price": price,
                            "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    log.info(f"{site}: {len(results)} 件")
    return results


def scrape_yuyu():
    site = "遊々亭"
    results = []
    soup = get_soup("https://yuyu-tei.jp/sell/poke/s/sell")
    if not soup:
        return results
    for item in soup.select(".card-list-item, .sell-item"):
        name_el = item.select_one(".card-name, .item-name")
        price_el = item.select_one(".sell-price, .price")
        if not name_el or not price_el:
            continue
        price = parse_price(price_el.get_text())
        if price:
            results.append({"site": site, "card_name": name_el.get_text(strip=True),
                            "buy_price": price,
                            "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    log.info(f"{site}: {len(results)} 件")
    return results


def scrape_clove():
    site = "Clove"
    results = []
    soup = get_soup("https://www.clove.co.jp/buy/pokemon/")
    if not soup:
        return results
    for row in soup.select("table tr, .buy-item"):
        cols = row.select("td")
        if len(cols) < 2:
            continue
        name = cols[0].get_text(strip=True)
        price = parse_price(cols[-1].get_text(strip=True))
        if name and price:
            results.append({"site": site, "card_name": name, "buy_price": price,
                            "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    log.info(f"{site}: {len(results)} 件")
    return results


def scrape_homura():
    site = "買取ホムラ"
    results = []
    soup = get_soup("https://homura.xyz/buy/pokemon/")
    if not soup:
        return results
    for item in soup.select(".buy-card, .item-row, table tr"):
        cols = item.select("td")
        if len(cols) < 2:
            continue
        name = cols[0].get_text(strip=True)
        price = parse_price(cols[-1].get_text(strip=True))
        if name and price:
            results.append({"site": site, "card_name": name, "buy_price": price,
                            "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    log.info(f"{site}: {len(results)} 件")
    return results


def scrape_otachu():
    site = "おたちゅー"
    results = []
    soup = get_soup("https://otachu.jp/category/pokemoncard/")
    if not soup:
        return results
    for item in soup.select(".product, .item, table tr"):
        name_el = item.select_one(".product-title, .item-name, td:first-child")
        price_el = item.select_one(".price, .buy-price, td:last-child")
        if not name_el or not price_el:
            continue
        price = parse_price(price_el.get_text())
        if price:
            results.append({"site": site, "card_name": name_el.get_text(strip=True),
                            "buy_price": price,
                            "updated": datetime.now().strftime("%Y-%m-%d %H:%M")})
    log.info(f"{site}: {len(results)} 件")
    return results


FIELDNAMES = ["site", "card_name", "buy_price", "updated"]


def save_csv(records, path):
    DATA_DIR.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(records)
    log.info(f"CSV保存: {path} ({len(records)} 件)")


def load_csv(path):
    if not path.exists():
        return {}
    result = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            key = (row["site"], row["card_name"])
            try:
                result[key] = int(row["buy_price"])
            except (ValueError, KeyError):
                pass
    return result


def detect_changes(prev, current):
    changes = []
    for rec in current:
        key = (rec["site"], rec["card_name"])
        old = prev.get(key)
        if old is None or old == 0:
            continue
        new = rec["buy_price"]
        rate = (new - old) / old
        if abs(rate) >= CHANGE_THRESHOLD:
            changes.append({"site": rec["site"], "card_name": rec["card_name"],
                            "old_price": old, "new_price": new, "change_rate": rate})
    return changes


def send_discord(changes):
    if not DISCORD_WEBHOOK_URL:
        log.warning("DISCORD_WEBHOOK_URL が未設定のため通知をスキップ")
        return
    if not changes:
        log.info("変動なし。通知スキップ。")
        return
    lines = ["**【ポケカ買取価格 変動アラート】**\n"]
    for c in changes:
        arrow = "⬆️" if c["change_rate"] > 0 else "⬇️"
        lines.append(
            f"{arrow} **[{c['site']}]** {c['card_name']}\n"
            f"　{c['old_price']:,}円 → {c['new_price']:,}円 ({c['change_rate']:+.1%})\n"
        )
    message = "\n".join(lines)
    chunks = [message[i:i+1900] for i in range(0, len(message), 1900)]
    for chunk in chunks:
        try:
            r = requests.post(DISCORD_WEBHOOK_URL, json={"content": chunk}, timeout=10)
            r.raise_for_status()
            time.sleep(1)
        except Exception as e:
            log.error(f"Discord通知失敗: {e}")
    log.info(f"Discord通知送信: {len(changes)} 件の変動")


def main():
    log.info("=== 価格取得開始 ===")
    prev_prices = load_csv(CURRENT_CSV)
    if CURRENT_CSV.exists():
        import shutil
        shutil.copy(CURRENT_CSV, PREVIOUS_CSV)
    scrapers = [scrape_cardrush, scrape_yuyu, scrape_clove, scrape_homura, scrape_otachu]
    all_records = []
    for fn in scrapers:
        try:
            all_records.extend(fn())
        except Exception as e:
            log.error(f"{fn.__name__} エラー: {e}")
        time.sleep(2)
    if not all_records:
        log.error("全サイトで取得失敗")
        return
    save_csv(all_records, CURRENT_CSV)
    changes = detect_changes(prev_prices, all_records)
    log.info(f"変動カード: {len(changes)} 件 (閾値 {CHANGE_THRESHOLD:.0%})")
    send_discord(changes)
    log.info("=== 完了 ===")


if __name__ == "__main__":
    main()
