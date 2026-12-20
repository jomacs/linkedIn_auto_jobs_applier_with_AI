"""采集香港站列表或指定同站职位详情，写入本机历史库，不进入申请表。"""
import argparse
import re
from pathlib import Path

from lxml import html
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException

from src.jobsdb.scraper import detail_panel, apply_link, already_applied
from src.jobsdb.preparation import parse_detail
from src.live_cli import init_browser
from src.preparation.collect import collect_page, import_log, platform_url
from src.preparation.history import JobHistory, DEFAULT_HISTORY


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search", choices=["ai-engineer", "machine-learning", "python-developer", "ai-developer"])
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--ids", nargs="+")
    args = parser.parse_args()
    history = JobHistory(DEFAULT_HISTORY)
    if args.search:
        for path in Path("job_apply_logs").glob("*_log.json"):
            import_log(history, path)
    with init_browser() as driver:
        driver.set_page_load_timeout(40)
        if args.search:
            from inspect_job_snapshot import parse_listing
            url = f"https://hk.jobsdb.com/{args.search}-jobs?daterange=14&page={args.page}"
            collect_page(history, driver, url, detail_limit=0)
            for job in parse_listing(driver.current_url, driver.page_source):
                key = job.get_platform_data("job_id")
                stored = history.get("jobsdb", key)
                print(key, (stored.apply_method if stored else ""), job.title, "|", job.company)
        for key in args.ids or []:
            if not re.fullmatch("[0-9]+", key):
                raise ValueError("职位 ID 必须为数字")
            stored = history.get("jobsdb", key)
            if stored and stored.apply_method in ("Applied", "UnknownSubmission"):
                print(key, "locked")
                continue
            try:
                driver.get(f"https://hk.jobsdb.com/job/{key}")
                WebDriverWait(driver, 12).until(detail_panel)
                current = platform_url(driver.current_url)
                if current.netloc != "hk.jobsdb.com" or current.path.rstrip("/") != f"/job/{key}":
                    print(key, "redirected")
                    continue
                job = parse_detail(html.fragment_fromstring(driver.page_source, create_parent="div"), key)
                if stored and stored.title and (stored.title != job.title or stored.company != job.company):
                    print(key, "identity mismatch")
                    continue
                def ready(browser):
                    panel = detail_panel(browser)
                    return panel and (already_applied(panel) or apply_link(panel))
                if job.apply_method == "Quick Apply":
                    WebDriverWait(driver, 12).until(ready)
                    if already_applied(detail_panel(driver)):
                        job.apply_method = "Applied"
                history.save([job], "browser-detail")
                print(key, job.title, job.apply_method, len(job.description))
            except (TimeoutException, ValueError) as exc:
                print(key, type(exc).__name__)


if __name__ == "__main__":
    main()
