# 前端 lint 与公开发布标签验收

基线 385b186。Oxlint 有 738 个警告，其中 720 个来自随包分发的第三方压缩脚本。其余来自应用源码和一条测试夹具。公开 1.1.3 标签当前指向 e197e60，私有标签指向 845743d。

| 步骤 | 目标及文件 | 验收 | 回滚 |
| --- | --- | --- | --- |
| 49 | 记录基线与验收方式，本文件 | git diff --check | git revert |
| 50 | 只排除第三方压缩文件，修正 e2e 夹具声明 | npm run lint，数据导入用例 | git revert |
| 51 | 提取导航常量和快捷键，AppShell、CommandPalette 与路由分步迁移 | npm run build，导航及无障碍用例 | 逆序 git revert |
| 52 | 日期和时间范围在页面初始化或输入时记录，Overview、RunLibrary | npm run build，总控台及运行列表用例 | git revert |
| 53 | 拆出研究线标签、路径及金额格式工具，逐一更新调用方 | npm run build，研究线及报告用例 | 逆序 git revert |
| 54 | 迁移数据请求与记录格式，处理 TanStack Table 的编译器提示 | npm run lint，数据、表格和报告用例 | 逆序 git revert |
| 55 | 在事件中保存抽屉焦点目标，通过 state 传到 Drawer | 无障碍定向反复及真实数据门禁 | git revert |
| 56 | 全量测试、零警告检查与重新打包 | pytest tests、release_check.ps1、npm run lint -- --deny-warnings | 依据日志回退对应最小提交 |
| 57 | 快进推送并确认 Actions 双矩阵 | git push --dry-run，GitHub Actions | 新增回退提交 |
| 58 | 将公开 1.1.3 标签指向已验收提交并核对私有标签 | git ls-remote、标签 Actions | 用原标签对象恢复 |
