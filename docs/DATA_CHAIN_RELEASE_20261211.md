# 数据链发布验收（2026-12-11）

从公开基线 `42dfb3b` 验收到代码提交 `8847b8a`。前一次对账见 [前后端数据链验收](DATA_CHAIN_AUDIT_20261211.md)。

- 行情按指定数据集与价基读取。看盘显示实际交易日，来源冲突、标的缺失和行情质量错误各有明确提示。390 px 和 1440 px 浏览器均验证了提示及返回演示行情。
- 有研究清单的运行同时校验 `run.json`、`result.json` 和 `manifest.json`。改写等长的数据集标识后，详情返回 404，列表排除该运行。无清单记录沿用原有运行头读取契约。
- 两个合成导入版本的预览、注册原文件和激活详情一致。重新对账了 17 份归档报告的 86 张图、102 项指标和 759 根日周月 K 线。三条 PIT 组合的 1,350 笔成交与原始收盘价、下一共同交易日和手续费一致，2,635 条持仓市值一致。

| 验收 | 实测 |
| --- | --- |
| `pwsh -NoProfile -File scripts/run_checks.ps1 -Fixture` | exit 0，pytest 142 passed，Playwright 44 passed |
| `pwsh -NoProfile -File scripts/run_checks.ps1` | exit 0，pytest 142 passed，Playwright 80 passed |
| 全量 `python -B -m pytest tests -ra -q` | 1,244 passed，3 项环境跳过 |
| `npm --prefix web run lint -- --deny-warnings` | exit 0 |
| 归档与截图 SHA-256 | 归档和登记清单 68/68 相符，历史截图 190/190 相符 |

三条旧前复权组合的历史快照继续按归档展示，并标注结论不可引用。当前前复权行情重算的数据指纹仍有漂移。
