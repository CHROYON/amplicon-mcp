# 客户端接入与配置

## 必需环境变量

| 变量 | 含义 |
|---|---|
| `AMPLICON_SCRIPTS_DIR` | 已安装扩增子插件的 `scripts` 目录（内含 `pipeline.py`）。核心算法跟随插件版本，本仓库不复制脚本。 |
| `AMPLICON_MCP_ROOTS` | 允许访问的数据根目录，多个用系统分隔符分隔。**未配置则拒绝一切路径**。 |

## 一键接入：install

自动探测已安装插件的 `scripts` 目录（可用 `--scripts-dir` 指定），把两项必需环境变量直接写入目标客户端配置，写入前自动备份 `.bak`：

```bash
amplicon-mcp install --client claude --roots <数据根目录>
amplicon-mcp install --client all --roots <数据根目录> --dry-run
```

- 支持 `claude` / `cursor` / `cline` / `workbuddy` / `codex` / `dsh` / `doubao` 与 `all`；`--config` 可覆盖默认配置文件路径。
- `--roots` 必填，不自动猜测数据目录，避免把私人目录意外写入客户端配置。
- `doubao` 为 GUI 登记：输出 HTTP 两步配置与一次性 token（可用 `--out` 保存说明文件），不自动改写客户端文件。
- 运行时探测本机 `uvx` 绝对路径写入配置，桌面客户端无需把 `uvx` 加入系统 PATH；同时附带 `PYTHONUTF8` / `PYTHONIOENCODING`，避免中文协议内容乱码。
- 检测到缺少 `uvx` 时只给出安装提示，不静默下载执行远程脚本；HTTP 模式仍用 `print-config --transport http`。

## 配置模板：print-config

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

## 协议接口

推荐调用顺序：`plan_focus` → `run_focus_report` → `get_job_status` → `get_report_summary`。

| 工具 | 作用 |
|---|---|
| `get_capabilities` | 环境自检：脚本目录 / 白名单 / 模块清单 / 默认值 |
| `plan_focus` | **只读预演**：按 `pos±pad` 推导窗口、按 `cluster_gap` 分簇、列出样本与将产出的文件 |
| `run_focus_report` | 出报告（碱基热图 / indel 折线 / 跨样本非参考频率放大图 + 明细表）；默认异步返回 `job_id`，`wait=true` 阻塞 |
| `get_job_status` | 任务状态、返回码、耗时、日志尾部 |
| `list_jobs` | 本进程内任务列表 |
| `get_report_summary` | 产物清单、mapping/QC 统计、各样本非参考占比最高位点 |

Resources：`amplicon://docs/metrics`、`amplicon://docs/workflow`，任务完成后追加 `amplicon://report/<job_id>`。
