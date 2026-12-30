# 数据与隐私边界

- 所有对外路径必须落在 `AMPLICON_MCP_ROOTS` 内；拒绝 `..`、UNC / 设备路径、软链指向外部；未配置白名单时 **fail-closed**。
- 只回传结构化数字、产物路径与报告 HTML，**不回传原始 read**；`.privacy_signatures.json` 等本地敏感配置禁止读取。
- 子进程一律 `subprocess.run([...], shell=False)`，不拼 shell 字符串；`pos` / `qc` 等参数做格式白名单校验。
- 配置模板只含占位符 `<允许的数据根目录>` 与 `<本地网关 token（勿提交）>`；token 一律走环境变量，不写进仓库。
- HTTP 网关只绑 `127.0.0.1` / `localhost` / `::1`，禁止 `0.0.0.0` 与公网托管；无 token 或无白名单则拒绝启动。
- 发布前运行 `python tools/privacy_check.py .` 与 `python tools/check_versions.py .`。
- 请只在合成或脱敏的最小复现上提交 issue，不要贴真实样本数据。
