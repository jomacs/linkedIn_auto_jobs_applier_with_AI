"""Exercise the submit boundary with a fake browser and a real isolated SQLite file."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

from selenium.common.exceptions import TimeoutException

from src.jobsdb.jobsdb_easy_applier import JobsDBEasyApplier
from src.preparation.history import JobHistory, legacy_job, onsite_eligible
from src.logging.logbase import logBase

MOD = "src.jobsdb.jobsdb_easy_applier"


class RuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.history = JobHistory(self.path / "history.sqlite3")
        self.job = legacy_job({"job_id": "123", "title": "Engineer", "apply_button_type": "Quick Apply"})
        self.history.save([self.job], "browser-detail")
        self.bot = object.__new__(JobsDBEasyApplier)
        self.bot.driver = Mock()
        self.bot.driver.find_element.return_value.is_displayed.return_value = True
        self.bot.base_url = "https://hk.jobsdb.com"
        self.bot.history = self.history
        self.bot.logging_system = Mock()
        self.bot.max_jobs = 35
        self.bot.daily_limit = 2
        self.bot.allow_submit = True
        self.bot._application_job_id = "123"
        self.bot.cover_letter_operator = Mock()
        self.bot.cover_letter_operator.get_resume_path.return_value = "Resume.pdf"
        self.bot.cover_letter_operator.get_cover_letter_path.return_value = "Cover Letter.pdf"
        self.bot.driver.find_elements.side_effect = lambda by, q: (
            [Mock()] if "resume-upload" in q or "cover-letter-upload" in q else [])
        self.bot.driver.find_element.return_value.text = "Resume.pdf\nCover Letter.pdf"

    def test_empty_listing_reports_error(self) -> None:
        self.bot.driver.find_elements.side_effect = None
        self.bot.driver.find_elements.return_value = []
        with patch(MOD + ".WebDriverWait") as wait:
            wait.return_value.until.side_effect = TimeoutException()
            with self.assertRaises(RuntimeError):
                self.bot.iterate_and_apply_jobs()
        self.bot.logging_system.stop.assert_called_once()

    def test_strict_page_limit(self) -> None:
        self.bot._get_all_job_cards = Mock(return_value=list(range(1, 59)))
        self.bot._extract_job_id_from_card = str
        self.bot._process_single_job_card = Mock(return_value=False)
        with patch(MOD + ".click_next_page", return_value=False) as turn, patch(MOD + ".time.sleep"):
            self.bot.iterate_and_apply_jobs()
        self.assertEqual(self.bot._process_single_job_card.call_count, 35)
        turn.assert_not_called()
        self.bot.logging_system.stop.assert_called_once()

    def test_reservation_survives_crash(self) -> None:
        self.assertTrue(self.history.reserve("jobsdb", "123", 2))
        other = JobHistory(self.history.path)
        other.save([self.job], "browser-list")
        self.assertFalse(onsite_eligible(other.get("jobsdb", "123")))
        self.assertFalse(other.reserve("jobsdb", "123", 2))
        self.assertEqual(other.jobs()[0].apply_method, "UnknownSubmission")
        other.resolve("jobsdb", "123", sent=False)
        self.assertTrue(other.reserve("jobsdb", "123", 1))
        other.resolve("jobsdb", "123", sent=True)
        self.assertEqual(other.get("jobsdb", "123").apply_method, "Applied")
        self.assertFalse(other.reserve("jobsdb", "123", 5))
        with self.assertRaises(ValueError):
            other.resolve("jobsdb", "123", sent=False)

    def test_daily_cap(self) -> None:
        self.history.save([legacy_job({"job_id": "777", "applied": True})],
                          "jobsdb-log", date.today().isoformat())
        self.assertFalse(self.history.reserve("jobsdb", "123", 1))
        self.assertFalse(self.history.reserve("jobsdb", "456", 5))
        self.assertTrue(self.history.reserve("jobsdb", "123", 2))
        self.assertEqual(len(self.history.attempts(date.today())), 2)

    def test_submit_requires_exact_success(self) -> None:
        from src.jobsdb.scraper import success_page
        url = "https://hk.jobsdb.com/job/123/apply/success"
        self.assertTrue(success_page(url + "?sol=x", "123"))
        for bad in (url.replace("123", "456"), url.replace("hk.", "fake."),
                    url + "-failed", "https://login.seek.com", url.replace("https", "http")):
            self.assertFalse(success_page(bad, "123"))

    def test_timeout_is_unknown(self) -> None:
        self.bot.driver.current_url = self.job.link + "/apply/review"
        with patch(MOD + ".WebDriverWait") as wait:
            wait.return_value.until.side_effect = TimeoutException()
            button = Mock()
            self.assertEqual(self.bot.submit_review(button), "UNKNOWN")
            self.assertEqual(self.bot.submit_review(button), "SKIPPED")
            button.click.assert_called_once()

    def test_no_submit_and_confirmed_success(self) -> None:
        button = Mock()
        self.bot.driver.current_url = self.job.link + "/apply/review"
        self.bot.allow_submit = False
        self.assertEqual(self.bot.submit_review(button), "NEEDS_REVIEW")
        button.click.assert_not_called()
        self.bot.allow_submit = True
        button.click.side_effect = lambda: setattr(self.bot.driver, "current_url", self.job.link + "/apply/success")
        self.assertEqual(self.bot.submit_review(button), "SUCCESS")
        self.assertEqual(self.history.get("jobsdb", "123").apply_method, "Applied")

    def test_logging_drains_queue(self) -> None:
        log = logBase(str(self.path))
        log.start()
        for i in range(12):
            log.add_log_job({"id": i})
        log.stop()
        self.assertFalse(log.is_alive())
        self.assertEqual(len(json.loads(next(self.path.glob("*_log.json")).read_text())), 12)

    def test_review_only_and_custom_limits(self) -> None:
        from src.jobsdb.jobsdb_job_manager import JobsDBJobManager
        manager = JobsDBJobManager(Mock())
        manager.set_parameters({"max_jobs": 8, "daily_limit": 7, "allow_submit": False})
        with patch(MOD + ".DEFAULT_HISTORY", self.history.path):
            manager.set_gpt_answerer(Mock())
            bot = manager._create_easy_applier_component()
            self.assertEqual((bot.max_jobs, bot.daily_limit, bot.allow_submit), (8, 7, False))

    def test_claim_competition(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(lambda _: self.history.reserve("jobsdb", "123", 1), range(2))), 1)

    def test_no_cover_letter_in_review(self) -> None:
        self.bot.driver.current_url = self.job.link + "/apply/review"
        self.bot.driver.find_element.return_value.text = "Resume.pdf"
        button = Mock()
        self.assertEqual(self.bot.submit_review(button), "NEEDS_REVIEW")
        button.click.assert_not_called()
        self.assertFalse(self.history.attempts(date.today()))

    def test_import_after_manual_resolution(self) -> None:
        row = legacy_job({"job_id": "123", "submission_status": "UNKNOWN"})
        for index in range(2):
            self.history.save([row], "jobsdb-log", "2026-12-12T00:00:00+00:00")
            if index == 0:
                self.history.resolve("jobsdb", "123", sent=False)
        self.assertTrue(self.history.reserve("jobsdb", "123", 1))

    def test_review_guard(self) -> None:
        self.bot.driver.current_url = self.job.link + "/apply/profile"
        button = Mock()
        with self.assertRaises(ValueError):
            self.bot.submit_review(button)
        button.click.assert_not_called()

    def test_jobsdb_flow(self) -> None:
        from src.jobsdb.jobsdb_easy_applier import DOCUMENT_STYLE
        driver = self.bot.driver
        driver.window_handles = ["listing"]
        driver.current_window_handle = "listing"
        driver.current_url = self.job.link
        apply_button = Mock()
        apply_button.get_attribute.return_value = self.job.link + "/apply"
        apply_button.text = "Quick Apply"
        self.bot._listing_url = "https://hk.jobsdb.com/jobs"
        self.bot.style = "B"
        self.bot.resume_path = None

        def visit(suffix: str) -> None:
            driver.current_url = self.job.link + "/apply" + suffix

        apply_button.click.side_effect = lambda: visit("")
        self.bot.document_page_control = Mock(side_effect=lambda: visit("/role-requirements"))
        self.bot.fillin_form = Mock()
        self.bot.press_continuous_button = Mock()
        self.bot.press_continuous_button.side_effect = lambda: visit(
            "/profile" if "role-requirements" in driver.current_url else "/review")
        submit = driver.find_element.return_value
        submit.click.side_effect = lambda: visit("/success")
        info = {"job_id": "123", "title": "Python", "company": "Example"}
        self.assertEqual(self.bot._handle_job_application(apply_button, info), "SUCCESS")
        self.assertEqual(info["selected_document"], DOCUMENT_STYLE["B"])
        self.bot.fillin_form.assert_called_once()
        submit.click.assert_called_once()

    def test_logging_failure_is_reported(self) -> None:
        log = logBase(str(self.path))
        log.start()
        log.add_log_job({"id": object()})
        with self.assertRaises(RuntimeError):
            log.stop()

    def test_ambiguous_options_stop_form(self) -> None:
        from src.jobsdb.jobsdb_easy_applier import answer_keys
        choices = {"A": "Python", "B": "Java", "C": "None of these"}
        self.assertEqual(answer_keys(["a", " Java "], choices, multiple=True), {"A", "B"})
        for answer in (["A", "B"], ["maybe A"], ["Z"], [], ["UNKNOWN"]):
            with self.assertRaises(ValueError):
                answer_keys(answer, choices)
        with self.assertRaises(ValueError):
            answer_keys(["C", "A"], choices, multiple=True)

    def test_invalid_question_stops_form(self) -> None:
        self.bot.capture_single_select_problem = Mock(side_effect=ValueError("bad answer"))
        self.bot.capture_dropdown_problem = Mock()
        self.bot.capture_multi_select_problem = Mock()
        with self.assertRaises(ValueError):
            self.bot.fillin_form()
