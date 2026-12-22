# Configuration

Environment variables and Claude Desktop config for blender-mcp.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `BLENDER_EXECUTABLE` | Auto-detected common paths | Path to `blender.exe` or `blender` binary |
| `BLENDER_PATH` | - | Legacy alias checked by CLI status |
| `BLENDER_ADDONS_PATH` | User addons folder | Override Blender addons directory |
| `BLENDER_MCP_LIVE_SESSION` | `1` | `0` keeps every tool headless even when a bridged Blender window is open (explicit `blender_session` window operations still reach it) |
| `BLENDER_BRIDGE_PORT` | `11267` | TCP port of the bridge addon in a live Blender window |
| `BLENDER_BRIDGE_HOST` | `127.0.0.1` | Host of the bridge addon |
| `BLENDER_MCP_PROJECTS_DIR` | `projects/` in a checkout, else `~/.blender-mcp/projects` | Project depot folder |
| `BLENDER_MCP_LLM_URL` | discovered | OpenAI-compatible endpoint for the prompt builder (e.g. `http://127.0.0.1:1234` LM Studio, `http://127.0.0.1:11434` Ollama, a cloud `/v1` URL) |
| `BLENDER_MCP_LLM_MODEL` | discovered | Model id for that endpoint (both must be set to override discovery) |
| `BLENDER_MCP_LLM_KEY` | `OPENAI_API_KEY` | Bearer key for that endpoint, if it needs one |
| `BLENDER_MCP_LLM_VISION` | `0` | `1` when the model takes images (Review and fix then sends a viewport screenshot) |
| `TRIPO_API_KEY` | key saved in Settings | Tripo text-to-3D key; overrides the one saved from the webapp (`~/.blender-mcp/keys.json`) |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama API (script generation, model list) |
| `OPENAI_API_BASE` | - | Cloud or vLLM OpenAI-compatible endpoint (Tier B weak-PC path) |
| `OPENAI_API_KEY` | - | API key for cloud / vLLM when required |
| `MCP_TRANSPORT` | `stdio` | `stdio`, `http`, or `sse` |
| `MCP_HOST` | `127.0.0.1` | HTTP/SSE bind address |
| `MCP_PORT` | `10849` | HTTP MCP port (fleet range 10700+) |
| `MCP_PATH` | `/mcp` | HTTP endpoint path |
| `BLENDER_MCP_LOG_LEVEL` | `INFO` | Python log level |
| `BLENDER_MCP_LOG_FORMAT` | text | Set to `json` for Loki-friendly logs |
| `BLENDER_MCP_METRICS_ENABLED` | `true` | Prometheus metrics on HTTP mode |
| `PROMETHEUS_HOST` | `127.0.0.1` | Metrics server bind address (the Docker image sets `0.0.0.0`) |
| `PROMETHEUS_PORT` | `9091` | Metrics scrape port when enabled |
| `SKETCHFAB_API_TOKEN` | - | Sketchfab mesh download (optional) |
| `PYTHONUNBUFFERED` | - | Set to `1` in Claude Desktop config |

AI mesh backends (optional): see `src/blender_mcp/utils/ai_mesh_backends.py` for
provider-specific keys (`RODIN_*`, `TRIPO_*`, etc.).

## Setting Variables in Claude Desktop

```json
{
  "mcpServers": {
    "blender-mcp": {
      "command": "uv",
      "args": [
        "--directory",
        "C:\\path\\to\\blender-mcp",
        "run",
        "blender-mcp",
        "--stdio"
      ],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "BLENDER_EXECUTABLE": "C:\\Program Files\\Blender Foundation\\Blender 5.1\\blender.exe"
      }
    }
  }
}
```

Config file locations:

- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

## Shell Examples

**Windows (PowerShell):**

```powershell
$env:BLENDER_EXECUTABLE = "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
$env:BLENDER_MCP_LOG_FORMAT = "json"
```

**Linux / macOS:**

```bash
export BLENDER_EXECUTABLE=/usr/bin/blender
export BLENDER_MCP_LOG_FORMAT=json
```

## Docker

**Not required** for Claude Desktop or Tauri install. Optional for developers and homelab observability (Prometheus/Grafana/Loki).

Container defaults and overrides: [DOCKER.md](DOCKER.md). Fleet rule: [mcp-central-docs - LLM and Install Tiers](https://github.com/sandraschi/mcp-central-docs/blob/master/standards/LLM_AND_INSTALL_TIERS.md).

## LLM settings (webapp)

The dashboard persists provider choice under **Settings → LLM**:

| Provider | Fields |
|----------|--------|
| Ollama | `ollama_url` (default `http://localhost:11434`), selected model |
| LM Studio | `lmstudio_url` (default `http://localhost:1234`), selected model |
| Cloud | `openai_api_key`, `openai_model`, optional custom base URL via env |

Cloud examples: DeepSeek API, OpenRouter, or an OpenCode `serve` gateway pointing at a cheap model.

## Related Docs

- [INSTALL.md](../INSTALL.md) - install paths
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - Blender path and port issues
- [MONITORING.md](MONITORING.md) - Prometheus / Grafana / Loki
