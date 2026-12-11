# 1.1.4 PIT 替代归档与发布验收

三个旧前复权组合继续按原始归档展示，保留不可引用标记。结果页在本地核验替代归档的完整性、raw 价格、共同观测日、标的集合和策略后提供入口。离线 HTML 保留替代归档编号。缺失或校验失败的替代归档显示警告。

| 冻结归档 | 已核验替代归档 | 原始前复权输入复核 |
| --- | --- | --- |
| `run-real-portfolio-30` | `run-real-portfolio-30-pit` | 本地备份的组合指纹和研究清单数据指纹均一致 |
| `run-factor-strategy` | `run-factor-strategy-pit` | 与前一条共用已核验的输入快照 |
| `run-real-portfolio` | `run-real-portfolio-pit` | 比对 90 组本地备份候选，尚缺两套指纹同时匹配的原始输入 |

恢复的原始输入仅用于本地历史复核。可引用范围仍以 PIT 替代归档的固定样本和日频公告日近似为准。

| 验收 | 实测 |
| --- | --- |
| 合成门禁 | pytest 142 passed、Playwright 44 passed、exit 0 |
| 真实数据门禁及 `release_check.ps1` | pytest 142 passed、Playwright 80 passed，包清单、装包路由及离线图均通过 |
| 全量 Python | 1,244 passed，3 项环境跳过 |
| 专项浏览器检查 | 390 px、1440 px 各验 3 条替代链接，全部目标返回 200，横溢 0 |
| ZIP | 3,845,936 字节，252 个文件，清单 251 项全匹配 |
| 私有归档和历史截图 | 归档 68/68、截图 190/190，SHA-256 一致 |
