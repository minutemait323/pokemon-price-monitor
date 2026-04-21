"""
ポケモンカード 買取価格監視スクリプト
対象: カードラッシュ / 遊々亭 / Clove / 買取ホムラ / おたちゅー
出力: CSV保存 + LINE Notify (10%以上変動時)
"""

import os
import csv
import time
import hashlib
import logging
import requests
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup

# ──────────────────────────────────────────────
# 設定
# ──────────────────────────────────────────────
LINE_NOTIFY_TOKEN = os.environ.get("LINE_NOTIFY_TOKEN", "")
DATA_DIR = Path("data")
CURRENT_CSV = DATA_DIR / "prices_current.csv"
PREVIOUS_CSV = DATA_DIR / "prices_previous.csv"
CHANGE_THRESHOLD = 0.10  # 10%

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# ユーティリティ
# ──────────────────────────────────────────────
def get_soup(url: str, retries: int = 3) -> BeautifulSoup | None:
    for i in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            r.encoding = r.apparent_encoding
            return BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            log.warning(f"[{i+1}/{retries}] {url} → {e}")
            time.sleep(3)
    return None


def parse_price(text: str) -> int | None:
    """'1,234円' → 1234"""
    try:
        return int("".join(filter(str.isdigit, text)))
    except Exception:
        return None


# ──────────────────────────────────────────────
# 各サイト スクレイパー
# ──────────────────────────────────────────────

def scrape_cardrush() -> list[dict]:
    """カードラッシュ (cardrush.jp)"""
    site = "カードラッシュ"
    results = []
    url = "https://www.cardrush-pokemon.jp/page/buy-list"
    soup = get_soup(url)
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


def scrape_yuyu() -> list[dict]:
    """遊々亭 (yuyu-tei.jp)"""
    site = "遊々亭"
    results = []
    url = "https://yuyu-tei.jp/sell/poke/s/sell"
    soup = get_soup(url)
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


def scrape_clove() -> list[dict]:
    """Clove (clove.co.jp)"""
    site = "Clove"
    results = []
    url = "https://www.clove.co.jp/buy/pokemon/"
    soup = get_soup(url)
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


def scrape_homura() -> list[dict]:
    """買取ホムラ"""
    site = "買取ホムラ"
    results = []
    url = "https://homura.xyz/buy/pokemon/"
    soup = get_soup(url)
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


def scrape_otachu() -> list[dict]:
    """おたちゅー"""
    site = "おたちゅー"
    results = []
    url = "https://otachu.jp/category/%E3%83%9D%E3%82%B1%E3%83%A2%E3%83%B3%E3%82%AB%E3%83%BC%E3%83%89/"
    soup = get_soup(url)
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


# ──────────────────────────────────────────────
# CSV 保存
# ──────────────────────────────────────────────
FIELDNAMES = ["site", "card_name", "buy_price", "updated"]


def save_csv(records: list[dict], path: Path):
    DATA_DIR.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(records)
    log.info(f"CSV保存: {path} ({len(records)} 件)")


def load_csv(path: Path) -> dict[str, int]:
    """(site, card_name) → buy_price の辞書を返す"""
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


# ──────────────────────────────────────────────
# 価格変動検出
# ──────────────────────────────────────────────
def detect_changes(prev: dict, current: list[dict]) -> list[dict]:
    changes = []
    for rec in current:
        key = (rec["site"], rec["card_name"])
        old = prev.get(key)
        if old is None or old == 0:
            continue
        new = rec["buy_price"]
        rate = (new - old) / old
        if abs(rate) >= CHANGE_THRESHOLD:
            changes.append({
                "site": rec["site"],
                "card_name": rec["card_name"],
                "old_price": old,
                "new_price": new,
                "change_rate": rate,
                "updated": rec["updated"],
            })
    return changes


# ──────────────────────────────────────────────
# LINE Notify
# ──────────────────────────────────────────────
def send_line_notify(changes: list[dict]):
    if not LINE_NOTIFY_TOKEN:
        log.warning("LINE_NOTIFY_TOKEN が未設定のため通知をスキップ")
        return
    if not changes:
        return

    lines = ["【ポケカ買取価格 変動アラート】\n"]
    for c in changes:
        arrow = "↑" if c["change_rate"] > 0 else "↓"
        lines.append(
            f"{arrow} [{c['site']}] {c['card_name']}\n"
            f"  {c['old_price']:,}円 → {c['new_price']:,}円 "
            f"({c['change_rate']:+.1%})\n"
        )
    message = "\n".join(lines)

    try:
        r = requests.post(
            "https://notify-api.line.me/api/notify",
            headers={"Authorization": f"Bearer {LINE_NOTIFY_TOKEN}"},
            data={"message": message},
            timeout=10,
        )
        r.raise_for_status()
        log.info(f"LINE通知送信: {len(changes)} 件の変動")
    except Exception as e:
        log.error(f"LINE通知失敗: {e}")


# ──────────────────────────────────────────────
# メイン
# ──────────────────────────────────────────────
def main():
    log.info("=== 価格取得開始 ===")

    # 前回CSVをバックアップ
    prev_prices = load_csv(CURRENT_CSV)
    if CURRENT_CSV.exists():
        import shutil
        shutil.copy(CURRENT_CSV, PREVIOUS_CSV)

    # スクレイピング
    scrapers = [
        scrape_cardrush,
        scrape_yuyu,
        scrape_clove,
        scrape_homura,
        scrape_otachu,
    ]
    all_records = []
    for fn in scrapers:
        try:
            records = fn()
            all_records.extend(records)
        except Exception as e:
            log.error(f"{fn.__name__} エラー: {e}")
        time.sleep(2)  # サーバー負荷軽減

    if not all_records:
        log.error("全サイトで取得失敗")
        return

    # CSV保存
    save_csv(all_records, CURRENT_CSV)

    # 変動検出 & 通知
    changes = detect_changes(prev_prices, all_records)
    log.info(f"変動カード: {len(changes)} 件 (閾値 {CHANGE_THRESHOLD:.0%})")
    send_line_notify(changes)

    log.info("=== 完了 ===")


if __name__ == "__main__":
    main()
