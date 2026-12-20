"""从 JobsDB 职位详情读取字段，调用方负责导航和申请决策。"""

from urllib.parse import urlsplit

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait


def read_detail_fields(sidebar: WebElement) -> dict[str, str]:
    """读取侧栏或独立详情页中的可见摘要；站点未披露的字段返回空串。"""
    selectors = {
        "title": 'h1[data-automation="job-detail-title"]',
        "company": '[data-automation="advertiser-name"]',
        "location": '[data-automation="job-detail-location"]',
        "description": '[data-automation="jobAdDetails"]',
        "work_style": '[data-automation="job-detail-work-type"]',
        "salary": '[data-automation="job-detail-salary"]',
    }
    fields = {}
    for name, selector in selectors.items():
        elements = sidebar.find_elements(By.CSS_SELECTOR, selector)
        fields[name] = elements[0].text.strip() if elements else ""
    return fields


def success_page(url: str, job_id: str) -> bool:
    page = urlsplit(url)
    return (page.scheme == "https" and page.netloc == "hk.jobsdb.com"
            and page.path.rstrip("/") == f"/job/{job_id}/apply/success")


def attachments_visible(driver: WebDriver, resume: str, letter: str) -> bool:
    """只有两个本轮文件名都出现在审阅页，才允许继续。"""
    if driver.find_elements(By.CSS_SELECTOR, '[data-testid="cover-letter-dont"]'):
        return False
    for marker in ("resume-upload", "cover-letter-upload"):
        matches = driver.find_elements(By.CSS_SELECTOR, f'[data-testid="{marker}"]')
        if len(matches) != 1 or not matches[0].is_displayed():
            return False
    text = driver.find_element(By.TAG_NAME, "body").text
    return bool(resume and letter and resume in text and letter in text)


def listing_cards(driver: WebDriver) -> list[WebElement]:
    for selector in ('article[data-testid="job-card"]', 'article[data-card-type="JobCard"]', '.job-card'):
        cards = driver.find_elements(By.CSS_SELECTOR, selector)
        if cards:
            return cards
    return []


def detail_panel(driver: WebDriver) -> WebElement | bool:
    # 等待导航完成后再按实际页面选取容器，避免在点击后立即猜测 URL。
    name = "jobDetailsPage" if urlsplit(driver.current_url).path.startswith("/job/") else "splitViewJobDetailsWrapper"
    panels = driver.find_elements(By.CSS_SELECTOR, f'div[data-automation="{name}"]')
    visible = [panel for panel in panels if panel.is_displayed()]
    return visible[0] if len(visible) == 1 else False


def already_applied(panel: WebElement) -> bool:
    # 初始 HTML 可能仍带着 Quick Apply，登录态加载后才会显示已投日期。
    return any(line.strip().casefold().startswith("you applied on ") for line in panel.text.splitlines())


def apply_link(sidebar: WebElement) -> WebElement | None:
    if already_applied(sidebar):
        return None
    for selector in ('a[data-automation="job-detail-apply"]', 'a[href*="/apply"]'):
        visible = [link for link in sidebar.find_elements(By.CSS_SELECTOR, selector)
                   if link.is_displayed() and link.is_enabled()]
        if visible:
            return visible[0] if len(visible) == 1 else None
    return None


STEPS = ("", "/role-requirements", "/role-requirement", "/profile", "/review")


def step(driver: WebDriver, job_id: str) -> str:
    url = urlsplit(driver.current_url)
    base = f"/job/{job_id}/apply"
    path = url.path.rstrip("/")
    if url.scheme != "https" or url.netloc != "hk.jobsdb.com" or not path.startswith(base):
        raise ValueError("不是目标职位的申请页面")
    suffix = path[len(base):]
    if suffix not in STEPS:
        raise ValueError("申请页面不在允许的步骤内")
    return suffix


def checked_continue(driver: WebDriver, job_id: str, expected: str) -> None:
    if expected not in STEPS[:-1] or step(driver, job_id) != expected:
        raise ValueError("禁止在当前步骤继续")
    if expected == "/profile":
        # 地址先变化，旧页面的 Continue 可能还没卸载。等到资料区真正渲染。
        WebDriverWait(driver, 40).until(lambda d: d.find_elements(By.CSS_SELECTOR, '[data-automation="add-role"]'))
    buttons = driver.find_elements(By.CSS_SELECTOR, 'button[data-testid="continue-button"]')
    active = [b for b in buttons if b.is_displayed() and b.is_enabled()]
    if len(active) != 1 or active[0].text.replace("\u2060", "").strip() != "Continue":
        raise ValueError("没有唯一可用的 Continue 按钮")
    if step(driver, job_id) != expected:
        raise ValueError("页面已改变")
    active[0].click()


def ensure_selected_resume(driver: WebDriver, name: str) -> None:
    # 文件名也可能只在历史列表中。若有可选项，必须确认本次文件已勾选。
    labels = [el for el in driver.find_elements(By.CSS_SELECTOR, "label[for]") if name in el.text]
    if not labels:
        return
    if len(labels) != 1:
        raise ValueError("相同名称的简历不唯一")
    radio = driver.find_element(By.ID, labels[0].get_attribute("for"))
    if radio.get_attribute("type") != "radio":
        raise ValueError("未知简历选择控件")
    if not radio.is_selected():
        labels[0].click()
        WebDriverWait(driver, 5).until(lambda d: radio.is_selected())
    print("确认简历已被选中")


def wait_for_upload_fields(driver: WebDriver) -> None:
    """头像也是文件输入框，必须分别锁定两个文档控件。"""
    WebDriverWait(driver, 45).until(lambda d: all(len(d.find_elements(
        By.CSS_SELECTOR, f"input#{name}-fileFile[data-testid='file-input']")) == 1
        for name in ("resume", "coverLetter")))
