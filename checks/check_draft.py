"""绝不调用真实浏览器的草稿保护测试。"""
import unittest
from unittest.mock import Mock

from checks.jobsdb_draft import checked_continue, pick_answers


class DraftTests(unittest.TestCase):
    def test_no_click_on_review_wrong_job_or_relabelled_button(self) -> None:
        driver, button = Mock(), Mock()
        driver.find_elements.return_value = [button]
        base = "https://hk.jobsdb.com/job/123/apply"
        for url, label in ((base + "/review", "Continue"), (base.replace("123", "456"), "Continue"),
                           (base, "Submit application"), (base.replace("hk.", "evil."), "Continue")):
            driver.current_url, button.text = url, label
            with self.assertRaises(ValueError):
                checked_continue(driver, "123", "")
            button.click.assert_not_called()
        driver.current_url, button.text = base, "Continue\u2060"
        checked_continue(driver, "123", "")
        button.click.assert_called_once()

    def test_production_continue_rejects_submit(self) -> None:
        from src.jobsdb.jobsdb_easy_applier import JobsDBEasyApplier
        driver, button = Mock(), Mock()
        driver.current_url = "https://hk.jobsdb.com/job/123/apply"
        driver.find_element.return_value = button
        driver.find_elements.return_value = [button]
        button.is_displayed.return_value = True
        button.is_enabled.return_value = True
        button.text = "Submit application"
        bot = object.__new__(JobsDBEasyApplier)
        bot.driver = driver
        bot._application_job_id = "123"
        with self.assertRaises(ValueError):
            bot.press_continuous_button()
        button.click.assert_not_called()

    def test_review_requires_both_markers(self) -> None:
        from src.jobsdb.scraper import attachments_visible
        driver = Mock()
        driver.find_element.return_value.text = "Resume-1.pdf Cover-1.pdf"
        driver.find_elements.return_value = []
        self.assertFalse(attachments_visible(driver, "Resume-1.pdf", "Cover-1.pdf"))

    def test_answer_match(self) -> None:
        questions = [{"question": "Language?", "options": ["English", "Chinese"],
                      "type": "checkbox", "field": "questionnaire.1"}]
        for answers in ({}, {"Language?": ["Unknown"]}, {"Language?": []}):
            with self.assertRaises(ValueError):
                pick_answers(questions, answers)
        self.assertEqual(pick_answers(questions, {"Language?": ["English"]}), [["English"]])
