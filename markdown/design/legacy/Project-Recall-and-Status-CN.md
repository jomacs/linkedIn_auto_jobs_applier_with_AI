> **文档状态：历史文档（写于 2025-11-03，原 task-markdown/Project-Recall-and-Status-CN.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

# 项目回忆与现状梳理（LinkedIn AIHawk + JobsDB）

## 概览
本项目是一个基于 Selenium 的自动化求职系统，最初支持 LinkedIn 的「Easy Apply」自动投递，并集成 GPT 生成/选择表单答案与简历材料。当前分支正在推进 JobsDB 平台的集成，实现双平台投递能力。

- 入口：`main.py`（带 CLI 参数，可选择平台：linkedin / jobsdb）
- 核心模块：认证（Authenticator）+ 求职管理（JobManager）+ 表单投递（EasyApplier）+ GPT 问答（gpt.py）
- 配置来源：`env/` 下 YAML（三件套）
  - `secrets.yaml`（邮箱/密码/OpenAI Key）
  - `config.yaml`（搜索条件、黑名单等）
  - `plain_text_resume.yaml`（简历结构化信息）

## 运行主流程（高层级）
1. 启动与配置校验（读取 env/ 下 YAML，校验字段）
2. 初始化浏览器与组件（Selenium + ChromeOptions 反检测）
3. 登录认证（平台对应的 Authenticator）
4. 搜索职位 + 迭代分页（JobManager）
5. 逐个职位执行「Easy Apply」（EasyApplier + GPT 问答）
6. 结果记录（success/failed/skipped 到 `env/output/*.json`）

## 模块职责与关键文件
- 入口与装配：
  - `main.py`：解析配置、初始化浏览器与各组件、根据 `--platform` 选择平台并调用 Facade。
  - `src/linkedIn_bot_facade.py`、`src/jobsdb_bot_facade.py`：统一编排组件（认证→应用）。
- 认证层：
  - `src/linkedIn_authenticator.py`：处理 LinkedIn 登录与安全挑战。
  - `src/jobsdb_authenticator.py`：JobsDB 登录（邮箱→验证码）流程；当前采用半自动方案（用户在浏览器输入验证码，系统监控 URL 跳转确认登录）。
- 求职管理：
  - `src/linkedIn_job_manager.py`：构造搜索 URL、翻页、抽取卡片信息、过滤黑名单、调用 EasyApplier。
  - `src/jobsdb_job_manager.py`：适配 JobsDB 搜索与卡片解析（多选择器兜底、中文提示），并创建 JobsDB 的 EasyApplier。
- 表单投递：
  - `src/linkedIn_easy_applier.py`：处理 Modal 多步表单、上传简历/封面、答题、提交/丢弃。
  - `src/jobsdb_easy_applier.py`：适配 JobsDB 页面跳转式表单（非 Modal），多页面识别、提交与返回列表。
- AI 问答与生成：
  - `src/gpt.py`：封装 GPT 问答（文本/多选/数字）、职位 JD 总结、决定上传简历或封面；使用链式模板（LangChain Core 组件：ChatPromptTemplate | 模型 | StrOutputParser）。
- 通用与基类：
  - `src/base_authenticator.py`、`src/base_job_manager.py`、`src/base_easy_applier.py`：抽象通用流程与复用逻辑。
  - `src/utils.py`：Chrome Options、滚动/延迟、人类化交互、打印工具等。

## 数据流与调用关系（简图）
```
main.py
  └─> {LinkedInBotFacade | JobsDBBotFacade}
        ├─> Authenticator.start()  # 登录
        └─> JobManager.start_applying()  # 搜索 + 投递
              ├─> 构造搜索 URL + 翻页
              ├─> 提取职位卡片（title/company/location/link/apply_method）
              ├─> 过滤黑名单 + 去重
              └─> EasyApplier.job_apply(job)
                    ├─> 读取职位描述 + GPT 上下文
                    ├─> 识别表单元素（文本/数字/单选/下拉/上传）
                    ├─> 调 GPT 生成/选择答案
                    ├─> 逐页 Next / Submit
                    └─> 回到列表，记录结果
```

## 反检测与稳健性
- 浏览器配置（`utils.chromeBrowserOptions()`）：去自动化开关、性能优化、禁图/禁样式以提速。
- 行为人类化：随机延迟、慢速滚动、可选鼠标动作链。
- 速率控制与休眠：分页最短驻留时间 + 定期长休眠，避免触发风控。
- 弹窗/错误兜底：提交失败时关闭弹窗或回退到列表，继续下一个职位。

## JobsDB 集成现状（feat/jobsdb 分支）
已实现（与文档一致或部分一致）：
- `main.py` 已支持 `--platform jobsdb` 切换，并装配：
  - 认证：`JobsDBAuthenticator`
  - 工作管理：`JobsDBJobManager`（其内创建 `JobsDBEasyApplier`）
- `src/jobsdb_authenticator.py`
  - 登录 URL 使用 OAuth 登录页：`https://hk.jobsdb.com/oauth/login/?returnUrl=%2F`
  - 登录检测：URL 与若干 Profile/Menu 选择器双重校验
  - Cookie 弹窗处理：`handle_cookie_consent()`
  - 验证码流程：
    - 自动输入邮箱 + 触发“发送验证码”
    - 统一的 `handle_security_check()`/URL 监控（人工在浏览器输入验证码，系统监控跳转完成）
    - 去除了独立的 `handle_verification_code/submit_verification_code`（符合你最近的建议：只保留一个“安全检查/验证码监控”函数即可）
- `src/jobsdb_job_manager.py`
  - 搜索 URL、分页（20/页）、结果等待
  - 职位卡片解析：多选择器兜底（title/company/location/link/apply_method），含中文错误提示
  - 无职位判定、滚动加载
- `src/jobsdb_easy_applier.py`
  - 页面跳转式表单流（非 Modal）：多页识别、Next/Submit 按钮多选择器
  - 文本/下拉/单选/复选/上传字段处理，接入 GPT；通用兜底（按按钮文案）
  - 失败回退：back 或直接回到搜索页

待完成 / 待验证：
- 选择器精细化与稳定性：
  - 列表页容器、卡片字段的 CSS 选择器需根据实际页面校正（参考 `task-markdown/JobsDB_CSS_Selector_Configuration_Guide.md`）。
- 表单完整链路的实测：
  - JobsDB 的多页表单复杂度与 LinkedIn 不完全一致，需端到端演练并补充异常分支（例如必填校验提示、文件上传控件差异）。
- Cookie 方案（可选增强）：
  - 文档已给出 Cookie 登录的混合策略（先 Cookie，失败回退邮箱验证码），代码尚未落地。

风险点：
- JobsDB 页面结构可能变动，需定期更新选择器。
- 邮箱验证码流程依赖人工输入（半自动），无法 24/7 全自动。
- 速率/风控策略需保守，避免账号异常。

## 与文档的一致性对照
- 《Project-Overview.md》：整体架构与流程一致；JobsDB 复用比例高（JobManager/EasyApplier ~85-90%）。
- 《Implementation-Status.md》：标记 Step 2（JobsDB 核心）基本完成；与当前代码吻合。
- 《JobsDB-Integration-Plan.md》：主干架构与文件命名一致；平台编排器（Platform Orchestrator）暂未实现，当前通过 `--platform` 在 `main.py` 切换。
- 《JobsDB-Authentication-Analysis.md》：已采用“半自动邮箱验证码 + URL 监控”的首选方案；Cookie 作为增强功能保留规划。
- 《JobsDB_CSS_Selector_Configuration_Guide.md》：代码中已预埋多套选择器，仍需你在真实页面上核准与微调。

## 下一步建议（可直接执行）
1. 选择器校准（高优先）：
   - 依据指南手动检查并更新以下选择器：
     - 列表页容器与卡片字段（标题/公司/地点/链接/Apply 按钮）
     - 表单页的输入、下拉、单选、多选、上传、Next/Submit 按钮
   - 建议先在 1~2 个具体职位样本上验证端到端流程。
2. 强化登录稳健性（中优先）：
   - 在 `JobsDBAuthenticator.request_verification_code()` 中补充更多稳妥的 XPATH 文案匹配（目前已含部分 contains 文案，建议加上大小写规避与常见同义词）。
   - 将 `handle_security_check()` 的“检测到验证码页 → 监控 URL 直至登录完成”的逻辑路径再延长一点可用时间，并在超时后提示二次人工确认。
3. 可选：实现 Cookie 混合登录（增强）：
   - 从 `secrets.yaml` 读取 cookies，先尝试注入；失败回退到现有邮箱验证码。
   - 登录成功后自动提取 cookies 写回（或打印）供后续复用。
4. 实测与日志化：
   - 对 `jobsdb_*` 模块增加关键步骤日志（已部分有 printyellow/printred），便于定位失败步骤。
   - 在 `env/output/` 记录 JobsDB 的投递成功/失败/跳过数据（与 LinkedIn 一致）。

## 本次代码调整要点回顾（你之前的建议已落实）
- 将“验证码输入与提交”两步合并为一个统一的“安全/验证码处理”函数，通过 URL 变化来判定登录是否完成；用户在浏览器中直接输入验证码即可，系统只负责等待与监控。
  - 相关文件：`src/jobsdb_authenticator.py`
  - 影响范围：登录流程更简洁，避免脆弱的输入框选择器与点击动作；更接近实际可维护的半自动策略。

## 受影响/关键文件一览
- 入口与平台切换：`main.py`
- JobsDB：
  - 认证：`src/jobsdb_authenticator.py`
  - 编排：`src/jobsdb_bot_facade.py`
  - 搜索：`src/jobsdb_job_manager.py`
  - 投递：`src/jobsdb_easy_applier.py`
- LinkedIn（对照/复用参考）：
  - `src/linkedIn_authenticator.py`
  - `src/linkedIn_job_manager.py`
  - `src/linkedIn_easy_applier.py`
- AI 问答：`src/gpt.py`
- 基类/工具：`src/base_*.py`、`src/utils.py`

## 验收建议
- 登录：在 JobsDB 登录页输入邮箱→发送验证码→浏览器中手动输入→URL 跳转至 profile/member/dashboard 视为成功。
- 搜索：指定 1 个职位与 1 个地点，能翻页抓取 ≥1 条卡片信息（title/company/location/link/apply_method）。
- 投递：在样本职位上完成 1 次 Quick Apply，表单页能被识别、问题能被 GPT 回答、流程能 Next/Submit 并返回列表。
- 结果文件：`env/output/success.json`/`failed.json`/`skipped.json` 有新增记录。

—— 以上内容可作为你快速恢复项目上下文与继续推进 JobsDB 集成的“作战手册”。如需，我可以按照你的实际页面截图/HTML 继续快速校准选择器并打通端到端流程。