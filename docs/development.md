# 开发与测试

```bash
python tests/test_config_gen.py --update-goldens   # 首次生成 14 个配置基准
python tests/test_config_gen.py                    # 配置 golden 与启动路径回归（10 例）
python tests/test_safety.py                        # 路径与参数校验（21 例）
python tests/test_transport_stdio.py               # stdio 传输与网关拒绝逻辑（9 例）
python tests/test_transport_http.py                # HTTP 网关鉴权 + 端到端（11 例）
python tests/test_protocol.py                      # 协议 + 端到端（13 例）
python tests/test_installer.py                     # 一键接入安装器（9 例）
```

`test_protocol.py` 的分析类用例需要 `AMPLICON_SCRIPTS_DIR`，未配置时自动 skip；夹具由 `tests/make_fixture.py` 生成，**纯合成、固定种子、样本名 SYN01–03**，不含任何真实测序数据。

零第三方依赖（server、生成器与全部测试只用 Python 标准库）；`test_codex_toml` 需要 Python 3.11+ 的 `tomllib`，更低版本会自动跳过。
