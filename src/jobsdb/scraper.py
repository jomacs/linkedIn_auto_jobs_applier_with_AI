"""从 JobsDB 职位详情读取字段，调用方负责导航和申请决策。"""

from urllib.parse import urlsplit

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement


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


def apply_link(sidebar: WebElement) -> WebElement | None:
    for selector in ('a[data-automation="job-detail-apply"]', 'a[href*="/apply"]'):
        visible = [link for link in sidebar.find_elements(By.CSS_SELECTOR, selector)
                   if link.is_displayed() and link.is_enabled()]
        if visible:
            return visible[0] if len(visible) == 1 else None
    return None
