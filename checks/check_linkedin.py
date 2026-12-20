import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pypdf import PdfWriter
from selenium.common.exceptions import TimeoutException

from src.linkedin.review import Package, review, submit
from src.preparation.history import JobHistory
from src.preparation.materials import digest
from src.utils.job import Job


class LinkedInTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.history = JobHistory(root / "db.sqlite3")
        self.job = Job("Engineer", "Example", "HK", "https://www.linkedin.com/jobs/view/45/",
                       "Easy Apply", platform_specific_data={"job_id": "45"})
        self.history.save([self.job], "browser-list")
        self.resume = root / "Resume.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=500)
        writer.write(self.resume)
        self.record = {"platform": "linkedin", "job_id": "45", "title": "Engineer",
                       "company": "Example", "job_url": self.job.link, "submitted": False,
                       "apply_method": "Easy Apply", "files": {"Resume.pdf": digest(self.resume)}}
        self.write_manifest()
        self.browser = Mock()
        self.browser.current_url = self.job.link

    def write_manifest(self) -> None:
        (self.resume.parent / "manifest.json").write_text(json.dumps(self.record), encoding="utf8")

    def test_invalid_package(self) -> None:
        self.assertEqual(Package.load(self.resume.parent, self.history).resume, self.resume)
        self.record["job_id"] = "123"
        self.write_manifest()
        with self.assertRaises(ValueError):
            Package.load(self.resume.parent, self.history)
        self.record["job_id"] = "45"
        self.write_manifest()
        self.resume.write_bytes(b"altered")
        with self.assertRaises(ValueError):
            Package.load(self.resume.parent, self.history)

    def test_unknown_after_click(self) -> None:
        button = Mock()
        with patch("src.linkedin.review.WebDriverWait") as wait:
            wait.return_value.until.side_effect = TimeoutException()
            self.browser.find_elements.return_value = []
            self.assertEqual(submit(self.browser, self.history, self.job, button, 1), "UNKNOWN")
            self.assertEqual(submit(self.browser, self.history, self.job, button, 1), "SKIPPED")
        button.click.assert_called_once()

    def test_wrong_page(self) -> None:
        self.browser.current_url = self.job.link + "elsewhere/"
        with self.assertRaises(ValueError):
            submit(self.browser, self.history, self.job, Mock(), 5)

    def test_review_and_submission(self) -> None:
        package = Package.load(self.resume.parent, self.history)
        for enabled, field_present, stale, expected in (
                (True, False, False, "NEEDS_REVIEW"), (False, True, False, "NEEDS_REVIEW"),
                (True, True, True, "NEEDS_REVIEW"), (True, True, False, "SUCCESS")):
            dialog, button, finish = Mock(), Mock(), Mock()
            dialog.find_elements.return_value = []
            button.text = "Review"
            dialog.text = package.resume.name
            field = Mock()
            def attach(path: str) -> None:
                self.assertEqual(digest(Path(path)), package.checksum)
                field.get_attribute.return_value = path
                if not stale:
                    dialog.text = Path(path).name
            field.send_keys.side_effect = attach
            with patch("src.linkedin.review.scraper") as dom:
                dom.easy_apply_button.return_value = Mock()
                dom.dialog_step.side_effect = [(dialog, "Review", button), (dialog, "Submit application", finish)]
                dom.step_key.side_effect = lambda dialog, label: (label,)
                dom.changed_step.return_value = True
                dom.needs_input.return_value = False
                dom.resume_step.return_value = True
                dom.resume_input.return_value = field if field_present else None
                dom.sent_notice.side_effect = [False, True]
                result = review(self.browser, self.history, package, enabled, 2)
            self.assertEqual(result, expected)
            self.assertEqual(finish.click.call_count, int(expected == "SUCCESS"))

    def test_bad_pdf_even_with_valid_digest(self) -> None:
        self.resume.write_bytes(b"%PDF-1.4\n%%EOF")
        self.record["files"]["Resume.pdf"] = digest(self.resume)
        self.write_manifest()
        with self.assertRaises(ValueError):
            Package.load(self.resume.parent, self.history)

    def test_rerender_before_locating_entry(self) -> None:
        from selenium.common.exceptions import StaleElementReferenceException
        from src.linkedin.scraper import easy_apply_button
        stale, ready = Mock(), Mock()
        stale.is_displayed.side_effect = StaleElementReferenceException()
        self.browser.find_elements.side_effect = [[stale], [ready]]
        self.assertFalse(easy_apply_button(self.browser))
        self.assertIs(easy_apply_button(self.browser), ready)
        stale.click.assert_not_called()
        ready.click.assert_not_called()

    def test_wrong_file_field(self) -> None:
        from src.linkedin.scraper import resume_input
        dialog, field = Mock(), Mock()
        dialog.find_elements.side_effect = lambda by, query: [field] if "file" in query else [Mock()]
        field.get_attribute.return_value = "coverLetter"
        self.assertIsNone(resume_input(dialog))

    def test_package_help(self) -> None:
        from check_entry import cli
        result = cli("--platform", "linkedin", "--package", str(self.resume.parent),
                     "--history", str(self.history.path), "--help")
        self.assertIn("--package", result.stdout)

    def test_answers_bound_to_platform_and_job(self) -> None:
        from src.linkedin.questions import load_answers
        path = self.resume.parent / "confirmed.json"
        record = {"platform": "linkedin", "job_id": "45", "answers": {"Years?": "1"}}
        path.write_text(json.dumps(record), encoding="utf8")
        self.assertEqual(load_answers(path, "45"), record["answers"])
        with self.assertRaises(ValueError):
            load_answers(path, "46")
        for invalid in ({"platform": "jobsdb"}, {"answers": {"Years?": "1\n2"}}, {"answers": []}):
            path.write_text(json.dumps({**record, **invalid}), encoding="utf8")
            with self.assertRaises(ValueError):
                load_answers(path, "45")
