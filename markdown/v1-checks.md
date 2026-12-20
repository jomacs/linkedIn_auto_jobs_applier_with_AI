# V1 验证记录

[使用说明](README.md) · [设计和调用链](design/v1.md)

## 本次变更

- `0ac7b02` 将两条分支合并到 `fix/upload-coverletter`，保留准备命令与明确指定平台的浏览器命令。
- `94488fa` 把两份 DOCX 模板接入同一替换器，增加跨平台职位和文件版本测试。
- `353d12a` 修复 JobsDB 限额、提交前占位、成功确认和日志退出。
- `3ffcabd` 增加 LinkedIn 单岗位审阅、JobsDB 双附件核对、模型供应商选择和答题校验。没有部署 Agent、MCP 服务或定时任务。

## 复现

在仓库根目录运行。Chrome 和 Word 两项需要相应的本机程序。`$driver` 填本机可用的 ChromeDriver 路径。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m unittest discover -s checks -p "check_*.py" -v
& $py -X utf8 -m checks.browser_smoke --driver $driver
& $py -X utf8 -m checks.word_smoke
git -c core.whitespace=cr-at-eol diff --check 8de05f4 HEAD
```

## 实测边界

- Windows、Python 3.11.7，35 项自动化测试全部通过。测试覆盖 CLI、两站同号职位、快照、模板跨样式节点、PDF 原样复制、旧日志、提交超时、进程重启、并发竞争、每日限额和模型路由。模型返回使用本地测试数据，未联网验证供应商、模型名或余额。
- coverage.py 启用分支统计和 CLI 子进程追踪。入口、准备命令、模板、历史库、LinkedIn 审阅、日志六个模块合计 83%。加入 JobsDB 旧执行器、两站 DOM 读取、在线入口和材料生成共 11 个模块后为 51%。单独运行的 Chrome 和 Word 验收未计入。
- 私有页面样本使用虚构履历和模拟答案。JobsDB 识别七道问题，走到第四步并保留需核对的附件警告。LinkedIn 四份样本可关联同一申请，第二步只有上传按钮，无法确认真实文件框。模拟成功页不作为真实提交凭证。
- 18 份旧日志导入临时 SQLite 得到 533 个唯一职位，其中 298 个标记为已申请。12 月 12 日样本为 58 个职位，22 个标记为已申请。未改写原始日志或将记录写入日常使用的数据库。
- 六套本地 DOCX 模板分别用测试公司、职位替换，源文件摘要未变，三份 PDF 简历可读取。另用虚构文档启动独立 Word，导出 PDF 后读取正文核对替换结果。pywin32 在初始化时报告旧 COM 缓存警告，导出成功。没有逐页检查实际简历的视觉排版。
- Chrome 159 在本地虚构 HTML 上执行 Selenium。JobsDB 从列表卡片、侧栏、上传、单选、下拉、资料页走到模拟成功页。LinkedIn 测试审阅模式及本轮简历回显后的模拟提交。站点地址由测试代码映射，浏览器未使用真实账号或访问职位。真实页面的登录、动态控件、服务端上传和回执仍待核对。
- 未在 Ubuntu 或 WSL 上执行，未验证旧版 LibreOffice 转换路径。线上不确定的步骤需要人工核实。当前验证结果不能证明可全天候无人值守投递。
