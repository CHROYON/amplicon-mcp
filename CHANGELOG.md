# 变更说明

## 0.2.0 — M1：MCP server 本体与 stdio 传输（2026-12-28）

- 新增 `amplicon_mcp/safety.py`：`AMPLICON_MCP_ROOTS` 路径白名单，拒绝 `..` / UNC / 设备路径 / 软链逃逸；未配置白名单时 fail-closed；`resolve_readable` 限制回传后缀并屏蔽本地敏感配置；pos / pad / cluster_gap / threads / platform / qc 参数校验（含命令注入形态拒绝）；`bind_host_ok` 只放行 loopback。
- 新增 `amplicon_mcp/runner.py`：经 `AMPLICON_SCRIPTS_DIR` 定位已安装插件的 scripts 目录，`subprocess.run([...], shell=False)` 调 `pipeline.py --only focus_report`；窗口与分簇语义直接复用核心脚本的 `parse_positions` / `cluster_positions`，不复制算法；后台线程 + `job_id` 任务模型，硬超时 3600 秒、日志回传截断。
- 新增 `amplicon_mcp/protocol.py`：标准库实现 JSON-RPC 2.0 与 MCP `initialize` / `tools` / `resources` / `prompts`；6 个 Tools（`get_capabilities`、`plan_focus`、`run_focus_report`、`get_job_status`、`list_jobs`、`get_report_summary`）、2 个 Resources（口径与流程文档，任务完成后追加报告入口）、2 个 Prompts。数值口径同时写入 tool description，兼容不桥接 Prompts 的客户端。
- 新增 `amplicon_mcp/transport.py`：stdio 按行读写；`serve-http` 只绑 loopback，`X-Amplicon-Key` 或 `Bearer` 定长比较鉴权，无 token / 无白名单 / 非 loopback 一律拒绝启动，请求体上限 4 MiB，日志不记录请求内容。
- `cli.py` 增 `serve` / `serve-http` / `doctor` 子命令，无子命令默认 stdio；新增 `__main__.py` 支持 `python -m amplicon_mcp`。
- 新增测试：`tests/make_fixture.py`（纯合成夹具，固定种子，样本名 SYN01–03）、`tests/test_safety.py`（21 例）、`tests/test_protocol.py`（13 例，含真实分析全链路）、`tests/test_transport_stdio.py`（9 例，含三种子进程拉起方式）。
- 核心脚本引用方式定为 `AMPLICON_SCRIPTS_DIR`（跟随已安装插件版本，不另发核心包）。

### 已知问题

- HTTP 传输下 `run_focus_report` 曾在一次手工探针中返回 `returncode=5`，同参数在 stdio 下成功；根因尚未定位（疑与子进程环境继承有关），故 **0.2.0 只把 stdio 标为可用，HTTP 网关标为实验性**。HTTP 的鉴权、`initialize`、`tools/list`、`/health` 已实测通过。

## 0.1.0 — 初始版本（2026-12-28）

- 新增 `amplicon_mcp/config_gen.py`：零第三方依赖的 `print-config` 生成器，覆盖 7 个客户端 × 2 种传输（stdio / 本地 loopback HTTP），输出配置内容、目标路径与验证命令。
- 新增 `amplicon_mcp/cli.py` 与 `pyproject.toml` 的 `amplicon-mcp` 入口；`serve-http` 预留到 M1。
- 新增 `tests/test_config_gen.py` 与 `tests/goldens/` 下 14 个 golden 基准，含 JSON/TOML 可解析、无明文 token、无公网绑定、DSH 命名空间稳定等断言。
- 复制并扩展发布前自检：`tools/privacy_check.py`（通用结构规则 + 本地哈希签名）、`tools/check_versions.py`（核对 pyproject、包版本与 CHANGELOG）。
- 新增 MIT LICENSE、README、.gitignore 与 CI workflow（隐私检查 / 编译 / 版本一致性 / golden 测试）。

说明：本仓库只含接入层源码与文档，不含任何测序数据、分析报告、私有路径或本机数据目录。
