# amplicon-variant-mcp

<!-- mcp-name: io.github.CHROYON/amplicon-variant-mcp -->

扩增子变异分析的 MCP 接入层：让同一套分析能力可以被 WorkBuddy、Claude、Cursor、Cline、Codex、DSH（DeepSeek Harness）、豆包工作台等不同 agent 调用。

> **0.2.3：MCP server 本体，stdio 与本地 HTTP 双传输均可用，已登记官方 MCP Registry。** 6 个 Tools、2 个 Resources、2 个 Prompts；70 个测试全通。
> HTTP 网关仅限 loopback（127.0.0.1）+ token 鉴权，不支持公网托管。

## 快速开始（stdio）

两个环境变量是必需的：

| 变量 | 含义 |
|---|---|
| `AMPLICON_SCRIPTS_DIR` | 已安装扩增子插件的 `scripts` 目录（内含 `pipeline.py`）。核心算法跟随插件版本，本仓库不复制脚本。 |
| `AMPLICON_MCP_ROOTS` | 允许访问的数据根目录，多个用系统分隔符分隔。**未配置则拒绝一切路径**。 |

```bash
amplicon-mcp doctor      # 自检：脚本目录、白名单、可用模块
amplicon-mcp serve       # stdio 传输（无子命令时同样默认 stdio）
```

一键写入客户端配置或仅生成配置模板，见下方 `install` 与 `print-config`。

## Tools

| 工具 | 作用 |
|---|---|
| `get_capabilities` | 环境自检：脚本目录 / 白名单 / 模块清单 / 默认值 |
| `plan_focus` | **只读预演**：按 `pos±pad` 推导窗口、按 `cluster_gap` 分簇、列出样本与将产出的文件 |
| `run_focus_report` | 出报告（碱基热图 / indel 折线 / 跨样本非参考频率放大图 + 明细表）；默认异步返回 `job_id`，`wait=true` 阻塞 |
| `get_job_status` | 任务状态、返回码、耗时、日志尾部 |
| `list_jobs` | 本进程内任务列表 |
| `get_report_summary` | 产物清单、mapping/QC 统计、各样本非参考占比最高位点 |

推荐顺序：`plan_focus` → `run_focus_report` → `get_job_status` → `get_report_summary`。

Resources：`amplicon://docs/metrics`、`amplicon://docs/workflow`，任务完成后追加 `amplicon://report/<job_id>`。

### 数值口径

某位点碱基频率 = `count / depth × 100%`。`count` 是覆盖该参考坐标的 read 中、在该对齐点测得该碱基的条数；`depth = A+C+G+T+N`，`del`/`ins` 单独统计不进碱基分母。图中 `0.1%` 背景线是 `depth≈1000` 时 1 read 的量级提示，**不是统计判定线**。口径同时写进 tool description，因此不桥接 Prompts 的客户端（如 DSH）也能看到。

## install（一键接入全部客户端）

自动探测已安装插件的 `scripts` 目录（可用 `--scripts-dir` 指定），把两项必需环境变量直接写入目标客户端配置，写入前自动备份 `.bak`：

```bash
amplicon-mcp install --client claude --roots <数据根目录>
amplicon-mcp install --client all --roots <数据根目录> --dry-run
```

- 支持 `claude` / `cursor` / `cline` / `workbuddy` / `codex` / `dsh` / `doubao` 与 `all`；`--config` 可覆盖默认配置文件路径。
- `--roots` 必填，不自动猜测数据目录，避免把私人目录意外写入客户端配置。
- `doubao` 为 GUI 登记：输出 HTTP 两步配置与一次性 token（可用 `--out` 保存说明文件），不自动改写客户端文件。
- 检测到缺少 `uvx` 时只给出安装提示，不静默下载执行远程脚本；HTTP 模式仍用 `print-config --transport http`。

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

- 所有对外路径必须落在 `AMPLICON_MCP_ROOTS` 内；拒绝 `..`、UNC / 设备路径、软链指向外部；未配置白名单时 **fail-closed**。
- 只回传结构化数字、产物路径与报告 HTML，**不回传原始 read**；`.privacy_signatures.json` 等本地敏感配置禁止读取。
- 子进程一律 `subprocess.run([...], shell=False)`，不拼 shell 字符串；`pos` / `qc` 等参数做格式白名单校验。
- 配置模板只含占位符 `<允许的数据根目录>` 与 `<本地网关 token（勿提交）>`；token 一律走环境变量，不写进仓库。
- HTTP 网关只绑 `127.0.0.1` / `localhost` / `::1`，禁止 `0.0.0.0` 与公网托管；无 token 或无白名单则拒绝启动。
- 发布前运行 `python tools/privacy_check.py .` 与 `python tools/check_versions.py .`。
- 请只在合成或脱敏的最小复现上提交 issue，不要贴真实样本数据。

## 开发与测试

```bash
python tests/test_config_gen.py --update-goldens   # 首次生成 14 个配置基准
python tests/test_config_gen.py                    # 配置 golden 回归（8 例）
python tests/test_safety.py                        # 路径与参数校验（21 例）
python tests/test_transport_stdio.py               # stdio 传输与网关拒绝逻辑（9 例）
python tests/test_transport_http.py                # HTTP 网关鉴权 + 端到端（11 例）
python tests/test_protocol.py                      # 协议 + 端到端（13 例）
```

`test_protocol.py` 的分析类用例需要 `AMPLICON_SCRIPTS_DIR`，未配置时自动 skip；夹具由 `tests/make_fixture.py` 生成，**纯合成、固定种子、样本名 SYN01–03**，不含任何真实测序数据。

零第三方依赖（server、生成器与全部测试只用 Python 标准库）；`test_codex_toml` 需要 Python 3.11+ 的 `tomllib`，更低版本会自动跳过。

## License

[MIT](LICENSE) © 2026 CHROYON
