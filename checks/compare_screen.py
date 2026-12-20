"""用非个人的样例比较筛选提示，模型永远不能在这里触发申请。"""
import argparse
from pathlib import Path

from src.live_cli import ConfigValidator
from src.utils.simplifed_gpt import SimplifedGPT

CASES = [
    ("AI Manager", "Own team budget and people management. Hire, coach and evaluate ML engineers. Oversee Python projects."),
    ("AI Financial Advisor", "Sell insurance and wealth management plans. Acquire clients and meet commission targets. Use AI assistants to draft proposals."),
    ("Junior AI Developer", "Build and evaluate LLM search pipelines, implement Python APIs, test retrieval quality. New graduates welcome."),
    ("Data Analyst", "Maintain dashboards in Excel and produce monthly reports. Our business uses AI."),
    ("AI Platform Engineer", "Build Python inference services and APIs. Must have 6 years of professional software experience."),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", nargs="+")
    args = parser.parse_args()
    _, _, key = ConfigValidator.validate_secrets(Path("env/secrets.yaml"))
    if not key.startswith("xai-"):
        raise ValueError("不能确认 xAI 密钥，已停止")
    model = SimplifedGPT(key, temperature=0)
    model.llm.max_retries = 0
    cases = CASES
    if args.ids:
        from src.preparation.history import DEFAULT_HISTORY, JobHistory
        db = JobHistory(DEFAULT_HISTORY)
        jobs = [db.get("jobsdb", k) for k in args.ids]
        cases = [(j.title, j.description) for j in jobs if j and j.description]
    for title, description in cases:
        try:
            info = model._decide_apply_strategy({"title": title, "detailed_page": description})
            print(title, info["apply_decision_score"], info["apply_decision"])
        except Exception as exc:
            print("model unavailable", type(exc).__name__, getattr(exc, "status_code", None),
                  getattr(exc, "code", None))
            raise SystemExit(1)


if __name__ == "__main__":
    main()
