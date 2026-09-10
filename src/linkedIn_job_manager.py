import os
import random
import time
import traceback
from itertools import product
from pathlib import Path
from datetime import datetime
from urllib.parse import quote_plus
from collections import Counter
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By
import src.utils as utils
from src.job import Job
from src.linkedIn_easy_applier import LinkedInEasyApplier, SkipJob
import json


class NoMoreJobs(Exception):
    """Normal end of a search: the results ran out. Not an error."""


class EnvironmentKeys:
    def __init__(self):
        self.skip_apply = self._read_env_key_bool("SKIP_APPLY")
        self.disable_description_filter = self._read_env_key_bool("DISABLE_DESCRIPTION_FILTER")

    @staticmethod
    def _read_env_key(key: str) -> str:
        return os.getenv(key, "")

    @staticmethod
    def _read_env_key_bool(key: str) -> bool:
        return os.getenv(key) == "True"

class LinkedInJobManager:
    def __init__(self, driver):
        self.driver = driver
        self.set_old_answers = set()
        self.easy_applier_component = None

    def set_parameters(self, parameters):
        self.company_blacklist = parameters.get('companyBlacklist', []) or []
        self.title_blacklist = parameters.get('titleBlacklist', []) or []
        self.description_blacklist = parameters.get('descriptionBlacklist', []) or []
        self.ai_job_screening = bool(parameters.get('aiJobScreening', False))
        max_years = parameters.get('maxYearsExperience')
        self.max_years_experience = int(max_years) if max_years is not None else None
        # Throttle between results pages. The original hardcoded 15 minutes, which
        # made the bot look hung. Lower is faster but looks more like a bot.
        self.minutes_between_pages = float(parameters.get('minutesBetweenPages', 5))
        self.positions = parameters.get('positions', [])
        self.locations = parameters.get('locations', [])
        self.preferred_location = parameters.get('preferredLocation', '')
        self.location_aliases = parameters.get('locationAliases', []) or []
        self.base_search_url = self.get_base_search_url(parameters)
        self.date_passes = self.get_date_passes(parameters)
        self.seen_jobs = []
        resume_path = parameters.get('uploads', {}).get('resume', None)
        if resume_path is not None and Path(resume_path).exists():
            self.resume_path = Path(resume_path)
        else:
            self.resume_path = None
        self.output_file_directory = Path(parameters['outputFileDirectory'])
        self.env_config = EnvironmentKeys()
        #self.old_question()

    def set_gpt_answerer(self, gpt_answerer):
        self.gpt_answerer = gpt_answerer

    def set_resume_generator_manager(self, resume_generator_manager):
        self.resume_generator_manager = resume_generator_manager

    def start_applying(self):
        self.easy_applier_component = LinkedInEasyApplier(
            self.driver,
            self.resume_path,
            self.set_old_answers,
            self.gpt_answerer,
            self.resume_generator_manager,
            description_blacklist=self.description_blacklist,
            preferred_location=self.preferred_location,
            location_aliases=self.location_aliases,
            ai_job_screening=self.ai_job_screening,
            max_years_experience=self.max_years_experience,
        )
        page_sleep = 0
        minimum_time = 60 * self.minutes_between_pages
        minimum_page_time = time.time() + minimum_time
        utils.printyellow(f"Minimum {self.minutes_between_pages} min per results page "
                          f"(set 'minutesBetweenPages' in config.yaml to change).")

        for date_label, date_param in self.date_passes:
            utils.printyellow(f"=== Pass: jobs posted within the last {date_label} ===")
            searches = list(product(self.positions, self.locations))
            random.shuffle(searches)

            for position, location in searches:
                location_url = "&location=" + quote_plus(location)
                job_page_number = -1
                utils.printyellow(f"Starting the search for {position} in {location} (last {date_label}).")

                try:
                    while True:
                        page_sleep += 1
                        job_page_number += 1
                        utils.printyellow(f"Going to job page {job_page_number}")
                        self.next_job_page(position, location_url, job_page_number, date_param)
                        time.sleep(random.uniform(1.5, 3.5))
                        utils.printyellow("Starting the application process for this page...")
                        self.apply_jobs()
                        utils.printyellow("Applying to jobs on this page has been completed!")

                        time_left = minimum_page_time - time.time()
                        if time_left > 0:
                            utils.printyellow(f"Sleeping for {time_left} seconds.")
                            time.sleep(time_left)
                            minimum_page_time = time.time() + minimum_time
                        if page_sleep % 5 == 0:
                            sleep_time = random.randint(5, 34)
                            utils.printyellow(f"Sleeping for {sleep_time / 60} minutes.")
                            time.sleep(sleep_time)
                            page_sleep += 1
                except NoMoreJobs as e:
                    utils.printyellow(f"Finished this search: {e}")
                except Exception:
                    # Was `traceback.format_exc(); pass` - built the traceback and
                    # discarded it, so every search failure vanished silently.
                    utils.printred(f"Search for '{position}' failed:\n{traceback.format_exc()}")
                time_left = minimum_page_time - time.time()
                if time_left > 0:
                    utils.printyellow(f"Sleeping for {time_left} seconds.")
                    time.sleep(time_left)
                    minimum_page_time = time.time() + minimum_time
                if page_sleep % 5 == 0:
                    sleep_time = random.randint(50, 90)
                    utils.printyellow(f"Sleeping for {sleep_time / 60} minutes.")
                    time.sleep(sleep_time)
                    page_sleep += 1

    # Verified against LinkedIn's live markup on 2026-09-07. The old class names
    # (jobs-search-results-list, scaffold-layout__list-container,
    # jobs-search-results__list-item, job-card-list__title,
    # job-card-container__primary-description, job-card-container__metadata-item,
    # job-card-container__apply-method) now all match zero elements.
    JOB_TILE_SELECTOR = 'li[data-occludable-job-id]'

    # LinkedIn randomises the class names of layout containers to frustrate
    # scraping, so the scrollable results panel cannot be selected by class -
    # it has to be found structurally by walking up from a job tile.
    SCROLL_CONTAINER_JS = """
        const li = document.querySelector('li[data-occludable-job-id]');
        if (!li) return null;
        let e = li.parentElement;
        for (let i = 0; i < 8 && e; i++) {
            if (e.scrollHeight > e.clientHeight + 20) return e;
            e = e.parentElement;
        }
        return null;
    """

    def apply_jobs(self):
        try:
            no_jobs_element = self.driver.find_element(By.CLASS_NAME, 'jobs-search-two-pane__no-results-banner--expand')
            if 'No matching jobs found' in no_jobs_element.text or 'unfortunately, things aren' in self.driver.page_source.lower():
                raise NoMoreJobs("LinkedIn reported no matching jobs")
        except NoSuchElementException:
            pass

        job_results = self.driver.execute_script(self.SCROLL_CONTAINER_JS)
        if job_results is None:
            raise NoMoreJobs("no job tiles rendered on this page")
        utils.scroll_slow(self.driver, job_results)
        utils.scroll_slow(self.driver, job_results, step=300, reverse=True)

        job_list_elements = self.driver.find_elements(By.CSS_SELECTOR, self.JOB_TILE_SELECTOR)
        if not job_list_elements:
            raise NoMoreJobs("no job tiles on this page")

        # The list is virtualised: off-screen tiles exist as empty shells with no
        # link, so anything without a URL is skipped rather than "applied" to.
        job_list = []
        for tile in job_list_elements:
            info = self.extract_job_information_from_tile(tile)
            if info[3]:
                job_list.append(Job(*info))
        utils.printyellow(f"Found {len(job_list)} rendered jobs on this page (of {len(job_list_elements)} tiles).")
        for index, job in enumerate(job_list, 1):
            utils.printyellow(f"[{index}/{len(job_list)}] {job.title[:52]} @ {job.company[:30]}")
            reason = self.skip_reason(job.title, job.company, job.link)
            if reason:
                utils.printyellow(f"Skipping {job.title} at {job.company}: {reason}")
                if 'already processed' not in reason:
                    self.write_to_file(job, "skipped")
                continue
            try:
                if job.apply_method not in {"Continue", "Applied", "Apply"}:
                    self.easy_applier_component.job_apply(job)
                    self.seen_jobs.append(job.link)
                    self.write_to_file(job, "success")
                    utils.printyellow("      SUBMITTED")
                else:
                    utils.printyellow(f"      not Easy Apply ({job.apply_method}), skipping")
            except SkipJob as e:
                utils.printyellow(f"Skipping {job.title} at {job.company}: {e}")
                self.seen_jobs.append(job.link)
                self.write_to_file(job, "skipped", str(e))
                continue
            except Exception as e:
                utils.printred(f"FAILED {job.title} at {job.company}: {e}")
                self.seen_jobs.append(job.link)
                self.write_to_file(job, "failed", str(e))
                continue
        self.print_summary()

    def write_to_file(self, job, file_name, reason: str = ""):
        # Skipped/failed jobs never reach the CV-generation step, so pdf_path is empty.
        pdf_path = Path(job.pdf_path).resolve().as_uri() if job.pdf_path else ""
        data = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "company": job.company,
            "job_title": job.title,
            "link": job.link,
            "job_recruiter": job.recruiter_link,
            "job_location": job.location,
            "pdf_path": pdf_path
        }
        if reason:
            data["reason"] = reason
        file_path = self.output_file_directory / f"{file_name}.json"
        if not file_path.exists():
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump([data], f, indent=4)
        else:
            with open(file_path, 'r+', encoding='utf-8') as f:
                try:
                    existing_data = json.load(f)
                except json.JSONDecodeError:
                    existing_data = []
                existing_data.append(data)
                f.seek(0)
                json.dump(existing_data, f, indent=4)
                f.truncate()

    def get_base_search_url(self, parameters):
        url_parts = []
        if parameters['remote']:
            url_parts.append("f_CF=f_WRA")
        experience_levels = [str(i+1) for i, (level, v) in enumerate(parameters.get('experienceLevel', {}).items()) if v]
        if experience_levels:
            url_parts.append(f"f_E={','.join(experience_levels)}")
        url_parts.append(f"distance={parameters['distance']}")
        job_types = [key[0].upper() for key, value in parameters.get('jobTypes', {}).items() if value]
        if job_types:
            url_parts.append(f"f_JT={','.join(job_types)}")
        url_parts.append("f_LF=f_AL")  # Easy Apply
        base_url = "&".join(url_parts)
        return f"?{base_url}"

    # Freshest window first: everything posted in the last 24h is applied to before
    # the search widens to the last week, so the newest postings are never buried.
    DATE_PASSES = [
        ("24 hours", "&f_TPR=r86400"),
        ("week", "&f_TPR=r604800"),
        ("month", "&f_TPR=r2592000"),
        ("all time", ""),
    ]

    def get_date_passes(self, parameters):
        date_config = parameters.get('date', {})
        passes = [(label, param) for label, param in self.DATE_PASSES if date_config.get(label)]
        return passes or [("all time", "")]

    def next_job_page(self, position, location, job_page, date_param=""):
        # Percent-encode: position names contain spaces and may contain "/" or "&",
        # which would otherwise corrupt the query string.
        keywords = quote_plus(position)
        url = f"https://www.linkedin.com/jobs/search/{self.base_search_url}{date_param}&keywords={keywords}{location}&start={job_page * 25}"
        utils.printyellow(f"  -> {url}")
        self.driver.get(url)
    
    def extract_job_information_from_tile(self, job_tile):
        job_title, company, job_location, link = "", "", "", ""
        try:
            title_link = job_tile.find_element(By.CSS_SELECTOR, 'a.job-card-container__link')
            # The anchor also carries visually-hidden text, so keep the first line only.
            job_title = title_link.text.strip().split('\n')[0]
            link = title_link.get_attribute('href').split('?')[0]
        except NoSuchElementException:
            pass
        try:
            company = job_tile.find_element(By.CSS_SELECTOR, '.artdeco-entity-lockup__subtitle').text.strip()
        except NoSuchElementException:
            pass
        try:
            job_location = job_tile.find_element(By.CSS_SELECTOR, '.artdeco-entity-lockup__caption').text.strip()
        except NoSuchElementException:
            pass

        # The apply method is no longer its own element - it is one of the footer
        # chips alongside "Promoted"/"Viewed"/"Applied".
        footer = [n.text.strip() for n in
                  job_tile.find_elements(By.CSS_SELECTOR, '.job-card-container__footer-item')]
        if any(text == 'Applied' for text in footer):
            apply_method = "Applied"          # already applied - the caller skips these
        elif any('Easy Apply' in text for text in footer):
            apply_method = "Easy Apply"
        else:
            apply_method = "Apply"            # external redirect - the caller skips these

        return job_title, company, job_location, link, apply_method
    
    def print_summary(self) -> None:
        """Running tally of submitted / failed / skipped, with the top failure causes."""
        counts, reasons = {}, Counter()
        for name in ('success', 'failed', 'skipped'):
            path = self.output_file_directory / f"{name}.json"
            try:
                with open(path, encoding='utf-8') as f:
                    entries = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                entries = []
            counts[name] = len(entries)
            if name == 'failed':
                reasons.update((e.get('reason') or 'unknown')[:70] for e in entries)

        total = counts['success'] + counts['failed']
        rate = f"{100 * counts['success'] / total:.0f}%" if total else "n/a"
        utils.printyellow(
            f"--- Totals: {counts['success']} submitted | {counts['failed']} failed "
            f"| {counts['skipped']} skipped | success rate {rate} ---")
        for reason, n in reasons.most_common(5):
            utils.printyellow(f"      {n:4} x {reason}")

    def skip_reason(self, job_title, company, link):
        """Why this job should be passed over, or None to process it.

        Returns a reason string so the log can distinguish an actual blacklist hit
        from a job already handled earlier in the run - previously both printed
        "Blacklisted", which was badly misleading when every job was being retried.
        """
        if link in self.seen_jobs:
            return "already processed earlier in this run"
        # Substring match so multi-word entries like "business development" work.
        title = job_title.lower()
        hit = next((w for w in self.title_blacklist if w and w.strip().lower() in title), None)
        if hit:
            return f"title matches blacklist entry '{hit}'"
        company_name = company.strip().lower()
        hit = next((w for w in self.company_blacklist if w and w.strip().lower() in company_name), None)
        if hit:
            return f"company matches blacklist entry '{hit}'"
        return None
