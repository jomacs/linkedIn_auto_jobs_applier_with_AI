import os
import re
import sys
from pathlib import Path
import yaml
import click
from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import WebDriverException

import logging
import logging.handlers

# lib_resume_builder_AIHawk calls logging.basicConfig(level=DEBUG,
# handlers=[FileHandler('log/app.log')]) at import time. That pins the root
# logger to DEBUG and lets *every* library (selenium/urllib3/openai/...) dump
# into a single unbounded file (it grew to ~1.5 GB). Pre-configure logging
# before that import so the package's basicConfig becomes a no-op, and cap
# the file with a rotating handler (50 MB x 3).
os.makedirs("log", exist_ok=True)
logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.handlers.RotatingFileHandler(
            "log/app.log", maxBytes=50 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
    ],
)

from src.utils.utils import chromeBrowserOptions
from src.preparation.history import JobHistory, DEFAULT_HISTORY
from src.linkedin.review import Package, review
from src.linkedin.questions import load_answers

# Windows consoles default to GBK/cp936 and crash on emoji prints (❌/✅/📍...).
# Keep the console's native encoding (so Chinese still renders) but never raise
# UnicodeEncodeError: characters missing from the codepage fall back to '?'.
try:
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
except Exception:
    pass

# Suppress stderr - TEMPORARILY DISABLED FOR DEBUGGING
# sys.stderr = open(os.devnull, 'w')

class ConfigError(Exception):
    pass

class ConfigValidator:
    @staticmethod
    def validate_email(email: str) -> bool:
        return re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email) is not None

    @staticmethod
    def validate_yaml_file(yaml_path: Path) -> dict:
        try:
            with open(yaml_path, encoding="utf-8-sig") as stream:
                data = yaml.safe_load(stream)
            if not isinstance(data, dict):
                raise ConfigError(f"{yaml_path.name} 需要 YAML 映射")
            return data
        except yaml.YAMLError:
            raise ConfigError(f"{yaml_path.name} 的 YAML 格式无效") from None
        except FileNotFoundError:
            raise ConfigError(f"File not found: {yaml_path}")


    def validate_config(config_yaml_path: Path) -> dict:
        parameters = ConfigValidator.validate_yaml_file(config_yaml_path)
        required_keys = {
            'remote': bool,
            'experienceLevel': dict,
            'jobTypes': dict,
            'date': dict,
            'positions': list,
            'locations': list,
            'distance': int,
            'companyBlacklist': list,
            'titleBlacklist': list
        }

        for key, expected_type in required_keys.items():
            if key not in parameters:
                if key in ['companyBlacklist', 'titleBlacklist']:
                    parameters[key] = []
                else:
                    raise ConfigError(f"Missing or invalid key '{key}' in config file {config_yaml_path}")
            elif not isinstance(parameters[key], expected_type):
                if key in ['companyBlacklist', 'titleBlacklist'] and parameters[key] is None:
                    parameters[key] = []
                else:
                    raise ConfigError(f"Invalid type for key '{key}' in config file {config_yaml_path}. Expected {expected_type}.")

        experience_levels = ['internship', 'entry', 'associate', 'mid-senior level', 'director', 'executive']
        for level in experience_levels:
            if not isinstance(parameters['experienceLevel'].get(level), bool):
                raise ConfigError(f"Experience level '{level}' must be a boolean in config file {config_yaml_path}")

        job_types = ['full-time', 'contract', 'part-time', 'temporary', 'internship', 'other', 'volunteer']
        for job_type in job_types:
            if not isinstance(parameters['jobTypes'].get(job_type), bool):
                raise ConfigError(f"Job type '{job_type}' must be a boolean in config file {config_yaml_path}")

        date_filters = ['all time', 'month', 'week', '24 hours']
        for date_filter in date_filters:
            if not isinstance(parameters['date'].get(date_filter), bool):
                raise ConfigError(f"Date filter '{date_filter}' must be a boolean in config file {config_yaml_path}")

        if not all(isinstance(pos, str) for pos in parameters['positions']):
            raise ConfigError(f"'positions' must be a list of strings in config file {config_yaml_path}")
        if not all(isinstance(loc, str) for loc in parameters['locations']):
            raise ConfigError(f"'locations' must be a list of strings in config file {config_yaml_path}")

        approved_distances = {0, 5, 10, 25, 50, 100}
        if parameters['distance'] not in approved_distances:
            raise ConfigError(f"Invalid distance value in config file {config_yaml_path}. Must be one of: {approved_distances}")

        for blacklist in ['companyBlacklist', 'titleBlacklist']:
            if not isinstance(parameters.get(blacklist), list):
                raise ConfigError(f"'{blacklist}' must be a list in config file {config_yaml_path}")
            if parameters[blacklist] is None:
                parameters[blacklist] = []

        return parameters



    @staticmethod
    def validate_secrets(secrets_yaml_path: Path, provider: str = "xai") -> tuple[str, str, str]:
        secrets = ConfigValidator.validate_yaml_file(secrets_yaml_path)
        mandatory_secrets = ['email', 'password']

        for secret in mandatory_secrets:
            if secret not in secrets:
                raise ConfigError(f"Missing secret '{secret}' in file {secrets_yaml_path}")

        if not ConfigValidator.validate_email(secrets['email']):
            raise ConfigError(f"Invalid email format in secrets file {secrets_yaml_path}.")
        if not secrets['password']:
            raise ConfigError(f"Password cannot be empty in secrets file {secrets_yaml_path}.")
        if provider not in {"xai", "deepseek"}:
            raise ConfigError("不支持的模型供应商")
        key = os.getenv(provider.upper() + "_API_KEY") or secrets.get(provider + "_api_key")
        if provider == "xai" and not key:
            # 仅兼容此项目原来的 xAI 配置。严禁将此值传给其他供应商。
            key = secrets.get("openai_api_key")
        if not isinstance(key, str) or not key.strip():
            raise ConfigError(f"请配置 {provider.upper()}_API_KEY 或 {provider}_api_key")
        return secrets["email"], str(secrets["password"]), key.strip()


class FileManager:
    @staticmethod
    def find_file(name_containing: str, with_extension: str, at_path: Path) -> Path:
        return next((file for file in at_path.iterdir() if name_containing.lower() in file.name.lower() and file.suffix.lower() == with_extension.lower()), None)

    @staticmethod
    def validate_data_folder(app_data_folder: Path) -> tuple:
        if not app_data_folder.exists() or not app_data_folder.is_dir():
            raise FileNotFoundError(f"Data folder not found: {app_data_folder}")

        required_files = ['secrets.yaml', 'config.yaml', 'plain_text_resume.yaml']
        missing_files = [file for file in required_files if not (app_data_folder / file).exists()]

        if missing_files:
            raise FileNotFoundError(f"Missing files in the data folder: {', '.join(missing_files)}")

        output_folder = app_data_folder / 'output'
        output_folder.mkdir(exist_ok=True)
        return (app_data_folder / 'secrets.yaml', app_data_folder / 'config.yaml', app_data_folder / 'plain_text_resume.yaml', output_folder)

    @staticmethod
    def file_paths_to_dict(resume_file: Path | None, plain_text_resume_file: Path) -> dict:
        if not plain_text_resume_file.exists():
            raise FileNotFoundError(f"Plain text resume file not found: {plain_text_resume_file}")

        result = {'plainTextResume': plain_text_resume_file}

        if resume_file:
            if not resume_file.exists():
                raise FileNotFoundError(f"Resume file not found: {resume_file}")
            result['resume'] = resume_file

        return result

def _resolve_chrome_service() -> ChromeService:
    """Prefer a cached chromedriver to avoid webdriver_manager's online
    version check (which fails when the machine's system proxy is broken).
    Fall back to a live download only when no cached driver exists."""
    import glob
    import os

    base = os.path.expanduser(r"~\.wdm\drivers\chromedriver\win64")
    candidates = sorted(
        glob.glob(os.path.join(base, "*", "chromedriver-win*", "chromedriver.exe")),
        reverse=True,
    )
    if candidates:
        return ChromeService(candidates[0])
    return ChromeService(ChromeDriverManager().install())

def init_browser() -> webdriver.Chrome:
    try:
        options = chromeBrowserOptions()
        service = _resolve_chrome_service()
        return webdriver.Chrome(service=service, options=options)
    except Exception as e:
        raise RuntimeError(f"Failed to initialize browser: {str(e)}")

def run_jobsdb(email: str, password: str, parameters: dict, api_key: str) -> None:
    from lib_resume_builder_AIHawk import Resume
    from src.jobsdb.jobsdb_authenticator import JobsDBAuthenticator
    from src.jobsdb.jobsdb_bot_facade import JobsDBBotFacade
    from src.jobsdb.jobsdb_job_manager import JobsDBJobManager
    from src.utils.simplified_job_application_profile import SimplifiedJobApplicationProfile
    from src.utils.simplifed_gpt import SimplifedGPT

    resume = Resume(parameters["uploads"]["plainTextResume"].read_text(encoding="utf-8"))
    profile = SimplifiedJobApplicationProfile(Path("env/backup.yaml").read_text(encoding="utf-8"))
    answerer = SimplifedGPT(api_key, provider=parameters["provider"], model_name=parameters["model"])
    with init_browser() as browser:
        bot = JobsDBBotFacade(JobsDBAuthenticator(browser), JobsDBJobManager(browser))
        bot.set_secrets(email, password)
        bot.set_job_application_profile_and_resume(profile, resume)
        bot.set_gpt_answerer_and_resume_generator(answerer, None)
        bot.set_parameters(parameters)
        bot.start_login()
        bot.start_apply()


def run_linkedin(folder: Path, history_file: Path, submit: bool, daily_limit: int,
                 cache_only: bool = False, answers: Path | None = None) -> None:
    history = JobHistory(history_file)
    package = Package.load(folder, history)
    confirmed = load_answers(answers, package.job.get_platform_data("job_id"))
    with init_browser() as browser:
        # 只用本机专用 Chrome 会话，不向 LinkedIn 传递 JobsDB 账号或密钥。
        browser.get("https://www.linkedin.com/feed/")
        if "/feed" not in browser.current_url:
            click.pause("请在专用浏览器中完成 LinkedIn 登录，然后按键继续")
        status = review(browser, history, package, submit, daily_limit, cache_only=cache_only, answers=confirmed)
        click.echo(f"LinkedIn {package.job.get_platform_data('job_id')} {status}")
        if status == "NEEDS_REVIEW":
            click.pause("请核对浏览器中的申请与附件，按键后关闭窗口")
        if status == "UNKNOWN":
            raise click.ClickException("提交结果未知，已锁定。请核实后使用 resolve。")


@click.command()
@click.option("--platform", type=click.Choice(["linkedin", "jobsdb"]), required=True)
@click.option("--package", type=click.Path(exists=True, file_okay=False, path_type=Path),
              help="LinkedIn 需要 recommend 生成的版本目录")
@click.option("--history", type=click.Path(dir_okay=False, path_type=Path), default=DEFAULT_HISTORY)
@click.option("--resume", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--provider", type=click.Choice(["xai", "deepseek"]), help="仅 JobsDB 评分、选组合和答题，默认 xai")
@click.option("--model", help="覆盖所选供应商的默认模型")
@click.option("--style", type=click.Choice(list("ABCDEF")), help="固定文档组合")
@click.option("--max-jobs", type=click.IntRange(min=1), default=35, show_default=True)
@click.option("--daily-limit", type=click.IntRange(min=1), default=50, show_default=True)
@click.option("--answers", type=click.Path(exists=True, dir_okay=False, path_type=Path), help="LinkedIn 已确认答案 JSON")
@click.option("--cache-only", is_flag=True, help="只复用可核验的站内简历，不上传新简历。")
@click.option("--submit", is_flag=True, help="允许最终提交。默认只到审阅，仍可能上传附件。")
def main(resume: Path | None, platform: str, style: str | None, max_jobs: int,
         daily_limit: int, submit: bool, package: Path | None, history: Path,
         provider: str | None, model: str | None, cache_only: bool, answers: Path | None) -> None:
    try:
        if platform == "linkedin":
            if not package or resume or style or provider or model:
                raise click.UsageError("LinkedIn 请使用 --package 指定已审阅的材料目录，不接受文档或模型选项")
            run_linkedin(package, history, submit, daily_limit, cache_only, answers)
            return
        if package or answers:
            raise click.UsageError("--package 和 --answers 仅用于 LinkedIn")
        secrets_file, config_file, text_cv, output = FileManager.validate_data_folder(Path("env"))
        parameters = ConfigValidator.validate_config(config_file)
        provider = provider or "xai"
        email, password, api_key = ConfigValidator.validate_secrets(secrets_file, provider)
        parameters.update(provider=provider, model=model, cache_only=cache_only)
        parameters.update(uploads=FileManager.file_paths_to_dict(resume, text_cv),
                          outputFileDirectory=output, allow_submit=submit, style=style,
                          max_jobs=max_jobs, daily_limit=daily_limit, history=history)
        run_jobsdb(email, password, parameters, api_key)
    except (ConfigError, OSError, RuntimeError, ValueError, WebDriverException) as exc:
        raise click.ClickException(str(exc)) from exc
