# JobsDB 定向投递与 LinkedIn 审阅验证

[运行入口](README.md) · [模块边界](design/v1.md)

## 真实账号结果

- JobsDB 本轮成功 5 份，成功页的职位 ID 和历史库逐一核对。复用同一份有本地归档的工程师简历，上传 5 封按公司和职位替换的求职信。雇主问题按资料确认后回读，不修改公开档案。此前已投的职位单独记为 Applied，不计入本轮。职位清单及回答不提交到 Git。
- 评分使用现有 xAI 模型，未查询余额。初版提示曾得到缺少职位信息的回复。分离系统规则和职位正文后，5 份入选岗位得到 8–9 分。少数边界岗位重复评分会浮动。本轮逐份复核了实际职责、硬性条件和提交对象，模型本身不会从评分脚本触发投递。
- LinkedIn 真实 Easy Apply 有联系方式、9 个历史附件单选项和最终审阅页。原有选中项可预览，能读取文件名与 Submit application。另行用工程师版做内容匹配时，没有能安全复用的文件，停在附件页。两份与通用版同名的记录也不是相同内容。没有上传、点击最终提交或验证真实回执。站点可能保留草稿。
- 本地 Chrome 的虚构页面验证了连续 Next、确认答案、选项不符、缓存命中、只许缓存、上传、审阅和模拟成功回执。模拟缓存测试替代了远端摘要读取。真实岗位未展示额外问答。

## 复核与复测

以下命令在项目根目录运行。测试命令使用临时数据，在线检查则会打开账号页面。不要同时启动两个占用同一 Chrome 会话的任务。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m unittest discover -s checks -p 'check_*.py'
& $py -X utf8 -m checks.browser_smoke --driver $chromeDriverPath
& $py -X utf8 -m checks.jobsdb_candidates --search ai-engineer --page 1
& $py -X utf8 -m checks.jobsdb_candidates --ids $jobId
& $py -X utf8 -u -m checks.jobsdb_reviewed --ids $jobId
& $py -X utf8 -m checks.linkedin_draft $linkedinId --inspect-review
```

- `$chromeDriverPath` 为本机匹配的 ChromeDriver 路径。其他两个变量为各自平台的数字职位 ID。
- `jobsdb_candidates` 只采集，指定搜索时会合并旧日志。`checks.compare_screen --ids` 单独使用 xAI 评分，会消耗额度。
- `jobsdb_reviewed` 是本轮定向复核工具，只处理已采集、逐条审阅的 ID，最多 10 个。它检查硬性条件，模型分数由操作人另外核对。使用特定 B 版模板的临时副本，修正行业和年限描述，原模板未改动。默认进入草稿并上传求职信，仅额外的 `--submit` 允许提交。没有雇主题时不会再次询问。有题时在 900 秒内按终端给出的路径写入题干和答案，格式见[单岗位草稿验收](README.md#jobsdb-单岗位草稿验收)。
- `linkedin_draft --inspect-review` 只预览原有选择，不代表所选材料已核实。换成 `--verify 路径` 可用本机 PDF 检查能否从现有附件安全复用。这两种检查都不会提交。正式入口使用已核对的材料包。

### LinkedIn 确认表

在 `data_folder/` 下另存独立 JSON。示例仅用于说明格式，按真实的题干、选项与职业资料填写。不要把材料包里的建议答案直接当作确认表。

```json
{"platform":"linkedin","job_id":"123","answers":{"Years?":"1","Language?":"English"}}
```

同一页面的题干须唯一。当前支持有明确标签的单行文本、数字、文本区、下拉和带 fieldset 及 legend 的单选题。未匹配的控件交给人工处理。提交开关和防重复记录见[运行入口](README.md)。
