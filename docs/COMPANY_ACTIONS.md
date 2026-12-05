# R2.0-A 公司行为账本

本账本为三条冻结运行的 PIT 重定价准备公司行为输入。三条归档现有的冻结结论继续有效。

## 数据与范围

唯一上游为 Tushare 的 dividend 接口。每只标的以 ts_code 请求历史，按归档的研究区间筛选 ex_date，只收录 div_proc 为「实施」的记录。完整字段一致的重复记录合并。同一标的同一天有不同记录时保留各条，交叉校验仍以跳变日计数。

| 归档 | 区间（含端点） | 标的数 |
| --- | --- | ---: |
| run-real-portfolio-30 | 2025-07-01 至 2026-05-06 | 30 |
| run-factor-strategy | 2025-07-01 至 2026-05-06 | 30 |
| run-real-portfolio | 2023-01-03 至 2024-02-26 | 4 |

去重后共 32 只，其中 600000.SH 与 600036.SH 各覆盖两个不连续区间。区间间隙不计入事件和跳变统计。empty 表示接口成功响应且所属区间无已实施事件。

## 字段

| 字段 | 来源与含义 |
| --- | --- |
| ts_code、div_proc | Tushare 标的代码与实施状态 |
| ann_date、record_date、ex_date、pay_date | Tushare 公告日、登记日、除权除息日、派息日。日期统一为 YYYY-MM-DD，缺失的可选日期保留 null，ex_date 必填 |
| cash_div_tax、stk_div | 源现金分红及送转比例，要求有限且非负。cash_div_tax 为税前口径。具体到账现金、税费与股份处理留给后续重定价 |
| base_share | 源分配基准股本，保留源单位，缺失时为 null |
| factor_first_seen | 本地 raw 在对应除权日确有因子跳变时，取跳变后因子值首次出现在该标的 raw 的交易日。源表目前缺供应商公布时点 |
| available_at | 按下述规则计算的最早可见交易日标签。无法确定时为 null |
| approximation | ann_date 缺失且已有 factor_first_seen 时写入 factor_first_seen |

## PIT 可见性

available_at 取三者最晚日：ex_date、ann_date 之后第一个交易日、factor_first_seen 之后第一个交易日。ann_date 缺失时以 factor_first_seen 代入。日期加一使用项目已有 SSE 日历取数路径（Tushare trade_cal），通过 SessionCalendar 校验并将会话表存入索引。已知因子观察日不在交易日历、缺少匹配的 raw 跳变或后续交易日无法确认时，available_at 为 null。查询传 as_of 时会排除这些记录。

factor_first_seen 是当前 raw 文件内最早的交易日证据。历史文件可能经历补录或修订，仍需按输入版本保存证据。现金分红和送转以公司行为发生日入账的时点由下一阶段定义。

## 落盘与复跑

- runtime_io/corporate_actions/<dataset_id>/index.json 保存数据集 ID、查询时间、覆盖区间、每只标的请求字段、状态、行数、payload SHA-256、凭据来源类型和交叉校验报告。calendar_request 和 calendar_sessions 保留交易日历请求范围及实际会话。
- 每只成功查询的标的保存 <symbol>.json，含 events 和 factor_change_dates。空事件列表仍有独立 payload。lock 为并发写入互斥文件。文件原子替换，索引逐只更新，重跑校验已有 payload 的 SHA-256 并续拉缺失项。
- 完成的相同范围普通重跑保持索引和 payload 原字节。--force 重新请求同范围数据，供显式刷新。换标的或窗口请用新的 dataset_id。
- token 缺失、拒绝、配额、网络、源字段或必要覆盖异常均报告 unavailable，停止后续请求。未请求的标的记录 not_attempted_after_stop。错误体不入盘。凭据来源类型为 env、file 或 default。
- 写入完成后匹配率低于 80% 返回非零。没有因子跳变时匹配率为 null。比较采用 raw 原值，连小幅跳变也入报告。同日有事件但无跳变时列入 unsupported_events，供复核。

    python -B tools/fetch_corporate_actions.py --dataset-id frozen-runs-v1 --dry-run
    python -B tools/fetch_corporate_actions.py --dataset-id frozen-runs-v1

## 本次数据核验

32 只中 29 只为 ok，共 45 条事件，均有可得日。3 只为 empty（000725.SZ、600276.SH、688981.SH），0 只 unavailable。raw 49 个跳变日中 45 个与事件的除权日一致，匹配率 91.84%。有事件而因子未变 0 条。4 个未解释跳变同在 2023-06-01，幅度较小，成因尚未验证。

| 标的 | 日期 | 前值 | 后值 |
| --- | --- | ---: | ---: |
| 000001.SZ | 2023-06-01 | 113.9362 | 113.936 |
| 000002.SZ | 2023-06-01 | 172.8236 | 172.824 |
| 600000.SH | 2023-06-01 | 14.8643 | 14.865 |
| 600036.SH | 2023-06-01 | 5.4146 | 5.415 |

## 下一阶段输入

用 load_ledger(dataset_id) 对照 index 校验 payload，检查数据集状态与每只标的的覆盖。events_between(..., as_of=决策日) 按账本的 available_at 查询当日已有完整证明的事件。重放时使用 ts_code、record_date、ex_date、pay_date、cash_div_tax、stk_div、base_share 作为公司行为和权益输入，用 ann_date、factor_first_seen、available_at、approximation、日历与 payload SHA-256 跟踪证据。

## R2.0-B1c PIT 信号复权

按标的将 raw 行情按交易日升序排列，连续两条行情的 adj_factor 原值不同就生成一个乘数。每个跳变都参与构造，包括幅度很小的跳变。

```text
k_j = adj_factor(上一条 raw 行情) / adj_factor(day_j)
qfq_T(t) = raw_close(t) × Π{k_j | day_j > t, signal_visible_at_j ≤ T}，t ≤ T
```

全跳变构造校验使用同一份 raw 全历史，以该标的自身最后一条行情的 adj_factor 为分母，比较 `raw_close(t) × adj_factor(t) / adj_factor(last)`，最大相对误差限为 1e-12。49 条分类统计只覆盖账本声明的研究区间，全历史的乘数用于序列校验。

| 时间戳 | 取值与用途 |
| --- | --- |
| `signal_visible_at` | 公告日。缺公告时取跳变后因子值在 raw 首次出现的交易日，标记 `approximation=factor_first_seen`。未归因跳变取跳变当日。用于构造当日信号的价格序列 |
| `event_effective_at` | 账本除权日 `ex_date`，用于 B2 权益处理。未归因跳变无对应事件，也无此日期 |
| `proof_available_at` | 沿用账本 `available_at`，取除权日、公告后首个交易日、因子首见后首个交易日的最大值。公告缺失沿用账本的替代规则。用于完整性审计 |

同一 raw 交易日对应多条账本记录时，合计每股现金分红与送转比例。该跳变的乘数在这些记录均可见后纳入信号。已有公告而尚未除权的跳变，会按同一个乘数缩放决策日前缀的所有收盘价，区间收益率保持一致。这项验证针对收益率。除权前的乘数仍来自后来观察到的 raw 因子跳变，使用绝对价格水平的信号需另行核验。

### 用价格空间校验现金分红

`implied_cash = P_prev × [1 − (1 + stk_div) × k_j]`。送转改变每股价格，直接用 `P_prev × (1 − k_j)` 会把这部分也计入隐含现金。无送转时两式相同。现金偏差是 `|implied_cash − cash_div_tax|`，单位为元/送转前股。价格空间的阈值对应现金偏差，可覆盖供应商因子存储精度与每股价格取整差异。

| 归类 | 条件 |
| --- | --- |
| `explained` | 有同一交易日的账本事件，现金偏差 ≤ 0.02 元 |
| `explained_rounding` | 有同一交易日的账本事件，现金偏差在 (0.02, 0.10] 元 |
| `unattributed` | 无同一交易日的账本事件，保留跳变乘数和明细 |
| `unexplained` | 有同一交易日的账本事件，现金偏差 > 0.10 元，审计失败 |

分类不改动原始乘数。2025-07-03 的 002371.SZ（送转比例 0.35）和 2025-07-29 的 002594.SZ（送转比例 2）现金偏差分别为 0.003652615604 元、0.004762881361 元。用 `python -B tools/audit_factor_events.py` 复跑。32 只在账本窗口内共 49 个跳变，依次归为 44、1、4、0。全历史构造最大相对误差为 8.881784197001252e-16，出现在 002371.SZ 的 2014-03-04。

### B2 接入约定

- 按标的将交易日索引的 raw `close`、`adj_factor` 和已校验账本事件传给 `event_factors(raw_frame, events)`。用 `adjust_asof(raw_close, jumps, asof)` 取得截至决策日的浮点 `pandas.Series`，保留日期索引。单次上界为 O(N + J log N)，N 为输入行情条数，J 为跳变数。成交继续使用 raw 报价，完整性审计使用 `proof_available_at`。
- 建议权益按登记日持股与公告比例计算，除权处理按 `event_effective_at`。账本保留整股和不足一手的整数零股，`lot_size` 用于订单约束。仅不足一股的尾数按有凭据的登记结算规则处理，现金补偿须有结算依据。002371.SZ 持有 100 股时理论新增 35 股，002594.SZ 同样持仓理论新增 200 股。
- `unattributed` 从跳变当日纳入信号并记录审计明细，无现金或股份分录。账本覆盖窗口内的 4 条均为 2023-06-01，乘数分别为 000001.SZ 的 1.0000017553714364、000002.SZ 的 0.9999976855066425、600000.SH 的 0.9999529095190044、600036.SH 的 0.9999261311172669。
