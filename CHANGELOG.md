# 变更说明

## 0.1.0 — 初始版本（2026-12-28）

- 新增 `amplicon_mcp/config_gen.py`：零第三方依赖的 `print-config` 生成器，覆盖 7 个客户端 × 2 种传输（stdio / 本地 loopback HTTP），输出配置内容、目标路径与验证命令。
- 新增 `amplicon_mcp/cli.py` 与 `pyproject.toml` 的 `amplicon-mcp` 入口；`serve-http` 预留到 M1。
- 新增 `tests/test_config_gen.py` 与 `tests/goldens/` 下 14 个 golden 基准，含 JSON/TOML 可解析、无明文 token、无公网绑定、DSH 命名空间稳定等断言。
- 复制并扩展发布前自检：`tools/privacy_check.py`（通用结构规则 + 本地哈希签名）、`tools/check_versions.py`（核对 pyproject、包版本与 CHANGELOG）。
- 新增 MIT LICENSE、README、.gitignore 与 CI workflow（隐私检查 / 编译 / 版本一致性 / golden 测试）。

说明：本仓库只含接入层源码与文档，不含任何测序数据、分析报告、私有路径或本机数据目录。
