# 发布技术记录

面向维护者的实现、校验与安全细节；面向用户的版本更新点见根目录 [CHANGELOG](../CHANGELOG.md)。

## 0.2.5（2026-12-30）

- `config_gen.py`：新增 `detect_uvx()` 运行时探测本机 `uvx` 绝对路径，找不到时回退裸 `uvx`；`build()` / `json_cfg()` / `codex_cfg()` / `dsh_cfg()` 接受 `uvx` 参数；新增 `UTF8_ENV` 与 `_toml_str()`（Windows 反斜杠路径用 TOML 字面量字符串）。
- `installer.py`：`_entry()` 与三类渲染器统一写入探测到的 `uvx` 绝对路径与 UTF-8 环境变量；`main()` 打印探测结果，缺失时仅提示安装 uv，不静默下载。
- 测试：`test_config_gen.py` 增 2 例、`test_installer.py` 增 1 例，共 73 例；14 份 golden 同步更新；隐私检查与版本一致性通过。

## 0.2.4（2026-12-30）

- 新增 `installer.py` 与 `amplicon-mcp install` 子命令：自动探测插件 `scripts` 目录与 `pipeline.py`，支持 `claude` / `cursor` / `cline` / `workbuddy` / `codex` / `dsh` / `doubao` 与 `all`。
- 写入前自动备份 `.bak` 并使用同目录原子替换；JSON / TOML / YAML 合并保留其他配置节；`--roots` 必填且不猜测数据目录，`--dry-run` 支持预演。
- `doubao` 走 GUI 两步登记说明并生成一次性 token；缺 `uvx` 仅提示不静默下载执行。
- 新增 `tests/test_installer.py`（8 例），测试总数 62 → 70；CI 与发布工作流同步增跑。
- README 精简至 28 行，工程细节下沉到 `docs/`（clients / metrics / security / development）；仓库 About、topics 与 Release 文案统一为功能视角。

## 0.2.3（2026-12-29）

- `safety.redact_text`：对回传文本中的已知数据根目录、本机绝对路径、网关令牌/常见 token 形态与邮箱做统一脱敏。
- `runner.py`：`get_job_status` 的 `log_tail`、`cmd_display`、`modules_raw` 与错误说明出口脱敏；新增 `_child_env()`，子进程不再继承 `AMPLICON_MCP_TOKEN`。
- `protocol.py`：`_err` 与 `_error` 统一脱敏，未捕获异常原文不再带本机路径外泄。
- `config_gen.py`：各客户端 stdio 配置补齐必需的 `AMPLICON_SCRIPTS_DIR` 与 `AMPLICON_MCP_ROOTS`；移除 codex stdio 冗余令牌变量；HTTP 模式不再误印 stdio 命令；同步 14 份 golden。
- `test_protocol.py` / `test_config_gen.py`：补齐脱敏、子进程环境与配置字段回归断言，测试总数保持 62。

## 0.2.2（2026-12-29）

- PyPI 包 README 增加 `mcp-name: io.github.CHROYON/amplicon-variant-mcp` 标记，满足 MCP Registry 对 PyPI 包的所有权校验要求。
- 新增 `server.json`（schema 2025-12-11）与 `publish-mcp.yml`：以 GitHub Actions OIDC 自动向官方 MCP Registry 发布元数据，并对 `mcp-publisher` 二进制做 Sigstore 验签。
- 0.2.1 已通过 OIDC Trusted Publishing 上线 PyPI；本版为 Registry 登记配套版本，服务端行为不变。

## 0.2.1（2026-12-28）

- **rc=5 排查结论：非代码缺陷。** 用规范方式重启网关后，同参数 `run_focus_report` 在 HTTP 下 `succeeded rc=0`；单点、多簇（10 HTML / 9 TSV）、Bearer 通道、异步 job + `get_job_status`、白名单逃逸拦截、401 全部实测通过；用旧 bash 后台方式复现也成功。旧失败为一次性测试环境状态问题（当时夹具/环境处于中间态），不可复现。核心脚本正常退出码只有 0/1，5 亦非其定义的错误码。
- **HTTP 网关从「实验性」转为可用**，与 stdio 同等级；`serve-http` 生产可用（仍仅限 loopback + token）。
- 新增 `tests/test_transport_http.py`（11 例）：随机端口真实 loopback 服务器，覆盖鉴权双通道、401/400/404/405、握手、plan_focus、同步与异步端到端；无 `AMPLICON_SCRIPTS_DIR` 时分析用例自动 skip。测试总数 51 → 62。
- CI 增跑 HTTP 套件。
- ~~HTTP 传输下 `run_focus_report` 曾在一次手工探针中返回 `returncode=5`~~ —— 排查确认为一次性测试环境状态问题，非代码缺陷；HTTP 已转正。

## 0.2.0（2026-12-28）

- 新增 `amplicon_mcp/safety.py`：`AMPLICON_MCP_ROOTS` 路径白名单，拒绝 `..` / UNC / 设备路径 / 软链逃逸；未配置白名单时 fail-closed；`resolve_readable` 限制回传后缀并屏蔽本地敏感配置；pos / pad / cluster_gap / threads / platform / qc 参数校验（含命令注入形态拒绝）；`bind_host_ok` 只放行 loopback。
- 新增 `amplicon_mcp/runner.py`：经 `AMPLICON_SCRIPTS_DIR` 定位已安装插件的 scripts 目录，`subprocess.run([...], shell=False)` 调 `pipeline.py --only focus_report`；窗口与分簇语义直接复用核心脚本的 `parse_positions` / `cluster_positions`，不复制算法；后台线程 + `job_id` 任务模型，硬超时 3600 秒、日志回传截断。
- 新增 `amplicon_mcp/protocol.py`：标准库实现 JSON-RPC 2.0 与 MCP `initialize` / `tools` / `resources` / `prompts`；6 个 Tools（`get_capabilities`、`plan_focus`、`run_focus_report`、`get_job_status`、`list_jobs`、`get_report_summary`）、2 个 Resources（口径与流程文档，任务完成后追加报告入口）、2 个 Prompts。数值口径同时写入 tool description，兼容不桥接 Prompts 的客户端。
- 新增 `amplicon_mcp/transport.py`：stdio 按行读写；`serve-http` 只绑 loopback，`X-Amplicon-Key` 或 `Bearer` 定长比较鉴权，无 token / 无白名单 / 非 loopback 一律拒绝启动，请求体上限 4 MiB，日志不记录请求内容。
- `cli.py` 增 `serve` / `serve-http` / `doctor` 子命令，无子命令默认 stdio；新增 `__main__.py` 支持 `python -m amplicon_mcp`。
- 新增测试：`tests/make_fixture.py`（纯合成夹具，固定种子，样本名 SYN01–03）、`tests/test_safety.py`（21 例）、`tests/test_protocol.py`（13 例，含真实分析全链路）、`tests/test_transport_stdio.py`（9 例，含三种子进程拉起方式）。
- 核心脚本引用方式定为 `AMPLICON_SCRIPTS_DIR`（跟随已安装插件版本，不另发核心包）。

## 0.1.0（2026-12-28）

- 新增 `amplicon_mcp/config_gen.py`：零第三方依赖的 `print-config` 生成器，覆盖 7 个客户端 × 2 种传输（stdio / 本地 loopback HTTP），输出配置内容、目标路径与验证命令。
- 新增 `amplicon_mcp/cli.py` 与 `pyproject.toml` 的 `amplicon-mcp` 入口；`serve-http` 预留到 M1。
- 新增 `tests/test_config_gen.py` 与 `tests/goldens/` 下 14 个 golden 基准，含 JSON/TOML 可解析、无明文 token、无公网绑定、DSH 命名空间稳定等断言。
- 复制并扩展发布前自检：`tools/privacy_check.py`（通用结构规则 + 本地哈希签名）、`tools/check_versions.py`（核对 pyproject、包版本与 CHANGELOG）。
- 新增 MIT LICENSE、README、.gitignore 与 CI workflow（隐私检查 / 编译 / 版本一致性 / golden 测试）。

说明：本仓库只含接入层源码与文档，不含任何测序数据、分析报告、私有路径或本机数据目录。
