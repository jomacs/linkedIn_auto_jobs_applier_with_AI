# 历史文档（只读参考）

> 2026-12-20 从项目根 `task-markdown/`（以及其 `finished/`）整体迁入；**原文未改**，仅在每份文件顶部加了状态横幅。
> ⚠️ 这些文档记录的是设计过程，**不代表当前实现**。当前事实源见：
> - [`../../README.md`](../../README.md)（交接入口）
> - [`../architecture.md`](../architecture.md)（当前架构）
> - [`../jobsdb-apply-pipeline.md`](../jobsdb-apply-pipeline.md)（JobsDB 实际流程）
> - [`../environment-and-runtime.md`](../environment-and-runtime.md)（环境/合并注意）

## 根目录迁入（原 task-markdown/）

| 文件 | 日期 | 一句话状态 |
|---|---|---|
| `Project-Overview.md` | 2025-09-06 | 早期 AIHawk 架构总览；已过时（`data_folder/` 等路径早就不对） |
| `Project-Recall-and-Status-CN.md` | 2025-11-03 | 2025-11 状态梳理；已被本次交接文档取代 |
| `AI-System-Analysis-and-Simplification.md` | 2025-11-09 | AI 决策链简化分析；部分已实现为 `SimplifedGPT` |
| `JobsDB-Analysis-and-Strategy-CN.md` | 2025-11-07 | JobsDB 可行性分析；历史 |
| `JobsDB-Code-Implementation-Guide-CN.md` | 2025-11-07 | JobsDB 实现指南；历史，代码已演进 |
| `JobsDB-Login-Detection-Analysis-CN.md` | 2025-11-07 | 登录检测方案分析；现行实现见 `jobsdb-apply-pipeline.md` |
| `Jobsdb-form-answering.md` | 2025-11-09 | 雇主问题页 DOM 观察；现行实现是 `capture_*` 系列 |
| `fetch_cover_letter.md` | 2025-11-08 | 旧 cover letter 抓取/上传草稿；已被 `_upload_file` 取代 |
| `Global-Logging-System-Implementation-Guide.md` | 2025-11-15 | 全局日志系统设计；`logbase.py` 已实现，轮转日志在 `main.py` |
| `JobsDB-Feature-Analysis-and-Upgrade-Plan.md` | 2026-03-23 | 翻页/每日上限/AI 链路升级计划；翻页已实现（`next_card_page.py`），其余部分未做 |
| `VPN-proxy-setting.md` | 2025-11-06 | WSL/Windows 代理设置指南；仍可作环境参考 |

## 原 task-markdown/finished/（已收尾的历史设计）

| 文件 | 日期 | 一句话状态 |
|---|---|---|
| `AI-decision-workflow-updated.md` | 2025-09-06 | 旧版 AI 决策工作流 |
| `Cookie-Login-Analysis.md` | 2025-09-11 | Cookie 登录分析；2025-12 实测失败（设备指纹） |
| `Implementation-Status.md` | 2025-09-08 | 旧实现状态快照；已过时 |
| `JobsDB-Authentication-Analysis.md` | 2025-09-11 | JobsDB 认证方案分析 |
| `JobsDB-Integration-Plan.md` | 2025-09-08 | 早期集成计划 |
| `JobsDB_CSS_Selector_Configuration_Guide.md` | 2025-09-08 | 旧 CSS 选择器说明；站点已改版 |
| `Linkedin-Web-Scraping.md` | 2025-09-06 | 旧 LinkedIn 抓取笔记；选择器已失效 |
| `restructure.md` | 2025-11-03 | 代码结构重组方案；已执行（`src/{base,jobsdb,linkedin,utils,logging}`） |

## 迁移规则

- 内容不修改；如需更新，请把新结论写进现行设计文档。
- 不要再往这里新增文档；新文档按 `markdown/README.md` 第 8 节的约定放。
- 废弃文档只由用户手动移入（`markdown/design/deprecate/`），不要自动清理。
