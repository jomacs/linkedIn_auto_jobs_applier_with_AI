> **文档状态：历史文档（写于 2025-11-09，原 task-markdown/Jobsdb-form-answering.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

# Asked Question
I think I made a very supid action, I just release that jobsdb fixed each problem with unique code:
firstly, we can fetch the entire form by directly capture
form class, as now I observed, form class in application page only appear one-time. and form class is fixed with unique id form class="_1m3jlfo0"
then within the form, there are 2 different problems styles, 
one is filedset, correspond to single select problem matched by fieldset class and id=radiogroup, within it, question could be matched by legend class=_1m3jlfo0, and options matched by div class="_1m3jlfo0 _1tzn2gi5c _1tzn2gihk _1tzn2gi6w", observed that in different fieldset class, lengend class and divclass = "_1m3jlfo0 _1tzn2gi5c _1tzn2gihk _1tzn2gi6w" is genertic used, which means, it is fixed.

for dropdown problem, defined by div class and with generic used, fixed class="_1m3jlfo0 _1tzn2gi5c _1tzn2gihk _1tzn2gi6w", within it, question as mentioned before, could be fetched by label for="question_" and answer/options could be fetched by select class

for multi-choise checkbox problem, defined by div class and with generic used, fixed class="_1m3jlfo0 _1tzn2gi5c _1tzn2gihk _1tzn2gi70"; within it, question cannot be captued by special class, but based on fixed div class='_1m3jlfo0 _1tzn2gi5c _1tzn2gihk _1tzn2gi6w _1tzn2giic'; answer/option can be captured via input[type='checkbox'], filled or not can be detected by "aria-checked"=True/Flase.

based on these observation, it greatly simplified our step:
we can easily divide problem into pieces will maintain each problem intergrated with question-answer by these weird but genertic used div class index or ids, I dont know how to call it. But the question is, will these weird but fixed ids changed in future as a method or anti-crawl techniques? or it is jused a fixed platform setting for frontend build? now pls update the markdown based on newly discovered structure. and answer my concern, in CHINESE pls, while necessary terminology/sentences/short phrase remain english

for any vague part, pls double confirm on internet first

下面给出基于 Python + Selenium 的“抓取规范（markdown）”重写版，并针对你说的 multi‑choice（多选）题目“只有 hash class、没有明显语义锚点”的困难，提供专门的兜底算法与代码示例。最后依然简要回答“这些 hashed classes 是否稳定”的担忧，并给出可查证依据（已在线核对）。

重要前提（已双重确认）
- 2024‑02 起 JobStreet/JobsDB 并入 SEEK 的单一平台，前端技术栈与设计系统统一后，类名和实现细节处于持续演进状态。故不应将样式类名视为稳定契约。参见 JobStreet 官方合并公告（2024‑02‑21 马来西亚版、2024‑02‑27 印尼版）。([my.jobstreet.com](https://my.jobstreet.com/about/news/article/seek-jobstreet-jobsdb-unify?utm_source=openai))
- SEEK 的 Braid Design System 已迁移到 vanilla‑extract 并移除了 treat；vanilla‑extract 支持 identifiers=short/debug 等多种生成策略，类名可随构建模式变化，天然不保证稳定。([seek-oss.github.io](https://seek-oss.github.io/braid-design-system/releases/?utm_source=openai))
- 对自绘 checkbox/radio，选中态需读 aria‑checked；对表单分组/题干，应优先依赖 fieldset/legend、role="group"/"radiogroup"+aria‑labelledby 等可访问性语义。([developer.mozilla.org](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Roles/checkbox_role?utm_source=openai))

——

JobsDB 应用表单抓取规范（Python + Selenium，2025‑11‑08 更新）

TL;DR
- 优先“语义选择器”：form、fieldset/legend、label[for]/id/name、role、aria‑label/aria‑labelledby/aria‑checked。  
- 对单选/多选同时兼容“原生 input 与自绘 ARIA 组件”：checked 与 aria‑checked 双通道检测。  
- 多选题若无语义锚点，采用“就近最小公共祖先分组 + 文本启发 + 可选哈希类兜底”的三段式算法；必要时才用你观测到的 hashed class 作为弱依赖。

0) 运行环境建议
- Python 3.10+，selenium 4.18+，配合 WebDriverWait。  
- 建议使用 Chrome + chromedriver，或 Playwright（若后续考虑 :has 等高级选择器）。  
- 页面多为 CSR，需等待可交互再抓取。

1) 表单定位（避免绑定 hash）
- 首选：document.querySelector('form') 的首个可见可交互表单；或 form[role="form"], form[aria-label], form[action]。  
- 避免把 form.className="_1m3jlfo0" 当作唯一锚点（仅作兜底）。

2) 题块分割（grouping）
优先顺序：
- fieldset → question=legend 文本；group=该 fieldset。  
- [role="radiogroup"] 或 [role="group"] → question 取 aria‑label/aria‑labelledby 指向元素文本。  
- 下拉题以 label[for] 与对应 select#id 组合为一块。  
- 若均缺失，走“结构启发 + 多选兜底算法”。

3) 三类题型识别与抽取要点
- Single‑select（radio）
  - 原生：input[type=radio] + <label for>；自绘：*[role=radio] + aria‑checked。  
- Dropdown（select）
  - select + label[for=select.id]；options=select.options。  
- Multi‑choice（checkbox）
  - 原生：input[type=checkbox]；自绘：*[role=checkbox]；选中依 checked 或 aria‑checked。  
  - 组题干：fieldset>legend 或 [role=group][aria‑labelledby]；若无，则见第 5 节兜底。

1) 表单定位
首选（语义优先）
- CSS: main form, 或 document.querySelector('form') 取首个可见可交互表单。  
- 备选：form[aria-label], form[role="form"], form[action] 等。

不推荐（仅作兜底）
- 直接依赖 form.className="_1m3jlfo0" 等 hashed class。

2) 题块分割（“problem chunking”）
统一策略：把每个题块识别为一个“group”，抽取 question 文本与该 group 内所有选项。

候选选择器优先级
- fieldset: 使用 form querySelectorAll('fieldset')；question = fieldset > legend 的文本；group = 当前 fieldset。  
- WAI-ARIA: 使用 [role="group"]、[role="radiogroup"]；question = 通过 aria-labelledby 指向的元素文本，或 group 内第一层级标题/label 文本。  
- 结构兜底：以 label[for^="question_"] 为锚，按 DOM 邻接关系（下一个 select/选项容器）聚合为一块。

3) 题型识别与抽取

A. Single-select（radio）
- 题块识别：
  - 优先：fieldset 或 [role="radiogroup"]。  
  - 兜底：包含 ≥2 个 input[type="radio"] 或 [role="radio"] 的容器。
- Question 获取：
  - 优先：fieldset > legend。  
  - 兜底：aria-labelledby 指向的元素；或题块内第一个 label/标题文本。
- Options 获取：
  - 原生：group.querySelectorAll('input[type="radio"]')；label 用 <label for=...> 或相邻文本。  
  - 自绘：group.querySelectorAll('[role="radio"]')；选中判定用 [aria-checked="true"]。
- 选中状态：
  - 原生：input.checked。  
  - 自绘：elem.getAttribute('aria-checked') === 'true'。

B. Dropdown（select）
- 题块识别：
  - 以 label[for^="question_"] 为锚点；对应的 select#question_*。  
  - 或直接 group.querySelector('select')。
- Question 获取：
  - label[for=select.id] 文本。  
- Options 获取：
  - select.options（value 与 visibleText）。

C. Multi-choice（checkbox）
- 题块识别：
  - 优先：fieldset 或 [role="group"] 且内部含 ≥2 checkbox。  
  - 原生：input[type="checkbox"]；自绘：*[role="checkbox"]。  
- Question 获取：
  - 优先：fieldset > legend。  
  - 若无，可取容器内用于呈现题干的 heading/label（避免依赖 hashed class）。  
- Options 获取与选中：
  - 原生：input[type="checkbox"]，checked 属性为真即选中。  
  - 自绘：*[role="checkbox"][aria-checked="true"] 视为选中，并从 aria-label 或邻近 label 获取文案。

4) 数据结构（建议）
- questionId: 来自控件 id/name 或 label.for；无则以稳定文本+序号生成哈希。  
- questionText: 去除前后空白的题干文本。  
- type: 'radio' | 'select' | 'checkbox'。  
- options: [{value, label, selected}]；value 优先取控件 value；无则回退 label 文本。  
- meta: { locatorHints: { name, id, role, for }, groupIndex, lang }。

5) 选择器清单（示例，尽量避开 hashed class）
- 单选题块：
  - form fieldset:has(input[type="radio"]),  
    form [role="radiogroup"]  
- 下拉题块：
  - form label[for^="question_"] + * select,  
    form select  
- 多选题块：
  - form fieldset:has(input[type="checkbox"]),  
    form [role="group"]:has([role="checkbox"]),  
    form :is(input[type="checkbox"], [role="checkbox"])


6) 参考实现（Python + Selenium，可直接改造）
说明：
- 代码优先语义定位；仅在多选题且无语义锚点时启用 hash 兜底（你可把哈希常量替换成你实测值）。  
- 省略登录与翻页/虚拟化处理；若列表懒加载，建议滚动/逐页展开后再抓取。

```python
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict, Any, Tuple
import hashlib
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# --- 数据结构 ---

@dataclass
class OptionItem:
    value: Optional[str]
    label: str
    selected: bool

@dataclass
class QuestionBlock:
    questionId: str
    questionText: str
    type: str  # 'radio'|'select'|'checkbox'
    options: List[OptionItem]
    meta: Dict[str, Any]

# --- 基础工具 ---

def visible_text(el: WebElement) -> str:
    try:
        return (el.text or "").strip()
    except Exception:
        return ""

def attr(el: WebElement, name: str) -> Optional[str]:
    try:
        v = el.get_attribute(name)
        return v if v is not None else None
    except Exception:
        return None

def hash_id(*parts: str) -> str:
    base = "|".join(p for p in parts if p)
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]

def wait_form(driver, timeout=20) -> WebElement:
    # 仅示例：等待第一个可见 form
    form = WebDriverWait(driver, timeout).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "form"))
    )
    return form

def find_label_text_for_control(root: WebElement, control: WebElement) -> str:
    # 优先 <label for=id>
    cid = attr(control, "id")
    if cid:
        labels = root.find_elements(By.CSS_SELECTOR, f"label[for='{cid}']")
        for lb in labels:
            t = visible_text(lb)
            if t:
                return t
    # 其次 aria-label
    al = attr(control, "aria-label")
    if al:
        return al.strip()
    # 再次 aria-labelledby
    alb = attr(control, "aria-labelledby")
    if alb:
        texts = []
        for _id in alb.split():
            try:
                ref = root.find_element(By.ID, _id)
                tt = visible_text(ref)
                if tt:
                    texts.append(tt)
            except Exception:
                pass
        if texts:
            return " ".join(texts).strip()
    # 兜底：同级或父级的可见文本
    try:
        sib_text = control.find_element(By.XPATH, "following-sibling::*[1]").text.strip()
        if sib_text:
            return sib_text
    except Exception:
        pass
    try:
        parent_text = control.find_element(By.XPATH, "ancestor::*[1]").text.strip()
        return parent_text
    except Exception:
        return ""

def get_group_question_text(group: WebElement) -> str:
    # 优先 legend
    try:
        legend = group.find_element(By.CSS_SELECTOR, "legend")
        t = visible_text(legend)
        if t:
            return t
    except Exception:
        pass
    # aria-label/aria-labelledby
    al = attr(group, "aria-label")
    if al:
        return al.strip()
    alb = attr(group, "aria-labelledby")
    if alb:
        texts = []
        for _id in alb.split():
            try:
                ref = group.find_element(By.XPATH, f".//*[@id='{_id}']")
                tt = visible_text(ref)
                if tt:
                    texts.append(tt)
            except Exception:
                pass
        if texts:
            return " ".join(texts).strip()
    # 标题型节点
    for sel in ["h1,h2,h3,h4,h5,h6", "label[for^='question_']"]:
        try:
            el = group.find_element(By.CSS_SELECTOR, sel)
            t = visible_text(el)
            if t:
                return t
        except Exception:
            pass
    # 兜底：容器首个非选项子元素文本
    try:
        el = group.find_element(By.XPATH, "./*[not(self::input or self::*[@role='checkbox' or @role='radio'])][1]")
        t = visible_text(el)
        if t:
            return t
    except Exception:
        pass
    return ""

# --- 题型提取 ---

def extract_radio_group(group: WebElement) -> QuestionBlock:
    # 识别 radio 元素（原生 + 自绘）
    radios = group.find_elements(By.CSS_SELECTOR, "input[type='radio'], *[role='radio']")
    opts: List[OptionItem] = []
    for r in radios:
        role = attr(r, "role")
        if role == "radio":
            selected = (attr(r, "aria-checked") or "").lower() == "true"
            label = find_label_text_for_control(group, r)
            value = attr(r, "data-value") or attr(r, "value")
        else:
            selected = r.is_selected()
            label = find_label_text_for_control(group, r)
            value = attr(r, "value")
        opts.append(OptionItem(value=value, label=label, selected=selected))
    qtext = get_group_question_text(group)
    qid = hash_id(qtext or group.id if hasattr(group, "id") else group.get_attribute("outerHTML")[:64])
    return QuestionBlock(qid, qtext or "Single select", "radio", opts, meta={"locators": {"role": attr(group, "role")}})

def extract_dropdown(select_el: WebElement, form: WebElement) -> QuestionBlock:
    sid = attr(select_el, "id") or ""
    qlabel = ""
    if sid:
        try:
            lbl = form.find_element(By.CSS_SELECTOR, f"label[for='{sid}']")
            qlabel = visible_text(lbl)
        except Exception:
            pass
    if not qlabel:
        qlabel = find_label_text_for_control(form, select_el)

    opts: List[OptionItem] = []
    for opt in select_el.find_elements(By.CSS_SELECTOR, "option"):
        value = attr(opt, "value")
        label = visible_text(opt)
        selected = attr(opt, "selected") is not None
        opts.append(OptionItem(value=value, label=label, selected=selected))
    qid = hash_id(sid or qlabel or select_el.get_attribute("outerHTML")[:64])
    return QuestionBlock(qid, qlabel or "Dropdown", "select", opts, meta={"locators": {"id": sid}})

def extract_checkbox_group_semantic(group: WebElement) -> Optional[QuestionBlock]:
    # 尝试用语义分组抽取
    boxes = group.find_elements(By.CSS_SELECTOR, "input[type='checkbox'], *[role='checkbox']")
    if len(boxes) < 2:
        return None
    opts: List[OptionItem] = []
    for b in boxes:
        role = attr(b, "role")
        if role == "checkbox":
            state = (attr(b, "aria-checked") or "").lower()
            selected = state in ("true", "mixed")
        else:
            selected = b.is_selected()
        label = find_label_text_for_control(group, b)
        value = attr(b, "value") or attr(b, "data-value")
        opts.append(OptionItem(value=value, label=label, selected=selected))
    qtext = get_group_question_text(group)
    qid = hash_id(qtext or group.get_attribute("outerHTML")[:64])
    return QuestionBlock(qid, qtext or "Multi-choice", "checkbox", opts,
                         meta={"locators": {"role": attr(group, "role")}, "hashFallbackUsed": False})

# --- 多选题兜底：仅 hash 的情况 ---

HASH_MULTI_GROUP = "._1m3jlfo0._1tzn2gi5c._1tzn2gihk._1tzn2gi70"
HASH_QUESTION_HINT = "._1m3jlfo0._1tzn2gi5c._1tzn2gihk._1tzn2gi6w._1tzn2giic"

def group_by_lowest_common_ancestor(form: WebElement) -> List[WebElement]:
    # 以“包含 >=2 个 checkbox 的最浅祖先”为组容器
    candidates = form.find_elements(By.CSS_SELECTOR, "input[type='checkbox'], *[role='checkbox']")
    groups = []
    seen = set()
    for c in candidates:
        anc = c
        best = None
        # 限制向上层数，避免爬太高
        for _ in range(6):
            try:
                anc = anc.find_element(By.XPATH, "..")
            except Exception:
                break
            cnt = len(anc.find_elements(By.CSS_SELECTOR, "input[type='checkbox'], *[role='checkbox']"))
            if cnt >= 2:
                best = anc
            else:
                break
        if best:
            key = best.id if hasattr(best, "id") else best.get_attribute("outerHTML")[:128]
            if key not in seen:
                seen.add(key)
                groups.append(best)
    return groups

def extract_checkbox_group_hash_fallback(group: WebElement) -> Optional[QuestionBlock]:
    boxes = group.find_elements(By.CSS_SELECTOR, "input[type='checkbox'], *[role='checkbox']")
    if len(boxes) < 2:
        return None
    # 题干优先尝试 hash 提示区
    qtext = ""
    try:
        hint = group.find_element(By.CSS_SELECTOR, HASH_QUESTION_HINT)
        t = visible_text(hint)
        if t:
            qtext = t
    except Exception:
        pass
    if not qtext:
        qtext = get_group_question_text(group)
    # 选项
    opts: List[OptionItem] = []
    for b in boxes:
        role = attr(b, "role")
        if role == "checkbox":
            state = (attr(b, "aria-checked") or "").lower()
            selected = state in ("true", "mixed")
        else:
            selected = b.is_selected()
        label = find_label_text_for_control(group, b)
        value = attr(b, "value") or attr(b, "data-value")
        opts.append(OptionItem(value=value, label=label, selected=selected))
    qid = hash_id(qtext or group.get_attribute("outerHTML")[:64])
    return QuestionBlock(qid, qtext or "Multi-choice", "checkbox", opts,
                         meta={"locators": {"hashGroup": True}, "hashFallbackUsed": True})

# --- 主入口 ---

def extract_all_questions(driver) -> List[QuestionBlock]:
    form = wait_form(driver, timeout=30)
    results: List[QuestionBlock] = []

    # 1) fieldset 分块（优先 radio/checkbox）
    fieldsets = form.find_elements(By.CSS_SELECTOR, "fieldset")
    for fs in fieldsets:
        # 先尝试 radio
        if fs.find_elements(By.CSS_SELECTOR, "input[type='radio'], *[role='radio']"):
            results.append(extract_radio_group(fs))
            continue
        # 再尝试 checkbox
        cb = extract_checkbox_group_semantic(fs)
        if cb:
            results.append(cb)
            continue

    # 2) WAI-ARIA 分组
    aria_groups = form.find_elements(By.CSS_SELECTOR, "[role='radiogroup'],[role='group']")
    for g in aria_groups:
        if g.find_elements(By.CSS_SELECTOR, "*[role='radio']"):
            results.append(extract_radio_group(g))
        elif g.find_elements(By.CSS_SELECTOR, "input[type='checkbox'], *[role='checkbox']"):
            cb = extract_checkbox_group_semantic(g)
            if cb:
                results.append(cb)

    # 3) 下拉题（与上面不重叠时）
    selects = form.find_elements(By.CSS_SELECTOR, "select")
    for s in selects:
        results.append(extract_dropdown(s, form))

    # 4) 多选题兜底（无语义，仅 hash 或结构启发）
    # 4.1 结构启发：LCA 分组
    lca_groups = group_by_lowest_common_ancestor(form)
    for g in lca_groups:
        # 避免重复：若该组已被前面捕获，跳过（粗略基于 outerHTML 摘要）
        sig = hash_id(g.get_attribute("outerHTML")[:256])
        if any(sig == hash_id(x.meta.get("locators", {}).get("role", "") + x.questionId) for x in results):
            continue
        cb = extract_checkbox_group_semantic(g)
        if cb:
            results.append(cb)

    # 4.2 hash 类容器兜底（仅当确实存在）
    try:
        hash_groups = form.find_elements(By.CSS_SELECTOR, f"div{HASH_MULTI_GROUP}")
        for g in hash_groups:
            cb = extract_checkbox_group_hash_fallback(g)
            if cb:
                results.append(cb)
    except Exception:
        pass

    return results

# 使用示例（伪代码）
# driver.get("https://.../application")
# blocks = extract_all_questions(driver)
# for b in blocks:
#     print(asdict(b))
```

7) 健壮性与变更监控
- “语义优先 + hash 兜底”：仅在多选题且无语义锚点时启用哈希选择器；并将 meta.hashFallbackUsed 记为 true，便于后续监控。  
- 回归告警：题块总数突变、某题型 0 命中、hashFallbackUsed 占比上升，均应报警。  
- 可优先寻找 data‑qa / data‑testid / data‑automation 等测试钩子（若存在），其稳定性通常高于样式类。  
- 对自绘控件，务必读取 aria‑checked；它是规范化的状态来源。([developer.mozilla.org](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Roles/checkbox_role?utm_source=openai))

8) 关于“这些 hashed classes 会不会变？”
- 结论：很可能会变。vanilla‑extract 的 identifiers 可配置为 short/debug，且会随构建模式调整；Braid 也在持续更新（含移除 treat、升迁新构建工具 Crackle），因此“_1m3jlfo0”“_1tzn2gi5c” 这类类名并非稳定接口，更多是构建产物。([vanilla-extract.style](https://vanilla-extract.style/documentation/integrations/webpack/?utm_source=openai))
- 这不是专门的 anti‑crawl 手段，而是现代前端的正常实践（CSS Modules/vanilla‑extract 的“本地作用域 + 哈希”），不应作为抓取契约。([github.com](https://github.com/css-modules/css-modules?utm_source=openai))
- 建议：尽量依赖 fieldset/legend、role/aria‑labelledby、label[for]/id/name 等“语义锚点”，并将 hash 仅作为“最后一公里”兜底。([w3.org](https://www.w3.org/WAI/WCAG21/Techniques/aria/ARIA17.html?utm_source=openai))

9) 合规提醒
- 遵守目标站点 ToS 与 robots.txt；控制速率与重试；遇到登录、风控、CAPTCHA 请走人工流程。  
- 跨市场环境（JobStreet/JobsDB by SEEK）前端会分阶段迭代，定期回归测试非常必要。([my.jobstreet.com](https://my.jobstreet.com/about/news/article/seek-jobstreet-jobsdb-unify?utm_source=openai))

参考与佐证
- SEEK 合并 JobStreet/JobsDB 并入单一平台（2024‑02 官方公告，MY/ID 版本）。([my.jobstreet.com](https://my.jobstreet.com/about/news/article/seek-jobstreet-jobsdb-unify?utm_source=openai))
- Braid Design System 发布记录与站点（移除 treat、采用 vanilla‑extract、Crackle 等）。([seek-oss.github.io](https://seek-oss.github.io/braid-design-system/releases/?utm_source=openai))
- vanilla‑extract identifiers（short/debug，可配置）。([vanilla-extract.style](https://vanilla-extract.style/documentation/integrations/webpack/?utm_source=openai))
- WAI‑ARIA checkbox/aria‑checked 语义与分组模式（MDN/W3C/APG）。([developer.mozilla.org](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Roles/checkbox_role?utm_source=openai))
- CSS Modules（本地作用域与哈希类名理念）。([github.com](https://github.com/css-modules/css-modules?utm_source=openai))

如果你愿意，我可以把上述代码直接接入你现有的 Selenium 脚本（保留你实测的 hash 选择器），并加一套“表单结构健检 + 命中率统计 + 报警”小模块，方便你持续监控 hash 依赖的风险。

---
Learn more:
1. [SEEK, Jobstreet and Jobsdb unify marketplace platforms, transforming APAC employment landscape | Jobstreet](https://my.jobstreet.com/about/news/article/seek-jobstreet-jobsdb-unify?utm_source=openai)
2. [Releases — Braid Design System](https://seek-oss.github.io/braid-design-system/releases/?utm_source=openai)
3. [ARIA: checkbox role - ARIA | MDN](https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Reference/Roles/checkbox_role?utm_source=openai)
4. [ARIA17: Using grouping roles to identify related form controls | WAI | W3C](https://www.w3.org/WAI/WCAG21/Techniques/aria/ARIA17.html?utm_source=openai)
5. [Webpack — vanilla-extract](https://vanilla-extract.style/documentation/integrations/webpack/?utm_source=openai)
6. [GitHub - css-modules/css-modules: Documentation about css-modules](https://github.com/css-modules/css-modules?utm_source=openai)


