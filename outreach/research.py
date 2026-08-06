"""The read layer. Multi backend with fallbacks, no paid API keys.

Same idea as agent-reach: each capability is a list of backends tried in order.
Swapping how you read the web means reordering a list, not rewriting callers.

READ ONLY. Nothing here posts, messages, connects or logs in anywhere.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " \
     "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"

_LAST_CALL = {"t": 0.0}
MIN_GAP = 1.5          # be a polite citizen of other people's servers


def _throttle():
    gap = time.time() - _LAST_CALL["t"]
    if gap < MIN_GAP:
        time.sleep(MIN_GAP - gap)
    _LAST_CALL["t"] = time.time()


def _get(url: str, timeout: int = 25) -> str:
    _throttle()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ── backends ────────────────────────────────────────────────────────────────
def read_via_jina(url: str) -> str | None:
    """r.jina.ai renders a page to clean markdown. Free, no key."""
    try:
        return _get("https://r.jina.ai/" + url)
    except Exception:
        return None


def read_via_direct(url: str) -> str | None:
    try:
        html = _get(url)
        html = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html)
        return re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", " ", html)).strip()
    except Exception:
        return None


READ_BACKENDS = [read_via_direct, read_via_jina]


def read(url: str) -> str | None:
    for fn in READ_BACKENDS:
        out = fn(url)
        if out and len(out.strip()) > 80:
            return out
    return None


def search_duckduckgo(query: str, limit: int = 10) -> list[dict]:
    try:
        q = urllib.parse.urlencode({"q": query})
        html = _get(f"https://html.duckduckgo.com/html/?{q}")
    except Exception:
        return []
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
        href, title = m.group(1), re.sub(r"<[^>]+>", "", m.group(2))
        title = re.sub(r"&amp;", "&", title).strip()
        # unwrap DuckDuckGo's redirect: //duckduckgo.com/l/?uddg=<urlencoded>&rut=...
        if "uddg=" in href:
            href = urllib.parse.unquote(href.split("uddg=", 1)[1].split("&", 1)[0])
        if href.startswith("//"):
            href = "https:" + href
        host = urllib.parse.urlparse(href).netloc.lower()
        if not host or "duckduckgo.com" in host or href in seen:
            continue
        seen.add(href)
        out.append({"url": href, "title": title})
        if len(out) >= limit:
            break
    return out


def search_brave(query: str, limit: int = 10) -> list[dict]:
    """Brave Search API. Free tier is 2,000 queries a month. Only used if a key exists.

    Every keyless search engine (DuckDuckGo, Mojeek, Startpage, SearXNG) now serves a
    bot challenge to automated queries, so headless search needs a key. Page READS still
    need no key at all, which is where most of the value is.
    """
    import os
    key = os.environ.get("BRAVE_API_KEY")
    if not key:
        return []
    try:
        q = urllib.parse.urlencode({"q": query, "count": limit})
        _throttle()
        req = urllib.request.Request(
            f"https://api.search.brave.com/res/v1/web/search?{q}",
            headers={"X-Subscription-Token": key, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read())
        return [{"url": w["url"], "title": w.get("title", "")}
                for w in data.get("web", {}).get("results", [])][:limit]
    except Exception:
        return []


SEARCH_BACKENDS = [search_brave, search_duckduckgo]


def search(query: str, limit: int = 10) -> list[dict]:
    for fn in SEARCH_BACKENDS:
        res = fn(query, limit)
        if res:
            return res
    return []


# ── the actual jobs ─────────────────────────────────────────────────────────
@dataclass
class Prospect:
    name: str = ""
    company: str = ""
    role: str = ""
    linkedin_url: str = ""
    website: str = ""
    signal: str = ""       # the thing that makes them worth contacting


def find_prospects(icp_query: str, limit: int = 20) -> list[Prospect]:
    """Find PUBLIC LinkedIn profiles and company pages matching an ICP.

    We read what LinkedIn serves publicly to anyone, the same pages Google
    indexes. No login, no connection requests, no private fields.
    """
    hits = search(f'site:linkedin.com/in {icp_query}', limit=limit)
    hits += search(f'site:linkedin.com/company {icp_query}', limit=limit)
    out = []
    for h in hits:
        title = h["title"]
        name = re.split(r"\s+[-|]\s+", title)[0].strip()
        role = ""
        m = re.search(r"[-|]\s*([^-|]+?)\s+(?:at|@)\s+(.+?)(?:\s*[-|]|$)", title)
        company = ""
        if m:
            role, company = m.group(1).strip(), m.group(2).strip()
        out.append(Prospect(name=name, role=role, company=company,
                            linkedin_url=h["url"], signal=title))
    return out[:limit]


def company_site(company: str) -> str | None:
    for h in search(f'"{company}" official site', limit=5):
        host = urllib.parse.urlparse(h["url"]).netloc.lower()
        if not any(b in host for b in ("linkedin.", "facebook.", "twitter.", "x.com",
                                       "instagram.", "crunchbase.", "wikipedia.")):
            return f"https://{host}"
    return None
