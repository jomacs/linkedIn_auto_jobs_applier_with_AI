# V1 使用与验证入口

当前开发分支 `fix/upload-coverletter`。本地 `0ac7b02` 合并了交接提交 `8de05f4` 与 `origin/main` 的 `1bf9301`，两侧的工作都在本分支。后续改动见 [V1 设计](design/v1.md) 和 [验证记录](v1-checks.md)。

**验证范围**　两站均已用真实 Chrome 验证列表、详情和申请入口。JobsDB 实投 5 份，均复用既有简历并收到回执。LinkedIn 用账户原有选项预览到了最终审阅页，未上传或真实提交。自动核验没有找到与本机工程师版一致的可用简历，已按预期停止。详见[本轮记录](2026-12-20-reviewed-applications.md)。未设置定时运行。

需要复测时，在项目根目录执行下列只读检查。`both` 也可换成 `jobsdb` 或 `linkedin`。登录失效时在专用窗口中手动完成登录。临时库与测试材料在检查结束时清除。若日志显示 `package skipped`，表示该岗位没有确认站内入口，本轮仅核验了读取。

```powershell
.\.venv\Scripts\python.exe -X utf8 -u -m checks.live_readonly both --wait-login 300
```

## 1. 初始化本地职位库

从项目根目录执行。安装与 YAML 示例见 [根目录说明](../README.md)。所有命令共用 `data_folder/job_history.sqlite3`，可用 `--history` 更换。更换库会切换去重记录和每日计数。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py main.py collect --legacy-log job_apply_logs
& $py main.py history --platform jobsdb
```

老用户应在首次在线运行前导入已有的 JobsDB 日志。没有日志时跳过这一步。以下命令按实际数据来源择一执行。最后一条会访问网站，只读采集列表和详情，适用于有权访问的搜索页面。Chrome 配置目录不能被另一个浏览器占用。

```powershell
& $py main.py collect --snapshot data_folder/list.html
& $py main.py collect --detail webResource/jobsdb_element/Jobsdb_general_single_board.md
& $py main.py collect --easy-apply-steps webResource/linkedin_element
& $py main.py collect --url "https://hk.jobsdb.com/ai-engineer-jobs" --browser-profile data_folder/collector
```

## 2. 离线排序与模板替换

```powershell
$inputs = @("--cv","data_folder/cv.yaml","--profile","data_folder/preferences.yaml")
$docs = @("--resume","data_folder/resume.docx","--cover-template","data_folder/letter.docx")
& $py main.py recommend @inputs --target 50 --top 5
& $py main.py recommend @inputs @docs --target 50 --top 5
& $py main.py jobsdb @inputs @docs --detail webResource/jobsdb_element/Jobsdb_general_single_board.md --steps webResource/jobsdb_element
```

第一条只推荐。第二条为入选的站内职位生成材料。第三条用四份本地样本演练 JobsDB，缺失答案时停在对应步骤。`--target` 是推荐目标，`--top` 是优先展示数量。两者都不会安排真实投递。

打开命令打印的批次 JSON。`results[].package` 相对于批次文件所在的日期目录，形如 `linkedin/123/v-xxxx`。里面有简历、求职信、`answers.json` 和 `manifest.json`。核对标题、公司、答案和排版，特别留意替换长公司名导致的换页。材料清单固定记录生成时 `submitted: false`，最新状态以 `history` 为准。只给 `--resume` 而不给 `--cover-template` 会进入旧 Personal Statement 路径，需要 LibreOffice 和 Poppler。

## 3. 在线审阅

**以下命令会接触真实账号，也可能上传附件、保存草稿或调用收费模型。** 仅在平台允许且确认资料后使用。`--platform` 必须放在第一位。请先用单个职位验证，不要无人值守运行。

```powershell
& $py main.py --platform jobsdb --max-jobs 1 --style B --cache-only
& $py main.py --platform linkedin --cache-only --package "data_folder/output/YYYY-MM-DD/linkedin/123/v-xxxx"
```

- 两站优先查找站内简历。加 `--cache-only` 后，无法确认同一版本就停止，不会新增简历。该开关仍允许 JobsDB 上传岗位专用求职信。
- **JobsDB** 运行前安装 `requirements.txt`，需要 Chrome、驱动、Windows Word，以及 `env/` 下的 `config.yaml`、`secrets.yaml`、`plain_text_resume.yaml` 与 `backup.yaml`。邮箱验证可能需手工完成。搜索沿用香港 AI Engineer、最近七天及现有筛选，修改 YAML 中的 positions 不会改变该搜索。`--style A` 至 `F` 对应 `src/utils/strings.py` 的六套本地组合。可用 `--resume` 指定 PDF 或 DOCX 替换组合中的简历。默认到审阅后返回列表，查看终端统计与 `job_apply_logs/`。
- JobsDB 在线评分、未固定时选组合和表单答题默认走 xAI。`--provider deepseek` 显式切换供应商，`--model` 可指定模型名。所选服务会收到职位、问题和相关个人资料。密钥优先读取 `XAI_API_KEY` 或 `DEEPSEEK_API_KEY`，其次读取 `secrets.yaml` 中的 `xai_api_key` 或 `deepseek_api_key`。仅 xAI 兼容旧项目借用的 `openai_api_key` 字段，该字段必须存放 xAI 的密钥。两种配置都需在文件中保留 `email` 和 `password`。文档正文由本地模板生成。
- **LinkedIn** 把例子中的路径换成已核对的版本目录。使用专用 Chrome 会话，一次只处理一个 Easy Apply。自动上传仅覆盖简历。可通过 `--answers data_folder/confirmed.json` 提供[该岗位的已确认答案](2026-12-20-reviewed-applications.md)。遇到无法复用或上传的简历、未确认的问题或不确定的步骤时，程序在交互终端等待人工核对，按键后关闭窗口。手动投递不自动进入本机计数。

### JobsDB 单岗位草稿验收

仅在已授权上传真实资料的岗位上运行。该入口不加载付费模型，不调用最终提交。浏览器关闭后站点可能仍保存简历或草稿。本机 `document_folder/submitted` 是生成目录，目录名不代表已投出。

```powershell
& $py -X utf8 -u -m checks.jobsdb_draft $jobId --title $exactTitle --style B --upload-real-files
```

使用网页的数字职位 ID 和完整标题。只检查附件控件时，用 `--inspect` 替换 `--upload-real-files`，也会打开申请页。已有附件版本时可加 `--prepared document_folder/submitted/job-版本号`，须与指定简历和职位一致，且简历仍在站点列表内。需要雇主答案时，按终端给出的临时路径写入 UTF-8 JSON，字段 `job_id` 为字符串，`answers` 以准确题干为键、完整选项文字为值，多选使用数组。未提供明确答案会超时退出。草稿测试不会计入提交名额。

## 4. 提交与核实

在线命令默认不会点击最终提交。额外的 `--submit` 才会允许程序在条件满足时提交。JobsDB `--max-jobs` 默认 35，限制本轮查看的不同卡片。`--daily-limit` 默认 50，限制同一数据库内两站当日的自动提交尝试，成功和结果未知都计入。它无法统计尚未导入的外部操作，也不保证每天成功 50 次。

遇到 `UNKNOWN` 时先核实平台记录和确认邮件。只有确认后才执行相应操作，示例中的平台和 ID 需替换为真实值。`sent` 记为已投，`not-sent` 释放名额并允许再试。命令只改本机记录。

```powershell
& $py main.py history | Select-String UnknownSubmission
# 已确认收到申请时使用以下命令。若确认未投出，将 sent 改成 not-sent。
& $py main.py resolve jobsdb 123 sent
```

个人配置、履历、职位库、投递日志、会话目录和抓取样本均留在本机。架构细节和旧版参考见 [设计索引](design/README.md)。
