"""读取 LinkedIn 的登录态搜索结果页。"""

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement

from src.utils.utils import scroll_slow


class ListingStructureError(Exception):
    """预期的职位列表结构缺失，调用方可据此区分空列表与解析失败。"""


def read_job_tiles(driver: WebDriver) -> list[WebElement]:
    """滚动已有结果区并读取卡片；不打开详情或申请弹窗。"""
    results = driver.find_elements(By.CLASS_NAME, "jobs-search-results-list")
    if not results:
        raise ListingStructureError("未找到 LinkedIn 搜索结果区 jobs-search-results-list")

    scroll_slow(driver, results[0])
    scroll_slow(driver, results[0], step=300, reverse=True)

    containers = driver.find_elements(By.CLASS_NAME, "scaffold-layout__list-container")
    if not containers:
        raise ListingStructureError("未找到 LinkedIn 卡片容器 scaffold-layout__list-container")
    return containers[0].find_elements(By.CLASS_NAME, "jobs-search-results__list-item")


# 下列选择器只面向当前职位及唯一可见的申请弹窗。
def easy_apply_button(driver: WebDriver) -> WebElement | bool:
    # 独立职位页会在首屏加载后替换按钮。让 WebDriverWait 重新定位，不重试点击。
    try:
        buttons = driver.find_elements(By.XPATH, '//button[normalize-space(.)="Easy Apply"]')
        visible = [b for b in buttons if b.is_displayed() and b.is_enabled()]
        return visible[0] if len(visible) == 1 else False
    except StaleElementReferenceException:
        return False


def dialog_step(driver: WebDriver) -> tuple[WebElement, str, WebElement] | bool:
    dialogs = driver.find_elements(By.CSS_SELECTOR, '[data-testid="dialog"], .jobs-easy-apply-content')
    visible = [d for d in dialogs if d.is_displayed()]
    if len(visible) != 1:
        return False
    dialog = visible[0]
    forward = [b for b in dialog.find_elements(By.TAG_NAME, "button")
               if b.is_displayed() and b.text.strip() in {"Next", "Review", "Submit application"}]
    if len(forward) != 1:
        return False
    return dialog, forward[0].text.strip(), forward[0]


def changed_step(driver: WebDriver, previous: str) -> bool:
    step = dialog_step(driver)
    return bool(step and step[1] != previous)


def needs_input(dialog: WebElement) -> bool:
    controls = dialog.find_elements(By.CSS_SELECTOR, 'input:invalid, textarea:invalid, select:invalid, [aria-invalid="true"]')
    return any(c.is_displayed() and c.get_attribute("type") != "file" for c in controls)


def resume_step(dialog: WebElement) -> bool:
    return bool(dialog.find_elements(By.XPATH, './/button[normalize-space(.)="Upload resume"]')
                or dialog.find_elements(By.CSS_SELECTOR, 'input[type="file"]'))


def resume_input(dialog: WebElement) -> WebElement | None:
    fields = dialog.find_elements(By.CSS_SELECTOR, 'input[type="file"]')
    if len(fields) != 1 or not dialog.find_elements(By.XPATH, './/button[normalize-space(.)="Upload resume"]'):
        return None
    # 弹窗也可能只有求职信的文件框。要求控件自身明确标注 resume。
    field = fields[0]
    labels = " ".join(field.get_attribute(key) or "" for key in ("name", "id", "aria-label", "data-testid"))
    if "resume" not in labels.lower() or "cover" in labels.lower() or not field.is_enabled():
        return None
    return field


def sent_notice(driver: WebDriver) -> bool:
    return any(h.is_displayed() for h in driver.find_elements(By.XPATH, '//h3[contains(.,"application was sent")]'))
