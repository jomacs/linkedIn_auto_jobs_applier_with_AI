"""从已核对的材料包进入 LinkedIn 站内申请，遇到未知步骤交给用户。"""
from dataclasses import dataclass
import json
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import urlsplit

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

from src.linkedin import scraper
from src.linkedin.resume_cache import select_saved
from src.linkedin.questions import complete_step
from src.preparation.history import JobHistory, onsite_eligible
from src.preparation.materials import check_resume, digest
from src.utils.job import Job


@dataclass(frozen=True)
class Package:
    job: Job
    resume: Path
    checksum: str

    @classmethod
    def load(cls, folder: Path, history: JobHistory) -> "Package":
        data = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
        if not isinstance(data, dict) or data.get("platform") != "linkedin" or data.get("submitted") is not False:
            raise ValueError("需要尚未提交的 LinkedIn 材料包")
        job = history.get("linkedin", data.get("job_id"))
        if not job or not onsite_eligible(job) or data.get("apply_method") != "Easy Apply":
            raise ValueError("历史库中找不到可申请的 LinkedIn 职位，或该岗位已经提交、待核实")
        if (job.link, job.title, job.company) != (data.get("job_url"), data.get("title"), data.get("company")):
            raise ValueError("材料包与职位库记录不一致")
        files = data.get("files")
        if not isinstance(files, dict):
            raise ValueError("缺少文件校验清单")
        names = [name for name in ("Resume.pdf", "Resume.docx") if name in files]
        if len(names) != 1:
            raise ValueError("材料包必须包含唯一的简历")
        resume = folder / names[0]
        if resume.is_symlink() or digest(resume) != files[resume.name]:
            raise ValueError("简历文件与版本记录不一致")
        check_resume(resume)
        return cls(job, resume, files[resume.name])


def require_job(url: str, job: Job) -> None:
    current = urlsplit(url)
    if (current.scheme != "https" or current.netloc != "www.linkedin.com"
            or current.path.rstrip("/") != urlsplit(job.link).path.rstrip("/")):
        raise ValueError("当前页面与材料包中的 LinkedIn 职位不一致")


def submit(driver: WebDriver, history: JobHistory, job: Job, button: WebElement, limit: int) -> str:
    require_job(driver.current_url, job)
    job_id = job.get_platform_data("job_id")
    if scraper.sent_notice(driver) or not history.reserve("linkedin", job_id, limit):
        return "SKIPPED"
    try:
        button.click()
        WebDriverWait(driver, 15).until(scraper.sent_notice)
        require_job(driver.current_url, job)
    except (WebDriverException, ValueError):
        return "UNKNOWN"
    history.resolve("linkedin", job_id, sent=True)
    return "SUCCESS"


def review(driver: WebDriver, history: JobHistory, package: Package,
           allow_submit: bool, daily_limit: int, *, cache_only: bool = False,
           answers: dict[str, str] | None = None) -> str:
    """只前进已识别的步骤。审阅时必须回显经过验证的附件名。"""
    with TemporaryDirectory(prefix="resume-") as folder:
        staged = Path(folder) / ("Resume-" + package.checksum[:16] + package.resume.suffix)
        try:
            return _advance(driver, history, package, allow_submit, daily_limit, staged, cache_only, answers or {})
        except TimeoutException:
            print("页面未显示可确认的申请步骤，请手动核实。")
            return "NEEDS_REVIEW"


def _advance(driver: WebDriver, history: JobHistory, package: Package,
             allow_submit: bool, daily_limit: int, staged: Path, cache_only: bool,
             answers: dict[str, str]) -> str:
    job = package.job
    driver.get(job.link)
    wait = WebDriverWait(driver, 15)
    start = wait.until(scraper.easy_apply_button)
    require_job(driver.current_url, job)
    start.click()
    verified_name = ""
    visited = set()
    for _ in range(8):
        dialog, label, button = wait.until(scraper.dialog_step)
        require_job(driver.current_url, job)
        key = scraper.step_key(dialog, label)
        if key in visited:
            return "NEEDS_REVIEW"
        visited.add(key)
        if label == "Submit application":
            if not verified_name or verified_name not in [line.strip() for line in dialog.text.splitlines()]:
                print("审阅页未核实简历版本")
                return "NEEDS_REVIEW"
            print("审阅页已核实简历文件名")
            if not allow_submit or not button.is_enabled() or scraper.needs_input(dialog):
                return "NEEDS_REVIEW"
            return submit(driver, history, job, button, daily_limit)
        resume = scraper.resume_step(dialog)
        if not complete_step(dialog, answers, resume) or scraper.needs_input(dialog):
            print("需要核对该页问题、联系方式或选项")
            return "NEEDS_REVIEW"
        if resume:
            if verified_name or package.checksum != digest(package.resume):
                return "NEEDS_REVIEW"
            verified_name = select_saved(driver, dialog, package.resume, package.checksum)
            if verified_name:
                print("已复用内容一致的 LinkedIn 简历")
            else:
                field = scraper.resume_input(dialog)
                if cache_only or field is None or staged.name in dialog.text:
                    print("无法核验站内简历，未上传")
                    return "NEEDS_REVIEW"
                shutil.copyfile(package.resume, staged)
                if package.checksum != digest(staged):
                    raise ValueError("简历在打开职位后发生变化")
                require_job(driver.current_url, job)
                field.send_keys(str(staged.resolve()))
                wait.until(lambda d: staged.name in (field.get_attribute("value") or ""))
                verified_name = staged.name
        # 单页应用可能复用原有按钮。防止等待附件时 Next 已被改成最终提交。
        if not button.is_enabled() or button.text.strip() != label:
            return "NEEDS_REVIEW"
        require_job(driver.current_url, job)
        # 附件选择可能改变控件数量。使用点击前的最新状态判断是否换页。
        previous = scraper.step_key(dialog, label)
        button.click()
        wait.until(lambda d: scraper.changed_step(d, previous))
    return "NEEDS_REVIEW"
