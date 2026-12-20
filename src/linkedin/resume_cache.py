"""只在领英本页核验已存简历。文件内容和下载地址均不写入日志或磁盘。"""
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

from src.linkedin.scraper import resume_rows
from src.preparation.materials import digest


def remote_digest(driver: WebDriver, row: WebElement) -> str:
    # 浏览器读取当前卡片的站内 Download 链接，禁止跨域跳转。仅返回摘要。
    links = row.find_elements(By.CSS_SELECTOR, 'a[href]')
    if len(links) != 1:
        return ""
    return driver.execute_async_script("""
        const link = new URL(arguments[0].href), done = arguments[1];
        if (link.origin !== 'https://www.linkedin.com' || link.origin !== location.origin ||
            !link.pathname.startsWith('/ambry/')) return done('');
        (async () => {
            const res = await fetch(link, {mode:'same-origin', redirect:'error',
                cache:'no-store', signal:AbortSignal.timeout(8000)});
            if (!res.ok || Number(res.headers.get('Content-Length')) > 10000000) return '';
            const bytes = await res.arrayBuffer();
            const sha = await crypto.subtle.digest('SHA-256', bytes);
            return Array.from(new Uint8Array(sha), n=>n.toString(16).padStart(2,'0')).join('');
        })().then(done, () => done(''));
    """, links[0])


def known_names(source: Path, checksum: str) -> set[str]:
    # 包内文件统一叫 Resume.pdf。只有内容相同的本地原件才可提供别名。
    names = {source.name, "Resume-" + checksum[:16] + source.suffix}
    for path in Path("document_folder").glob("*" + source.suffix):
        if path.is_file() and not path.is_symlink() and digest(path) == checksum:
            names.add(path.name)
    return names


def select_saved(driver: WebDriver, dialog: WebElement, source: Path, checksum: str) -> str:
    rows = resume_rows(dialog)
    if not rows:
        return ""
    names = known_names(source, checksum)
    # 历史文件可能已改名，优先同名和当前选中项，最终只认内容。
    candidates = [row for row in rows if row[0].lower().endswith(source.suffix.lower())]
    for name, radio, row in sorted(candidates, key=lambda item: (item[0] not in names, not item[1].is_selected())):
        if sum(n == name for n, _, _ in rows) != 1:
            continue
        if not radio.is_enabled() or remote_digest(driver, row) != checksum:
            continue
        if not radio.is_selected():
            labels = [el for el in row.find_elements(By.TAG_NAME, "label")
                      if el.get_attribute("for") == radio.get_attribute("id") and el.is_displayed()]
            if len(labels) == 1:
                labels[0].click()
            elif radio.is_displayed():
                radio.click()
            else:
                continue

        def selected(_: WebDriver) -> bool:
            return [n for n, r, _ in resume_rows(dialog) if r.is_selected()] == [name]
        WebDriverWait(driver, 6).until(selected)
        return name
    return ""
