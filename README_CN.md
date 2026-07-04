# Web Tools MCP

面向 AI Agent 的多引擎网页搜索与内容提取 MCP 服务器。作为原生 `web_search` / `web_fetch` 工具的即插即用替代，兼容 Grok Build、Claude Code、Cursor 及任何 MCP 主机。

![banner](readme_images/01-hero-banner.svg)

## 特性

- **10 个分类数据源** — Bing、360 搜索、Wikipedia、arXiv、Semantic Scholar、StackOverflow、Hacker News、Brave（可选）、综合混合、代码搜索
- **4 路并行多角度搜索** — 每次查询自动展开为 4 个互补搜索角度，通过 `asyncio.gather` 并发执行
- **内容优先提取** — Jina Reader 将任意 URL 转为干净 Markdown；BeautifulSoup 作为 HTML 回退
- **智能 TTL 缓存** — 搜索结果缓存 5 分钟，页面内容缓存 30 分钟；缓存命中时提速约 3000 倍
- **零 API Key 即可使用** — 所有数据源开箱即用；可选 Brave Search API Key 获得独立搜索索引
- **即插即用兼容** — 工具名称和参数模式与 Grok 原生 `web_search`/`web_fetch` 完全一致

## 快速开始

### 环境要求

- Python 3.11+
- Grok Build / Claude Code / Cursor / 任何兼容 MCP 的主机

### 安装

```bash
git clone https://github.com/hellowind777/web-tools-mcp.git
cd web-tools-mcp
pip install -r requirements.txt
```

### 配置

在 `~/.grok/config.toml`（或其他 MCP 主机配置）中添加：

```toml
[mcp_servers.web-tools]
command = "python"
args = ["/path/to/web-tools-mcp/mcp_server/server.py"]
enabled = true
startup_timeout_sec = 30
tool_timeout_sec = 30
```

重启 MCP 主机后，`web-tools__web_search` 和 `web-tools__web_fetch` 工具即可供模型使用。

### 可选：Brave Search API

如需获得独立搜索索引的更高质量结果：

```bash
export BRAVE_API_KEY="your-key-here"
```

免费获取 Key：[brave.com/search/api](https://brave.com/search/api/)（每月 2000 次免费查询）。

## 工具

### web_search

支持 10 种数据源的分类搜索。web/comprehensive/news 源自动执行 4 路并行查询。

| 参数 | 类型 | 默认值 | 说明 |
|-----------|------|---------|-------------|
| `query` | string | 必填 | 搜索查询 |
| `source` | string | `"web"` | 数据源（见下表） |
| `num_results` | integer | 10 | 返回结果数 |

**可用数据源：**

| 数据源 | 后端 | 适用场景 |
|--------|---------|----------|
| `web` | Bing（或 Brave，如已设置 Key） | 通用搜索 |
| `comprehensive` | Bing + Wikipedia + arXiv | 研究课题 |
| `wikipedia` | Wikipedia API | 定义、事实 |
| `scholar` | Semantic Scholar → arXiv 回退 | 计算机论文、引用 |
| `academic` | arXiv API | 预印本、论文 |
| `code` | 通过 Bing 搜索 GitHub | 仓库、Issue |
| `stackoverflow` | StackExchange API | 含评分的问答 |
| `hackernews` | HN Algolia API | 科技新闻、讨论 |
| `chinese` | 360 搜索 (so.com) | 中文内容 |
| `news` | Bing（语义别名） | 新闻查询 |

### web_fetch

获取并提取任意 URL 的可读内容。

| 参数 | 类型 | 默认值 | 说明 |
|-----------|------|---------|-------------|
| `url` | string | 必填 | 要获取的 URL |
| `max_length` | integer | 8000 | 返回的最大字符数 |

以 Jina Reader 作为主后端（干净 Markdown，可处理 JS 页面），BeautifulSoup HTML 提取作为回退。

## 架构

```
web_search(query, source)         web_fetch(url)
         │                              │
    ┌────▼────┐              ┌──────────▼──────────┐
    │   缓存    │              │   Jina Reader (首选) │
    │ TTL 300s │              │  BeautifulSoup (回退)│
    └────┬────┘              └──────────┬──────────┘
         │                              │
    ┌────▼──────────────────────────────▼──┐
    │           数据源层                     │
    │                                       │
    │  Bing ─── 360 ─── Wikipedia ─── arXiv │
    │  Scholar ─── StackOverflow ─── HN     │
    │  Brave (可选) ─── Comprehensive       │
    └───────────────────────────────────────┘
```

对于 `web`/`comprehensive`/`news` 源，每次查询自动展开为 4 路并行搜索：
1. 原始查询
2. 官方文档
3. 社区来源（GitHub/CSDN/知乎）
4. 最新（年份感知时效性）

## 对比

| | Web Tools MCP | Tavily MCP | Brave MCP | Exa MCP |
|---|---|---|---|---|
| 免费额度 | ✅ 无限 | 1000/月 | 2000/月 | 仅试用 |
| 数据源数量 | 10 | 1 | 1 | 1 |
| 并行多角度 | ✅ 4 路 | `search_depth` | 单次查询 | 单次查询 |
| 内容提取 | ✅ Jina+BS4 | `extract` | 无 | 无 |
| API Key 必需 | ❌ | ✅ | ✅ | ✅ |
| 中文支持 | ✅ 360 搜索 | ❌ | ❌ | ❌ |
| 学术搜索 | ✅ arXiv+Scholar | ❌ | ❌ | ❌ |

## 开发

```bash
# 安装开发依赖
pip install -r requirements.txt

# 运行测试（手动 — MCP 协议）
python mcp_server/server.py
```

## 许可证

Apache-2.0
