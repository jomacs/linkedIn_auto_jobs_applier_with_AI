"""核对 LinkedIn 弹窗，默认只前进已预填的联系方式页，始终禁止上传和提交。"""
import argparse
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from src.live_cli import init_browser
from src.linkedin import scraper
from src.linkedin.review import require_job
from src.utils.job import Job


def final_review(driver):
    step = scraper.dialog_step(driver)
    return step if step and step[1] == "Submit application" else False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id", type=int)
    parser.add_argument("--verify", type=Path, help="比对本机简历，匹配才前进至审阅页")
    parser.add_argument("--inspect-review", action="store_true",
                        help="仅预览平台默认已选的附件，不变更选择，不提交")
    args = parser.parse_args()
    job = Job("", "", "", f"https://www.linkedin.com/jobs/view/{args.job_id}/", "Easy Apply",
              platform_specific_data={"job_id": str(args.job_id)})
    local = {p.name for p in Path("document_folder").rglob("*.pdf") if "submitted" not in p.parts}
    with init_browser() as driver:
        wait = WebDriverWait(driver, 18)
        driver.set_page_load_timeout(40)
        if args.verify:
            from tempfile import TemporaryDirectory
            from src.linkedin.review import Package, review
            from src.preparation.history import JobHistory
            from src.preparation.materials import check_resume, digest
            check_resume(args.verify)
            package = Package(job, args.verify, digest(args.verify))
            with TemporaryDirectory(dir=".") as tmp:
                result = review(driver, JobHistory(Path(tmp) / "draft.db"), package, False, 1, cache_only=True)
                current = scraper.dialog_step(driver)
                print(result, "last step", current[1] if current else "unknown")
            return
        driver.get(job.link)
        start = wait.until(scraper.easy_apply_button)
        require_job(driver.current_url, job)
        start.click()
        for index in range(2):
            dialog, label, button = wait.until(scraper.dialog_step)
            require_job(driver.current_url, job)
            invalid = scraper.needs_input(dialog)
            rows = scraper.resume_rows(dialog)
            controls = dialog.find_elements(By.CSS_SELECTOR, "input,select,textarea")
            types = [c.get_attribute("type") for c in controls]
            print(index, label, "controls", types, "invalid", invalid,
                  "resume", scraper.resume_step(dialog), "identified files", len(rows),
                  "matching local names", sum(name in local for name, _, _ in rows),
                  "checked", sum(radio.is_selected() for _, radio, _ in rows),
                  "file input", bool(scraper.resume_input(dialog)))
            if (args.inspect_review and index == 1 and label == "Review" and not invalid
                    and rows and len(rows) == len(types) and sum(r.is_selected() for _, r, _ in rows) == 1):
                # 仅观察账户原有草稿，不将它视作通过材料校验的申请。
                require_job(driver.current_url, job)
                name = next(n for n, r, _ in rows if r.is_selected())
                button.click()
                last, action, _ = wait.until(final_review)
                require_job(driver.current_url, job)
                print("preview only", action, "existing name visible", name in last.text.splitlines())
                break
            if index or label != "Next" or invalid or types.count("tel") != 1:
                break
            if any(t not in {"select-one", "tel", "email"} for t in types):
                break
            if not all(c.get_attribute("value") for c in controls) or not button.is_enabled():
                break
            previous = scraper.step_key(dialog, label)
            button.click()
            wait.until(lambda d: scraper.changed_step(d, previous))


if __name__ == "__main__":
    main()
