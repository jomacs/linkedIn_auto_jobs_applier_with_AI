"""本地 Chrome 验收。显式指定已有驱动，使用临时配置和无网络的虚构页面。"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch, PropertyMock
from urllib.parse import quote

from docx import Document
from selenium import webdriver
from selenium.webdriver.chrome.service import Service

from src.jobsdb.jobsdb_easy_applier import JobsDBEasyApplier
from src.logging.logbase import logBase
from src.linkedin.review import Package, review
from src.preparation.history import JobHistory
from src.preparation.materials import digest
from src.utils.job import Job

JOBSDB = """
<article data-testid="job-card" data-job-id="123">
<a data-automation="jobTitle" href="#detail">Engineer</a></article>
<div data-automation="splitViewJobDetailsWrapper">
<h1 data-automation="job-detail-title">Engineer</h1>
<span data-automation="advertiser-name">Example</span>
<div data-automation="jobAdDetails"><p>Python</p></div>
<a data-automation="job-detail-apply" href="https://hk.jobsdb.com/job/123/apply"
   onclick="show('apply'); return false">Quick Apply</a></div>
<div hidden id="apply">
<input id="resume-fileFile" type="file" data-testid="file-input" hidden
       onchange="this.nextElementSibling.textContent=this.files[0].name"><span></span>
<input id="coverLetter-fileFile" type="file" data-testid="file-input" hidden
       onchange="this.nextElementSibling.textContent=this.files[0].name"><span></span>
<button data-testid="continue-button" onclick="show('role-requirements')">Continue</button></div>
<div hidden id="role-requirements">
<form>
<fieldset role="radiogroup"><legend>Can you work here?</legend>
<input type="radio" id="r1" name="r"><label for="r1">Yes</label>
<input type="radio" id="r2" name="r"><label for="r2">No</label>
</fieldset>
<label for="question-1">Preferred language?</label>
<select id="question-1"><option value="">Select</option><option value="en">English</option></select>
</form>
<button data-testid="continue-button"
 onclick="if(document.getElementById('r1').checked && document.querySelector('select').value==='en')show('profile')">Continue</button>
</div>
<div hidden id="profile"><span data-automation="add-role">Add role</span>
<button data-testid="continue-button" onclick="show('review')">Continue</button></div>
<div hidden id="review">
<span data-testid="resume-upload"></span><span data-testid="cover-letter-upload"></span>
<button data-testid="review-submit-application" onclick="show('success')">Submit</button></div>
<script>
function show(id) {
  if (id === 'profile') {
    const fields = document.querySelectorAll('input[type=file]');
    document.querySelector('[data-testid="resume-upload"]').textContent = fields[0].files[0].name;
    document.querySelector('[data-testid="cover-letter-upload"]').textContent = fields[1].files[0].name;
  }
  document.querySelectorAll('button[data-testid="continue-button"]').forEach(b=>{
    if(!b.parentElement.hidden) b.remove();
  });
  if (id !== 'success') document.getElementById(id).hidden = false;
  document.title = 'apply' + (id === 'apply' ? '' : '/' + id);
}
</script>
"""
LINKEDIN = r"""
<button onclick="this.hidden=true; document.querySelector('div').hidden=false">Easy Apply</button>
<div data-testid="dialog" hidden>
<button>Upload resume</button>
<input hidden id="resume-input" type="file">
<button onclick="advance(this)">Review</button>
</div>
<script>
function advance(button) {
  const name = document.querySelector('input').files[0].name;
  button.parentElement.innerHTML = '<p>' + name + '</p>' +
    '<button onclick="this.parentElement.innerHTML=\'<h3>Your application was sent</h3>\'">Submit application</button>';
}
</script>
"""


LINKEDIN_SAVED = """
<button onclick="this.hidden=true; document.querySelector('div').hidden=false">Easy Apply</button>
<div data-testid="dialog" hidden>
<section><h2>Contact</h2><input type="tel" value="1234" required><button onclick="advance(this)">Next</button></section>
</div><aside hidden><section hidden><h2>Questions</h2>
<label for="exp">Years?</label><input type="number" required id="exp">
<label for="language">Language?</label><select required id="language"><option value="">Select</option>
<option>English</option></select>
<fieldset><legend>Can you start?</legend>
<input type="radio" name="start" id="yes" required><label for="yes">Yes</label>
<input type="radio" name="start" id="no"><label for="no">No</label></fieldset>
<button onclick="if(document.getElementById('exp').value==='1' && document.getElementById('language').value==='English' && document.getElementById('yes').checked) advance(this)">Next</button></section>
<section hidden><h2>Resume</h2><button>Upload resume</button>
<div><p>stale.docx</p><input type="radio" name="resume" checked></div>
<div><p>original.docx</p><input type="radio" name="resume" id="cv"><label for="cv">Select</label></div>
<button onclick="if(cv.checked) advance(this)">Review</button></section>
<section hidden><p>original.docx</p>
<button onclick="document.title='SENT'; this.parentNode.innerHTML='<h3>Your application was sent</h3>'">Submit application</button>
</section></aside>
<script>
function advance(button) {
    const next = document.querySelector('aside section');
    next.hidden = false;
    button.parentElement.replaceWith(next);
}
</script>
"""


def verify(driver: webdriver.Chrome, root: Path) -> None:
    cv = root / "sample.docx"
    Document().save(cv)
    letter = root / "cover.docx"
    Document().save(letter)
    # 虚构页面只用 JS 更新 title。把 title 映射为测试 URL，不让 driver 访问真实站点。
    navigate = driver.get
    history = JobHistory(root / "test.sqlite3")
    def listing(url: str) -> None:
        assert url.startswith("https://hk.jobsdb.com/ai-engineer-jobs")
        navigate("data:text/html," + quote(JOBSDB))

    def address() -> str:
        if driver.title.startswith("apply"):
            return "https://hk.jobsdb.com/job/123/" + driver.title
        return "https://hk.jobsdb.com/ai-engineer-jobs"

    with patch.object(driver, "get", listing), patch.object(type(driver), "current_url",
                                                           new_callable=PropertyMock, side_effect=address):
        answerer = Mock()
        answerer._decide_apply_strategy.side_effect = lambda info: info.update(apply_decision=True)
        answerer.standard_simplified_profile_chain.return_value = ["A"]
        bot = JobsDBEasyApplier(driver, None, [], answerer, None, history.path)
        bot.logging_system = logBase(str(root))
        bot.max_jobs, bot.allow_submit, bot.style = 1, True, "A"
        bot.cover_letter_operator = Mock()
        bot.cover_letter_operator.get_resume_path.return_value = cv
        bot.cover_letter_operator.get_cover_letter_path.return_value = letter
        bot.iterate_and_apply_jobs()
        assert answerer.standard_simplified_profile_chain.call_count == 2
        assert history.get("jobsdb", "123").apply_method == "Applied"
    job = Job("Engineer", "Example", "HK", "https://www.linkedin.com/jobs/view/42/",
              "Easy Apply", platform_specific_data={"job_id": "42"})
    history.save([job], "browser-list")
    package = Package(job, cv, digest(cv))
    # 映射为本地虚构页面，只给业务层暴露预期的测试 URL。
    def local_page(url: str) -> None:
        assert url == job.link
        navigate("data:text/html," + quote(page))
    page = LINKEDIN_SAVED
    answers = {"Years?": "1", "Language?": "English", "Can you start?": "Yes"}
    with patch.object(driver, "get", local_page), patch.object(type(driver), "current_url", job.link), \
         patch("src.linkedin.resume_cache.remote_digest", side_effect=lambda d, row: (
             package.checksum if "original.docx" in row.text else "different")):
        assert review(driver, history, package, True, 2, cache_only=True) == "NEEDS_REVIEW"
        assert driver.find_element("id", "exp").get_attribute("value") == ""
        wrong = dict(answers, **{"Language?": "Unknown"})
        assert review(driver, history, package, True, 2, cache_only=True, answers=wrong) == "NEEDS_REVIEW"
        assert driver.find_element("id", "exp").get_attribute("value") == ""
        assert review(driver, history, package, False, 2, cache_only=True, answers=answers) == "NEEDS_REVIEW"
        assert "Submit application" in driver.find_element("tag name", "body").text
        assert driver.title != "SENT"
    page = LINKEDIN
    with patch.object(driver, "get", local_page), patch.object(type(driver), "current_url", job.link):
        assert review(driver, history, package, True, 2, cache_only=True) == "NEEDS_REVIEW"
        assert not driver.find_element("id", "resume-input").get_attribute("value")
        assert review(driver, history, package, False, 1) == "NEEDS_REVIEW"
        assert history.get("linkedin", "42").apply_method == "Easy Apply"
        assert review(driver, history, package, True, 2) == "SUCCESS"
        assert history.get("linkedin", "42").apply_method == "Applied"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--driver", type=Path, required=True)
    args = parser.parse_args()
    options = webdriver.ChromeOptions()
    for flag in ("--headless=new", "--disable-background-networking", "--disable-sync",
                 "--no-first-run", "--host-resolver-rules=MAP * ~NOTFOUND"):
        options.add_argument(flag)
    with TemporaryDirectory(dir=".") as folder:
        with webdriver.Chrome(service=Service(str(args.driver)), options=options) as browser:
            verify(browser, Path(folder).resolve())
            print("Local Chrome smoke passed", browser.capabilities["browserVersion"])
