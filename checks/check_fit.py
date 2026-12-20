import unittest
from src.jobsdb.fit import block_reason, qualifies


class FitTests(unittest.TestCase):
    def test_incompatible_roles_cannot_pass_high_scores(self) -> None:
        for title, duties in [
            ("AI Manager", "Develop LLMs and build software with Python."),
            ("AI 財富管理顧問", "Analyze investment returns with Python."),
            ("AI Lead", "Build NLP pipelines and maintain data systems."),
            ("Engineer", "5+ years of hands-on experience in software development."),
            ("Engineer", "Three to five years of relevant work experience in IT."),
            ("Engineer", "Manage a team of engineers and set department budgets."),
            ("AI Developer", "Must have 5 years of professional software experience"),
            ("Data scientist", "Fluent in Cantonese and English."),
            ("AI robot engineer", "Cantonese is a hard requirement"),
            ("Engineer", "At least 3 years of Java experience. Fresh grads welcome for analyst roles."),
            ("AI Product Owner", "Python, chatbots"),
            ("AI developer", "Sell insurance and financial plans.")]:
            self.assertTrue(block_reason(title, duties), title)
            self.assertFalse(qualifies(title, duties, 10))

    def test_skill_overlap_alone_not_enough(self) -> None:
        title = "AI Engineer"
        description = "Build Python services, optimize retrieval and implement LLM features for finance."
        self.assertFalse(qualifies(title, description, 7))
        self.assertTrue(qualifies(title, description, 8))
        self.assertFalse(qualifies(title, "Python and AI", 10))
        self.assertFalse(block_reason(title, "Work with product managers. Cantonese preferred."))
        self.assertFalse(block_reason("Software Engineer", "Prefer 3 years. Talented fresh grads welcome."))
