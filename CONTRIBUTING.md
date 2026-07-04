# Contributing

Contributions are welcome. Please follow these guidelines.

## Development Setup

```bash
git clone https://github.com/hellowind777/web-tools-mcp.git
cd web-tools-mcp
pip install -r requirements.txt
```

## Code Style

- Python 3.11+ with type hints
- Standard library first, minimal dependencies
- Async/await for all network I/O
- Functions documented with docstrings

## Adding a New Data Source

1. Add a `_xxx_search()` function in `mcp_server/server.py`
2. Register the source in the `web_search()` routing
3. Add the source to the tool schema enum
4. Update README tables

## Testing

The server uses the MCP stdio protocol. Test manually:

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}' | python mcp_server/server.py
```

## Commit Convention

Follow [Conventional Commits](https://www.conventionalcommits.org/):

- `feat:` new feature
- `fix:` bug fix
- `docs:` documentation
- `refactor:` code restructuring
- `chore:` maintenance

## License

By contributing, you agree that your contributions will be licensed under the Apache-2.0 License.
