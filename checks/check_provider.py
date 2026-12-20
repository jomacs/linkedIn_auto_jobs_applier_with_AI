"""配置路由测试。构造本地对象，不调用远程模型。"""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.live_cli import ConfigValidator, ConfigError


class ProviderTests(unittest.TestCase):
    def test_keys_are_provider_specific(self) -> None:
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            config = Path(folder) / "test.yaml"
            config.write_text("email: a@example.com\npassword: pass\nopenai_api_key: old\n", encoding="utf8")
            self.assertEqual(ConfigValidator.validate_secrets(config)[2], "old")
            with self.assertRaises(ConfigError):
                ConfigValidator.validate_secrets(config, "deepseek")
            os.environ["DEEPSEEK_API_KEY"] = "test-ds"
            os.environ["XAI_API_KEY"] = "test-xai"
            self.assertEqual(ConfigValidator.validate_secrets(config, "deepseek")[2], "test-ds")
            self.assertEqual(ConfigValidator.validate_secrets(config, "xai")[2], "test-xai")

    @unittest.skipUnless(importlib.util.find_spec("langchain_xai") and importlib.util.find_spec("langchain_openai"),
                         "需要完整的模型依赖")
    def test_model_binding(self) -> None:
        from src.utils.simplifed_gpt import SimplifedGPT
        for provider in ("deepseek", "xai"):
            answerer = SimplifedGPT("test-local-only", model_name="local-demo", provider=provider)
            self.assertEqual(answerer.llm.model_name, "local-demo")
            with patch.object(answerer, "_create_chain") as chain:
                chain.return_value.invoke.return_value = "B"
                info = {"title": "Original", "detailed_page": {"Intro": "Engineer"}}
                self.assertEqual(answerer.job_info_parser(info)["selected_document_index"], "B")
                self.assertEqual(info["title"], "Original")
                chain.return_value.invoke.assert_called_once()

    @unittest.skipUnless(importlib.util.find_spec("langchain_openai"), "需要模型依赖")
    def test_local_answer_chains(self) -> None:
        from types import SimpleNamespace
        from langchain_core.runnables import RunnableLambda
        from src.utils.simplifed_gpt import SimplifedGPT
        replies = iter(["8", "B", "Languages", "A", "Unknown", "12"])
        with patch("src.utils.simplifed_gpt.create_llm", return_value=RunnableLambda(lambda _: next(replies))):
            answerer = SimplifedGPT("fake")
        answerer.set_job_application_profile(SimpleNamespace(languages="English"))
        job = {"title": "Engineer", "detailed_page": {"Intro": "Deliver Python APIs and build tools for LLM evaluation."}}
        self.assertTrue(answerer._decide_apply_strategy(job)["apply_decision"])
        self.assertEqual(answerer.job_info_parser(job)["selected_document_index"], "B")
        question = {"Question": "Language?", "options": {"A": "English"}}
        self.assertEqual(answerer.standard_simplified_profile_chain(question), ["A"])
        with self.assertRaises(ValueError):
            answerer.standard_simplified_profile_chain(question)
        with self.assertRaises(ValueError):
            answerer._decide_apply_strategy(job)
        self.assertFalse(job["apply_decision"])
        job["description"] = "This position requires at least 5 years of professional experience."
        self.assertFalse(answerer._decide_apply_strategy(job)["apply_decision"])
        self.assertEqual(job["decision_reason"], "experience requirement")
