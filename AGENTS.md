# AGENTS.md — 本项目对 AI 编码代理的约束

> 本文件同时是 `CLAUDE.md` 与 Cursor/Copilot 的仓库级指令来源。改动前先读完整份。
> 目标：让任何模型（GPT / Claude / Gemini / 本地模型）在这个仓库里的行为可预测、可回滚、不破坏研究结论。

## 1. 项目是什么

A 股量化研究工作台。前端是 Streamlit，后端是纯 Python 的研究/回测/组合引擎。

- 公开入口：`streamlit_app.py` → `portfolio_app/app.py`
- 本地研究入口：设置 `PORTFOLIO_MODE=local` 后同上，会加载 `portfolio_app/local_app.py`（七个工作区）
- 主代码目录：`portfolio_app/`（约 2 万行 Python，115 文件）
- 测试目录：`tests/`（约 2.7 万行，1400+ 用例）

## 2. 目录地图（改代码前先确认落点）

| 目录 | 内容 | 允许改动 |
| --- | --- | --- |
| `portfolio_app/` | 工作区 UI、研究引擎、图表载荷 | ✅ 可以 |
| `portfolio_app/chart_assets/` | 本地打包的 Lightweight Charts 与前端脚本 | ✅ 可以（小心契约） |
| `tests/` | 回归测试 | ⚠️ 仅在明确要求时，且必须单独提交 |
| `data/` `output/` `public_evidence/` `.local_state/` `tmp/` | 行情、产物、证据、本机状态 | ❌ 禁止改动 |
| `docs/` | 文档 | ✅ 可以（新增为主） |

## 3. 硬约束（违反即视为失败）

1. **先读后改**。修改任何文件前先读它；不要凭印象重写。
2. **禁止为了让测试通过而修改断言**。测试失败时，先判断是代码错还是断言错；改断言必须单独一个提交并在说明里写理由。
3. **禁止改动数据与产物目录**：`data/`、`output/`、`public_evidence/`、`.local_state/`、`tmp/`。
4. **禁止删除历史文档**。要更新就新增，或明确标注"已废弃"。
5. **单次改动范围**：一次最多 1 个模块 / 3 个文件。跨模块重构必须先出计划、经确认后再做。
6. **不要新增依赖**。需要新库时先说明理由，等确认。
7. **不要联网抓数据**。本项目所有数据来自本地行情，禁止在代码或测试里引入网络调用。
8. **不要动研究口径**：`research_*`、`temporal_contracts`、`portfolio_*`、`offline_*` 里的时点、成本、可交易性语义，属于研究结论的地基；需要改时先写"改了会怎样"的影响说明。

## 4. 标准工作流

```
1) 只读审查 → 产出问题清单（不要改代码）
2) 写计划 docs/plan_<主题>.md：8–12 步，每步含目标 / 改动文件 / 验收命令 / 回滚方式
3) 逐步执行：一次一步，每步结束跑验收命令，贴输出
4) 收尾：全量测试 + 变更摘要
```

执行时的硬性动作：

- 每步开始前：`git status --short` 确认工作区干净。
- 每步结束：跑该步的验收命令，把**实际输出**贴出来，不要写"应该通过"。
- 每步一个提交，提交信息格式：`step N: <一句话>`。
- 连续 2 轮修不好同一个问题：停下来，写清"卡在哪 / 试过什么 / 需要什么"，不要继续堆改动。

## 5. 验收命令

```powershell
# 语法检查（快，先跑）
python -m compileall -q portfolio_app

# 目标测试（改哪个模块就跑对应的）
python -m pytest tests/test_portfolio_app.py -q
python -m pytest tests/test_public_evidence.py -q

# 全量（收尾必跑）
python -m pytest tests -q
```

说明：全量测试在本机可能因缺少 `xtquant` 无法收集，这是已知情况；不要为此修改测试或删用例，如实报告即可。

## 6. 本机已知坑（别踩第二次）

1. **PowerShell 编码**：`Get-Content` / `Set-Content` 可能按 GBK 读写，导致中文乱码。读写文本请用 `.NET`：
   ```powershell
   $utf8 = New-Object System.Text.UTF8Encoding($false)
   [System.IO.File]::ReadAllText($path, $utf8)
   [System.IO.File]::WriteAllText($path, $text, $utf8)
   ```
2. **解释器不唯一**：不同 Python 环境装的包不同。跑 Streamlit 与跑 pytest 前先确认用的是哪个解释器（`python -c "import sys; print(sys.executable)"`）。
3. **Streamlit 无 URL 路由**：页面切换靠 query 参数 + session_state（见 `workspace_router.py` / `workspace_navigation.py`），深链必须带 `dataset_id` 与 `as_of`。
4. **图表价格精度**：`portfolio_app/chart_assets/workbench.js` 里精度写死为 4 位小数，A 股应 2 位；改它时同步改坐标轴、徽章、pane 抬头。
5. **设计令牌未接入**：`design_tokens.py` 目前只有单测引用，实际颜色散落在 Python/CSS/JS 三处。改颜色时以 `design_tokens.COLOR_TOKENS` 为准并同步三处，不要新增字面量色值。
6. **不要把 Streamlit 组件当 HTML**：图表是 `st.plotly_chart` 或注入的 HTML 组件，改动要同时看 Python 侧载荷与 `chart_assets/` 前端。
7. **中文路径**：仓库与桌面目录含中文，脚本里拼接路径时用 `pathlib`，不要手拼字符串。

## 7. 输出格式要求

任何一次任务结束，按这三段汇报：

1. **做了什么**：文件清单（新增/修改），一句话说明。
2. **怎么验证的**：实际执行的命令 + 关键输出（贴真实结果，不写"应该"）。
3. **还差什么**：未完成项、已知风险、建议下一步。

不要写"已完美完成""全部通过"这类没有证据的结论。

## 8. 参考文档

- `docs/WORKBENCH_V4_UX_SPEC.md` — UI/UX 固定规格（当前实现与之有冲突，改造时以此为准）
- `docs/CHART_ENGINE_COMPARISON.md` — 图表引擎分工（LWC 看盘，Plotly 统计图）
- `docs/仪表盘可视化诊断与改造建议_20261118.md` — 上一轮可视化审计与改造清单
- `docs/项目对比_Kairos_vs_本地工作台_20261118.md` — 与同类项目的差距分析
