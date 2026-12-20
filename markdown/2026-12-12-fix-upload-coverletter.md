# 2026-12-12 JobsDB 投递链路修复 + Cover Letter 生成修复

> 阶段总结，供无上下文的接手者阅读。
> 分支 `fix/upload-coverletter`（提交 `c8edf4b`），基于旧 `main`（`e598b44`）。
> ⚠️ 远端 `origin/main` 已前进到 `1bf9301`（`vibe update` + `yep yep`），带了一套新的"本地准备流程"（`prepare_jobs.py` + `src/preparation/*`）。本分支**尚未与之合并**，合并风险见第 4 节。
> 📌 2026-12-20：已整理交接文档，入口见 [`README.md`](README.md)；分支 HEAD 现为 `29d48d8`（仅追加本文件），代码修复仍为 `c8edf4b`。

---

## 1. 这一轮实际改了什么

### 1.1 JobsDB 投递链路（核心 bug 修复）

- `src/jobsdb/jobsdb_easy_applier.py`
  - 新增 `_upload_file(file_input_selector, doc_path, label)`：JobsDB 文档页的真实文件输入（`input#resume-fileFile` / `input#coverLetter-fileFile`，`type=file`）是隐藏的（`display:none`，包在 "Upload" 按钮后）。用 JS 显示输入框 → `send_keys(绝对路径)` → `WebDriverWait` 等 `input.value` 含文件名确认。
  - `document_page_control()` 不再调 `info_upload(web_pattern=...)`。旧逻辑找 `fieldset[role='radiogroup'][id^='resume-method-']` 里的 radio，但真实站点没有这些属性（实际是 `id='radio-resume-0/1/2'` + 隐藏 `input#resume-fileFile`）→ 20s 超时 → "Form filling failed" → `applied=False`。改为直接 `_upload_file` 上传简历和 cover letter。
  - `_extract_job_info_from_sidebar()`：原来把 selector 字符串当初始值、缺失时 `except: continue`，导致 selector 泄漏进 salary（日志出现 `"[data-automation=\"job-detail-salary\"]"`）。改为显式 `selectors` 字典，缺失置空串。
- `src/jobsdb/jobsdb_job_manager.py`
  - `__init__` 补 `self.resume_generator_manager = None`。此前 `_create_easy_applier_component()` 访问它 → `AttributeError`（JobsDB 走 `resume_generator_manager=None`，facade 从不调 `set_resume_generator_manager`）。
- `src/jobsdb/jobsdb_bot_facade.py`
  - `self.resume: Optional[str] = False` → `Optional[Any] = None`；`self.resume = resume`（原来写死 `False`）；`if self.resume and hasattr(gpt_answerer_component, 'set_resume')`（`SimplifedGPT` 没有 `set_resume`）。
- `src/jobsdb/jobsdb_authenticator.py`
  - `button_selectors` 补上 `'button[data-cy="login"]'` 后缺的逗号（原来与 `.continue-button` 被拼成一个字符串）。
  - `handle_verification_wait` 的轮询 lambda 从调用 `self.is_logged_in()`（会导航浏览器、打断用户输验证码）改为 `lambda driver: "login.seek.com" not in driver.current_url.lower()`。

### 1.2 Cover Letter 生成（模板被改坏）

- `src/utils/coverLetter.py`
  - `word_replace_to_pdf_win`：原实现 Word `Find/Replace` 旧值→新值后 `doc.Save()` 写回模板——每次生成都把模板改坏，且"旧值"取自 history（会逐次丢链）。改为：python-docx 载入模板副本 → 逐 run 替换 `[[company]]` / `[[job_title]]`（单 run 快路径 + 跨 run 段落级兜底）→ 存临时 docx → Word COM `SaveAs2(PDF)` → 关并删临时文件。**不再 `doc.Save()`**。
  - `load_and_generate`：直接用 `job_info["company"]` / `job_info["title"]` 填 `[[company]]` / `[[job_title]]`；不再依赖 `cover_letter_last_job.json`（`_build_replacements` / `_update_history_after_generate` 弃用）。
  - 一次性模板清理（针对 `document_folder/*.docx`）：把历史残留的公司/职位串统一换成 `[[company]]` / `[[job_title]]` 占位符。
- `src/utils/strings.py`：`job_info` 提示词删掉 `## ignore below info / Ignored data: {options}` 这段会被 grok 回显成垃圾 title 的 hack。
- `src/utils/simplifed_gpt.py`：`job_title_chain.invoke` 去掉 `options=""`；标题抽取加清洗（按 `##` / `Ignored data:` 截断、正则剥 `-- top-4` / `(high salary)` / `-- (AI education)`）。

### 1.3 入口、跨平台、编码

- `main.py`
  - 新增 `--platform`（`jobsdb` / `linkedin`）；`create_and_run_bot` 分支：jobsdb 用 `SimplifiedJobApplicationProfile` + `SimplifedGPT`（读 `env/backup.yaml`），linkedin 用旧 `GPTAnswerer` + `choose_style()`。
  - 删掉 `file_path: str = r"D:/StudyWork/Job Application/Qi Shihao.pdf"` 硬编码，`--resume` 默认 `None`。
  - 新增 `_resolve_chrome_service()`：优先 `~/.wdm` 缓存里的本地 chromedriver（离线、避免 `webdriver_manager` 联网查版本被代理拦截），否则回退 `ChromeDriverManager().install()`。
  - 开头加 `sys.stdin.reconfigure(errors="replace")`（GBK 控制台打印 ✅/❌ 等 emoji 会 `UnicodeEncodeError`）。
  - 日志：import `lib_resume_builder_AIHawk` 前先配 `RotatingFileHandler`（50MB×3），避免 DEBUG 日志无限涨到 1.5GB。
- `requirements.txt`：UTF-16 → UTF-8；版本对齐实际安装（langchain 1.0.3 / community 0.4.1 / openai 2.7.1 等）；`pywin32` 加 `sys_platform=='win32'` 标记。
- `src/utils/llm_providers.py`（新增）：`create_llm(provider, api_key=, model=)`，支持 `deepseek`（`https://api.deepseek.com/v1`，默认 `deepseek-chat`）与 `openrouter`（`https://openrouter.ai/api/v1`）。原 `ChatXAI` / `ChatOpenAI` 保留。
- `.gitignore`：加 `webResource/`。

---

## 2. 验证到什么程度

- ✅ `py_compile` 全部通过。
- ✅ Selenium 冒烟：Chrome 158 + chromedriver 自启 + `hk.jobsdb.com` 首页 + 截图。
- ✅ 登录实测：JobsDB 邮箱验证码手动登录成功（自动化 Chrome `chrome_profile/linkedin_profile`，`LOGIN_DETECTED: /oauth/callback?code=...`）。
- ✅ **真实投递链路跑通**：`python main.py --platform jobsdb` 自动迭代 58 个职位，**22 个 `applied=true`**（落地 `/apply/success`）；含表单题（`fillin_form`：radio / `<select>` / 多选）实测答对。
- ✅ Cover letter 生成实测：B 英文模板（"Dear Test Company Ltd Hiring Team... AI Engineer position at Test Company Ltd"）与 F 中文模板（"尊敬的 测试科技有限公司 招聘团队... AI Engineer职位"）都正确，无 `[[` 残留。
- ⚠️ 未验证：LinkedIn 投递（选择器全废，需重写）；Windows + Ubuntu/WSL 双平台；日志轮转是否彻底止住 1.5GB。

---

## 3. 在整体框架中的位置

- 旧投递链路（`main.py --platform`，Selenium easy applier）在 JobsDB 上已可用。
- 远端 `origin/main` 的 `vibe update` 另起一套"本地准备流程"：`prepare_jobs.py`（`collect` / `recommend` / `history`）+ `src/preparation/*`（collect/history/matching/materials）+ `src/jobsdb/scraper.py`（`read_detail_fields`）+ `snapshot.py` + `requirement.txt`。入口改为 `python main.py` 先跑 `prepare_jobs`。
  - 这套流程也把 `jobsdb_easy_applier.py` 换成更严格版本：`read_detail_fields`、`_confirmed_button`、`history` 去重（≈ 跳过已投）。**但它仍缺本分支的两个关键修复**（`_upload_file` 上传、cover letter 占位符）。

---

## 4. 下一步 + 已知风险

1. **合并风险（最高）**：`fix/upload-coverletter` 基于旧 `e598b44`，`origin/main` 在上面。将来合并进 `main` 时，`src/jobsdb/jobsdb_easy_applier.py`、`src/utils/coverLetter.py`、`main.py` 会与 main 新版本冲突。合并建议：**以 main 新版本为准**，再把本分支的 `_upload_file` 与 cover letter 占位符修复重新叠上去（salary / 按钮校验修复已被 main 的 `read_detail_fields` / `_confirmed_button` 覆盖，可丢弃）。
2. JobsDB "不重复投同一岗位"：main 的 `history` + `onsite_eligible` 是起点，还要确认已投判定与本地缓存。
3. 简历多模板 + 自介模板（用户既定方向）。
4. LinkedIn 投递重写（选择器过时）。
5. 双平台：`pywin32` 已加 win32 标记；WSL 侧仍缺 pip3 / chromedriver / xvfb。
6. DeepSeek / OpenRouter 切换（`llm_providers.py` 已备好，尚未接入 `SimplifedGPT`）。

---

## 5. 未解决 / 需要提供

- JobsDB 登录态寿命短（约 50 分钟）；cookie 注入可过 Auth0 但最终仍被 SEEK 设备指纹拦到登录页 → 现用"持久 profile + 手动登录"。
- `log/app.log` 曾涨到 1.5GB（已加日志轮转，需再确认）。
- Cover letter 模板清理是对 `document_folder/`（gitignored）的本地文件做的；换新环境要重新跑一次模板占位符化（公司/职位串 → `[[company]]` / `[[job_title]]`）。
- 合并策略需用户拍板。
