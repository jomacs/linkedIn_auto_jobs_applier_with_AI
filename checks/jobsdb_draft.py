"""单个真实 JobsDB 草稿验收。只允许 Quick Apply、上传、明确答案和 Continue。"""
import argparse
import json
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit

from lxml import html
from pypdf import PdfReader
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import Select, WebDriverWait

from src.jobsdb.jobsdb_easy_applier import JobsDBEasyApplier, DOCUMENT_STYLE
from src.jobsdb.preparation import fill_questions, parse_detail
from src.jobsdb.scraper import (apply_link, attachments_visible, checked_continue, detail_panel,
                                ensure_selected_resume, step, wait_for_upload_fields)
from src.live_cli import init_browser
from src.preparation.history import onsite_eligible
from src.preparation.materials import digest
from src.utils.job import Job


def pick_answers(questions: list[dict], answers: dict) -> list[list[str]]:
    """完成全部校验后才开始填写，禁止猜选项或复用别的岗位的答案。"""
    if not questions or len({q["question"] for q in questions}) != len(questions):
        raise ValueError("题干不唯一或缺失")
    result = []
    for q in questions:
        value = answers.get(q["question"])
        labels = value if isinstance(value, list) else [value]
        if (not q["question"] or not q["field"].startswith("questionnaire.")
                or q["type"] not in {"select", "radio", "checkbox"} or not labels
                or q["type"] != "checkbox" and len(labels) != 1
                or any(not isinstance(v, str) or q["options"].count(v) != 1 for v in labels)
                or len(set(labels)) != len(labels)):
            raise ValueError("答案不完整或不匹配")
        if len(labels) > 1 and any(v.casefold() in {"none of these", "none of the above"} for v in labels):
            raise ValueError("互斥选项不能同时选中")
        result.append(labels)
    return result


def answer_form(driver: WebDriver, job_id: str, page: str, folder: Path, seconds: int) -> None:
    form = WebDriverWait(driver, 15).until(lambda d: d.find_element(By.TAG_NAME, "form"))
    questions = fill_questions(html.fromstring(form.get_attribute("outerHTML")), {})
    if not questions:
        raise ValueError("未识别到雇主问题")
    for i, q in enumerate(questions):
        print("question", i, q["type"], q["question"], json.dumps(q["options"], ensure_ascii=False))
    answer_file = folder / "answers.json"
    print("等待本次确认的答案", answer_file)
    WebDriverWait(driver, seconds, poll_frequency=2).until(lambda d: answer_file.exists())
    answers = json.loads(answer_file.read_text(encoding="utf-8-sig"))
    if answers["job_id"] != job_id:
        raise ValueError("答案与职位 ID 不同")
    choices = pick_answers(questions, answers["answers"])
    for q, selected in zip(questions, choices):
        if step(driver, job_id) != page:
            raise ValueError("页面已改变，停止填写")
        controls = form.find_elements(By.NAME, q["field"])
        if q["type"] == "select" and len(controls) == 1:
            selector = Select(controls[0])
            selector.select_by_visible_text(selected[0])
            if selector.first_selected_option.text.strip() != selected[0]:
                raise ValueError("页面未确认下拉答案")
            continue
        if len(controls) != len(q["options"]):
            raise ValueError("表单控件数目变化")
        labels = {el.get_attribute("for"): el for el in form.find_elements(By.CSS_SELECTOR, "label[for]")}
        for control, option in zip(controls, q["options"]):
            label = labels.get(control.get_attribute("id"))
            if not label or " ".join(label.text.split()) != " ".join(option.split()):
                raise ValueError("页面上的选项已改变")
            if control.is_selected() != (option in selected) and (q["type"] == "checkbox" or option in selected):
                label.click()
        if [c.is_selected() for c in controls] != [opt in selected for opt in q["options"]]:
            raise ValueError("页面未确认选项")
    print("已回读确认答案", len(questions))


def open_draft(bot: JobsDBEasyApplier, job: Job) -> None:
    driver = bot.driver
    job_id = job.get_platform_data("job_id")
    # 职位详情有时先于账号的已投状态渲染。每次重新定位，禁止重复点击。
    def ready(browser: WebDriver):
        panel = detail_panel(browser)
        link = apply_link(panel) if panel else None
        return link if bot._confirmed_button(link, job_id) else False
    link = WebDriverWait(driver, 12).until(ready)
    existing = set(driver.window_handles)
    link.click()
    WebDriverWait(driver, 20).until(lambda d: set(d.window_handles) != existing or "/apply" in d.current_url)
    tabs = set(driver.window_handles) - existing
    if len(tabs) == 1:
        driver.switch_to.window(tabs.pop())
    if len(tabs) > 1 or step(driver, job_id) != "":
        raise ValueError("未进入目标职位附件页")
    bot._application_job_id = job_id


def inspect_documents(driver: WebDriver) -> None:
    from time import sleep
    sleep(6)
    print("document controls", driver.execute_script("""
        const clean = s => (s || '').slice(0,60);
        const elems = s => Array.from(document.querySelectorAll(s));
        return {
          inputs: elems('input[type=file]').map(e=>[clean(e.id),clean(e.name),clean(e.dataset.testid),
             clean(e.accept), e.parentElement.closest('[data-testid]')?.dataset.testid]),
          groups: elems('[data-testid]').map(e=>clean(e.dataset.testid)).filter(s=>/resume|file|cover|upload|continue|captcha|error|sign-in/i.test(s)),
          buttons: elems('button').map(e=>clean(e.innerText)).filter(s=>/upload|continue|sign in|resume|cover letter|choose file/i.test(s)),
          h: elems('h1,h2').map(e=>clean(e.innerText)).slice(0,7),
          frames: elems('iframe').map(e=>clean(e.title)),
          errors: elems('[role=alert]').map(e=>clean(e.innerText)).slice(0,3)
        }
    """))


def run(driver: WebDriver, job_id: str, title: str, style: str, folder: Path, seconds: int, inspect: bool, prepared: Path | None) -> None:
    wait = WebDriverWait(driver, 25)
    driver.get(f"https://hk.jobsdb.com/job/{job_id}")
    wait.until(detail_panel)
    job = parse_detail(html.fragment_fromstring(driver.page_source, create_parent="div"), job_id)
    if not onsite_eligible(job) or job.title != title or urlsplit(driver.current_url).path.rstrip("/") != f"/job/{job_id}":
        raise ValueError("岗位身份或申请方式与指定目标不一致")
    print("已确认", job_id, job.title, job.company, "组合", style)
    bot = JobsDBEasyApplier(driver, None, [], None, None, folder / "test.sqlite3")
    if inspect:
        open_draft(bot, job)
        inspect_documents(driver)
        return
    op = bot.cover_letter_operator
    if prepared:
        # 重跑时保留同一份文件名，便于核对上一次是否已经写入草稿。
        if not re.fullmatch(r"job-[a-zA-Z0-9_-]+", prepared.name) or prepared.resolve().parent != Path(op.out_dir).resolve():
            raise ValueError("复用目录必须是本机生成的单次附件目录")
        token = prepared.name[4:]
        resume = (prepared / f"Resume-{token}.pdf").resolve()
        letter = (prepared / f"Cover Letter-{token}.pdf").resolve()
        if resume.parent != prepared.resolve() or letter.parent != prepared.resolve():
            raise ValueError("附件路径与版本不符")
        if digest(resume) != digest(Path(op.input_docx_folder) / (DOCUMENT_STYLE[style][0] + ".pdf")):
            raise ValueError("简历与组合不一致")
    else:
        op.load_and_generate({"company": job.company, "title": title, "selected_document": DOCUMENT_STYLE[style]})
        resume = Path(op.get_resume_path())
        letter = op.get_cover_letter_path()
    pdf = PdfReader(letter)
    text = " ".join(" ".join(p.extract_text() for p in pdf.pages).split())
    if "[[" in text or title not in text or job.company not in text:
        raise ValueError("求职信正文未通过公司与职位校验")
    print("求职信 PDF 已核对，页数", len(pdf.pages))
    open_draft(bot, job)
    wait_for_upload_fields(driver)
    for control, path in (("resume", resume), ("coverLetter", letter)):
        if step(driver, job_id) != "":
            raise ValueError("已离开附件页")
        if path.name in driver.find_element(By.TAG_NAME, "body").text:
            print(control, "已显示相同文件名，跳过重复上传")
        else:
            if prepared and control == "resume":
                raise ValueError("未识别已上传简历，停止重复上传")
            bot._upload_file(f"input#{control}-fileFile[data-testid='file-input']", str(path), control)
            wait.until(lambda d: path.name in d.find_element(By.TAG_NAME, "body").text)
        print(control, "上传后可见文件名已确认")
    ensure_selected_resume(driver, resume.name)
    checked_continue(driver, job_id, "")
    stage = wait.until(lambda d: step(d, job_id))
    print("当前步骤", stage)
    if stage in ("/role-requirements", "/role-requirement"):
        answer_form(driver, job_id, stage, folder, seconds)
        checked_continue(driver, job_id, stage)
        wait.until(lambda d: step(d, job_id) == "/profile")
    check_profile(driver, job_id, resume, letter)


def check_profile(driver: WebDriver, job_id: str, resume: Path, letter: Path) -> None:
    wait = WebDriverWait(driver, 40)
    wait.until(lambda d: step(d, job_id) == "/profile" and
               d.find_elements(By.CSS_SELECTOR, '[data-automation="add-role"]'))
    print("资料页已加载，不更改个人档案")
    checked_continue(driver, job_id, "/profile")
    wait.until(lambda d: step(d, job_id) == "/review" or d.find_elements(By.CSS_SELECTOR, '[role=dialog]'))
    if step(driver, job_id) != "/review":
        raise ValueError("个人资料页有确认弹窗，停止自动操作")
    wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, 'button[data-testid="review-submit-application"]'))
    wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '[data-testid="resume-upload"], [data-testid="edit-resume"]'))
    print("已到审阅页，未点击提交。两份文件名回显", attachments_visible(driver, resume.name, letter.name))
    print("审阅页文件标志", [el.get_attribute("data-testid") for el in driver.find_elements(
        By.CSS_SELECTOR, '[data-testid^="cover-letter-"], [data-testid^="resume-"]')])
    if not attachments_visible(driver, resume.name, letter.name):
        raise ValueError("未确认两份文件的回显")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job_id")
    parser.add_argument("--title", required=True)
    parser.add_argument("--style", required=True, choices=list(DOCUMENT_STYLE))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--upload-real-files", action="store_true")
    mode.add_argument("--inspect", action="store_true")
    parser.add_argument("--prepared", type=Path, help="仅当草稿仍显示本次简历时复用之前的附件版本")
    parser.add_argument("--wait", type=int, default=900)
    args = parser.parse_args()
    if not re.fullmatch("[0-9]+", args.job_id):
        parser.error("需要数字职位 ID")
    root = Path("data_folder")
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix="draft-") as folder, init_browser() as driver:
        driver.set_page_load_timeout(45)
        try:
            run(driver, args.job_id, args.title, args.style, Path(folder), args.wait, args.inspect, args.prepared)
        except (ValueError, TimeoutException):
            print("停止，当前页面", urlsplit(driver.current_url).path[:60])
            raise


if __name__ == "__main__":
    main()
