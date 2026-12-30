# amplicon-variant-mcp

<!-- mcp-name: io.github.CHROYON/amplicon-variant-mcp -->

扩增子变异分析的 MCP 接入层，一套能力接入 WorkBuddy / Claude / Cursor / Cline / Codex / DSH / 豆包。

**6 Tools · 2 Resources · 2 Prompts｜stdio + 本地 HTTP｜一键接入 7 客户端｜零第三方依赖｜官方 MCP Registry 已登记**

| 能力 | 说明 |
|---|---|
| 一键接入 | `install` 写入客户端配置；`print-config` 仅生成模板 |
| 聚焦报告 | 碱基热图、indel 折线、跨样本非参考频率图与明细表 |
| 预演与汇总 | `plan_focus` 只读推导窗口与分簇；`get_report_summary` 汇总产物与 QC |
| 数据边界 | 根目录白名单 fail-closed，不回传原始 read |

## 快速上手

需 `uvx` 与已安装扩增子插件；配置自动写入 `uvx` 绝对路径与两项必需环境变量。

```bash
amplicon-mcp install --client all --roots <数据根目录>   # 一键接入全部客户端
amplicon-mcp doctor                                   # 环境自检
amplicon-mcp serve                                    # 启动 stdio 服务
```

**最近更新**：0.2.5 各客户端开箱即连｜0.2.4 `install` 一键接入 7 客户端｜0.2.3 配置字段补齐｜0.2.2 官方 Registry

文档：[客户端接入](docs/clients.md) · [数值口径](docs/metrics.md) · [隐私边界](docs/security.md) · [开发测试](docs/development.md) · [CHANGELOG](CHANGELOG.md) · [MIT](LICENSE) © 2026 CHROYON
