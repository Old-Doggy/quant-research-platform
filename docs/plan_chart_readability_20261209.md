# 图表易读性复核计划

基线为 0a8c170。逐张查看了 30 种 Web 图表的桌面、窄屏和深色截图，并对照 BreadthLab 的图轴留白、分组间距和对齐数值列。问题集中在组合归因、暴露和散点，作品成本也有两个情景同色的问题。修改限于呈现与交互，沿用归档中的数值。

| 步骤 | 目标与文件 | 验收 | 回滚 |
| --- | --- | --- | --- |
| 1 | 记录复核范围和基线，本文件 | git diff --check | git revert 计划提交 |
| 2 | 给归因柱留出间距并标明贡献单位，portfolio_view.py | pytest tests/test_portfolio_view.py | git revert 归因提交 |
| 3 | 降低现金底色的视觉权重，按顺序呈现持仓图例，portfolio_view.py | pytest tests/test_portfolio_view.py，390px 图例检查 | git revert 暴露提交 |
| 4 | 读数排列与动效，ResultContent.tsx、Result.module.css | npm run build，320/390/1440px 归因实图 | git revert 读数提交 |
| 5 | 完善散点的权重分组与键盘读数，ResultContent.tsx、Result.module.css | 浏览器验证选择、重合点及键盘操作 | git revert 散点提交 |
| 6 | 核对作品成本情景及直接标注，showcase_figures.py | pytest tests/test_showcase_api.py，桌面及移动实图 | git revert 作品提交 |
| 7 | 复核三种报告的在线、离线和 A4 版式 | pytest tests/test_report_html.py，浏览器打印与对照图 | git revert 对应版式提交 |
| 8 | 全量门禁及截图完整性验证 | run_checks.ps1、pytest tests、截图 SHA-256 | 依据日志定位对应提交 |
| 9 | 汇总实际结果并审核公开分支增量 | git diff --check，公开路径与文件扫描 | git revert 对应提交 |
