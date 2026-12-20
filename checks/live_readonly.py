"""在项目专用 Chrome 核对账户页面、搜索列表和一份详情，不触发申请。"""
import argparse
from datetime import date
from functools import partial
import json
import tempfile
import re
from pathlib import Path
from time import sleep
from urllib.parse import parse_qs, urlsplit

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import WebDriverWait

from docx import Document
from prepare_jobs import recommended_questions
from src.jobsdb.scraper import apply_link, detail_panel
from src.linkedin.scraper import easy_apply_button
from src.linkedin.review import Package, require_job
from src.live_cli import init_browser
from src.preparation.matching import cv_facts, evaluate, read_mapping
from src.preparation.materials import digest, prepare_version
from src.utils.job import Job
from src.preparation.collect import collect_page
from src.preparation.history import JobHistory, onsite_eligible

SEARCH = {
    "jobsdb": "https://hk.jobsdb.com/ai-engineer-jobs?daterange=7",
    "linkedin": "https://www.linkedin.com/jobs/search-results/?keywords=AI%20Engineer&location=Hong%20Kong&f_AL=true",
}

ACCOUNT = {"jobsdb": "https://hk.jobsdb.com/profile/me", "linkedin": "https://www.linkedin.com/feed/"}


def signed_in(driver: WebDriver, platform: str) -> bool:
    current = urlsplit(driver.current_url)
    target = urlsplit(ACCOUNT[platform])
    if current.scheme != "https" or current.netloc != target.netloc:
        return False
    if driver.execute_script("return document.readyState") != "complete":
        return False
    if driver.find_elements("css selector", "input[type=password], #main-frame-error"):
        return False
    if platform == "linkedin":
        # 登录后的新版动态页不一定有 main。限制在本站动态页，绝不依赖单独的窗口标题。
        if not re.fullmatch(r"/feed(?:/.*)?", current.path):
            return False
        title = driver.title.casefold()
        return ("linkedin" in title or "领英" in title) and any(
            label in title for label in ("feed", "动态", "首页", "動態", "首頁"))
    return (current.path.rstrip("/") == target.path.rstrip("/")
            and bool(driver.find_elements("css selector", "main, [role='main'], #app, #root")))


def verify_package(job: Job, root: Path) -> bool:
    """使用明确标记的虚构材料，验证实际岗位可以通过模板与清单校验。"""
    root.mkdir(exist_ok=True)
    source = root / "sample.docx"
    doc = Document()
    doc.add_paragraph("TEST ONLY | [[company]] | [[job_title]]")
    doc.save(source)
    cv = root / "example.yaml"
    cv.write_text("projects: [{description: Example}]", encoding="utf8")
    match, fact = evaluate(job, {}, cv_facts(read_mapping(cv)))
    package = prepare_version(root, date.today(), job, match, fact, source, digest(cv), "",
                              partial(recommended_questions, job, {}), source)
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf8"))
    if job.platform == "linkedin":
        history = JobHistory(root / "test.sqlite3")
        history.save([job], "browser-detail")
        Package.load(package, history)
    for name in ("Resume.docx", "Cover Letter.docx"):
        rendered = Document(package / name).paragraphs[0].text
        if rendered != f"TEST ONLY | {job.company} | {job.title}":
            return False
    return manifest["submitted"] is False and manifest["job_id"] == job.get_platform_data("job_id")


def verify_button(driver: WebDriver, job: Job) -> bool:
    """用正式入口的选择器定位按钮。不点击，也不打开申请弹窗。"""
    wait = WebDriverWait(driver, 8)
    if job.platform == "linkedin":
        # 在线审阅器从职位独立页启动，同一个职位在搜索侧栏和独立页布局可能不同。
        driver.get(job.link)
        try:
            wait.until(easy_apply_button)
        except TimeoutException:
            buttons = driver.find_elements("xpath", '//button[contains(., "Easy Apply")]')
            print("linkedin Easy Apply candidates", len(buttons), "visible", sum(b.is_displayed() for b in buttons))
            return False
        require_job(driver.current_url, job)
        return True
    panel = wait.until(detail_panel)
    button = apply_link(panel)
    if not button:
        return False
    target = urlsplit(button.get_attribute("href") or "")
    return (button.text.strip().casefold() == "quick apply" and target.scheme == "https"
            and target.netloc == "hk.jobsdb.com"
            and target.path.rstrip("/") == f"/job/{job.get_platform_data('job_id')}/apply")


def verify_listing(driver: WebDriver, platform: str) -> bool:
    # 临时库退出时销毁，测试绝不写入用户的投递记录。
    with tempfile.TemporaryDirectory(dir=".") as folder:
        db = JobHistory(Path(folder) / "test.sqlite3")
        try:
            count, completed = collect_page(db, driver, SEARCH[platform], detail_limit=1)
        finally:
            page = urlsplit(driver.current_url)
            print(platform, "page", page.hostname, page.path[:40])
            if page.hostname == urlsplit(SEARCH[platform]).hostname:
                for selector in ('article[data-testid="job-card"]', '[data-automation="jobAdDetails"]',
                                 '[componentkey="SearchResultsMainContent"]', '[componentkey^="job-card-component-ref-"]',
                                 '[data-job-id]', 'a[href*="/jobs/view/"]', '[data-testid="expandable-text-box"]',
                                 '.jobs-search__results-list', 'input[type="password"]'):
                    n = len(driver.find_elements("css selector", selector))
                    if n:
                        print(selector, n)
        jobs = db.jobs()
        valid = [job for job in jobs if job.title and job.company and job.get_platform_data("job_id").isdecimal()]
        print(platform, "cards", count, "valid", len(valid), "verified details", completed)
        for job in valid:
            if job.description:
                print(platform, "detail", job.get_platform_data("job_id"), job.title[:64], "length",
                      len(job.description), "method", job.apply_method, "eligible", onsite_eligible(job))
        if completed != 1:
            return False
        current = urlsplit(driver.current_url)
        selected = (current.path.rstrip("/").split("/")[-1] if platform == "jobsdb"
                    else parse_qs(current.query).get("currentJobId", [""])[0])
        detail = next((job for job in valid if job.description and job.get_platform_data("job_id") == selected), None)
        if detail is None:
            return False
        if onsite_eligible(detail):
            ok = verify_package(detail, Path(folder))
            print(platform, "offline sample package", ok)
            visible = verify_button(driver, detail)
            print(platform, "application entry verified (not clicked)", visible)
            return visible and ok
        print(platform, "no confirmed onsite method, package skipped")
        return True


def run(driver: WebDriver, platform: str, seconds: int) -> bool:
    driver.get(ACCOUNT[platform])
    try:
        sleep(3)  # 等待单页应用完成可能的登录重定向。
        WebDriverWait(driver, 6).until(lambda d: signed_in(d, platform))
    except TimeoutException:
        address = urlsplit(driver.current_url)
        print(platform, "login not verified", address.hostname, address.path.split("/")[1:2])
        if (seconds and platform == "linkedin" and address.hostname == "www.linkedin.com"
                and address.path.startswith(("/authwall", "/uas/"))):
            driver.get("https://www.linkedin.com/login")
        if not seconds:
            return False
        print(platform, "waiting for manual login")
        def logged_in(browser: WebDriver) -> bool:
            current = urlsplit(browser.current_url)
            if current.scheme != "https" or current.hostname != urlsplit(ACCOUNT[platform]).hostname:
                return False
            if signed_in(browser, platform):
                return True
            if platform == "linkedin":
                return bool(browser.find_elements("css selector", 'nav a[href*="/mynetwork/"], a[href*="/messaging/"]'))
            return bool(browser.find_elements("css selector", '[data-automation="member-menu"]'))
        WebDriverWait(driver, seconds, poll_frequency=2).until(logged_in)
    print(platform, "account page loaded")
    return verify_listing(driver, platform)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=(*ACCOUNT, "both"))
    parser.add_argument("--wait-login", type=int, default=0, help="等待手工登录的秒数")
    args = parser.parse_args()
    result = True
    with init_browser() as driver:
        driver.set_page_load_timeout(40)
        for site in ACCOUNT if args.platform == "both" else [args.platform]:
            try:
                result = run(driver, site, args.wait_login) and result
            except ValueError as exc:
                print(site, "structure", str(exc)[:120])
                result = False
            except TimeoutException:
                print(site, "等待登录、网络响应或可解析的列表超时")
                result = False
            except WebDriverException as exc:
                result = False
                print(site, type(exc).__name__, (exc.msg or "").split("net::")[-1].splitlines()[0][:65]
                      if "net::" in (exc.msg or "") else "page unavailable")
    return 0 if result else 1


if __name__ == "__main__":
    raise SystemExit(main())
