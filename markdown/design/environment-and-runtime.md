> 合并前记录。当前命令与模块关系见 [V1 设计](v1.md) 和 [使用说明](../README.md)。

# 环境与运行（Windows / WSL Ubuntu）

> 最后更新：2026-12-20 ｜ 环境核对：Windows 当前项目 `.venv` + WSL Ubuntu 实查
> 相关代码：`main.py`、`requirements.txt`、`src/utils/utils.py`、`src/utils/coverLetter.py`

## 1. 已核对的本机环境

### Windows（已验证可运行 JobsDB）

- 项目路径：`D:\CodingArea\Python\linkedIn_auto_jobs_applier_with_AI`
- Python：`.venv`，3.11.7
- Chrome：158.x；自动化用 `chrome_profile/linkedin_profile` 持久 profile
- chromedriver：`~/.wdm/drivers/chromedriver/win64/.../chromedriver-win*/chromedriver.exe`（`main.py::_resolve_chrome_service()` 优先用缓存）
- 依赖：见 `requirements.txt`（langchain 1.0.3 系列、openai 2.7.1、selenium 4.9.1、webdriver-manager 4.0.2、pyyaml、click、`pywin32==311; sys_platform == 'win32'`、`git+https://github.com/feder-cr/lib_resume_builder_AIHawk.git` 等）
- **Word（Microsoft Office）必须安装**：cover letter 的 docx→PDF 走 `win32com` 调 Word（`Word.Application`）
- `.venv` 由 Anaconda Python 的 venv 创建；启动时会出现一个 launcher python + 子 python（不是"重复运行两个实例"）

### WSL Ubuntu（**尚未搭好**，2026-12-20 实查）

| 项 | 现状 |
|---|---|
| Python | `python3 --version` → 3.10.12 |
| pip3 | `which pip3` 无结果（未装） |
| Google Chrome | `/usr/bin/google-chrome` 存在 |
| chromedriver | 未装 / `which` 无结果 |
| xvfb | 未装 / `which` 无结果 |
| selenium | `python3 -c "import selenium"` 失败（ModuleNotFoundError） |
| 项目目录 | `/mnt/d/CodingArea/Python/linkedIn_auto_jobs_applier_with_AI` 可访问（Windows D 盘挂载） |

结论：WSL 上现在**跑不起来**，需要装 Python 依赖 + 浏览器驱动 + 显示（或 headless）；并且 cover letter / resume-builder 的 Windows COM 路径必须替代。

## 2. 运行方式

```powershell
cd D:\CodingArea\Python\linkedIn_auto_jobs_applier_with_AI
.\.venv\Scripts\python.exe main.py --platform jobsdb
```

- 只支持 `--platform jobsdb|linkedin`（默认 jobsdb）与 `--resume <path>`（默认 None）。
- `--data_folder` / `--view-logs` 是旧 README 的**过时选项**，代码里没有；数据目录固定 `env/`。
- 运行前本地必须有（均被 `.gitignore` 忽略，仓库里没有）：
  - `env/config.yaml`（`ConfigValidator` 必需键：remote / experienceLevel / jobTypes / date / positions / locations / distance / companyBlacklist / titleBlacklist）
  - `env/secrets.yaml`（`email` / `password` / `openai_api_key`）
  - `env/plain_text_resume.yaml`
  - `env/backup.yaml`（JobsDB `SimplifiedJobApplicationProfile`）
  - `document_folder/`：简历 PDF（3 套）+ cover letter 模板 docx（公司/职位用 `[[company]]` / `[[job_title]]` 占位）
- 首次/过期登录：人工在打开的自动化 Chrome 输邮箱验证码；JobsDB 会话约 50 分钟。
- 不要同时开多个自动化实例；自动化 Chrome 用独立 profile，与用户日常 Chrome 不冲突。

## 3. 网络 / 代理 / 编码

- 本机系统代理可能拦 `webdriver_manager` 联网查 Chrome 版本 → 表现为 `ConnectionAbortedError` / `_prepare_proxy` 之类；`_resolve_chrome_service()` 已优先读 `~/.wdm` 缓存；前次可用代理端口 7897。若仍报代理错误，先查系统代理设置。
- PowerShell 控制台是 GBK（cp936）：打印 emoji 会 `UnicodeEncodeError`，`main.py` 已在启动时 `sys.stdout.reconfigure(errors="replace")` / stderr 同理。
- PowerShell 里 `Get-Content` 读 UTF-8 中文 md 可能乱码（ps5.1 控制台解码问题）；文件本身是 UTF-8。查看请用支持 UTF-8 的工具或 `pwsh`。

## 4. 日志 / 产物 / 调试

- `log/app.log`：`main.py` 在导入第三方库**之前**配置 `RotatingFileHandler("log/app.log", maxBytes=50MB, backupCount=3, encoding="utf-8")`、level DEBUG。
  - 背景：`lib_resume_builder_AIHawk` import 时调 `basicConfig(DEBUG, FileHandler("log/app.log"))`，曾让日志涨到 1.5GB。
- `job_apply_logs/YYYY-MM-DD_log.json`：`logBase` 线程写入的投递记录（JSON 数组，字段见 `jobsdb-apply-pipeline.md` 第 6 节）。
- `document_folder/submitted/Cover Letter <公司>.pdf`：每次投递生成的 cover letter。
- 根目录 `_tmp_*.py`、`_tmp_smoke_profile/` 等是调试脚本/产物，被 `.gitignore` 的 `_*` 忽略。
- 常见排查：
  - 登录后马上掉登录：会话过期（~50 min）或用了别的 profile；重新 `--platform jobsdb` 走人工登录。
  - 投递 `applied=false`：看 `job_apply_logs` 的 `reason`/字段与 `log/app.log`；`Form filling failed` 常是 DOM/上传/题目变化。
  - 生成 cover letter 报错：确认 Word 安装、`win32com` 可用、模板文件名与 `DOCUMENT_STYLE` 对应、模板含占位符。

## 5. 跨平台差距清单（Windows → WSL / Linux）

| 能力 | Windows | WSL / Linux | 要做的事 |
|---|---|---|---|
| Selenium + Chrome + chromedriver | 可用（缓存 driver） | 缺 pip3、selenium、chromedriver | 建 venv、装依赖、装 chromium + chromedriver（或 Selenium Manager）、`xvfb-run` 或 headless |
| JobsDB 浏览 / 投递逻辑 | 已验证 | 逻辑本身是纯 Python/Selenium | 装好依赖后应可跑；需实测登录验证码/新标签页/上传在 Linux Chrome 下行为 |
| cover letter docx→PDF | Word COM (`pywin32`) | **无 Word COM** | 换 LibreOffice headless（`soffice --headless --convert-to pdf`）或纯 Python docx→pdf 库；在 `coverLetter.py` 做平台分支 |
| `lib_resume_builder_AIHawk` | 依赖 win32com，Windows 可用 | win32com 不兼容 | `requirements.txt` 已加 `sys_platform` 标记；LinkedIn 的 `choose_style` 路径在 Linux 要另做替代或禁用 |
| 路径/编码 | 已去掉绝对路径，使用相对路径 + `os.path.join` | 相对路径可用；注意 `chrome_profile` 基于 `cwd()` | 统一从项目根启动 |
| 日志轮转 / GBK | 已修 | stdout 已是 UTF-8，无需 reconfigure 也安全 | — |
| 浏览器 profile | `chrome_profile/linkedin_profile` | 同一相对目录 | 注意 Linux Chrome 沙箱（WSL2 通常可 `--no-sandbox`） |

建议路线（待用户确认）：先保 Windows 跑通 JobsDB → 用 LibreOffice 替换 Word COM → 在 WSL 建 venv 装 deps/chromedriver/xvfb → 实测登录 + 一条投递。

## 6. 分支与合并注意（相对 `origin/main`）

本分支 `fix/upload-coverletter`（`29d48d8`）基于旧 main `e598b44`；`origin/main` 为 `1bf9301`（多 `b6fd1b3 vibe update` + `1bf9301 yep yep`）。

本分支相对 `origin/main` 改过的文件（`git diff --name-only origin/main...HEAD`）：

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

`origin/main` 新增/重写（本分支没有）：
- `prepare_jobs.py`（collect / recommend / history）+ `src/preparation/*`（collect / history / matching / materials）
- `src/jobsdb/scraper.py`、`src/jobsdb/snapshot.py`、`src/jobsdb/preparation.py`
- `src/linkedin/scraper.py`、`src/linkedin/snapshot.py`
- `requirement.txt`（注意另一个名字）、`README.md` 重写、`main.py` 入口改为先跑 `prepare_jobs`
- `jobsdb_easy_applier.py` 更严格版本（`read_detail_fields` / `_confirmed_button` / `history` 去重），但仍缺 `_upload_file` 上传修复与 cover letter 占位符修复

合并建议：
1. 先把 `origin/main` 的新流程合进来（或 rebase），**以 main 新版本为准**
2. 把本分支的修复重放上去：`_upload_file` / `document_page_control` 上传、cover letter 模板占位符 + 不 `doc.Save`、日志 RotatingFileHandler、`_resolve_chrome_service`、GBK reconfigure、`llm_providers.py`、`--platform` 入口
3. 已被 main 覆盖可丢的：salary 选择器泄漏修复（main 的 `read_detail_fields` 重写）、按钮选择器验证
4. 预计冲突文件：`main.py`、`src/jobsdb/jobsdb_easy_applier.py`、`src/utils/coverLetter.py`、`requirements.txt`
5. 合并后必须重跑：`py_compile` → 登录 → 真实投递一条（验证上传/cover letter/表单）→ 检查日志轮转

## 7. 安全 / 凭据

- `env/secrets.yaml` 含真实邮箱/密码/API key；`document_folder/` 含简历 PDF；`chrome_profile/` 含登录 cookie。全部被 `.gitignore` 忽略，**不要提交、不要贴进文档或聊天记录**。
- 仓库里已提交的示例配置在 `data_folder_example/`，只作模板，不含真实凭据。
- `env/jobsdb_cookies.json` 是登录 cookie 实验产物；虽被忽略也不要外传。

## 8. 验证状态（切勿混淆）

- ✅ 代码路径 + 真实服务已验证：JobsDB 登录（人工 OTP）、搜索、评分、文档上传、cover letter 生成、表单答题、Review/Submit、日志、Windows 环境。
- ⚠️ 代码路径未跑 / 真实服务未验证：LinkedIn 全链路、WSL/Linux 全链路、`llm_providers` 接入主流程、`origin/main` 新准备流程与本分支的合并结果。
- 无正式单元测试；项目里是临时 `_tmp_*.py` 冒烟脚本（gitignored）。改动后至少 `py_compile`，真实投递以 `job_apply_logs` 里 `applied=true` 为准。
