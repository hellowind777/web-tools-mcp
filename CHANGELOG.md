# Changelog

## [0.1.0] - 2026-07-04

### Added
- Initial release of web-tools MCP server
- `web_search` tool with 10 classified sources (web, comprehensive, wikipedia, scholar, academic, code, stackoverflow, hackernews, chinese, news)
- `web_fetch` tool with Jina Reader primary and BeautifulSoup fallback
- Multi-angle parallel search: 4 concurrent query variants for web/comprehensive/news sources
- TTL caching (300s search, 1800s fetch)
- Brave Search API integration (optional, via BRAVE_API_KEY env var)
- Bing HTML scraping with dynamic Accept-Language
- 360 Search (so.com) Chinese-language web search
- Wikipedia REST API with structured summaries and thumbnails
- arXiv API with author and date metadata
- Semantic Scholar API with citation counts (arXiv fallback on rate limit)
- StackExchange API for StackOverflow Q&A
- Hacker News Algolia API for tech news and discussions
- Jina Reader integration for clean Markdown content extraction
- Drop-in compatibility with Grok native web_search/web_fetch parameter schema
