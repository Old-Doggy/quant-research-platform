# 图表窄屏和发布复核

基线为 96a4558。390px 下归因瀑布图仍使用 760px 绘区，尾部需横滑。Windows 全量门禁曾在作品页等待标题时超时，截图随后显示标题与目录加载状态。作品路由依赖约 4.7 MB 图表模块。可在浏览器暂缓该模块加载，检查首屏是否因此受阻。

| 步骤 | 目标与文件 | 验收 | 回滚 |
| --- | --- | --- | --- |
| 40 | 记录窄屏与加载基线，本文件 | git diff --check | git revert 计划提交 |
| 41 | 根据容器宽度自适应全部归因分类，ResultContent.tsx 与 Result.module.css | npm run build，320/390/1440px 实图与原用例 | git revert 窄屏提交 |
| 42 | 让独立 HTML 报告使用容器宽度，report_html.py | pytest tests/test_report_html.py，离线实图与 A4 | git revert 报告提交 |
| 43 | 独立加载作品图表，Showcase.tsx | 延迟图表模块的浏览器复现，作品路由既有用例 | git revert 加载提交 |
| 44 | 复核筛选、读数、颜色与交互，检查跨档位尺寸 | 浏览器验收脚本，必要时更正定位到的缺陷 | git revert 对应修复 |
| 45 | 跑全量 Python 和真实及合成数据门禁 | pytest tests、run_checks.ps1 -Fixture、release_check.ps1 | 依据日志定位变更 |
| 46 | 重打包、核对历史截图哈希与公开增量 | package_release.ps1 -Zip，路径与密钥扫描 | 使用上一版 ZIP |
| 47 | 快进推送并观察双矩阵，保留实图 | git push --dry-run，GitHub Actions | 以新增提交回退 |
