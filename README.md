# amplicon-variant-mcp

<!-- mcp-name: io.github.CHROYON/amplicon-variant-mcp -->

扩增子变异分析的 MCP 接入层：一套分析能力，在 WorkBuddy、Claude、Cursor、Cline、Codex、DSH、豆包等 agent 中直接调用。

**6 个 Tools · 2 个 Resources · 2 个 Prompts｜stdio + 本地 HTTP｜一键接入 7 个客户端｜零第三方依赖｜已登记官方 MCP Registry**

## 能做什么

| 能力 | 说明 |
|---|---|
| 一键接入 | `install` 自动探测插件脚本目录并写入客户端配置；也可 `print-config` 只生成模板 |
| 聚焦报告 | 碱基热图、indel 折线、跨样本非参考频率放大图与数值明细表 |
| 预演与汇总 | `plan_focus` 只读推导窗口与分簇；`get_report_summary` 汇总产物、mapping/QC 与高变异位点 |
| 双传输 | stdio 由客户端拉起本地进程；HTTP 仅绑 loopback 并用 token 鉴权 |
| 数据边界 | 数据根目录白名单 fail-closed；不回传原始 read |

## 快速上手

需要已安装扩增子插件（提供 `scripts/pipeline.py`）与 `uvx`。两个必需环境变量见 [客户端接入与配置](docs/clients.md)。

```bash
amplicon-mcp install --client all --roots <允许访问的数据根目录>   # 一键接入全部客户端
amplicon-mcp doctor                                             # 环境自检
amplicon-mcp serve                                              # 启动 stdio 服务
```

只需生成配置模板、不改动客户端文件：`python -m amplicon_mcp.config_gen --client all`。

## 最近更新

- **最新**：新增 `install` 子命令，一键接入全部 7 个客户端，写入前自动备份既有配置。
- **0.2.3 / 0.2.2**：stdio 配置字段补齐；登记官方 MCP Registry。
- **0.2.1**：本地 HTTP 网关可用，与 stdio 同等级。

完整版本记录见 [CHANGELOG.md](CHANGELOG.md)。

## 文档

- [客户端接入与配置](docs/clients.md) · [数值口径](docs/metrics.md) · [数据与隐私边界](docs/security.md) · [开发与测试](docs/development.md)

## License

[MIT](LICENSE) © 2026 CHROYON
