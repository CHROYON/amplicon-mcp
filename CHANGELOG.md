# 更新日志

## 0.2.5 — 各客户端开箱即连（2026-12-30）

- 配置自动写入本机 `uvx` 绝对路径，桌面客户端无需把 `uvx` 加入系统 PATH
- stdio 配置默认附带 UTF-8 编码设置，避免干净环境下中文协议内容乱码
- 升级：`pip install --upgrade amplicon-variant-mcp`

## 0.2.4 — 一键接入全部 7 个 AI 客户端（2026-12-30）

- 新增 `amplicon-mcp install`：自动探测插件脚本目录，写入客户端配置并备份既有配置
- 支持 `--roots` / `--scripts-dir` / `--dry-run`；豆包输出 HTTP 两步登记说明
- README 精简，工程文档归入 `docs/`

## 0.2.3 — 配置字段补齐与官方 Registry 登记（2026-12-29）

- stdio 配置补齐必需环境变量，导入即可连接
- 同步上线 PyPI 与官方 MCP Registry：`io.github.CHROYON/amplicon-variant-mcp`

## 0.2.2 — 官方 MCP Registry 登记（2026-12-29）

- 完成官方 MCP Registry 元数据登记；服务端行为与 0.2.1 一致

## 0.2.1 — 本地 HTTP 网关可用（2026-12-28）

- 新增本地 loopback HTTP 传输（`127.0.0.1` + token 鉴权），与 stdio 同等级

## 0.2.0 — MCP 服务器本体（2026-12-28）

- 聚焦报告：碱基热图、indel 折线、跨样本非参考频率图与数值明细表
- `plan_focus` 只读预演、`get_report_summary` 产物与 QC 汇总
- 6 Tools / 2 Resources / 2 Prompts；核心算法复用已安装插件

## 0.1.0 — 客户端配置生成器（2026-12-28）

- `print-config` 覆盖 7 个客户端 × stdio / 本地 HTTP 两种传输

实现与测试细节见 [发布技术记录](docs/release-details.md)。
