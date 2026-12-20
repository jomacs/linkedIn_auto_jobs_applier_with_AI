> 合并前记录。当前命令与模块关系见 [V1 设计](v1.md) 和 [使用说明](../README.md)。

# 架构总览（当前分支 `fix/upload-coverletter`）

> 最后更新：2026-12-20 ｜ 事实源：代码本身。本文描述**当前工作分支**，不是 `origin/main` 的新流程（见文末「分支差异」）。

## 1. 总体链路

```text
main.py
  ├─ ConfigValidator: 校验 env/config.yaml 必需键 + env/secrets.yaml (email/password/openai_api_key)
  ├─ FileManager: 确认 env/{secrets,config,plain_text_resume}.yaml 存在，创建 env/output/
  ├─ init_browser(): Selenium Chrome（持久 profile: chrome_profile/linkedin_profile）
  └─ create_and_run_bot(platform=jobsdb|linkedin)
       ├─ jobsdb:
       │    JobsDBAuthenticator  ── 登录（半自动邮箱验证码，/profile/me 判定）
       │    JobsDBJobManager     ── 组装 JobsDBEasyApplier，调 apply_jobs()
       │    JobsDBBotFacade      ── 注入 profile / GPT / 参数，start_login → start_apply
       │      └─ JobsDBEasyApplier.iterate_and_apply_jobs()
       │            ├─ get_job_search_url() → 搜索结果页
       │            ├─ 卡片 → sidebar → 取 job_info → SimplifedGPT 评分/选文档
       │            ├─ 点 Quick apply → 新标签页
       │            │    ├─ CoverLetterPDF.load_and_generate() → submitted/*.pdf
       │            │    ├─ 文档页：_upload_file(简历) + _upload_file(cover letter) → Continue
       │            │    ├─ role-requirement? → fillin_form()（AI 答题）→ Continue
       │            │    ├─ Update Jobsdb Profile → Continue
       │            │    └─ Review and Submit → 成功页（/apply/success）
       │            ├─ logBase.add_log_job() → job_apply_logs/YYYY-MM-DD_log.json
       │            └─ 翻页 click_next_page()，直到达到 max_application=35 或没有下一页
       └─ linkedin（旧链路，本分支未验证）:
            LinkedInAuthenticator / LinkedInJobManager / LinkedInBotFacade
            → LinkedInEasyApplier（旧选择器，已失效）
```

## 2. 目录与模块

```text
main.py                                  入口 + CLI（--platform jobsdb|linkedin，--resume）
requirements.txt                         依赖（UTF-8；pywin32 仅 win32）
src/
  base/
    base_authenticator.py                认证基类（set_secrets / start / wait_for_page_load / 登录流程钩子）
    base_job_manager.py                  岗位管理器基类（参数、搜索 URL、apply_jobs 约定）
    base_easy_applier.py                 投递器基类（driver / resume_dir / set_old_answers / gpt_answerer / resume_generator_manager）
  jobsdb/
    jobsdb_authenticator.py              JobsDB 登录（SEEK 邮箱验证码；is_logged_in 访问 /profile/me）
    jobsdb_job_manager.py                创建 JobsDBEasyApplier 并启动 iterate_and_apply_jobs()
    jobsdb_easy_applier.py               JobsDB 投递主流程（~1035 行，核心）
    jobsdb_bot_facade.py                 把 authenticator/manager/applier 串起来，校验状态
    front_fetch/next_card_page.py        搜索结果翻页
    front_fetch/web_library.py           选择器/常量
  linkedin/
    linkedIn_authenticator.py            LinkedIn 登录（邮箱+密码，安全验证检测）
    linkedIn_job_manager.py              LinkedIn 搜索 URL 组装（读 env/config.yaml）
    linkedIn_easy_applier.py             LinkedIn Easy Apply（旧流程）
    linkedIn_bot_facade.py               同 JobsDB facade
  utils/
    gpt.py                               GPTAnswerer（ChatOpenAI gpt-4o-mini；LinkedIn 用）
    simplifed_gpt.py                     SimplifedGPT（ChatXAI grok-3-mini；JobsDB 用）
    llm_providers.py                     create_llm()：deepseek / openrouter 适配器（已写，未接入）
    strings.py                           所有 prompt + DOCUMENT_STYLE（简历/cover letter 模板映射）
    coverLetter.py                       CoverLetterPDF：模板 → 占位符替换 → PDF（Word COM）
    job.py                               Job 模型
    job_application_profile.py           LinkedIn 用的 profile 模型
    simplified_job_application_profile.py JobsDB 用的 profile 模型（读 env/backup.yaml）
    utils.py                             Chrome 选项 / 持久 profile 路径（chrome_profile/linkedin_profile）
  logging/
    logbase.py                           线程化 JSON 投递日志（job_apply_logs/YYYY-MM-DD_log.json）
markdown/                                本批文档（交接入口 + design/ + 阶段总结 + legacy/）
env/                                     本地配置（gitignored，见第 3 节）
document_folder/                         简历 PDF + cover letter 模板 + submitted/（gitignored）
chrome_profile/linkedin_profile/         自动化 Chrome 持久 profile（gitignored）
log/app.log                              DEBUG 应用日志（RotatingFileHandler 50MB×3，由 main.py 配置）
job_apply_logs/YYYY-MM-DD_log.json       投递记录（gitignored）
```

## 3. 配置与输入文件（都在本地、被 gitignore 忽略）

| 文件 | 作用 | 关键点 |
|---|---|---|
| `env/config.yaml` | 搜索筛选（remote / experienceLevel / jobTypes / date / positions / locations / distance / companyBlacklist / titleBlacklist） | `main.py` 的 `ConfigValidator` 校验必需键；**LinkedIn 的 job manager 会读它，JobsDB 当前搜索 URL 是硬编码的**（见 `jobsdb-apply-pipeline.md`） |
| `env/secrets.yaml` | `email`、`password`、`openai_api_key` | 真实凭据，**禁止提交**。`main.py` 会把 `openai_api_key` 同时赋给环境变量 `XAI_API_KEY`（SimplifedGPT 读它） |
| `env/plain_text_resume.yaml` | 简历结构化数据 | `main.py` 读入构造 `Resume` 对象（LinkedIn / resume generator 用） |
| `env/backup.yaml` | JobsDB 用的 `SimplifiedJobApplicationProfile` 数据 | JobsDB 分支读它；字段供 `SimplifedGPT` 答题使用 |
| `env/output/` | resume builder 输出 | 由 `FileManager` 创建 |
| `env/cover_letter_last_job.json` | 旧 cover letter 替换历史 | 占位符方案后**已不再使用**，遗留文件 |
| `env/jobsdb_cookies.json` | Cookie 注入实验产物 | 当前流程不读取 |
| `document_folder/*.docx` | cover letter 模板（含 `[[company]]` / `[[job_title]]` 占位符）；另有简历数据 docx | 模板名与 `DOCUMENT_STYLE` 对应（见 `jobsdb-apply-pipeline.md`） |
| `document_folder/*.pdf` | 简历 PDF | `DOCUMENT_STYLE` 每项的简历文件名（不含 `.pdf`） |
| `document_folder/submitted/` | 生成的 `Cover Letter <公司>.pdf` | `CoverLetterPDF.load_and_generate()` 输出 |

### DOCUMENT_STYLE（`src/utils/strings.py`）

AI 为每个岗位从 6 套组合里选一套（`selected_document_index` = A–F）：

| 索引 | 简历（`document_folder/<名>.pdf`） | cover letter 模板（`document_folder/A1-Cover Letter -- <名>.docx`，带 `.docx` 的直接用文件名） |
|---|---|---|
| A | Qi Shihao | AI research |
| B | Qi Shihao_Software_Engineer | Software Engineer |
| C | Qi Shihao | Blockchain AI |
| D | Qi Shihao | Data Engineer |
| E | Qi Shihao | Fintech-AI research |
| F | 祁世豪-计算机系 | Cover Letter -- AI Engineer CN.docx |

## 4. LLM 角色

| 用途 | 类/文件 | 模型 | key 来源 |
|---|---|---|---|
| JobsDB 评分、岗位信息抽取、表单答题 | `src/utils/simplifed_gpt.py::SimplifedGPT` | `ChatXAI(model="grok-3-mini")` | 环境变量 `XAI_API_KEY`（`main.py` 从 secrets 的 `openai_api_key` 赋值）；构造参数 `open_ai_key` 被忽略 |
| LinkedIn 答题 / cover letter | `src/utils/gpt.py::GPTAnswerer` | `ChatOpenAI(model="gpt-4o-mini", api_key=openai_api_key)` | `secrets.yaml` 的 `openai_api_key` |
| DeepSeek / OpenRouter（预留） | `src/utils/llm_providers.py::create_llm()` | deepseek-chat / openrouter 默认模型 | 环境变量 `DEEPSEEK_API_KEY` / `OPENROUTER_API_KEY`（也可传 `api_key=`） |

JobsDB 评分规则（`SimplifedGPT`）：1–10 分，`THRESHOLD = 6`；`COMPANY_BLACKLIST = ["TCL"]`；`JOB_TITLE_BLACKLIST = ["solution enginner", "manager"]`；prompt 规则见 `strings.py::apply_decision_template`。

## 5. 日志与产物

- `log/app.log`：`main.py` 在 import 第三方库**之前**配置 `RotatingFileHandler("log/app.log", maxBytes=50MB, backupCount=3, encoding="utf-8")` + level=DEBUG。
  - 原因：`lib_resume_builder_AIHawk` import 时会 `basicConfig(DEBUG, FileHandler("log/app.log"))`；先前造成 `app.log` 涨到 1.5GB。
- `job_apply_logs/YYYY-MM-DD_log.json`：`logBase` 线程按天追加 JSON 数组；每条包含岗位信息、评分/决策、`applied`（是否成功）、`selected_document_index` 等（字段由 applier 组装）。
- `document_folder/submitted/Cover Letter <公司名>.pdf`：每个岗位投递前实时生成。
- `_tmp_*.py` / `_tmp_*.png` 等调试脚本（根目录，gitignore 的 `_*`）。

## 6. 平台差异（当前分支）

- **JobsDB**：已实测跑通（2026-12-12）；半自动登录；投递走**新标签页 + 多步表单**。
- **LinkedIn**：旧链路；登录态可持久（profile），但搜索/投递选择器是旧 DOM，2026-12-11 校验 0 命中（`/jobs/search/` 现在会跳到 `/jobs/search-results/`）。**不要相信 LinkedIn 能直接跑**。

## 7. 分支差异（相对 `origin/main`）

`git diff --name-only origin/main...HEAD`（2026-12-20）显示本分支改过：

```text
.gitignore
main.py
markdown/2026-12-12-fix-upload-coverletter.md
requirements.txt
src/jobsdb/jobsdb_authenticator.py
src/jobsdb/jobsdb_bot_facade.py
src/jobsdb/jobsdb_easy_applier.py
src/jobsdb/jobsdb_job_manager.py
src/utils/coverLetter.py
src/utils/llm_providers.py
src/utils/simplifed_gpt.py
src/utils/strings.py
```

`origin/main`（`1bf9301`，比本分支基线新 2 个提交）另外带有：

- `prepare_jobs.py`（collect / recommend / history 本地准备流程）与 `src/preparation/*`（collect / history / matching / materials）
- `src/jobsdb/scraper.py`、`src/jobsdb/snapshot.py`、`src/jobsdb/preparation.py`
- `src/linkedin/scraper.py`、`src/linkedin/snapshot.py`
- `requirement.txt`（注意与 `requirements.txt` 是不同文件）
- 重写的 `README.md`、`main.py` 入口改为先跑 `prepare_jobs`
- `jobsdb_easy_applier.py` 的更严格版本（`read_detail_fields`、`_confirmed_button`、`history` 去重）——但**仍缺少**本分支的 `_upload_file` 上传修复与 cover letter 占位符修复

合并原则：**保留 main 的新流程，把本分支的 upload / cover letter / 日志轮转 / 路径修复重新叠上去**。详见 `environment-and-runtime.md` 的合并清单。
