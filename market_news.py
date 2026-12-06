"""Market news feed using Google News RSS search results.

Headlines remain attributed to their publishers. This module does not create
BUY/SELL signals and does not claim that a headline caused a price move.
"""
from datetime import datetime
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus
import requests

BASE = "https://news.google.com/rss/search?q={}+when:2d&hl=en-IN&gl=IN&ceid=IN:en"
QUERIES = {
    "India markets": "NIFTY OR BANK NIFTY OR Indian stock market",
    "RBI and economy": "RBI OR India inflation OR India GDP",
    "Global markets": "Federal Reserve OR US inflation OR global markets",
    "Crude, currency and commodities": "crude oil OR USD INR OR gold prices"
}


def fetch_market_news(max_items=8, timeout=12):
    items, seen = [], set()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; MarketNewsReader/1.0)"}
    for category, query in QUERIES.items():
        url = BASE.format(quote_plus(query))
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            root = ET.fromstring(response.content)
            for node in root.findall("./channel/item"):
                title = (node.findtext("title") or "").strip()
                link = (node.findtext("link") or "").strip()
                pub = (node.findtext("pubDate") or "").strip()
                source_node = node.find("source")
                publisher = (source_node.text or "Unknown publisher").strip() if source_node is not None else "Publisher not identified"
                if not title or not link or link in seen:
                    continue
                seen.add(link)
                try:
                    published = parsedate_to_datetime(pub).isoformat()
                except Exception:
                    published = pub or "Publication time unavailable"
                items.append({"category": category, "headline": title,
                              "publisher": publisher, "published": published,
                              "link": link,
                              "note": "Headline summary only; verify the original report."})
        except Exception:
            continue
    items.sort(key=lambda x: x["published"], reverse=True)
    return items[:max_items]
