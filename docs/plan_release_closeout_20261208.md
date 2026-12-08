# 发布验收收尾计划

基线为公开提交 d81978b。完整 pytest 有 15 条失败，其中公开曲线读取回归可用仓库已有的聚合曲线重现，其余依赖未公开的研究证据或注册表。Windows 已记录 Vite 进程中途退出及一次空格未关闭抽屉，后一次独立门禁通过。

| 步骤 | 目标与文件 | 验收 | 回滚 |
| --- | --- | --- | --- |
| 1 | 记录复验范围与基线 | git diff --check | revert 本计划提交 |
| 2 | 恢复已公开聚合曲线读取，local_project_curves.py | pytest 的曲线与 Streamlit 作品用例 | revert 曲线提交 |
| 3 | 用已有合成摘要和示例数据复验公开产物索引 | pytest test_bilingual_portfolio.py | revert 输入适配 |
| 4 | 为私有结果解析和脱敏适配器提供隔离的合成产物 | pytest test_portfolio_app.py test_research_artifacts.py | revert 夹具提交 |
| 5 | 为注册表读写契约生成合成输入 | pytest test_factor_catalog.py test_strategy_registry.py | revert 注册表夹具提交 |
| 6 | Windows 发布门禁验证实际交付构建，保留开发调试入口 | run_checks.ps1 -Fixture 及真实数据门禁 | revert 门禁提交 |
| 7 | 用事件探针复验键盘关闭与聚焦回归 | accessibility.spec.ts 20 次重复 | revert 有证据支持的焦点提交 |
| 8 | 运行完整 pytest，核对 CI 所需夹具 | pytest tests、GitHub Actions | revert 引入失败的最小提交 |
| 9 | 重打包、核对历史截图与公开历史，快进发布 | package_release.ps1 -Zip、release_check.ps1、远端 SHA 和双矩阵 | revert 发布提交后重验 |
