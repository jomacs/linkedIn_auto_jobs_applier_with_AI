# design/ — 设计文档索引

> 事实源按此优先级：**代码 > `markdown/design/` 下的现行文档 > `markdown/design/legacy/` 历史文档**。
> 最后更新：2026-12-20。当前工作分支 `fix/upload-coverletter`（`29d48d8`）。

## 现行设计文档（请读）

| 文档 | 内容 |
|---|---|
| [`../README.md`](../README.md) | 交接入口：当前状态、运行方式、坑、下一步 |
| [`architecture.md`](architecture.md) | 当前架构总览、模块职责、数据流、配置/产物 |
| [`jobsdb-apply-pipeline.md`](jobsdb-apply-pipeline.md) | JobsDB 登录/搜索/投递/答题/cover letter 全流程，含真实 DOM 选择器与已踩的坑 |
| [`environment-and-runtime.md`](environment-and-runtime.md) | Windows / WSL 环境、依赖、代理、日志、分支合并冲突清单 |
| [`../2026-12-12-fix-upload-coverletter.md`](../2026-12-12-fix-upload-coverletter.md) | 最近一轮修复的阶段总结（JobsDB 投递链路 + cover letter） |

## 历史文档（只读参考）

原 `task-markdown/` 下 19 份旧文档，**原文未改**，只在每份文件顶部加了状态横幅，已迁入 [`legacy/`](legacy/README.md)。
它们记录的是设计过程，**不要当作当前实现的描述**；与代码冲突时以代码和上面的现行文档为准。

- 2025-09 ~ 2025-11 的架构/集成/登录/Cookie/选择器/AI 工作流文档
- 2026-03 的 JobsDB 功能升级计划（翻页、每日上限、AI 链路等；部分已实现）
- 2025-11-06 的 `VPN-proxy-setting.md`（WSL / Windows 代理指南，仍可作环境参考）

完整列表与一句话状态见 [`legacy/README.md`](legacy/README.md)。
