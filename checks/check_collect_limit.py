import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.preparation.collect import collect_page
from src.preparation.history import JobHistory


class LimitedReadTests(unittest.TestCase):
    def test_linkedin_feed_without_main_container(self) -> None:
        from checks.live_readonly import signed_in
        driver = Mock()
        driver.current_url = "https://www.linkedin.com/feed/?ref=foo"
        driver.title = "(1) Feed | LinkedIn"
        driver.execute_script.return_value = "complete"
        driver.find_elements.return_value = []
        self.assertTrue(signed_in(driver, "linkedin"))
        driver.current_url = "https://www.linkedin.com/login"
        self.assertFalse(signed_in(driver, "linkedin"))
        driver.current_url = "https://www.linkedin.com/feed/"
        driver.title = "Sign In | LinkedIn"
        self.assertFalse(signed_in(driver, "linkedin"))
        driver.title = "Feed | LinkedIn"
        driver.find_elements.return_value = [Mock()]
        self.assertFalse(signed_in(driver, "linkedin"))

    def test_verified_card_to_sample_package(self) -> None:
        from checks.live_readonly import verify_package
        from src.utils.job import Job
        with tempfile.TemporaryDirectory() as temp:
            for platform, label, link in (
                ("jobsdb", "Quick Apply", "https://hk.jobsdb.com/job/11"),
                ("linkedin", "Easy Apply", "https://www.linkedin.com/jobs/view/11/"),
            ):
                job = Job("Software Engineer", "Example", "HK", link, label, platform=platform,
                          description="Example job", platform_specific_data={"job_id": "11"})
                self.assertTrue(verify_package(job, Path(temp) / platform))

    def test_live_check_never_clicks(self) -> None:
        from checks.live_readonly import verify_button
        from src.utils.job import Job
        from unittest.mock import patch
        driver = Mock()
        driver.current_url = "https://www.linkedin.com/jobs/view/11/"
        job = Job("Engineer", "Example", "HK", driver.current_url, "Easy Apply",
                  platform_specific_data={"job_id": "11"})
        button = Mock()
        button.is_enabled.return_value = True
        with patch("checks.live_readonly.easy_apply_button", return_value=button):
            self.assertTrue(verify_button(driver, job))
        button.click.assert_not_called()
        driver.get.assert_called_once_with(job.link)
        driver.current_url = "https://hk.jobsdb.com/job/11"
        job.platform = "jobsdb"
        button.text = "Quick Apply"
        button.get_attribute.return_value = "https://hk.jobsdb.com/job/12/apply"
        with patch("checks.live_readonly.detail_panel"), patch("checks.live_readonly.apply_link", return_value=button):
            self.assertFalse(verify_button(driver, job))
            button.get_attribute.return_value = "https://hk.jobsdb.com/job/11/apply"
            self.assertTrue(verify_button(driver, job))
        button.click.assert_not_called()

    def test_one_detail_keeps_other_cards(self) -> None:
        url = "https://hk.jobsdb.com/ai-engineer-jobs"
        with tempfile.TemporaryDirectory() as temp:
            db = JobHistory(Path(temp) / "history.sqlite3")
            driver = Mock()

            def load(address: str) -> None:
                driver.current_url = address
                if address == url:
                    driver.page_source = """
                    <article data-testid="job-card" data-job-id="11"></article>
                    <article data-testid="job-card" data-job-id="12"></article>"""
                elif address == "https://hk.jobsdb.com/job/11":
                    driver.page_source = """
                    <h1 data-automation="job-detail-title">Engineer</h1>
                    <span data-automation="advertiser-name">Example</span>
                    <div data-automation="jobAdDetails">Python</div>"""
                else:
                    self.fail("超出测试授权的详情页")

            driver.get.side_effect = load
            self.assertEqual(collect_page(db, driver, url, timeout=1, detail_limit=1), (2, 1))
            self.assertEqual(driver.get.call_count, 2)
            self.assertEqual(len(db.jobs()), 2)
            self.assertEqual(db.get("jobsdb", "11").description, "Python")
