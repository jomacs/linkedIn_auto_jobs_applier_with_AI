import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from src.jobsdb.resume_cache import match_cached


class ResumeCacheTests(unittest.TestCase):
    def test_local_bytes_and_unique_visible_name(self) -> None:
        with TemporaryDirectory() as temp:
            base = Path(temp)
            cv = base / "Resume-new.pdf"
            cv.write_bytes(b"v1")
            old = base / "job-previous"
            old.mkdir()
            file = old / "Resume-previous.pdf"
            file.write_bytes(b"v2")
            self.assertIsNone(match_cached(cv, base, [file.name]))
            file.write_bytes(b"v1")
            self.assertEqual(match_cached(cv, base, [file.name]), file)
            self.assertIsNone(match_cached(cv, base, ["Resume.pdf", file.name + ".bak"]))
            self.assertIsNone(match_cached(cv, base, [file.name, file.name]))

    def test_logged_in_applied_notice_overrides_initial_link(self) -> None:
        from unittest.mock import Mock
        from src.jobsdb.scraper import apply_link
        panel = Mock()
        panel.text = "Engineer\nYou applied on 17 Dec 2026"
        panel.find_elements.return_value = [Mock()]
        self.assertIsNone(apply_link(panel))
        panel.find_elements.assert_not_called()


class LinkedInCacheTests(unittest.TestCase):
    def test_cached_digest_and_selected_state(self) -> None:
        from unittest.mock import Mock, patch
        from src.linkedin.resume_cache import select_saved
        radio, row, label, driver = Mock(), Mock(), Mock(), Mock()
        radio.get_attribute.return_value = label.get_attribute.return_value = "r"
        radio.is_selected.return_value = False
        label.click.side_effect = lambda: setattr(radio.is_selected, "return_value", True)
        row.find_elements.return_value = [label]
        item = ("renamed.pdf", radio, row)
        with patch("src.linkedin.resume_cache.resume_rows") as rows, \
             patch("src.linkedin.resume_cache.remote_digest") as remote, \
             patch("src.linkedin.resume_cache.known_names", return_value={"Resume.pdf"}):
            args = (driver, Mock(), Path("Resume.pdf"), "abc")
            rows.return_value = [item, item]
            self.assertFalse(select_saved(*args))
            remote.assert_not_called()
            rows.return_value = [item]
            remote.return_value = "different"
            self.assertFalse(select_saved(*args))
            label.click.assert_not_called()
            remote.return_value = "abc"
            self.assertEqual(select_saved(*args), "renamed.pdf")
            label.click.assert_called_once()
