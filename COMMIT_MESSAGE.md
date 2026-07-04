feat: initial release of web-tools MCP server v0.1.0

Multi-engine web search and content extraction MCP server with:
- 10 classified data sources (Bing, 360 Search, Wikipedia, arXiv, etc.)
- 4-way parallel multi-angle search via asyncio.gather
- Jina Reader + BeautifulSoup content extraction
- TTL caching (300s search, 1800s fetch)
- Drop-in compatibility with Grok native web_search/web_fetch
- Zero API keys required; optional Brave Search API support
