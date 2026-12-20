"""Optional private fixtures. Reads snapshots and logs only, never sends any data."""
from pathlib import Path
import json
import tempfile
import unittest

import yaml
from docx import Document

from check_entry import cli
from src.jobsdb.preparation import fill_questions, page, read_detail
from src.linkedin.snapshot import read_easy_apply_capture
from src.preparation.history import JobHistory

JD = Path("webResource/jobsdb_element")
LI = Path("webResource/linkedin_element")
LOG = Path("job_apply_logs/2026-12-12_log.json")


class LocalSamples(unittest.TestCase):
    @unittest.skipUnless(JD.is_dir() and LI.is_dir(), "需要本机私有快照")
    def test_capture_to_review(self) -> None:
        detail = JD / "Jobsdb_general_single_board.md"
        jobs = [read_detail(detail), read_easy_apply_capture(LI)]
        self.assertTrue(all(j.description and j.company and j.title for j in jobs))
        form = page(next(JD.glob("*step2.md"))).xpath(".//form")[0]
        questions = fill_questions(form, {})
        self.assertEqual(len(questions), 7)
        # 虚构选择只用于复现控件，不读取或提交本人的答案。
        answers = {str(q["question"]): str(q["options"][0]) for q in questions}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "history.sqlite3"
            cv, prefs, template = root / "cv.yaml", root / "prefs.yaml", root / "template.docx"
            cv.write_text("projects: [{description: Example}]", encoding="utf8")
            prefs.write_text(yaml.safe_dump({"answers": answers, "positions": [str(j.title) for j in jobs]}),
                             encoding="utf8")
            doc = Document()
            doc.add_paragraph("[[company]] / [[job_title]]")
            doc.save(template)
            options = ("--cv", str(cv), "--profile", str(prefs), "--resume", str(template),
                       "--cover-template", str(template), "--output", tmp, "--history", str(db))
            result = cli("jobsdb", "--detail", str(detail), "--steps", str(JD), *options)
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads(next(root.rglob("manifest.json")).read_text(encoding="utf8"))
            self.assertEqual(record["steps"], [1, 2, 3, 4])
            result = cli("recommend", "--easy-apply-steps", str(LI), *options)
            self.assertEqual(result.returncode, 0, result.stderr)
            batch = json.loads(next(root.rglob("recommend-*.json")).read_text(encoding="utf8"))
            self.assertEqual({r["package"].split("/")[0] for r in batch["results"]}, {"linkedin", "jobsdb"})
            self.assertFalse(batch["submitted"])

    @unittest.skipUnless(LOG.exists(), "需要 12 月 12 日的私有日志")
    def test_historical_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "history.sqlite3"
            result = cli("collect", "--legacy-log", str(LOG), "--history", str(db))
            self.assertEqual(result.returncode, 0, result.stderr)
            jobs = JobHistory(db).jobs()
            self.assertEqual(len(jobs), 58)
            self.assertEqual(sum(j.apply_method == "Applied" for j in jobs), 22)
