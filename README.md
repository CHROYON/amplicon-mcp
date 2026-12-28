# amplicon-variant-mcp

扩增子变异分析的 MCP 接入层：让同一套分析能力可以被 WorkBuddy、Claude、Cursor、Cline、Codex、DSH（DeepSeek Harness）、豆包工作台等不同 agent 调用。

> **当前版本 0.1.0 只包含 `print-config` 配置生成器。** MCP 服务器本体（Tools / Resources / Prompts）与本地 loopback HTTP 网关属于后续里程碑，尚不可用。

## print-config

为不同客户端生成可直接使用的接入配置，输出包含「配置内容 + 目标路径 + 验证命令」：

```bash
python -m amplicon_mcp.config_gen --list
python -m amplicon_mcp.config_gen --client codex
python -m amplicon_mcp.config_gen --client all --transport http
python -m amplicon_mcp.config_gen --client dsh --out dsh.yaml
```

| 客户端 | 配置格式 | 目标位置 |
|---|---|---|
| claude / cursor / cline / workbuddy | JSON `mcpServers` | `.mcp.json` / `~/.claude.json` / `~/.cursor/mcp.json` |
| codex | TOML `[mcp_servers.amplicon]` | `~/.codex/config.toml` |
| dsh | YAML patch | `$DSH_HOME/profiles/<name>/cordis.patch.yml` |
| doubao | GUI 表单字段 | 豆包工作台 → 新建自定义连接器 |

两种传输：`stdio`（客户端拉起本地进程）与 `http`（先启动 127.0.0.1 本地网关，再登记 URL）。DSH 下工具名会变成 `mcp__amplicon__<tool>`。

## 数据与隐私边界

- 配置模板只含占位符 `<允许的数据根目录>` 与 `<本地网关 token（勿提交）>`；token 一律走环境变量，不写进仓库。
- HTTP 网关只绑 `127.0.0.1`，禁止 `0.0.0.0` 与公网托管；分析结果只写入用户指定的本地目录。
- 发布前运行 `python tools/privacy_check.py .` 与 `python tools/check_versions.py .`；CI 会同时跑 golden 测试。
- 请只在合成或脱敏的最小复现上提交 issue，不要贴真实样本数据。

## 开发与测试

```bash
python tests/test_config_gen.py --update-goldens   # 首次生成 14 个基准
python tests/test_config_gen.py                    # 回归
```

零第三方依赖（生成器与测试均只用 Python 标准库）；`test_codex_toml` 需要 Python 3.11+ 的 `tomllib`，更低版本会自动跳过。

## License

[MIT](LICENSE) © 2026 CHROYON
