"""
Web Search & Fetch MCP Server v2
─────────────────────────────────
Multi-engine, classified search with content-first extraction.

Backends:
  - web_search: Bing (free) + Jina Reader (content extraction)
  - academic:   arXiv API + Semantic Scholar (free)
  - code:       GitHub via Bing site:github.com (free)
  - news:       Bing News (free)
  - web_fetch:  Jina Reader (primary) → BeautifulSoup (fallback)

Key upgrades:
  - Content-first design: Jina Reader returns clean markdown from any URL
  - Smart caching: TTL-based cache avoids repeat requests
  - Classification: source="web"|"academic"|"code"|"news" auto-routes
  - Parallel multi-angle search (multi_search tool)
"""

import json
import sys
import asyncio
import base64
import re
import time
import hashlib
from typing import Any
from urllib.parse import urlparse, quote_plus

import httpx
from bs4 import BeautifulSoup
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent


# ── Config ──────────────────────────────────────────────────────────
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
JINA_READER = "https://r.jina.ai"
FETCH_TIMEOUT = 15

# Premium API keys (optional — set via environment variables)
# BRAVE_API_KEY: Brave Search API (independent index, 2000 free/month)
#   Get key at: https://brave.com/search/api/
BRAVE_API_KEY = (__import__('os').environ.get("BRAVE_API_KEY") or "").strip()

# ── Simple TTL Cache ────────────────────────────────────────────────
_cache: dict[str, tuple[float, Any]] = {}  # key → (expiry_ts, value)

def _cache_key(prefix: str, *args) -> str:
    raw = prefix + "|" + "|".join(str(a) for a in args)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]

def _cache_get(key: str) -> Any | None:
    entry = _cache.get(key)
    if entry and time.time() < entry[0]:
        return entry[1]
    if entry:
        del _cache[key]
    return None

def _cache_set(key: str, value: Any, ttl_sec: int = 300):
    _cache[key] = (time.time() + ttl_sec, value)


# ── Text Helpers ────────────────────────────────────────────────────

def _clean_text(text: str) -> str:
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'[ \t]{2,}', ' ', text)
    return text.strip()

def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside",
                      "noscript", "iframe", "form", "button", "input", "select"]):
        tag.decompose()
    text = soup.get_text(separator='\n')
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    meaningful = [l for l in lines if len(l) >= 40]
    return _clean_text('\n'.join(meaningful))

def _truncate(text: str, max_chars: int = 8000) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n\n... [truncated {len(text) - max_chars} chars]"


# ── Jina Reader (Content-First Extraction) ──────────────────────────

async def _jina_fetch(url: str) -> str | None:
    """Fetch clean markdown via Jina Reader. Free, handles anti-bot pages."""
    try:
        jina_url = f"{JINA_READER}/{url}"
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(jina_url, headers={
                "Accept": "text/markdown",
                "User-Agent": USER_AGENT,
                "X-Return-Format": "markdown",
            })
            if response.status_code == 200 and len(response.text) > 200:
                return response.text
    except Exception:
        pass
    return None


# ── Bing Search ─────────────────────────────────────────────────────

def _bing_extract_url(href: str, cite_text: str) -> str:
    if cite_text and cite_text.startswith("http"):
        parts = re.split(r'\s+[-–—>›»]\s+', cite_text.strip())
        if len(parts) >= 2:
            return f"{parts[0].rstrip('/')}/{'/'.join(p.strip('/') for p in parts[1:])}"
        return parts[0]
    match = re.search(r'[?&]u=(a1[a-zA-Z0-9+/=_-]+)', href)
    if match:
        try:
            encoded = match.group(1)[2:]
            padding = 4 - len(encoded) % 4
            if padding != 4:
                encoded += '=' * padding
            return base64.b64decode(encoded).decode('utf-8')
        except Exception:
            pass
    return href


def _parse_bing_results(html: str) -> list[dict]:
    """Parse Bing web search results."""
    soup = BeautifulSoup(html, "lxml")
    results = []
    for item in soup.select("li.b_algo"):
        title_el = item.select_one("h2 a")
        if not title_el:
            continue
        cite_el = item.select_one("cite, .b_attribution cite, .b_caption cite")
        body_el = item.select_one(".b_caption p, .b_lineclamp2, .b_algoSlug, .b_caption")
        results.append({
            "title": title_el.get_text(strip=True),
            "url": _bing_extract_url(title_el.get("href", ""), cite_el.get_text(strip=True) if cite_el else ""),
            "snippet": body_el.get_text(strip=True) if body_el else "",
        })
    return results


async def _bing_search(query: str, count: int = 10) -> list[dict]:
    url = f"https://www.bing.com/search?q={quote_plus(query)}&count={count}"
    has_ch = bool(re.search(r'[\u4e00-\u9fff]', query))
    accept_lang = "zh-CN,zh;q=0.9,en;q=0.8" if has_ch else "en-US,en;q=0.9,zh-CN;q=0.8"
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=True) as client:
        response = await client.get(url, headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": accept_lang,
        })
        response.raise_for_status()
        return _parse_bing_results(response.text)


# ── Academic Search (arXiv + Semantic Scholar) ──────────────────────

async def _arxiv_search(query: str, count: int = 8) -> list[dict]:
    """Search arXiv API — free, no key required."""
    url = f"https://export.arxiv.org/api/query?search_query=all:{quote_plus(query)}&start=0&max_results={count}&sortBy=relevance"
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT) as client:
        response = await client.get(url, headers={"User-Agent": USER_AGENT})
        if response.status_code != 200:
            return []
        soup = BeautifulSoup(response.text, "xml")
        results = []
        for entry in soup.select("entry"):
            title = entry.select_one("title")
            summary = entry.select_one("summary")
            link = entry.select_one("id")
            published = entry.select_one("published")
            authors = [a.get_text(strip=True) for a in entry.select("author name")]
            results.append({
                "title": title.get_text(strip=True) if title else "",
                "url": link.get_text(strip=True) if link else "",
                "snippet": (summary.get_text(strip=True)[:400] if summary else ""),
                "published": published.get_text(strip=True)[:10] if published else "",
                "authors": authors[:5],
                "source": "arxiv",
            })
        return results


async def _scholar_search(query: str, count: int = 8) -> list[dict]:
    """Search Semantic Scholar API — free, citation-aware, CS-focused."""
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": query,
        "limit": count,
        "fields": "title,url,year,abstract,authors,venue,citationCount,publicationTypes"
    }
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT) as client:
        response = await client.get(url, params=params, headers={"User-Agent": USER_AGENT})
        if response.status_code != 200:
            return []
        data = response.json()
        results = []
        for paper in data.get("data", []):
            authors = [a.get("name", "") for a in paper.get("authors", [])[:3]]
            results.append({
                "title": paper.get("title", ""),
                "url": paper.get("url", "") or f"https://doi.org/{paper.get('paperId','')}",
                "snippet": (paper.get("abstract") or "")[:400],
                "published": str(paper.get("year", "")),
                "authors": authors,
                "citations": paper.get("citationCount", 0),
                "venue": paper.get("venue", ""),
                "source": "semantic_scholar",
            })
        return results


# ── Wikipedia (Authority Knowledge Base) ────────────────────────────

WIKI_UA = "WebToolsMCP/2.0 (https://github.com; research bot)"

async def _wikipedia_search(query: str, count: int = 8, lang: str = "en") -> list[dict]:
    """Search Wikipedia — free, authoritative, structured knowledge."""
    base = f"https://{lang}.wikipedia.org/w/api.php"
    # Search for pages
    search_params = {
        "action": "query", "format": "json",
        "list": "search", "srsearch": query,
        "srlimit": count, "srprop": "snippet|titlesnippet",
    }
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT) as client:
        resp = await client.get(base, params=search_params, headers={"User-Agent": WIKI_UA})
        if resp.status_code != 200:
            return []
        search_data = resp.json()
        pages = search_data.get("query", {}).get("search", [])
        if not pages:
            return []

        results = []
        for page in pages:
            # Get page summary via REST API
            title = page["title"]
            summary_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote_plus(title)}"
            try:
                s = await client.get(summary_url, headers={"User-Agent": WIKI_UA})
                if s.status_code == 200:
                    summary = s.json()
                    results.append({
                        "title": summary.get("title", title),
                        "url": summary.get("content_urls", {}).get("desktop", {}).get("page", f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ','_'))}"),
                        "snippet": (summary.get("extract", page.get("snippet", "")))[:600],
                        "description": summary.get("description", ""),
                        "image": summary.get("thumbnail", {}).get("source", ""),
                        "source": "wikipedia",
                    })
                    continue
            except Exception:
                pass
            # Fallback: basic result
            results.append({
                "title": title,
                "url": f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ','_'))}",
                "snippet": (page.get("snippet", "")).replace('<span class="searchmatch">','').replace('</span>','')[:400],
                "source": "wikipedia",
            })

        return results


# ── Brave Search (Premium — Free Tier: 2000/month) ─────────────────

async def _brave_search(query: str, count: int = 10) -> list[dict]:
    """Brave Search API — independent web index, not dependent on Google/Bing.
    Requires BRAVE_API_KEY environment variable or set in config.
    Free tier: 2000 queries/month. Get key: https://brave.com/search/api/"""
    if not BRAVE_API_KEY:
        return []
    try:
        url = "https://api.search.brave.com/res/v1/web/search"
        params = {"q": query, "count": min(count, 20)}
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": BRAVE_API_KEY,
            "User-Agent": USER_AGENT,
        }
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code != 200:
                return []
            data = resp.json()
            results = []
            for r in data.get("web", {}).get("results", []):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": r.get("description", "")[:400],
                    "source": "brave",
                })
            return results
    except Exception:
        return []


# ── StackOverflow & Hacker News (Vertical Community APIs) ──────────

async def _stackoverflow_search(query: str, count: int = 8) -> list[dict]:
    """StackExchange API — free, returns Q&A with scores and answer counts."""
    url = "https://api.stackexchange.com/2.3/search"
    params = {
        "order": "desc", "sort": "relevance",
        "intitle": query, "site": "stackoverflow",
        "pagesize": count, "filter": "withbody",
    }
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT) as client:
        resp = await client.get(url, params=params)
        if resp.status_code != 200:
            return []
        data = resp.json()
        results = []
        for item in data.get("items", []):
            # Extract clean text from HTML body (first 300 chars)
            body = BeautifulSoup(item.get("body", ""), "lxml").get_text()[:300]
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": body,
                "score": item.get("score", 0),
                "answers": item.get("answer_count", 0),
                "tags": item.get("tags", []),
                "source": "stackoverflow",
            })
        return results


async def _hackernews_search(query: str, count: int = 8) -> list[dict]:
    """Hacker News via Algolia API — free, tech news and discussions."""
    url = "https://hn.algolia.com/api/v1/search"
    params = {"query": query, "hitsPerPage": count, "tags": "story"}
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT) as client:
        resp = await client.get(url, params=params)
        if resp.status_code != 200:
            return []
        data = resp.json()
        results = []
        for hit in data.get("hits", []):
            results.append({
                "title": hit.get("title", ""),
                "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID','')}",
                "snippet": (hit.get("story_text") or hit.get("comment_text") or "")[:300],
                "score": hit.get("points", 0),
                "comments": hit.get("num_comments", 0),
                "source": "hackernews",
            })
        return results


# ── 360 Search (Chinese search engine) ──────────────────────────────

async def _360_search(query: str, count: int = 10) -> list[dict]:
    """360 Search (so.com) — accessible from China, returns Chinese-language results."""
    url = f"https://www.so.com/s?q={quote_plus(query)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=True) as client:
        resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "lxml")
        results = []
        for item in soup.select(".res-list, .result"):
            title_el = item.select_one("h3 a, .res-title a, a[class*=title]")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            href = title_el.get("href", "")
            # Extract snippet
            snippet_el = item.select_one(".res-desc, .result-description, p")
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""
            if title and len(title) > 5:
                results.append({
                    "title": title,
                    "url": href,
                    "snippet": snippet[:300],
                    "source": "360search",
                })
        return results[:count]


# ── Tool Implementations ────────────────────────────────────────────

async def web_search(query: str, num_results: int = 10, source: str = "web") -> str:
    """Search with automatic multi-angle parallel mode for web/comprehensive/news sources."""
    try:
        source = source.lower()
        cache_k = _cache_key("search", query, num_results, source)
        cached = _cache_get(cache_k)
        if cached:
            return cached

        # Academic/wikipedia/code/stackoverflow/hackernews are single-source APIs
        if source in ("academic", "scholar", "wikipedia", "code", "stackoverflow", "hackernews", "chinese"):
            if source == "academic":
                results = await _arxiv_search(query, num_results)
            elif source == "scholar":
                results = await _scholar_search(query, num_results)
                if not results:
                    results = await _arxiv_search(query, num_results)
                    for r in results:
                        r["source"] = "arxiv (scholar fallback)"
            elif source == "wikipedia":
                has_chinese = bool(re.search(r'[\u4e00-\u9fff]', query))
                results = await _wikipedia_search(query, num_results, "zh" if has_chinese else "en")
            elif source == "code":
                results = await _bing_search(f"{query} site:github.com", num_results)
            elif source == "stackoverflow":
                results = await _stackoverflow_search(query, num_results)
            elif source == "hackernews":
                results = await _hackernews_search(query, num_results)
            elif source == "chinese":
                results = await _360_search(query, num_results)

            if not results:
                return json.dumps({"query": query, "source": source, "results": [], "note": "No results."}, ensure_ascii=False, indent=2)

            output = json.dumps({"query": query, "source": source, "result_count": len(results), "results": results}, ensure_ascii=False, indent=2)
            _cache_set(cache_k, output, ttl_sec=300)
            return output

        # ── Web / Comprehensive / News: always multi-angle parallel ──
        has_chinese = bool(re.search(r'[\u4e00-\u9fff]', query))
        q = query.strip()
        year = str(time.localtime().tm_year)

        # Phase 1: determine base search function
        if BRAVE_API_KEY and source == "web":
            base_search = _brave_search
        else:
            base_search = _bing_search

        # Phase 2: build parallel query variants
        variants = [
            q,
            f'{q} official documentation OR release notes',
            f'{q} site:github.com' if not has_chinese else f'{q} site:csdn.net OR site:zhihu.com',
            f'{q} latest {year}' if year not in q else f'{q} recent',
        ]
        variants = [v.strip() for v in variants if v.strip()]

        # Phase 3: parallel execution
        if source == "comprehensive":
            # Each variant: Bing + Wikipedia + arXiv
            async def _comprehensive_variant(query_text, count):
                tasks = [base_search(query_text, count),
                         _wikipedia_search(query_text, max(count//2, 3), "zh" if has_chinese else "en"),
                         _arxiv_search(query_text, max(count//2, 3))]
                batches = await asyncio.gather(*tasks, return_exceptions=True)
                res = []
                s = set()
                for b in batches:
                    if isinstance(b, Exception) or not b:
                        continue
                    for r in b:
                        k = r["url"].rstrip("/")
                        if k not in s:
                            s.add(k)
                            res.append(r)
                return res
            search_fn = _comprehensive_variant
        else:
            search_fn = base_search
        tasks = [search_fn(v, max(num_results // len(variants), 3)) for v in variants]
        batches = await asyncio.gather(*tasks, return_exceptions=True)

        all_results: list[dict] = []
        seen: set[str] = set()
        for variant, batch in zip(variants, batches):
            if isinstance(batch, Exception):
                continue
            for r in batch:
                k = r["url"].rstrip("/")
                if k not in seen:
                    seen.add(k)
                    r["source_query"] = variant[:80]
                    all_results.append(r)

        if not all_results:
            return json.dumps({"query": query, "source": source, "results": [], "note": "No results."}, ensure_ascii=False, indent=2)

        output = json.dumps({
            "query": query, "source": source,
            "parallel_queries": len(variants),
            "result_count": len(all_results),
            "results": all_results[:num_results * 2],
        }, ensure_ascii=False, indent=2)
        _cache_set(cache_k, output, ttl_sec=300)
        return output

    except Exception as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


async def web_fetch(url: str, max_length: int = 8000) -> str:
    """Fetch URL — Jina Reader first, BeautifulSoup fallback."""
    cache_k = _cache_key("fetch", url, max_length)
    cached = _cache_get(cache_k)
    if cached:
        return cached

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return json.dumps({"error": f"Invalid scheme: {parsed.scheme}"}, ensure_ascii=False)

    try:
        # Primary: Jina Reader (clean markdown, handles JS sites)
        text = await _jina_fetch(url)
        method = "jina"

        # Fallback: BeautifulSoup
        if not text:
            async with httpx.AsyncClient(timeout=FETCH_TIMEOUT, follow_redirects=True,
                                          headers={"User-Agent": USER_AGENT}) as client:
                response = await client.get(url)
                response.raise_for_status()
                text = _html_to_text(response.text)
                method = "bs4"

        text = _truncate(_clean_text(text), max_length)
        output = json.dumps({
            "url": url, "method": method,
            "text_length": len(text), "text": text,
        }, ensure_ascii=False, indent=2)
        _cache_set(cache_k, output, ttl_sec=1800)
        return output

    except Exception as e:
        return json.dumps({"error": str(e), "url": url}, ensure_ascii=False)

# ── MCP Server ──────────────────────────────────────────────────────

server = Server("web-tools")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="web_search",
            description=(
                "Classified web search. Automatically uses multi-angle parallel search "
                "for web/comprehensive/news sources (4 query variants run concurrently "
                "and merge deduplicated results). "
                "Use source parameter to choose backend:\n"
                "  'web' (default) — Bing (or Brave if API key set), general topics\n"
                "  'comprehensive' — Bing + Wikipedia + arXiv in parallel, best coverage\n"
                "  'wikipedia' — Wikipedia API, authoritative structured summaries\n"
                "  'scholar' — Semantic Scholar, CS papers with citation counts\n"
                "  'academic' — arXiv API, preprints and research papers\n"
                "  'code' — GitHub via Bing, repositories and issues\n"
                "  'stackoverflow' — StackExchange API, Q&A with scores and answers\n"
                "  'hackernews' — Hacker News Algolia API, tech news and discussions\n"
                "  'chinese' — 360 Search (so.com), Chinese-language web search\n"
                "  'news' — Bing search, same as web (semantic alias for news queries)\n"
                "TIP: Use web_fetch on the best results to get full page content."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "num_results": {"type": "integer", "description": "Results count (default: 10, max: 15)", "default": 10, "minimum": 1, "maximum": 15},
                    "source": {"type": "string", "description": "Search source", "default": "web", "enum": ["web", "comprehensive", "wikipedia", "scholar", "academic", "code", "stackoverflow", "hackernews", "chinese", "news"]},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="web_fetch",
            description=(
                "Fetch and extract readable content from a URL. "
                "Uses Jina Reader (returns clean markdown) as primary backend, "
                "falls back to BeautifulSoup HTML extraction. "
                "Handles anti-bot pages, JavaScript-rendered content, "
                "GitHub repos, and documentation sites well."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to fetch"},
                    "max_length": {"type": "integer", "description": "Max chars (default: 8000)", "default": 8000, "minimum": 500, "maximum": 20000},
                },
                "required": ["url"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    if name == "web_search":
        result = await web_search(
            query=arguments["query"],
            num_results=arguments.get("num_results", arguments.get("max_results", 10)),
            source=arguments.get("source", "web"),
        )
    elif name == "web_fetch":
        result = await web_fetch(
            url=arguments["url"],
            max_length=arguments.get("max_length", 8000),
        )
    else:
        result = json.dumps({"error": f"Unknown tool: {name}"})
    return [TextContent(type="text", text=result)]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())
