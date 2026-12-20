"""真实 CLI 集成测试。临时数据库、虚构岗位，禁止联网及真实投递。"""
import json
import tempfile
import unittest
from pathlib import Path

from docx import Document

from check_entry import cli
from src.preparation.history import JobHistory

DETAIL = """
<h1 data-automation="job-detail-title">Python Engineer</h1>
<span data-automation="advertiser-name">A &amp; B</span>
<div data-automation="jobAdDetails">Python</div>
<a data-automation="job-detail-apply" href="/job/123/apply">Quick Apply</a>
"""
LINKEDIN = """https://www.linkedin.com/jobs/search-results/?currentJobId=123
<div componentkey="SearchResultsMainContent">
<div role="button" componentkey="job-card-component-ref-123">
<div><div><p><span aria-hidden="true">Python Developer</span></p></div>
<div><p>Example</p></div></div><p>Easy Apply</p></div></div>
<a href="/jobs/view/123/">Details</a>
<div><div><h2>About the job</h2></div><div data-testid="expandable-text-box">Python</div></div>
"""
STEPS = [
    '<input id="resume-fileFile" type="file" accept=".pdf, .docx">'
    '<input id="coverLetter-fileFile" type="file" accept=".docx">',
    '<form><label for="q">Language?</label><input name="lang" id="q"></form>',
    '<div data-automation="add-role"></div>',
    '<div data-testid="review-role-req"></div><button data-testid="review-submit-application"></button>',
]


class PreparationTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.history = self.path / "jobs.sqlite3"
        self.cv = self.write("cv.yaml", "projects: [{description: I write Python}]")
        self.profile = self.write("profile.yaml", 'skills: [Python]\nanswers: {"Language?": English}')
        self.detail = self.write("job.html", DETAIL)
        self.listing = self.write("list.md", LINKEDIN)
        self.resume = self.path / "cv.docx"
        self.letter = self.path / "letter.docx"
        doc = Document()
        p = doc.add_paragraph("Role ")
        p.add_run("[[job_").bold = True
        p.add_run("title]]")
        p.add_run(" end").italic = True
        doc.add_table(1, 1).cell(0, 0).text = "[[company]]"
        doc.sections[0].header.paragraphs[0].text = "[[company]]"
        doc.save(self.resume)
        doc.save(self.letter)
        self.inputs = ("--cv", str(self.cv), "--profile", str(self.profile),
                       "--output", str(self.path), "--day", "2026-12-12", "--resume", str(self.resume),
                       "--cover-template", str(self.letter))
        for num, step in enumerate(STEPS, 1):
            self.write(f"step{num}.md", '<h1>Python Engineer</h1><p>A &amp; B</p>' + step +
                       '<button data-testid="continue-button">Continue</button>')

    def write(self, name: str, content: str) -> Path:
        path = self.path / name
        path.write_text(content, encoding="utf8")
        return path

    def invoke(self, *args: str) -> str:
        result = cli(*args, "--history", str(self.history))
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_two_platforms_same_id(self) -> None:
        originals = [p.read_bytes() for p in (self.resume, self.letter)]
        self.invoke("collect", "--detail", str(self.detail), "--snapshot", str(self.listing))
        self.assertIn("linkedin/123", self.invoke("history"))
        self.invoke("recommend", *self.inputs)
        day = self.path / "2026-12-12"
        report = json.loads(next(day.glob("recommend*.json")).read_text(encoding="utf8"))
        self.assertEqual(len(report["results"]), 2)
        for result in report["results"]:
            folder = day / result["package"]
            self.assertFalse(result["submitted"])
            for filename in ("Resume.docx", "Cover Letter.docx"):
                doc = Document(folder / filename)
                runs = doc.paragraphs[0].runs
                self.assertEqual(doc.paragraphs[0].text, "Role " + result["title"] + " end")
                self.assertTrue(runs[1].bold)
                self.assertTrue(runs[-1].italic)
                self.assertEqual(doc.tables[0].cell(0, 0).text, result["company"])
                self.assertEqual(doc.sections[0].header.paragraphs[0].text, result["company"])
        self.assertEqual(originals, [p.read_bytes() for p in (self.resume, self.letter)])

    def test_unknown_token_and_readonly_source(self) -> None:
        from src.preparation.templates import render_docx
        with self.assertRaises(ValueError):
            render_docx(self.resume, self.resume, {})
        with self.assertRaises(ValueError):
            render_docx(self.resume, self.path / "unfilled.docx", {"[[company]]": "A"})
        self.assertFalse((self.path / "unfilled.docx").exists())

    def test_pdf_preserved(self) -> None:
        from pypdf import PdfWriter
        pdf = self.path / "source.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=500)
        writer.write(pdf)
        self.invoke("collect", "--snapshot", str(self.listing))
        self.invoke("recommend", *self.inputs[:8], "--resume", str(pdf), "--cover-template", str(self.letter))
        self.assertEqual(next(self.path.rglob("Resume.pdf")).read_bytes(), pdf.read_bytes())

    def test_step_validation(self) -> None:
        for count in (4, 2):
            if count == 2:
                self.write("profile.yaml", "{}")
            self.invoke("jobsdb", *self.inputs, "--detail", str(self.detail), "--steps", str(self.path))
            versions = list(self.path.rglob("manifest.json"))
            records = [json.loads(f.read_text(encoding="utf8")) for f in versions]
            self.assertIn(list(range(1, count + 1)), [r["steps"] for r in records])
            self.assertTrue(all(not r["submitted"] for r in records))
        self.assertEqual(len(records), 2)

    def test_legacy_history(self) -> None:
        path = self.write("2026-12-12_log.json", json.dumps([{"action": "click_next_page"},
                          {"job_id": "123", "title": "Python", "applied": True}]))
        for _ in range(2):
            self.invoke("collect", "--legacy-log", str(path), "--detail", str(self.detail))
        db = JobHistory(self.history)
        self.assertEqual(len(db.jobs()), 1)
        self.assertEqual(db.get("jobsdb", "123").apply_method, "Applied")
