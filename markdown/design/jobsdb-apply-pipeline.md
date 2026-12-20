> 合并前记录。当前命令与模块关系见 [V1 设计](v1.md) 和 [使用说明](../README.md)。

# JobsDB 投递链路（已实测）

> 最后更新：2026-12-20 ｜ 对应代码：`src/jobsdb/*`、`src/utils/{coverLetter,simplifed_gpt,strings}.py`、`main.py`
> 实测基线：2026-12-12，`python main.py --platform jobsdb`（详见 `../2026-12-12-fix-upload-coverletter.md`）

## 1. 登录（半自动邮箱验证码）

入口：`JobsDBAuthenticator.start()`（`src/jobsdb/jobsdb_authenticator.py`）

- 站点：
  - base：`https://hk.jobsdb.com`
  - 登录页：`https://hk.jobsdb.com/oauth/login/?returnUrl=%2F`（会跳到 `login.seek.com`，Auth0/SEEK 登录）
- 流程：
  1. 打开 base → `wait_for_page_load` → `handle_cookie_consent`（可选的 Accept 按钮，失败不阻塞）
  2. `is_logged_in()`：保存当前 URL → 访问 `https://hk.jobsdb.com/profile/me` → 睡 3 秒 → 看最终 URL：含 `/oauth/login` 或 `/login` = 未登录；含 `/profile` = 已登录
  3. 未登录则 `handle_login()`：`enter_email`（选择器 `input[type="email"]` / `input[name="emailAddress_seekanz"]` / `input[autocomplete="seekanz username"]`；5s 等可点）→ `request_verification_code`（`button[type="submit"]` 优先，含 `:contains` 的选择器会转成 XPath `//button[contains(text(), '...')]`；等 3s 可点）→ 睡 5 秒
  4. `handle_verification_wait()`：**人工在浏览器里输验证码/点邮件确认**；`WebDriverWait(..., 300)` 等待 `"login.seek.com" not in driver.current_url.lower()`；5 分钟超时会 `input("Press Enter...")` 再兜底
  5. `verify_login_success()`：15s 内反复 `is_logged_in()`；失败抛 `Failed to verify successful login`
- 注意：
  - `is_logged_in()` 会 `driver.get()` 导航，**不要在轮询 lambda 里调它**（会打断用户输验证码）；代码里已注释说明。
  - 会话很短：实测约 50 分钟量级（23:29 登录 → 00:22 失效）。长期运行/隔天跑要重新登录，或考虑自动保活。
  - 持久 profile：`chrome_profile/linkedin_profile/`（`src/utils/utils.py::chromeProfilePath`，相对 `os.getcwd()`）。
  - Cookie 注入（`env/jobsdb_cookies.json`）2025-12 实测失败：Auth0 域与 SEEK 域 cookie 不通用 + 设备指纹 `da_*` 绑定；**不要走这条路**。

## 2. 搜索列表与翻页

`JobsDBEasyApplier.get_job_search_url()`（硬编码，不读 `env/config.yaml`）：

```text
https://hk.jobsdb.com/ai-engineer-jobs?daterange=7&workarrangement=1%2C2&worktype=242%2C244
```

- `daterange=7`（最近 7 天）；`workarrangement=1%2C2`；`worktype=242%2C244`；路径里的 `ai-engineer-jobs` 是职位关键词。
- `iterate_and_apply_jobs()`：`seen_job_ids` 去重，`max_application = 35`；回到搜索页 → 循环取卡片 → 处理 → 翻页。
- 卡片/侧栏选择器（都在 `jobsdb_easy_applier.py`）：

| 用途 | 选择器 |
|---|---|
| 卡片列表 | `article[data-testid="job-card"]`（回退 `article[data-card-type="JobCard"]`、`.job-card`） |
| 卡片里的岗位 id | `data-job-id` 属性，或 link href 的 `/job/(\d+)`；兜底 `card_<hash>` |
| 卡片点击（开侧栏） | `a[data-automation="job-list-item-link-overlay"]`（回退 `a[data-automation="jobTitle"]`） |
| 侧栏容器 | `div[data-automation="splitViewJobDetailsWrapper"]`；若点卡片后页面跳转（`jumped`）则是 `div[data-automation="jobDetailsPage"]` |
| 侧栏申请按钮 | `a[data-automation="job-detail-apply"]`（回退 `button[data-automation="job-detail-apply"]`、`.apply-button`、`a[href*="/apply"]`） |
| 职位标题 | `h1[data-automation="job-detail-title"]` |
| 公司 | `[data-automation="advertiser-name"]` |
| 工作类型 | `[data-automation="job-detail-work-type"]` |
| 薪资 | `[data-automation="job-detail-salary"]` |
| 职位详情正文 | `div[data-automation="jobAdDetails"]`（`sidebar_job_detail` 按其直接子元素解析出 `sections`，标题段落靠 `<strong>` 检测） |

- `_extract_job_info_from_sidebar` 产出 `{job_id, title, company, work_style, salary, link, detailed_page}`；缺字段置空串（修过 selector 泄漏进 `salary` 的 bug）。
- 只有按钮文字含 `quick apply` / `easy apply`（小写子串匹配）才进入投递；否则只记日志跳过。
- 翻页：`src/jobsdb/front_fetch/next_card_page.py::click_next_page(driver, logging_system)`
  - 选择器：`a[aria-label='Next'][rel~='next']`、`a[data-automation^='page-'][aria-label='Next']`、`a[title='Next'][aria-label='Next']`
  - 点击失败会用 `href` 直接 `driver.get(href)`；等 URL 变化 + 卡片出现；再缓慢滚动触发懒加载；记录 `click_next_page` 日志
  - 守卫：URL 含 `/job/` 时拒绝点击（必须在列表页）

## 3. AI 决定投不投 / 投哪套文档

在 `_process_single_job_card`：

1. 取 `apply_button.text` → 存 `job_info["apply_button_type"]`、`job_info["platform"]="JobsDB"`、`job_info["applied"]=False`
2. `job_info = SimplifedGPT._decide_apply_strategy(job_info)`（评分，返回 `apply_decision` 等）
3. 按钮符合 → 如果 `job_info["apply_decision"]` 为真 → `_handle_job_application`；结果写 `job_info["applied"]`
4. `logging_system.add_log_job(job_info)`（无论投不投都记）

说明：
- 评分规则在 `src/utils/strings.py::apply_decision_template`；`SimplifedGPT` 的 `THRESHOLD = 6`、`COMPANY_BLACKLIST = ["TCL"]`、`JOB_TITLE_BLACKLIST = ["solution enginner", "manager"]`。
- `job_info_parser()` 在投递前再跑一次：纠正/清洗 title、抽取公司等，并产出 `selected_document_index`（A–F）。
- `DOCUMENT_STYLE` 映射见 `architecture.md` 第 3 节。

## 4. Cover Letter + 简历准备（投递前）

`_handle_job_application` 里：

```text
job_info = gpt_answerer.job_info_parser(job_info)
job_info["selected_document"] = DOCUMENT_STYLE[job_info["selected_document_index"]]
cover_letter_operator.load_and_generate(job_info=job_info)
```

`src/utils/coverLetter.py::CoverLetterPDF`：

- `load_and_generate(job_info)`：
  - `company_name = job_info["company"]`；`job_title = job_info["title"]`
  - `resume_name, cover_ref = job_info["selected_document"]`
  - `_resolve_cover_letter_template_path(cover_ref)`：
    - 以 `.docx` 结尾 → `document_folder/<cover_ref>`
    - 否则尝试 `document_folder/A1-Cover Letter -- <cover_ref>.docx`
    - 否则 `document_folder/<cover_ref>.docx`
  - `replacements = {"[[company]]": company_name, "[[job_title]]": job_title}`
  - `word_replace_to_pdf_win(template, replacements, out_dir="document_folder/submitted", target_name=f"Cover Letter {company_name}")`
  - `self.resume_path = abspath("document_folder/<resume_name>.pdf")`
- `word_replace_to_pdf_win`（Windows 专用）：
  1. `python-docx` 打开模板 **副本**，逐 run 替换占位符（单 run 快路径 + 跨 run 段落级兜底）
  2. 存临时文件 `...__tmp__.docx`
  3. `win32com` 启动 Word → `Open` → `SaveAs2(pdf, FileFormat=17)` → `Close(False)` → `Quit` → 删临时文件
  4. **不做 `doc.Save()`**（旧实现会改坏模板，导致下次替换失效）
  - `_create_word_app()` 会处理 Word gen_py 缓存损坏（删 gen_path 后 Rebuild / Dispatch 回退）
- 结果：`get_resume_path()` → `document_folder/<resume_name>.pdf`；`get_cover_letter_path()` → `document_folder/submitted/Cover Letter <company>.pdf`。
- `document_folder/submitted/` 里是每次生成的 PDF（会累积历史公司文件，不会清理）。
- 模板占位符：所有 cover letter 模板里的旧公司名/旧职位应已替换为 `[[company]]` / `[[job_title]]`；换机器/换模板要重做。旧历史文件 `env/cover_letter_last_job.json` 已不再使用。

## 5. 投递步骤（新标签页）

`_handle_job_application(apply_button, job_info, new_windows, job_list_windows)`：

1. 记录 `main_window` 与已有 handles → `_click_with_retry(apply_button)` → 睡 2–4 秒
2. 若未拿到新窗口则取 handles 差集 → `switch_to.window(new_window)`（JobsDB 的 Quick apply 会开新标签页）
3. 解析岗位（`job_info_parser`）、选文档、生成 cover letter PDF
4. **Choose documents 页**（实测 URL：`.../job/<id>/apply?sol=...`，title `Choose documents | Jobsdb`）
   - 调 `document_page_control()`：
     - `_upload_file("input#resume-fileFile[data-testid='file-input']", get_resume_path(), "resume")`
     - `_upload_file("input#coverLetter-fileFile[data-testid='file-input']", get_cover_letter_path(), "cover letter")`
     - `_upload_file`：文件必须存在；15s 等 input；JS 把 `display:none` 的 input 设成可见（移到屏幕外）→ `send_keys(绝对路径)` → 20s 等 `input.value` 含文件名（小写）→ 打印确认
     - 睡 3–5 秒 → 等 `button[data-testid='continue-button']` 可点 → `scrollIntoView` → `click`
   - 真实 DOM 备注（2026-12-12 扒下来的页面）：
     - 简历已有选项：`fieldset id='radio-resume-0/1/2'`（个人 profile 里的简历）+ `id='_r_1c_'`（Don't include），**不是**旧代码以为的 `resume-method-*`
     - 上传真实控件：隐藏的 `input#resume-fileFile[data-testid='file-input']`、`input#coverLetter-fileFile[data-testid='file-input']`；前面有 `button[data-testid='upload-button']`（文字 Upload）
     - cover letter 方式：`fieldset id='coverLetter-method-change'`（Write a cover letter）、`id='coverLetter-method-none'`；按钮 `button[data-testid='coverLetter-method-upload']`
     - `button[data-testid='continue-button']` 文字 "Continue"
     - 步骤按钮：`Choose documents`、`Answer employer questions`、`Update Jobsdb Profile`、`Review and submit`
5. **雇主问题页**（仅当 `re.search(r'role-requirement?', current_url)`）
   - `fillin_form()`：
     - `capture_single_select_problem`：`fieldset[role='radiogroup']` + `legend` + `input[type=radio]` + `label[for=id]`；AI 判断答案（`SimplifedGPT.standard_simplified_profile_chain`）→ 点击对应 radio
     - `capture_dropdown_problem`：2 个 `<select>`（薪资、年限等）；跳过空 value 选项，`Select.select_by_value(...)`
     - `capture_multi_select_problem`：多选（如语言）→ 按 AI 结果勾选
   - 答完 `press_continuous_button()`（`button[data-testid='continue-button']`）
   - 实测会考：right-to-work、AI 设计经验、项目领导、期望薪资（含 `$25K` 等选项）、通知期、工作年限、语言（多选）
6. **Update Jobsdb Profile 页**（实测 URL：`.../apply/profile?sol=...`，title `Update Jobsdb Profile | Jobsdb`）
   - `press_continuous_button()`（等 `continue-button`）
   - 页面会显示简历解析出的经历 "Found in resumé"（如 Full Stack Software Engineer、Research Assistant…），每项有 "Add to Profile" / "Don't include"；当前代码**不处理**这些项，直接继续（实测可通过）
7. **Review and submit 页**
   - `press_continuous_button(False, True)` → 点 `button[data-testid='review-submit-application']`
   - 等最多 15s URL 变化；成功页实测：`https://hk.jobsdb.com/job/<id>/apply/success?sol=...`
8. `finally`：`driver.close()` 关新标签页 → `switch_to.window(main_window)`
9. 异常：内层 `Form filling failed: {e}` + `Current URL when failed: {url}` → return False；外层 `Application failed: {e}` → return False；都只打印不抛出，循环继续下一个岗位

## 6. 投递日志

`src/logging/logbase.py::logBase`（线程化，`queue.Queue`）：

- `logging_system.start()` 在线程里消费；`add_log_job(job)` 补 `timestamp=YYYY-MM-DD` 入队
- 输出 `job_apply_logs/YYYY-MM-DD_log.json`，标准 JSON 数组（`_load_existing_records` 兼容旧的拼接 JSON 对象并迁移）
- 实测日志字段：`job_id`、`title`、`company`、`work_style`、`salary`、`link`、`detailed_page`、`apply_button_type`、`platform`、`applied`、`apply_decision`、`score`（AI 评分）、`selected_document_index`、`reason` 等
- `iterate_and_apply_jobs` 结束时 `logging_system.stop()`（会 `job_queue.join()`）；翻页失败也会写一条 `action=click_next_page`

## 7. 已踩过的坑（改代码前先看）

- **隐藏 file input**：`send_keys` 前必须用 JS 让它可交互；不要等 `Upload` 按钮弹系统文件框（Selenium 点不动系统对话框）。
- **不要用旧 `info_upload()`**（仍在文件里，是死代码）：它找 `fieldset[role='radiogroup'][id^='resume-method-']`，真实站点没有 → 20s 超时 → `applied=false`。
- **cover letter 模板**：占位符化后每次复制模板生成 PDF；不要改回 `Word.Find/Replace + doc.Save()`。
- **登录态**：持久 profile + 人工 OTP；不要用 cookie 注入，也不要在轮询里调 `is_logged_in()`。
- **搜索条件硬编码**：`get_job_search_url` 不读 `config.yaml`；要投别的关键词/地点改这里。
- **单次上限**：`max_application = 35`（`iterate_and_apply_jobs`），不是配置项。
- **`selected_document_index` 必须是 A–F**：AI 返回别的值会在 `DOCUMENT_STYLE[...]` 抛 KeyError。
- **`log/app.log` 增长**：根因是第三方库 import 时 DEBUG handler；`main.py` 已在 import 前配 RotatingFileHandler，保持顺序。
- **旧日志里 `salary` 是 selector 字符串**：已修（缺字段置空）。
- **Windows 控制台 GBK**：打印 emoji 会崩；`main.py` 已有 `reconfigure(errors="replace")`。

## 8. 验证记录（2026-12-12）

- `python main.py --platform jobsdb`：自动迭代 58 个岗位，22 个 `applied=true`（落地 `/apply/success`）
- 样本：
  - job 96416084 / ConnectedGroup / AI Engineer（score 9）：上传简历 `Qi Shihao_Software_Engineer.pdf` + `Cover Letter ConnectedGroup Limited.pdf` → 成功
  - job 96425768 / APJ Software / AI Analyst（score 7）：表单题（right-to-work、Agentic AI、$25K、通知期、2 年、语言多选）答对 → 成功
- 以上为**真实服务验证**；LinkedIn 投递与 WSL 双平台未验证。
