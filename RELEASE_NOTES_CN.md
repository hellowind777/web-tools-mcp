# 发布说明

## v0.1.0 (2026-07-04)

### 新功能

- **10 个分类搜索源**: `web`, `comprehensive`, `wikipedia`, `scholar`, `academic`, `code`, `stackoverflow`, `hackernews`, `chinese`, `news`
- **多角度并行搜索**: web/comprehensive/news 源自动展开为 4 个并发查询变体（原始查询、官方文档、社区来源、最新信息）
- **内容优先提取**: Jina Reader 将任意 URL 转为干净 Markdown；BeautifulSoup 作为 HTML 回退
- **智能 TTL 缓存**: 搜索结果 300 秒，页面内容 1800 秒
- **可选 Brave Search API**: 独立搜索索引，每月 2000 次免费查询
- **StackOverflow 集成**: StackExchange API，含回答评分和数量
- **Hacker News 集成**: Algolia API，含故事积分和评论数
- **360 搜索**: 通过 so.com 提供中文网页搜索
- **arXiv 与 Semantic Scholar**: 学术论文搜索，含作者和引用信息
- **Wikipedia**: 权威知识库，含结构化摘要和缩略图
- **原生兼容即插即用**: 工具名称和参数模式与 Grok 原生 `web_search`/`web_fetch` 完全一致

### 已知限制

- DuckDuckGo、Google、百度、搜狗在中国大陆被屏蔽或返回验证码
- Semantic Scholar 在限流时可能返回空结果；自动回退至 arXiv
- 部分搜索引擎返回追踪链接而非直接链接
