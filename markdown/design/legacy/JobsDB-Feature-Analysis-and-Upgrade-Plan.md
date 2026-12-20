> **文档状态：历史文档（写于 2026-03-23，原 task-markdown/JobsDB-Feature-Analysis-and-Upgrade-Plan.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

# JobsDB 功能分析与升级计划

> 分析日期：2026-03-23  
> 涉及文件：`src/jobsdb/jobsdb_easy_applier.py`、`src/utils/simplifed_gpt.py`、`src/utils/strings.py`、`src/logging/logbase.py`

---

## 一、翻页检测（下一页按钮）

### 现状分析：**当前不存在翻页逻辑**

在 `iterate_and_apply_jobs()` 中，主循环逻辑如下：

```
for iteration in range(max_iterations=50):
    cards = _get_all_job_cards()          # 只抓当前已加载的卡片
    for card in cards:
        if card_id in seen_job_ids: skip
        process(card)
        seen_job_ids.add(card_id)

    if new_jobs_processed == 0:
        break                             # 停止——但从不换页
```

关键缺陷：
- `get_platform_selectors()` 里虽然定义了 `next_button` 列表（含 `"Next"`、`"Continue"` 的文字选择器），**但这个方法返回值从未被任何地方调用使用**，是纯装饰性代码。
- 循环终止条件是"本轮没有新任务"，第一页处理完毕后第二轮扫描同一页仍为 0 新任务，直接退出，**永远不会翻到第二页**。

### 应如何实现翻页

JobsDB 分页方式：URL 参数分页（`?page=2`）或页面底部有 `<a>` / `<button>` 翻页元素。

**方案：URL 参数分页（推荐，最稳定）**

```
base_url = "https://hk.jobsdb.com/ai-engineer-jobs?daterange=14"

page = 1
while True:
    driver.get(f"{base_url}&page={page}")
    wait_for_cards()
    cards = _get_all_job_cards()
    if not cards:
        break                  # 无卡片说明已超出最后一页

    process_all_cards(cards)
    page += 1
```

**方案：DOM 翻页按钮点击**

```
CSS selector: 'a[data-automation="page-next"]'
             或 'a[aria-label="Next page"]'
```

检测逻辑：
```
next_btn = find_element('a[data-automation="page-next"]')
if next_btn exists and is_enabled:
    click(next_btn)
    wait_for_new_cards()
else:
    break   # 最后一页
```

**改造位置**：在 `iterate_and_apply_jobs()` 外层循环中，将按卡片遍历改为按页遍历，内层仍是当前卡片处理逻辑。

---

## 二、每日投递上限锁（50 jobs/day locker）

### 现状分析：**完全没有此功能**

当前系统无任何每日配额限制；日志虽按天记录但只用于查阅，不用于计数控制。

### 设计原则

**读取已有日志 → 统计今日已成功投递数量 → 超出则拒绝继续**

锁应在 `iterate_and_apply_jobs()` 的每一次投递决策前触发，而非仅在启动时检查一次。

### 实现位置：`logBase` 扩展

在 `logBase` 中增加一个查询方法：

```python
# logBase 新增方法
def get_today_applied_count(self) -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(self.log_path, f"{today}_log.json")
    records = self._load_existing_records(path)    # 已有方法，复用
    return sum(1 for r in records if r.get("applied") is True)
```

### 调用位置：`_process_single_job_card()` 入口

```python
def _process_single_job_card(self, card, job_id) -> bool:
    DAILY_LIMIT = 50

    applied_today = self.logging_system.get_today_applied_count()
    if applied_today >= DAILY_LIMIT:
        utils.printyellow(f"JobsDB: 今日已投递 {applied_today} 份，达到上限，停止。")
        raise DailyLimitReachedException()   # 自定义异常，由外层捕获并 break 主循环

    # ... 正常流程
```

外层 `iterate_and_apply_jobs()` 中捕获此异常并退出循环：

```python
except DailyLimitReachedException:
    utils.printyellow("JobsDB: 每日上限触发，终止本轮迭代。")
    break
```

### 关于 txt 计数文件（备选方案）

如果觉得每次计数都要扫描全部 JSON 太慢，可以在日志目录维护一个 `daily_counter.txt`：

```
格式：2026-03-23,37
```

每次成功投递后 +1，启动时读取；日期变化时自动归零。  
但目前日志文件一天最多几十条，直接扫描 JSON 已经足够快，**不建议额外维护状态文件**增加同步负担。

---

## 三、AI 回答链路定位

### 系统整体结构

```
用户问题（表单题）
    │
    ▼
SimplifedGPT.standard_simplified_profile_chain(question)
    │
    ├─ [Step 1] 路由 Chain：判断属于哪个简历章节
    │       Prompt 位置：该方法内 section_prompt 字符串（inline，非 strings.py）
    │       模型输出示例："Experience Details"
    │
    └─ [Step 2] 章节专用 Chain：用对应简历内容回答问题
            Prompt 位置：src/utils/strings.py 中各 *_template 变量
            返回值：逗号分隔字符串，.split(",") 后得到 list
```

### 各模板与对应文件位置一览

| 功能 | 调用入口 | Prompt 变量 | 位置 |
|------|----------|-------------|------|
| 职位名称清洗 | `job_info_parser()` | `strings.job_info` | `strings.py:15` |
| 简历文档选择 | `job_info_parser()` | `strings.document_selection` | `strings.py:33` |
| 章节路由分类 | `standard_simplified_profile_chain()` | 内联 `section_prompt` | `simplifed_gpt.py:38~56` |
| 工作经验回答 | 路由后调用 | `strings.experience_details_template` | `strings.py:198` |
| 在港工作签证 | 路由后调用 | `strings.visa_in_hk_template` | `strings.py:92` |
| 开发岗位年限 | 路由后调用 | `strings.develop_role_template` | `strings.py:109` |
| 编程语言技能 | 路由后调用 | `strings.programming_language_template` | `strings.py:127` |
| 在职/到岗时间 | 路由后调用 | `strings.availability_template` | `strings.py:253` |
| 薪资期望 | 路由后调用 | `strings.salary_expectations_template` | `strings.py:271` |
| 语言能力 | 路由后调用 | `strings.languages_template` | `strings.py:309` |

### 模型与 Chain 构建

- **模型**：`ChatXAI`，默认 `grok-3-mini`，temperature=0.4
- **Chain 构建**：`_create_chain(template)` → `ChatPromptTemplate | llm | StrOutputParser`
- **文件**：`src/utils/simplifed_gpt.py`，类 `SimplifedGPT`

### 常见修改场景对应位置

| 想改的内容 | 去哪里改 |
|-----------|---------|
| 修改某个问题的回答逻辑/措辞 | `strings.py` 对应 `*_template` |
| 修改职位名称清理规则 | `strings.py` → `job_info` 变量 |
| 修改文档选择的判断逻辑 | `strings.py` → `document_selection` 变量 |
| 新增一类问题的回答 | 在 `strings.py` 增加新 template，在 `simplifed_gpt.py` 的 `chains` dict 和 `section_prompt` 中注册 |
| 修改章节路由规则 | `simplifed_gpt.py` → `standard_simplified_profile_chain` 内的 `section_prompt` |
| 换模型 | `simplifed_gpt.py` → `SimplifedGPT.__init__` 中的 `model_name` |

---

## 总结：三项待实现任务

| # | 功能 | 当前状态 | 改动范围 |
|---|------|----------|----------|
| 1 | 翻页检测 | ❌ 完全缺失 | `iterate_and_apply_jobs()` 改为按页循环 |
| 2 | 每日50条锁 | ❌ 完全缺失 | `logBase` 增加计数查询；`_process_single_job_card` 增加前置检查 |
| 3 | AI 链路定位 | ✅ 已存在，位置已明确 | 无需改造，按上表修改对应 template 即可 |
