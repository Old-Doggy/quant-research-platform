# 项目状态 / 交接（2026-11-23）

> 给新会话：先读本文件，再读 `docs/visual/06_执行上下文包.md` 与当前步骤的 review。
> 不要从零重做；下面标了“已完成”“未验证”“下一步”。

---

## 1. 现在在哪

| 阶段 | 状态 |
| --- | --- |
| S1 Run Store + 只读 API | 完成；`run-full-demo` 在 `runtime_io/web_runs/`，上下文/run_id 正确 |
| S2 策略 view-model | 完成；6 verdict、4 evidence、24 行交易、private/public provenance 测试 |
| S2b-1 series/tables | 完成；`/series/nav` 300 点、`/tables/trades` 分页、错误契约 |
| M2 React 壳 + 策略页 | **已验收**；8 路由、`/strategy` 列表、`/runs/:id` 六段式、抽屉、月度热力图白底 |
| M2.2 视觉收口 | **通过**：侧栏/汉堡、年份左置、12+全年、成本百分比、白底、Pydantic alias |
| M3 因子页 | **已验收**：4 标的演示、6 KPI、IC 时序/分布/月度 IC/分组/换手、样本不足灰化、768 断点 |
| M4 组合页 + 总控台/研究线 | 已通过 M4.1：百分点瀑布、真实单标的组合父链、可读标题和登记空态 |
| M5 M4.1 + 实验对比 + 报告 | **已验收**：百分点瀑布、linked thread、2 run 对比、打印/分享页 |
| M6 看盘页 + M5 展示收尾 | **已验收**；日线报价、LWC 三 pane、质量检查器与成交联动；50 项目标 Python、24 项 Playwright 通过 |
| M7 数据页 + 作品页 | **功能通过**；数据覆盖、反向血缘、七项目公开作品 |
| M8 交付与一致性 | **已验收**；数据范围/样本质量、自包含报告、4 项目公开证据图与 5 个 CSV；19 项目标 Python、29 项 Playwright 通过 |
| M9 研究深度 | **已验收（C2 延期）**；Top5/表图联动/折叠导航、因子 QQ/分位柱/截面、三类报告离线；20 Python/34 Playwright |
| M10 收口发布 | **已发布**；11 路由/40 项 Playwright/84 项目标 Python；入口 327.62KB；全量 Python 受 `xtquant` 限制 |
| M11 真实数据接入 | **已验收（C3 部分）**；真实 000001.SZ 看盘/5 事件、local-daily 5,757 标的、registry manifest-only；冷点击仍 1.4s、Plotly 4.70MB |
| M12 真实研究闭环 | **已验收**；真实 10/40（13 笔）、4 标因子、4 标组合、真实实验；idle 预取首图 346–418ms |
| M13 真实多标的 | **已验收**；CSI300 30 标的、194 IC 日、组合对账 0、6 真实 run |
| M14 收口与看盘扩展 | **已验收**：瀑布 Top8+其他、周/月看盘、最终交付；Plotly 4.70MB 风险保留 |
| **M15 IC 衰减 + 终验** | **展示层、真实研究与 IC 衰减已终验**；14 路由 × 2 宽度、58 项目标 Python、56 项 Playwright |
| **M16 行情更新** | BaoStock 三标的与 Tushare 全市场续跑已实测。最新日 `20261125` 覆盖 5,486/5,757，状态 `partial` |
| **M16.1 数据完整性** | **C0/C1/C3 通过**：字节恢复/数据页修正；BaoStock smoke 0 新行，C4 待补 |
| **M16.2 真实增量** | **C0–C3 通过，M16 C4 补验**；BaoStock 三标的各新增 7 行，5,757 dry-run，10 只测速 |
| **M16.2 真实增量** | **通过**：3 标的 +7 到 20261124、36 列、其他 5,754 未变；全市场 30.2h 估计 |
| **M16.3 覆盖度** | **C0–C2 通过**；数据卡与抽屉展示实际文件末日和覆盖，区分最近成功任务 |
| **M17 Tushare 增量** | **单标的实更通过**；`000001.SZ` 仅拉取 8 个交易日，raw/qfq 均为 3,134 行，末日 `20261125` |
| **M18 全市场加速** | **全市场缓存续跑通过**；6 workers，26 分 36 秒，5,924/5,924 完成，167 跳过，0 失败 |
| **M18.1 最终收口** | 5,757 份 qfq 36 列，5,757 份 raw 37 列，排除 0。最终截图已更新，单 worker 全市场缓存复测 19 分 45 秒，默认 1 |
| **M19 数据导入与版本** | CSV/XLSX/XLS/Parquet 预览、质量、不可覆盖登记及版本选择已验证。45 项目标及相关 Python、7 项 Playwright 通过 |
| **M20 覆盖补齐与调度** | 87 只缺 raw 的上市标的已补齐。`20261125` 本地当前 5,573/5,844，有效覆盖 5,573/5,573。Windows 每日 18:00 任务已注册，手动单标的日更退出 0 |
| **M21 研究编排** | 草案、真实因子策略模拟、同类实验和 IC 衰减离线报告已验证。组合归档 `run-factor-strategy` 与原因子版本指纹一致，真实数据血缘 8 条。30 项目标 Python、25 项 Playwright 通过。[验收](assets/reviews/M21-report.md) |
| **M21.1 因子对比与移动端收口** | 新增 `run-real-factor-30-vol`，与基准共享同一批 30 标的和输入指纹。默认对比两种因子，IC、曲线与因子参数有差异，manifest 允许排名。数据血缘 9 条，390px 表格可滚动，在线和离线报告 IC 明细统一四位小数。16 项目标 Python、8 项 Playwright 通过。[验收](assets/reviews/M21-report.md#m211-因子对比与移动端收口2026-11-27) |
| **M22 作品、自选与首图** | 7 项目、12 条公开证据，作品链接可复制，自选最多 20 条本地日线。保留含 waterfall 的完整 Plotly，运行页冷浏览器首图 1.074–1.154 秒。18 项目标 Python、12 项目标 Playwright、66 项全量 Playwright 通过。[验收](assets/reviews/M22-report.md) |

| **M23 工程化与终验** | **本地单用户可交付**。140 项目标 pytest、66 项 Playwright、15×2 生产路由通过。20261127 本地 5,576/5,844、有效 5,576/5,576、本地排除 268。远端 CI、Docker 运行及 QMT 依赖仍待外部环境验证。[终验](assets/reviews/M23-report.md) |
| **FE-V2 前端体验改造** | **已交付（本地单用户，2026-11-29）**。浅深双主题、结果明细与键盘收口。生产构建 Playwright 75 项通过，15 路由 × 4 视口 × 2 主题共 120 组。结果页冷首图仍高于 1.5 秒；空实验页与无图作品页仍加载 Plotly。 [交付报告与截图](assets/reviews/FE-V2-report.md) · [实施计划](../plan_前端体验V2_20261128.md) |

当前 `web/` 是 Vite + React 19 + TS，`api/` 是 FastAPI；Streamlit 仍保留，未迁移。

---

## 2. M2.2 最终状态（已验证）

2026-11-22 09:18 完成：

| 文件 | 最终改动 |
| --- | --- |
| `api/services/figures.py` | 月度热力图 `yaxis side='left'`、`template='plotly_white'`、`plot_bgcolor/paper_bgcolor='#FFFFFF'`、`margin {l:50,r:12,t:20,b:45}`、`x tickfont 9`、`dragmode=False`；成本图百分比 |
| `web/src/pages/run/StrategyResult.tsx` | `Chart` 增加 `wide`；月度图包 `.monthlyChart` + `.monthlyScroll`，加“左右滑动…”提示 |
| `web/src/pages/run/Result.module.css` | `.monthlyChart` / `.monthlyScroll`：`min-width:520px`、`overflow-x:auto`、滚动提示 |
| `web/e2e/strategy-result.spec.ts` | 渲染后 SVG 文本断言：`2023/2024/全年`、成本 `%`、移动端横滑 |
| `api/schemas/view.py` | `schema` 用 alias，Pydantic 无警告 |

验收：`npm run build` 通过；`npx playwright test e2e/strategy-result.spec.ts` 5 passed；
`python -m pytest tests/test_view_models.py tests/test_api_view.py -q` 9 passed；
三张截图已重生成（`docs/visual/assets/step-m2/`）。

**没有改**：研究层、`view_models` 的计算逻辑、S1/S2 的 API 契约。

---

## 3. M5–M10 交接

M5 已完成：

- C0：百分点瀑布合计 3.9089213，账本差额为 0 元。真实链路为 `run-full-demo → run-portfolio-linked`。
- C1/C2：`run-strategy-alt` 10/40 与原 20/60 可比。实验页支持 2–4 个策略运行的净值、指标和参数对比。
- C3：`/reports/:id` 支持三类运行的只读报告、复制链接和 A4 打印。
- C4：构建通过，54 项目标 Python 与 22 项 Playwright 通过。全量 Python 在两个 QMT 模块收集时因缺 `xtquant` 中止。

M6 已完成：

- C0：实验参数中文标签、换手倍数和年月轴，报告敏感性名称与折叠溯源。
- C1：`/api/watch/{symbol}` 提供日线报价、后端指标点、归档成交与质量。SYNTH_SINGLE 截至 2024-02-26 有 300 根日线、24 笔成交，成交额缺失。
- C2：`/watch` 支持 LWC 价格、量、MACD/RSI，事件条和图上标记对应同一成交详情；1440 和 390 均无页面横溢。
- C3：构建通过，50 项目标 Python、24 项 Playwright 通过。全量 Python 仍受本机缺少 `xtquant` 限制。

M7 已完成。侧栏的总控台、看盘、因子、策略、组合、数据、实验、作品均已接入实际页面。

- C1：`/api/datasets` 合并 registry+run context；`/{id}`/`/{id}/runs`/coverage。
- C2：`/data` 数据集卡/覆盖/质量/反向血缘。
- C3：`/api/showcase` 七项目 + claim/evidence/limitations；public 脱敏。
- C4：`/showcase` 七项目列表 + 详情 + 分享占位。
- C5：22 项目标 Python、28 项 Playwright 通过。全量 Python 仍因本机缺少 `xtquant` 中止收集。

M8 已完成：

- C0：`seeded-demo/v001` 四个运行的归档范围为 300–1,144 行、1–4 标的。质量详情注明基于 1,185 行的四标的演示样本。Playwright 默认 4 workers。
- C1：策略、因子、组合均可下载自包含 HTML。策略文件经 `file://` 离线验收，5 图、0 外部请求。
- C2：模型 1、3、5、6 有公开证据图，白名单内共 5 个经核验的 CSV。作品复制按钮标明待接入。
- C3：19 项目标 Python、29 项 Playwright 通过。全量 Python 仍因缺少 `xtquant` 中止收集。

[M8 验收报告](assets/reviews/M8-report.md) · [M8 执行进度](assets/reviews/M8-progress.md) · [M8 原文件备份](assets/baseline/step-m8-before/)

M9 已完成：

- C0：策略 Top5 回撤、成交表图双向定位、168/64px 桌面侧栏。因子和组合报告均经下载后离线打开，各 5 图，0 控制台错误、0 外部请求。
- C1：IC 分布与 QQ 合图，因子运行页独立展示分位平均收益柱，点击每日 IC 点查看归档截面；报告维持 5 图。
- C2：打包优化和模板整理为可选项，延期。
- C3：20 项目标 Python 与 34 项 Playwright 通过。全量 Python 仍受本机缺少 `xtquant` 限制。

[M9 验收报告](assets/reviews/M9-report.md) · [M9 执行进度](assets/reviews/M9-progress.md) · [M9 原文件备份](assets/baseline/step-m9-before/)

M10 已完成：

- C0：最长水下交易日 KPI 和 Top5 首段均为 110。两者共用连续负回撤记录计数。
- C1：按路由分包，首屏入口 327.62 kB，gzip 104.30 kB。总控台 10 个同源请求，0 Plotly 请求。
- C2：结果页与看盘关键交互通过键盘和焦点恢复测试，390 px 触摸目标与减弱动效通过定向验收。
- C3：总控台加七工作区、结果、研究线和报告共 11 条生产路由在 1440/390 下均 200、0 控制台错误、0 外部请求、无页面横溢。演示种子可幂等执行。
- C4：发布报告、运行文档和快照已归档。FastAPI/React 使用合成演示数据。真实数据接入、数据导入、IC 衰减、策略草案、看盘周/月和多标的延期。

[M10 发布报告](assets/reviews/M10-report.md) · [M10 执行进度](assets/reviews/M10-progress.md) · [M10 截图](assets/step-m10/) · [M10 原文件备份](assets/baseline/step-m10-before/)

**M11 真实数据只读接入（已完成）**：

- C0：只读 registry fallback 与 5,757 符号 local-daily catalog；符号搜索有界，详情不伪造覆盖。
- C1：本地 qfq 行情看盘，000001.SZ 截止 2024-02-26 有 300 根 K 线和来源事件。
- C2：run-real-000001 幂等归档；6 KPI、5 traces 主图、4 evidence、5 笔交易；数据页反向血缘已验证。
- C3：hover/focus 预取后首图 354 ms；冷点击首图 1.41–1.53 s，Plotly chunk 4.70 MB，性能余量已记录。
- 最终验收：目标 Python 44 用例、默认 4 workers 的 Playwright 43 用例通过。原始输出和测试契约变更见报告。

[M11 验收报告](assets/reviews/M11-report.md) · [M11 执行进度](assets/reviews/M11-progress.md) · [M11 截图](assets/step-m11/) · [M11 原文件备份](assets/baseline/step-m11-before/)

**M12 真实研究闭环（已完成）**：

- C0：幂等归档 `run-real-000001-alt`、`run-real-factor`、`run-real-portfolio`，保留既有 `run-real-000001`。真实策略 10/40 实际 13 笔交易，未改研究输出；因子只用指定 4 标的并保留样本不足 guard；组合对账状态 `ok`，NAV 金额差 0，瀑布归因差 `3.64e-12`。
- C1：验收策略/因子/组合结果页、local-daily 四 run 血缘、10/40 与 20/60 实验对比、真实看盘事件。看盘事件来自 `run-real-000001-alt`，13 条日期与策略交易一致。
- C2：AppShell 增加 RunResult 闲时预取。生产预览 idle 后首图点击 346–418ms，低于 1 秒；Plotly chunk 仍为 4,703.69 kB，超过 3.5 MB 包体目标，未增加依赖或移除图表。
- C3：指定 pytest 47 项通过，完整 Playwright 43 项通过，编译与构建通过。完整命令和偏差见报告。

真实 run 只写入 `runtime_io/web_runs/`；`data/` 与 `.local_state/` 保持只读。

[M12 验收报告](assets/reviews/M12-report.md) · [M12 执行进度](assets/reviews/M12-progress.md) · [M12 截图](assets/step-m12/) · [M12 原文件备份](assets/baseline/step-m12-before/)

**M12 遗留**：Plotly chunk 仍 4.70MB；冷点击依赖 idle 预取后 346–418ms；包体风险记录。

[M13 验收报告](assets/reviews/M13-report.md) · [M13 执行进度](assets/reviews/M13-progress.md) · [M13 截图](assets/step-m13/) · [M13 原文件备份](assets/baseline/step-m13-before/)

[M14 验收报告](assets/reviews/M14-report.md) · [M14 执行进度](assets/reviews/M14-progress.md) · [M14 截图](assets/step-m14/) · [M14 原文件备份](assets/baseline/step-m14-before/)

M15 已归档 `run-real-factor-decay`，有效 IC 日分别为 198、194、189、179，h5 结果与 M13 一致。因子页新增第六张证据图。真实数据血缘共 7 个 run。全量 Python 在两处 QMT 测试收集时缺少 `xtquant`。

[M15 终验报告](assets/reviews/M15-report.md) · [M15 执行进度](assets/reviews/M15-progress.md) · [最终交付](FINAL.md)

**M14 收口与看盘扩展（已完成）**：30 标的组合瀑布按绝对贡献保留 Top8，其余聚合为“其他 22 只”，合计保持百分点对账。因子三组图例统一为低组/中组/高组。看盘 API 支持日/周/月，周线 61 根、月线 14 根，事件保留日线日期并对齐到聚合 bar。交付文档和 10 张最终截图已更新。

M14 时延期的 Web 数据导入已由 M19 补齐。策略草案待后续阶段。Plotly 4.70 MB 仍是已知包体风险。

**M13 真实多标的（已完成）**：按 2025-06-30 CSI300 权重降序确定性选取 30 只本地 qfq 标的，研究期间为 2025-07-01 至 2026-05-06。因子有效 IC 日 194、中位截面 30、IC 均值 0.010453、ICIR 0.037507，页面不显示整页样本不足。组合 NAV 10,242,197.31 元、收益 2.42197%、最大回撤 -6.72360%，账本差额 0、归因差额 -5.326e-9，期末实际持仓 11 只。C1 页面与 C2 回归/build/Playwright 均通过。

只读边界不变；标的按权重确定性选取，不按收益/IC 挑。Plotly `ResultContent` chunk 为 4,703.69 kB，作为已知性能风险保留。

[M7 验收报告](assets/reviews/M7-report.md) · [M7 执行进度](assets/reviews/M7-progress.md) · [M7 原文件备份](assets/baseline/step-m7-before/)

[M6 验收报告](assets/reviews/M6-report.md) · [M6 执行进度](assets/reviews/M6-progress.md) · [M6 原文件备份](assets/baseline/step-m6-before/)

[M5 验收报告](assets/reviews/M5-report.md) · [执行进度](assets/reviews/M5-progress.md) · [原文件备份](assets/baseline/step-m5-before/)

---

## 4. 已知坑

1. **PowerShell 显示中文会乱码**（`Get-Content` 用 GBK 解码 UTF-8）。文件本身是 UTF-8 时，`read` 工具/Python 看是正常的；**不要用 `Set-Content` 重写中文文件**。
2. Codex 的 503 是后端服务不可用，不是代码问题；新会话直接继续，不要重做设计。
3. M10 将 Plotly 移入按需分包，单个 Plotly 分包仍约 4.70 MB，首次进入相应页面有加载开销。
4. M10 基线已移除 Vite 模板残留，部署使用 `web/dist` 和工作台图标。
5. OOS 灰区待后续阶段处理。

---

## 5. 文件地图

```text
api/
  main.py, deps.py
  routers/health.py, runs.py, datasets.py
  services/run_store.py, run_context.py, view_models.py, figures.py
  schemas/run.py, view.py
web/
  src/components/AppShell.tsx, Shell.module.css
  src/pages/strategy/StrategyList.tsx
  src/pages/run/StrategyResult.tsx, Result.module.css
  src/app/api.ts, query.ts, router.tsx
  e2e/shell.spec.ts, strategy-result.spec.ts
docs/visual/
  03_方案...md, 06_执行上下文包.md
  prompts/02b_M2_策略结果页.md
  assets/reviews/M2-review-01.md, M2-review-02.md
  assets/step-m2/*.png
runtime_io/web_runs/run-full-demo/
```

---

## 6. 不要

- 不要重做 S1/S2/M2 已完成的部分。
- 研究层和 `view_models` 计算逻辑按硬约束保护。展示契约和测试更新按 [长期授权](AUTHORIZATION.md) 记录。
- 不要 `commit/stash/clean`；仓库基线是“脏”的，按 `07_工作区基线说明.md`。
- 不要把 PowerShell 显示的乱码当成文件损坏去重写。
- 不要为了截图通过而缩小 viewport 或隐藏问题。


**M16 原批次记录**：新增 Tushare 批量 raw/adj_factor、AkShare/BaoStock qfq 兜底、全量与增量、修复、断点、备份和原子替换。原批次的 AkShare smoke 遇到限流。后续真实增量和当前覆盖见 M16.2 与 M16.3。

原批次目标 Python 58 项通过，Playwright 全套 58 项通过，Vite 构建成功。

[M16 报告](assets/reviews/M16-report.md) · [M16 进度](assets/reviews/M16-progress.md) · [M16 阻塞](assets/reviews/M16-blocked.md) · [M16 截图](assets/step-m16/) · [M16 备份](assets/baseline/step-m16-before/)

**M16 遗留（以下为 M16.1 修复前记录）**：

- 恢复不是字节一致：当前 000001.SZ 37 列（多 `adjustment`），SHA `991b…`；备份 36 列，SHA `9e745…`。必须 copy backup → os.replace，不能重编码。
- 旧文件更新不得新增列；`adjustment` 只能新文件/显式 migration。
- `/data` local-daily 卡“截至 20261125”与实际末日 20261113 不符；覆盖矩阵仍显示 SYNTH_*；更新记录显示 20260506。
- AkShare `Push2RateLimitError`；需 BaoStock 或 Tushare 1 标的真实 smoke；全市场 5,757 不跑 CI。

**M16.1 历史记录**。恢复字节与原备份一致，验收时 `000001.SZ` 为 3,126 行、36 列、末日 `20261113`。BaoStock smoke 使用同截止日，新增 0 行，随后恢复指定备份。[M16.1 报告](assets/reviews/M16.1-report.md)

**M16.2 C0–C3 通过**。BaoStock 更新 `000001.SZ`、`000002.SZ`、`600000.SH` 至 `20261124`，每只新增 7 行，保留原有 36 列。其余 qfq 的文件清单、大小及修改时间一致。dry-run 确认 5,757 只，BaoStock 10 只临时副本平均 18.86 秒/只，串行外推约 30 小时。Tushare token 未配置，全市场尚未实跑。目标 Python 27 项、Playwright 58 项、构建通过。[M16.2 报告](assets/reviews/M16.2-report.md) · [执行进度](assets/reviews/M16.2-progress.md)

**M16.3 C0–C2 通过**。按 qfq 实际文件末日，`20261124` 覆盖 3/5,757（0.05%），`20261113` 有 5,483 只，更早 271 只。M16 局部验收通过，全市场待实测。全市场首轮预计小时–天级，日更建议 Tushare。当前环境未配置 token。[M16 报告](assets/reviews/M16-report.md) · [覆盖度进度](assets/reviews/M16.3-progress.md)

**M17 Tushare 增量 C0–C3**。已有 raw 的增量先按日期补齐本地历史因子，窗口从 raw 末日后一天开始。`000001.SZ` 实更窗口为 `20261114–20261125`，8/8 个交易日、0 错误。raw 新增 `adj_factor` 成为 37 列，qfq 保持 36 列，均为 3,134 行，末日 `20261125`。当前数据 API 显示最新日覆盖 1/5,757，状态 `partial`。目标 pytest 20 项通过，全量收集仍缺 `xtquant`。全市场真实发布待实测。[M17 验收报告](assets/reviews/M17-report.md) · [M17 执行进度](assets/reviews/M17-progress.md)

**M18 全市场加速**。复用 `45e01f…` 的 8 个真实交易日缓存，6 workers 续跑 26 分 36 秒，5,924/5,924 完成，167 只无 raw 跳过，0 失败。本轮发布 5,387 对 raw/qfq，最新日 `20261125` 覆盖 5,486/5,757（95.29%），271 只无目标日行情。已发布文件保持旧 qfq 列结构，因子变化仍重建。数据页默认跟踪池，显示独立跳过和失败。目标 pytest 23 项、Playwright 5 项，编译和构建通过。[M18 验收](assets/reviews/M18-report.md) · [M18 进度](assets/reviews/M18-progress.md)

---

## 7. FE-V3 图表体验收口（2026-11-30）

**结论**：策略与组合主图统一为 380px，净值轴 5 个显式刻度、回撤轴 3 个；窄屏（容器 <480px）自动切两列图例并降轴字号，390px 下刻度不重叠、图例不裁切；深色主题刻度/图例对比度 14.7:1；页面主图、组合主图、SPA 报告页与独立 HTML 报告统一 380。全量门禁绿：目标 pytest 140、Playwright 80、构建 0、`run_checks.ps1` exit 0。

### 7.1 改动文件（工作区当前哈希）

| 文件 | SHA-256 前 8 位 | 改动 |
| --- | --- | --- |
| `api/services/chart_theme.py` | `0607163F` | 新增 `result-primary` profile：380 高、边距 16/60/44/36、图例字号 12、显式 5/3 刻度 |
| `api/services/figures.py` | `CABADFD6` | `figure_json` / `empty_figure` 增加 keyword-only `profile` |
| `api/services/view_models.py` | `E1247BE9` | 策略主图接入 `profile='result-primary'` |
| `api/services/portfolio_view.py` | `03638645` | 组合主图接入同一 profile |
| `api/services/report_html.py` | `2B11836D` | 独立 HTML `.primary` 高度 360 → 380 |
| `web/src/pages/run/ResultContent.tsx` | `633B9263` | 容器 <480px 时两列图例（字号 10）、x 轴字号 10 |
| `web/src/pages/run/StrategyResult.tsx` | `2CE548CB` | 主图高度 420 → 380 |
| `web/src/pages/run/PortfolioResult.tsx` | `5F670B68` | 主图 420 → 380，并加 `fitContainer` |
| `web/src/pages/reports/Report.tsx` | `025AD608` | 报告主图 360 → 380 |
| `web/e2e/strategy-result.spec.ts` | `118AE00E` | 桌面 / 390 / 深色三条几何与对比度用例 |
| `web/e2e/portfolio-result.spec.ts` | `6B37CB3A` | 组合主图几何用例 |
| `web/e2e/report.spec.ts` | `2E121248` | 报告主图 380 与独立 HTML CSS 断言 |
| `web/e2e/release.spec.ts` | `4D45BA09` | 路由就绪等待 5s → 15s（并发排队，断言语义不变） |

### 7.2 验收数据

| 场景 | 高度 | 净值刻度 | 回撤刻度 | 净值绘图区 | x 最小间隙 | 图例行 |
| --- | --- | --- | --- | --- | --- | --- |
| 策略 1440 | 380 | 0.90 / 1.00 / 1.10 / 1.20 / 1.30 | 3 | 201 | 90 | 1 |
| 策略 390 | 380 | 同上 | 3 | 178 | 9 | 3 |
| 组合 1440 | 380 | 0.98 / 1.00 / 1.02 / 1.04 / 1.06 | 3 | 191 | 90 | 1 |
| 组合 390 | 380 | 同上 | 3 | 195 | 10 | 1 |
| 深色 1440 / 390 | 380 | 5 | 3 | 201 / 178 | — | 1 / 3 |

- 深色：`surface = rgb(17, 27, 42)`，刻度与图例文字 `rgb(230, 237, 247)`，对比度 **14.7:1**（门槛 4.5）。
- 报告：SPA 报告页主图 380，独立 HTML `.primary{height:380px}`，两处一致。

### 7.3 截图

[策略主图 1440](assets/step-fe-v3/strategy-primary-1440.png) · [策略主图 390](assets/step-fe-v3/strategy-primary-390.png) · [策略全页 390](assets/step-fe-v3/strategy-page-390.png) · [策略深色 1440](assets/step-fe-v3/strategy-dark-1440.png) · [策略深色 390](assets/step-fe-v3/strategy-dark-390.png) · [组合主图 1440](assets/step-fe-v3/portfolio-primary-1440.png) · [组合主图 390](assets/step-fe-v3/portfolio-primary-390.png) · [报告主图 1440](assets/step-fe-v3/report-primary-1440.png)

### 7.4 已知边界与遗留

- 375px 及更窄视口：两列图例会贴到裁剪界（390 余量 7px，375 约差 1px，360 更紧）。这是"两列 + 5 个中文标签 + 图例符号最小 30px"的物理限制；要覆盖需改信息结构（例如窄屏只留 3 个图例项）。
- `legend.itemwidth` 在 plotly.js 4.3 的 schema 里最小值是 30，无法靠缩符号腾空间。
- `/api/threads/*` 单次约 0.5s，2 workers 并发跑 18 个路由时会排队，`release.spec.ts` 因此把就绪等待上限提到 15s；根治需要视图缓存或减少重复加载。
- 全量 pytest 仍受 `xtquant` 缺失影响无法收集，按既有约定如实记录。

### 7.5 回滚

`api/`、`web/` 未纳入 git，本阶段未 commit，工作区当前状态即验收状态；回滚只能按文件用备份覆盖（备份仅在临时目录，未入库）。若后续要纳管，建议先补 `.gitignore` 规则，再对 `api/`、`web/` 整体单独提交一次。
---

## 8. 全链条审计与 P0 修复（2026-12-01）

**结论**：审计出 **8 条 P0、6 条 P1**；7 条 P0 已修复，第 8 条（复权未来锚点）完成检测、冻结与入口阻断，根治（PIT 重定价）待执行。六条 P1 已全部处置。最终门禁：目标 pytest **142**、全量 Playwright **80**、`run_checks.ps1` **exit 0**。

### 8.1 文档入口

- [全链条审计报告](AUDIT_全链条_20261130.md)：53 项独立重算、12 项跨层对账、P0/P1 清单
- [P0 修复记录](AUDIT_修复记录_20261130.md)
- [P0-1 处置](AUDIT_P0-1_处置_20261201.md)：冻结清单与逐笔证据
- [收口记录](AUDIT_收口_20261201.md)：A0/A/B/D/C1–C6 逐阶段证据
- [PIT 复权重定价方案](PLAN_PIT复权重定价_20261201.md)：根治路径

### 8.2 冻结运行（不得引用收益/成本/可交易性结论）

| 运行 | 有疑 / 总成交 | 归档标记 |
| --- | ---: | --- |
| `run-real-portfolio-30` | 920 / 994 | `baseline.integrity.status = BLOCKED` |
| `run-factor-strategy` | 333 / 337 | 同上 |
| `run-real-portfolio` | 39 / 43 | 同上 |

三条运行的结果页与离线报告会显示「因子可得时点未证明，本运行的收益/成本/可交易性结论不可引用」徽章；1440 与 390 两个视口均已截图（`assets/step-fe-v3/blocked-run-1440.png`、`-390.png`），窄屏下徽章换行、页面无横溢。

### 8.3 已修复的 7 条 P0

滑点成本三处对齐（P0-5）· 均值回归统一窗口（P0-7）· Amihud 千元归一为元（P0-6）· 超额标签端点对齐（P0-4）· 策略代理持仓改为「名义现金（代理模型）」+ 归一化仓位（P0-2）· 换手 KPI 样本数改用窗口（P0-8）· 质量动量无可用时点证明即拒绝运行（P0-3）。

### 8.4 未完成

**PIT 重定价与重刊**是唯一能让三条冻结运行重新可引用的路径，尚未执行；按 [PIT 方案](PLAN_PIT复权重定价_20261201.md) 推进（信号用 as-of 可见因子、成交用当日 raw、公司行为进账本）。

### 8.5 复验与启动

- 门禁：`pwsh -NoProfile -File scripts/run_checks.ps1`（目标 pytest + build + 全套 Playwright）
- 启动：双击 `启动工作台.cmd`（自动起服务并开浏览器），`停止工作台.cmd` 关闭；细节见 `scripts/start_workbench.ps1`
---

## 9. R1.0 交付（2026-12-02）

**结论**：可作为 **Windows 本地单用户版**交付。空目录首启、备份/恢复/升级、交付门禁均已实测通过。

### 9.1 产物

| 项 | 值 |
| --- | --- |
| 绿色包 | `release/workbench-1.0.0.zip`（3,828,497 B，251 个条目） |
| 目录 | `release/workbench-1.0.0/`（251 文件 / 12.3 MB） |
| 清单 | `MANIFEST.sha256`（250 项） |
| 版本 | `VERSION` = `1.0.0`（`/api/health` 的 API 版本仍为 `0.1.0`） |

### 9.2 交付判据

| # | 项 | 结果 |
| --- | --- | --- |
| D1 | 可打包 | `scripts/package_release.ps1 -Zip`，解压逐文件核对一致 |
| D2 | 可首启 | 空目录解压 → 双击启动 → 无行情时提示并生成 5 条演示 → `/api/health` 200、`runs=5` |
| D3 | 备份/恢复/升级 | 备份 22 文件、恢复校验 23 项哈希、同版本换包后 runs 5 → 5 |
| D4 | 文档 | `README.md`（三步上手 + 四条边界）、`docs/使用手册.md`、`docs/升级手册.md`、`RELEASE-NOTES.md` |
| D5 | 交付门禁 | `scripts/release_check.ps1` 全 PASS、`exit=0`；源码门禁 142 pytest / 80 Playwright |
| D6 | 边界 | README 首屏明写：三条运行不可引用、30 标的、无鉴权、无 Docker |

### 9.3 残余风险与未包含

- **残余风险**：包内"依赖不足时自动安装"未在无预装依赖的机器上实测（需可用包源）。
- **未包含**：PIT 复权重定价与重刊（R2.0）；三条冻结运行仍不可引用。

## 10. R2.0 PIT 重定价与 1.1.0

三条本地运行于 2026-12-02 重刊，分别为 `run-real-portfolio-30-pit`、`run-factor-strategy-pit` 和 `run-real-portfolio-pit`。v1 保留冻结状态，新增的 `baseline.integrity.superseded_by` 指向相应 v2。

信号使用当日可见的因子跳变，成交和估值使用 raw。权益以先前共同观测日收盘持仓为基数，在覆盖除权日的下一共同观测日开盘前过账。30 标的趋势组合在 2025-09-09 入账 1,834.00 元，实际除权日为 2025-09-05。

PIT 回归 76 项通过。演示组合的历史归档、改前重放和改后重放按规定归一化后 SHA-256 一致。源码门禁 142 项 pytest 和 80 项 Playwright 通过，五阶段退出码均为 0。交付检查 9 项通过，离线报告渲染 5 张图。1.1.0 绿色包包含 257 个文件，其中 256 个文件有 SHA-256 清单项，ZIP 大小为 4,313,681 字节。真实行情及运行归档通过本地备份恢复。

当日因子可见性采用公告日期与本地日频因子作为证据，应用范围为固定样本的离线研究。新订单沿用整手约束，送转整数零股保留在持仓中，不足一股的尾数记录后舍弃。未归因跳变只进入信号。

12 月 2 日 18:00 的独立行情调度更新了 raw 和 qfq 目录。次日以当时磁盘行情只读重放，三条 v2 的研究窗口输入指纹、PIT 信号指纹、账本、持仓、订单、成交及指标均与发布版一致。

[重定价报告](../PIT_REPRICING_REPORT.md) · [冻结处置](../AUDIT_P0-1_处置_20261201.md) · [使用手册](../使用手册.md) · [发布说明](../../RELEASE-NOTES.md)

**1.1.1（2026-12-03）**：修复 `tools/verify_archive_drift.py` 对 `_prepare` 的解包崩溃（此前在 1.1.0 包内必崩）；刷新三条 v1 的 `artifacts.json` 中 `result.json` 的 SHA-256（旧值留在 `previous_sha256`，metrics 未变）；把「严格 PIT 可得性缺证」写入 README、使用手册与发布说明。ZIP 4,314,236 字节、257 文件、256 条清单；`release_check` 9 项 PASS，`run_checks` 五段退出码 0。

## 11. 1.1.2 视觉整改与签收

P0 5/5、P1 9/9。沿用 1.1.1 规则，客观指标通过率由 81.8% 升至 95.3%，美观达到 10 分的状态由 133/234 升至 211/234。6 份 A4 PDF 共 32 张图，裁切 0。89 个页面状态横溢 0，图例遮挡 0。

2026-12-04 独立门禁两次均为 pytest 142 passed。Playwright 第一次 79 passed、1 failed、exit 1，第二次 80 passed、exit 0。两次临时运行目录均为 17 条，68 个归档文件和源目录哈希一致。策略列表与因子衰减路由重跑通过。第一次的焦点失败在第二次及同状态定向 10 次均未复现，具体触发条件待确认。316 张历史截图还原后哈希差异为 0。

重打包后的 `workbench-1.1.2.zip` 为 4,319,837 字节，含 258 个文件和 257 条清单记录。`release_check.ps1` 9 项 PASS，退出码 0，内置源码回归为 pytest 142 passed、Playwright 80 passed。

[视觉规范](../VISUAL_LANGUAGE.md) · [逐图测量与门禁归因](../VISUAL_QA_AFTER_20261203.md) · [发布说明](../../RELEASE-NOTES.md)

## 12. 1.1.3 抽屉焦点与门禁

策略明细打开抽屉时记录页内行号。关闭后在下一动画帧查找当前标签面板的对应行，目标缺失时聚焦首行。溯源抽屉沿用触发元素。v3 首次定向测试 80 项通过。启用新版门禁配置后定向复跑 79 项通过、1 项失败，失败发生在按空格后抽屉仍打开，焦点恢复断言未执行。

旧门禁日志记录 Vite 端口 5173 在浏览器测试中途拒绝连接，同期 API 仍返回 200。旧日志未记录 Vite 的退出原因。新版门禁先检查 5173 的监听状态，由脚本启动 Vite、核实本轮 API 的代理目标，并在退出时清理该进程。2026-12-05 连续三轮均退出 0，每轮 pytest 142 项、Playwright 80 项通过，预检均显示端口空闲、等待 0.0 秒。

`workbench-1.1.3.zip` 为 4,321,508 字节，含 258 个文件、257 条 SHA-256 清单记录。`release_check.ps1` 9 项 PASS，退出码 0，内置源码门禁通过 142 项 pytest 和 80 项 Playwright。316 张历史截图还原后哈希差异为 0，既有测试断言保持原样。

## 13. 公开发布

1.1.3 公开候选版从 GitHub `main` 的 `8856e82` 建立。源码使用可复现的研究工作台、离线夹具与部署脚本。既有公开作品证据、许可证和旧文档继续保留。

私有行情、运行归档、券商文档、实盘配置、未公开证据和本地验收截图留在本地。公开候选版需要完成历史审计、源码验证和发布验收。
