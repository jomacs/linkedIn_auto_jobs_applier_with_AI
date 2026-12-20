# 设计索引

1. [运行与配置](../README.md)
2. [V1 数据流、模块边界与提交保护](v1.md)
3. [本轮验证与局限](../v1-checks.md)

## 合并前参考资料

以下三篇保留当时的实现和问题定位记录。分支状态、命令、模型及提交条件以 V1 为准。

- [旧版架构和配置](architecture.md)
- [JobsDB 页面选择器与实测记录](jobsdb-apply-pipeline.md)
- [Windows、WSL 和原冲突清单](environment-and-runtime.md)
- [12 月 12 日修复记录](../2026-12-12-fix-upload-coverletter.md)

## 历史文档（只读参考）

原 `task-markdown/` 下 19 份旧文档，**原文未改**，只在每份文件顶部加了状态横幅，已迁入 [`legacy/`](legacy/README.md)。
它们记录的是设计过程，**不要当作当前实现的描述**；与代码冲突时以代码和V1 文档为准。

- 2025-09 ~ 2025-11 的架构/集成/登录/Cookie/选择器/AI 工作流文档
- 2026-03 的 JobsDB 功能升级计划（翻页、每日上限、AI 链路等；部分已实现）
- 2025-11-06 的 `VPN-proxy-setting.md`（WSL / Windows 代理指南，仍可作环境参考）

完整列表与一句话状态见 [`legacy/README.md`](legacy/README.md)。
