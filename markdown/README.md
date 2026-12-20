# 项目交接入口 — linkedIn_auto_jobs_applier_with_AI

> 最后更新：2026-12-20 ｜ 写给下一位接手者（AI 或人），无对话上下文也能接上。
> 先读本文件，再按「推荐阅读顺序」读设计文档，约 10 分钟即可接手。

## 1. 这是什么

基于 Selenium + LLM 的求职自动投递工具。
GitHub: <https://github.com/QI-Joe/linkedIn_auto_jobs_applier_with_AI>（衍生自 feder-cr/LinkedIn_AIHawk）。

- 平台：**JobsDB**（香港 SEEK 系）、**LinkedIn**
- 入口：`python main.py --platform jobsdb|linkedin`
- LLM：目前用 xAI（`grok-3-mini`）+ OpenAI（`gpt-4o-mini`）；已写好 DeepSeek / OpenRouter 适配器 `src/utils/llm_providers.py`，但**尚未接入主流程**。
- 目标：快速投递香港的 AI / 软件岗位。第一阶段（JobsDB 自动投递）已真实跑通；后续计划是「按公司定制简历 / cover letter」的子流程。

## 2. 当前状态（一句话版）

- ✅ **JobsDB 真实端到端已验证可用**（2026-12-12 实测：搜索 → AI 评分 → 上传简历/cover letter → 答雇主问题 → Review → 提交成功；日志记录 58 条岗位、22 条 `applied=true`）。
- ⚠️ **LinkedIn 尚未恢复**：本分支的选择器是旧版，全部失效；`origin/main` 有较新抓取流程但未合并、未验证。
- ⚠️ **双平台只在 Windows 验证过**：cover letter 导出 PDF 走 Word COM / pywin32，仅 Windows；WSL Ubuntu 可访问本目录但环境未搭好。
- ⚠️ **分支未合并**：当前工作分支 `fix/upload-coverletter` 基于旧 `e598b44`；`origin/main` 已到 `1bf9301`（多了 `prepare_jobs.py` + `src/preparation/*` 新「本地准备流程」）。合并见第 6 节。

### 分支拓扑（2026-12-20 用 `git branch -a -vv` 核对）

| 分支 | 位置 | 说明 |
|---|---|---|
| `fix/upload-coverletter`（当前） | `29d48d8` | 基于 `e598b44`；`c8edf4b` 是代码修复提交，`29d48d8` 只追加 `markdown/2026-12-12-fix-upload-coverletter.md`。**JobsDB 已验证的代码在这里**。origin 有同名分支。 |
| `main`（本地） | `e598b44` | 落后 `origin/main` 2 个提交 |
| `origin/main` | `1bf9301` | 最新上游：`b6fd1b3 vibe update` + `1bf9301 yep yep`；新增 prepare_jobs / src/preparation / scraper / snapshot 流程；**不含**本分支的 upload / cover letter / 日志轮转等修复 |
| `feat/jobsdb` | `fcc50cb` | 旧分支（2025-11），已并入历史，不必使用 |
| `origin/feat/logging` | `8439155` | 旧分支（2025-11），已并入历史，不必使用 |

工作树另有未跟踪文件：`src/logging/script.html`、`webResource.zip`（不是修复的一部分）。

## 3. 运行方式（Windows，已实测）

```powershell
cd D:\CodingArea\Python\linkedIn_auto_jobs_applier_with_AI
.\.venv\Scripts\python.exe main.py --platform jobsdb
```

- Python：`.venv`（3.11.7）。依赖见 `requirements.txt`（已 UTF-8，按本机环境锁版本；`pywin32` 只在 `sys_platform == 'win32'` 装）。
- 运行所需文件在仓库里**没有**（都被 `.gitignore` 忽略），换机器要自备：
  - `env/config.yaml`、`env/plain_text_resume.yaml`、`env/secrets.yaml`（`email` / `password` / `openai_api_key`）
  - `env/backup.yaml`（JobsDB 简历 profile）
  - `document_folder/`：简历 PDF（`Qi Shihao.pdf`、`Qi Shihao_Software_Engineer.pdf`、`祁世豪-计算机系.pdf`）+ cover letter 模板 docx（正文里要有 `[[company]]` / `[[job_title]]` 占位符）
  - `chrome_profile/linkedin_profile/`（持久浏览器 profile；首次或过期需人工登录）
- 登录：脚本打开 JobsDB 登录页 → 自动填邮箱发验证码 → **验证码/邮件确认要人工在浏览器完成**（最多等 5 分钟）。JobsDB 会话很短（实测约 50 分钟量级）。
- 常用命令：
  - `--resume <path>`：指定简历；但 JobsDB 实际传哪些文件由 `src/utils/strings.py` 的 `DOCUMENT_STYLE` 决定（见 `design/architecture.md`）。
  - `--data_folder`、`--view-logs` 是旧 README 的过时选项，**代码里没有**；数据目录固定为 `env/`。
- 网络：`webdriver-manager` 联网查版本会被本机系统代理拦（前次可用端口 7897）；`main.py::_resolve_chrome_service()` 已优先用 `~/.wdm` 缓存 chromedriver。若网络报错先查代理。
- 日志：`log/app.log`（`RotatingFileHandler`，50MB×3，DEBUG）；投递记录 `job_apply_logs/YYYY-MM-DD_log.json`（标准 JSON 数组）。
- 运行时注意：只开一个自动化实例；自动化 Chrome 使用独立的 `chrome_profile/linkedin_profile`，与用户日常 Chrome 不冲突。

## 4. 推荐阅读顺序

1. 本文件
2. [`design/architecture.md`](design/architecture.md) — 当前架构、模块职责、数据流
3. [`design/jobsdb-apply-pipeline.md`](design/jobsdb-apply-pipeline.md) — JobsDB 全流程与实际 DOM 选择器（含已踩过的坑）
4. [`design/environment-and-runtime.md`](design/environment-and-runtime.md) — 环境、跨平台差距、日志/代理/凭据注意、合并冲突清单
5. [`2026-12-12-fix-upload-coverletter.md`](2026-12-12-fix-upload-coverletter.md) — 最近一轮修复的阶段总结
6. [`design/README.md`](design/README.md) — 设计文档索引 + 历史文档地图

## 5. 已知限制与勿踩的坑

- **别照根目录 `README.md` 操作**：它的配置路径/参数已过时（写 `data_folder/`、`--data_folder`），以本文件和代码为准；本轮只在它顶部加了提示。
- **不要提交/外传** `env/`（真实邮箱、密码、API key）、`document_folder/`、`job_apply_logs/`、`chrome_profile/`、`log/`（均在 `.gitignore`）。
- JobsDB 搜索 URL **硬编码**在 `JobsDBEasyApplier.get_job_search_url()`：`ai-engineer-jobs` + `daterange=7&workarrangement=1%2C2&worktype=242%2C244`，**没有读 `env/config.yaml` 的 positions / locations**；要改搜索条件先改这里。
- JobsDB 单次运行最多处理 35 个新岗位（`iterate_and_apply_jobs` 里 `max_application = 35`）；旧文档提到过站内每日 50 上限。
- xAI key 复用：`main.py` 把 `secrets.yaml` 的 `openai_api_key` 同时赋给 `XAI_API_KEY` 环境变量；`SimplifedGPT` 用 `ChatXAI` 读该环境变量，忽略构造参数 `open_ai_key`。换供应商时改这里。
- JobsDB 的 `SimplifedGPT` **没有 `set_resume()`**（LinkedIn 的 `GPTAnswerer` 才有）；facade 已用 `hasattr` 防御。
- cover letter 模板：`word_replace_to_pdf_win()` 先复制模板 → python-docx 填 `[[company]]` / `[[job_title]]` → Word COM 导出 PDF；**不要改回直接 `doc.Save()`**（会覆盖模板，下次替换失效，已修过一次）。换新环境要重新把模板占位符化。
- Windows 控制台 GBK 下打印 emoji 会崩，`main.py` 已用 `sys.stdout.reconfigure(errors="replace")` 兜底。
- JobsDB 登录的 Cookie 注入方案 2025-12 实测失败（SEEK 设备指纹 + Auth0 域名 cookie 不通用），不要再当捷径。

## 6. 下一步（按优先级，待用户确认后动手）

1. **合并 `origin/main` 的 `vibe update`**：把它（prepare_jobs / src/preparation / scraper / snapshot）与本分支的修复合并；预计 `main.py` / `jobsdb_easy_applier.py` / `coverLetter.py` / `requirements.txt` 会冲突，原则 = **保留 main 新流程 + 重放 upload / cover letter / 日志 / 路径修复**。冲突清单见 `design/environment-and-runtime.md`。
2. **LinkedIn 恢复**：旧选择器全部失效（2026-12-11 实测 0 命中，URL 已改 `/jobs/search-results/`）；先评估 `origin/main` 已有的 scraper / snapshot 能否复用。
3. **双平台（Windows + WSL Ubuntu）**：目前 cover letter 依赖 Word COM（Windows-only）；WSL 缺 pip3 / selenium / chromedriver / xvfb。可选路线：LibreOffice headless 导出 PDF，或把 Word COM 抽成平台适配层。
4. **AI 供应商抽象**：`llm_providers.py` 已支持 deepseek / openrouter，但 `SimplifedGPT` / `GPTAnswerer` 仍硬编码 `ChatXAI` / `ChatOpenAI`；用户明确说后面要换 DeepSeek / OpenRouter。
5. **用户规划中但尚未实现**：简历定制子 agent（按公司改写，严格排版 / 字数 / 精准描述）、多套简历模板、自介 / cover letter 模板化、投递缓存 / 跳过已投岗位（`origin/main` 的 history 是起点）。
6. 自动化登录：目前 JobsDB 是半自动（人工 OTP）；评估是否值得做验证码读取自动化。

## 7. 需要用户拍板 / 提供的

- 是否 / 何时把 `fix/upload-coverletter` 合并进 `main`，以及如何处理 `origin/main` 的新准备流程。
- 更换 LLM 供应商用哪家（DeepSeek / OpenRouter）及 key。
- LinkedIn 是现在恢复，还是先只保 JobsDB。
- WSL 双平台是必须，还是「能跑就行」。

## 8. 历史文档 & 项目约定

- 旧设计文档已统一迁入 [`design/legacy/`](design/legacy/README.md)（标注了状态，仅作参考）。
- 项目根目录的 `docs/original_linkedin_aihawk_readme.md` 是上游 AIHawk 原 README。
- 文档习惯：当前状态 / 阶段总结放 `markdown/` 根目录；长期设计放 `markdown/design/`；废弃文档只由用户移入 `design/deprecate/`（不要自动动）。阶段总结由用户触发才写。
