# Release Notes

## v0.1.0 (2026-07-04)

### New Features

- **10 classified search sources**: `web`, `comprehensive`, `wikipedia`, `scholar`, `academic`, `code`, `stackoverflow`, `hackernews`, `chinese`, `news`
- **Multi-angle parallel search**: web/comprehensive/news sources auto-expand into 4 concurrent query variants (original, official docs, community, latest)
- **Content-first extraction**: Jina Reader returns clean Markdown from any URL; BeautifulSoup fallback for raw HTML
- **Smart TTL caching**: 300s for search results, 1800s for fetched pages
- **Optional Brave Search API**: independent search index with 2000 free queries/month
- **StackOverflow integration**: StackExchange API with answer scores and counts
- **Hacker News integration**: Algolia API with story points and comment counts
- **360 Search**: Chinese-language web search via so.com
- **arXiv & Semantic Scholar**: academic paper search with authors and citations
- **Wikipedia**: authoritative knowledge base with structured summaries and thumbnail images
- **Drop-in native compatibility**: same tool names and parameter schema as Grok native `web_search`/`web_fetch`

### Known Limitations

- DuckDuckGo, Google, Baidu, Sogou are blocked or return CAPTCHA from mainland China
- Semantic Scholar may return empty under rate limiting; falls back to arXiv
- Some search engines return tracking URLs rather than direct links
