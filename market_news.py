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



def assess_market_impact(headline):
    """Conservative headline context; informational only, never a trade signal."""
    text = str(headline or "").lower()
    rules = [
        (("crude oil", "oil prices", "brent"), ("surge", "rises", "jump", "spike", "higher", "climbs"), "NEGATIVE", "Higher crude can pressure India's import bill, inflation and transport costs.", "MEDIUM"),
        (("crude oil", "oil prices", "brent"), ("fall", "falls", "drop", "slump", "decline", "lower", "eases"), "POSITIVE", "Lower crude can ease India's import and inflation pressures.", "MEDIUM"),
        (("inflation", "cpi", "wpi"), ("falls", "eases", "cools", "slows", "lower"), "POSITIVE", "Cooling inflation may improve the outlook for rates and consumption, subject to context.", "LOW"),
        (("inflation", "cpi", "wpi"), ("rises", "surges", "accelerates", "hotter", "higher"), "NEGATIVE", "Rising inflation may constrain rate cuts and pressure valuations.", "MEDIUM"),
        (("rbi", "reserve bank"), ("rate cut", "cuts rate", "eases policy"), "POSITIVE", "A rate cut can support borrowing and rate-sensitive sectors, but the reason and guidance matter.", "LOW"),
        (("rbi", "reserve bank"), ("rate hike", "hikes rate", "tightens policy"), "NEGATIVE", "Tighter policy can raise borrowing costs and weigh on rate-sensitive sectors.", "LOW"),
        (("earnings", "profit", "results"), ("beats estimates", "profit rises", "record profit"), "POSITIVE", "Potentially supportive for the named company or sector; broad-index impact depends on weight and breadth.", "LOW"),
        (("earnings", "profit", "results"), ("misses estimates", "profit falls", "loss widens"), "NEGATIVE", "Potentially negative for the named company or sector; broad-index impact depends on weight and breadth.", "LOW"),
        (("war", "attack", "sanctions", "geopolitical"), ("escalates", "intensifies", "disruption", "clashes"), "NEGATIVE", "Geopolitical escalation can increase risk aversion and volatility.", "LOW"),
    ]
    for subjects, triggers, direction, rationale, confidence in rules:
        if any(word in text for word in subjects) and any(word in text for word in triggers):
            return {"impact": direction, "likely_effect": rationale, "confidence": confidence,
                    "disclaimer": "Informational headline context only, not a BUY/SELL signal; confirm with price action and the original report."}
    return {"impact": "UNCERTAIN", "likely_effect": "The headline alone does not provide enough reliable context to infer a broad-market effect.",
            "confidence": "LOW", "disclaimer": "No BUY/SELL conclusion is generated from news."}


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
