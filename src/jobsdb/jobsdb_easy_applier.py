import os
import random
import time
import traceback
from typing import List, Optional, Any
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
import src.utils.utils as utils
from src.base.base_easy_applier import BaseEasyApplier
from src.jobsdb.scraper import read_detail_fields, success_page
from datetime import date
from src.jobsdb.snapshot import read_jobs
from src.preparation.history import DEFAULT_HISTORY, JobHistory, legacy_job, onsite_eligible
from lxml import html
from urllib.parse import urlsplit
from src.utils.coverLetter import CoverLetterPDF
import src.utils.strings as strings
from collections import defaultdict
import re
from src.logging.logbase import logBase
from src.jobsdb.front_fetch.next_card_page import click_next_page

def charIsIn(receiver: str, examiner: list[str]):
    recvlist = receiver.split()
    for token in recvlist:
        if token.strip().upper() in examiner:
            return True, token.upper()
    return False, None

DOCUMENT_STYLE = strings.DOCUMENT_STYLE
LOG_PATH = "job_apply_logs"

class JobsDBEasyApplier(BaseEasyApplier):
    """
    JobsDB-specific easy applier implementation.
    Handles JobsDB application forms with page navigation instead of modals.
    """
    
    def __init__(self, driver: Any, resume_dir: Optional[str], set_old_answers: List, gpt_answerer: Any, resume_generator_manager):
        super().__init__(driver, resume_dir, set_old_answers, gpt_answerer, resume_generator_manager)
        self.base_url = "https://hk.jobsdb.com"
        self.cover_letter_operator = CoverLetterPDF()
        self.logging_system: logBase = logBase(LOG_PATH)
        self.history = JobHistory(DEFAULT_HISTORY)
        self.allow_submit = False
        self.daily_limit = 50
        self.max_jobs = 35

    def get_job_search_url(self):
        self.job_title, self.job_posting_date_range = "ai-engineer-jobs", 7
        workarrangement, worktype = "1%2C2", "242%2C244"
        
        # Added &workarrangement={workarrangement}&worktype={worktype} to the f-string
        target_url = f"{self.base_url}/{self.job_title}?daterange={self.job_posting_date_range}&workarrangement={workarrangement}&worktype={worktype}"
        
        return target_url
    
    def get_platform_selectors(self):
        """Return JobsDB-specific CSS selectors"""
        return {
            'apply_button': [
                '[data-automation="job-detail-apply"]',
                '.apply-button',
                '.quick-apply',
                'button.apply-btn',
                '.btn-apply',
                'button[contains(text(), "Apply Now")]',
                'button[contains(text(), "Quick Apply")]'
            ],
            'submit_button': [
                'button[type="submit"]',
                'button[contains(text(), "Submit")]',
                'button[contains(text(), "Send")]'
            ],
            'next_button': [
                'button[contains(text(), "Next")]',
                'button[contains(text(), "Continue")]'
            ]
        }

    def iterate_and_apply_jobs(self) -> None:
        """按岗位计数，独立于每日提交限额。同一页重复出现时停止。"""
        seen: set[str] = set()
        self.logging_system.start()
        try:
            self.driver.get(self.get_job_search_url())
            while len(seen) < self.max_jobs:
                before = len(seen)
                for index in range(len(self._get_all_job_cards())):
                    if len(seen) >= self.max_jobs:
                        return
                    if self.allow_submit and len(self.history.attempts(date.today())) >= self.daily_limit:
                        return
                    cards = self._get_all_job_cards()
                    if index >= len(cards):
                        break
                    card = cards[index]
                    job_id = self._extract_job_id_from_card(card)
                    if job_id in seen:
                        continue
                    seen.add(job_id)
                    self._process_single_job_card(card, job_id)
                if len(seen) == before or len(seen) >= self.max_jobs:
                    break
                if not click_next_page(self.driver, self.logging_system):
                    break
        finally:
            self.logging_system.stop()
            utils.printyellow(f"JobsDB: processed {len(seen)} unique cards")

    def job_apply(self, job: Any):
        """Deprecated - use iterate_and_apply_jobs instead"""
        utils.printred("JobsDB: job_apply method is deprecated, use iterate_and_apply_jobs instead")
        raise Exception("Use iterate_and_apply_jobs method for JobsDB")

    def _find_apply_button(self):
        """depreciated - used to fullfill abstract method implementation"""
        utils.printred("JobsDB: _find_apply_button function is depreciated")
        raise Exception("Use _get_all_job_cards method instead")

    def _get_all_job_cards(self) -> List[WebElement]:
        """Get all job cards on current page"""
        selectors = [
            'article[data-testid="job-card"]',
            'article[data-card-type="JobCard"]',
            '.job-card'
        ]
        
        for selector in selectors:
            try:
                cards = self.driver.find_elements(By.CSS_SELECTOR, selector)
                if cards:
                    utils.printyellow(f"JobsDB: Found {len(cards)} cards with selector: {selector}")
                    return cards
            except Exception:
                continue
        
        return []

    def _extract_job_id_from_card(self, card: WebElement) -> str:
        """Extract job ID from card"""
        try:
            # Try data attribute first
            job_id = card.get_attribute("data-job-id")
            if job_id:
                return job_id
                
            # Try href extraction
            link_selectors = [
                'a[data-automation="job-list-item-link-overlay"]',
                'a[data-automation="jobTitle"]',
                'a[href*="/job/"]'
            ]
            
            for selector in link_selectors:
                try:
                    link = card.find_element(By.CSS_SELECTOR, selector)
                    href = link.get_attribute("href")
                    if href and "/job/" in href:
                        import re
                        match = re.search(r'/job/(\d+)', href)
                        if match:
                            return match.group(1)
                except Exception:
                    continue
                    
            # Use card hash as fallback ID
            return f"card_{hash(card.get_attribute('outerHTML'))}"
            
        except Exception:
            return f"unknown_{time.time()}"

    def _process_single_job_card(self, card: WebElement, job_id: str) -> bool:
        job_info = {"job_id": job_id, "platform": "JobsDB", "applied": False,
                    "submission_status": "SKIPPED"}
        try:
            if not re.fullmatch(r"[0-9]+", job_id):
                job_info["reason"] = "missing_id"
                return False
            wrapper = html.fragment_fromstring(card.get_attribute("outerHTML"), create_parent="div")
            article = wrapper.xpath("./article")
            if article:
                article[0].set("data-testid", "job-card")
                article[0].set("data-job-id", job_id)
                self.history.save(read_jobs(wrapper), "browser-list")
            stored = self.history.get("jobsdb", job_id)
            if stored and stored.apply_method in {"Applied", "UnknownSubmission"}:
                job_info["reason"] = stored.apply_method
                return False
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", card)
            self._listing_url = self.driver.current_url
            jumped, _ = self._click_card_to_open_sidebar(card)
            sidebar = self._wait_for_sidebar(jumped)
            button = self._find_apply_button_in_sidebar(sidebar)
            # 新卡片载入前侧栏可能还显示上一份工作，不能复用旧按钮。
            if not self._confirmed_button(button, job_id):
                def current_button(driver: Any) -> WebElement | bool:
                    current = self._wait_for_sidebar(jumped)
                    candidate = self._find_apply_button_in_sidebar(current)
                    return candidate if self._confirmed_button(candidate, job_id) else False

                try:
                    button = WebDriverWait(self.driver, 4).until(current_button)
                    sidebar = self._wait_for_sidebar(jumped)
                except TimeoutException:
                    job_info["reason"] = "unconfirmed_apply_button"
                    return False
            if not self._confirmed_button(button, job_id):
                job_info["reason"] = "unconfirmed_apply_button"
                return False
            job_info.update(self._extract_job_info_from_sidebar(sidebar, job_id))
            job_info["apply_button_type"] = button.text.strip()
            record = legacy_job(job_info)
            record.set_platform_data("apply_url", button.get_attribute("href"))
            self.history.save([record], "browser-detail")
            if not onsite_eligible(self.history.get("jobsdb", job_id)):
                return False
            self.gpt_answerer._decide_apply_strategy(job_info)
            if not job_info["apply_decision"]:
                return False
            status = self._handle_job_application(button, job_info)
            job_info.update(submission_status=status, applied=status == "SUCCESS")
            return job_info["applied"]
        except Exception as exc:
            # 点击后的异常可能已送达，不能将其降级为可自动重试的失败。
            stored = self.history.get("jobsdb", job_id)
            method = stored.apply_method if stored else ""
            status = {"Applied": "SUCCESS", "UnknownSubmission": "UNKNOWN"}.get(method, "FAILED")
            job_info.update(submission_status=status, applied=status == "SUCCESS", reason=type(exc).__name__)
            utils.printred(f"JobsDB {job_id}: {status} ({type(exc).__name__})")
            return job_info["applied"]
        finally:
            self.logging_system.add_log_job(job_info)

    def _click_card_to_open_sidebar(self, card: WebElement):
        """Click card to open sidebar"""
        link_selectors = [
            'a[data-automation="job-list-item-link-overlay"]',
            'a[data-automation="jobTitle"]'
        ]
        
        for selector in link_selectors:
            try:
                link = card.find_element(By.CSS_SELECTOR, selector)
                self._click_with_retry(link)
                
                current_windows_handle = list(self.driver.window_handles)[0]
                current_windows_url = self.driver.current_url
                if self.job_title not in str(current_windows_url):
                    return True, current_windows_handle
                return False, current_windows_handle
            except Exception:
                # should add in log...
                continue
        

    def _wait_for_sidebar(self, jumped:bool) -> WebElement:
        """Wait for sidebar to appear"""
        selectors = [
            'div[data-automation="splitViewJobDetailsWrapper"]',
        ]
        if jumped:
            selectors=[
                'div[data-automation="jobDetailsPage"]',
            ]
        
        for selector in selectors:
            try:
                sidebar = WebDriverWait(self.driver, 10).until(
                    EC.visibility_of_element_located((By.CSS_SELECTOR, selector))
                )
                utils.printyellow(f"JobsDB: Sidebar loaded with selector: {selector}")
                return sidebar
            except Exception:
                continue
        
        raise Exception("Sidebar load timeout")

    def _find_apply_button_in_sidebar(self, sidebar: WebElement) -> Optional[WebElement]:
        """Find apply button in sidebar"""
        selectors = [
            'a[data-automation="job-detail-apply"]',
            'button[data-automation="job-detail-apply"]',
            '.apply-button',
            'a[href*="/apply"]'
        ]
        
        for selector in selectors:
            try:
                button = sidebar.find_element(By.CSS_SELECTOR, selector)
                if button.is_displayed() and button.is_enabled():
                    return button
            except Exception:
                continue
        
        return None

    def _extract_job_info_from_sidebar(self, sidebar: WebElement, job_id: str) -> dict:
        """Extract job info from sidebar"""
        info = read_detail_fields(sidebar)
        if not info["title"] or not info["company"]:
            raise ValueError("JobsDB 详情缺少职位名称或公司，无法确认申请对象")
        info["job_id"] = job_id
        info["link"] = self.driver.current_url
        info["detailed_page"] = self.sidebar_job_detail(sidebar)
        
        return info

    def _el_text(self, el: WebElement) -> str:
        # More consistent text for lists: join <li> with newline
        tag = el.tag_name.lower()
        if tag == "ul" or tag == "ol":
            lis = el.find_elements(By.XPATH, "./li")
            return "\n".join(li.text.strip() for li in lis if li.text.strip())
        return el.text.strip()

    def sidebar_job_detail(self, sidebar: WebElement) -> dict:
        """
        Walk direct children (<p>, <ul>, etc.) of the job detail container.
        Detect section titles as <p><strong>Title:</strong></p> and
        collect subsequent siblings until the next title.
        Returns:
        - full_text: str
        - sections: dict { title: "joined text" }
        """
        container: WebElement = sidebar.find_element(By.CSS_SELECTOR, 'div[data-automation="jobAdDetails"]')

        # 2) Structured sections
        sections = {}
        current_title = None
        buffer, intro_idx = [], 1

        children = container.find_elements(By.XPATH, "./*")  # only direct children of the wrapper div
        for child in children:
            # Is this child a title paragraph? (contains a <strong> … >)
            strongs = child.find_elements(By.XPATH, ".//strong[normalize-space()]")
            if strongs:
                # Flush previous section
                if current_title and buffer:
                    sections[current_title] = "\n".join(b for b in buffer if b)
                buffer = []

                # New title
                title_raw = strongs[0].text.strip()
                title = title_raw.rstrip(":：")  # normalize trailing colon
                current_title = title
                # If the title paragraph has more text after <strong>, capture it too
                # (rare, but harmless)
                remaining = child.text.replace(title_raw, "", 1).strip()
                if remaining:
                    buffer.append(remaining)
            else:
                # Not a title: content line for current section (or intro if no title yet)
                txt = self._el_text(child)
                if txt:
                    if not current_title:
                        current_title = "Intro" + str(intro_idx)
                        intro_idx += 1
                    buffer.append(txt)

        # Flush last section
        if current_title and buffer:
            sections[current_title] = "\n".join(b for b in buffer if b)

        return sections
        

    def _should_apply_by_button_text(self, button_text: str) -> bool:
        """Decide whether to apply based on button text"""
        return button_text.strip().casefold() == "quick apply"

    def _confirmed_button(self, button, job_id):
        if button is None or not self._should_apply_by_button_text(button.text):
            return False
        page = urlsplit(self.driver.current_url)
        if (page.scheme, page.netloc) != ("https", "hk.jobsdb.com"):
            return False
        target = urlsplit(button.get_attribute("href") or "")
        return (target.scheme == "https" and target.netloc == "hk.jobsdb.com"
                and target.path.rstrip("/") == f"/job/{job_id}/apply")

    def _handle_job_application(self, apply_button: WebElement, job_info: dict) -> str:
        job_id = job_info["job_id"]
        if not self._confirmed_button(apply_button, job_id):
            return "SKIPPED"
        main_window = self.driver.current_window_handle
        existing = set(self.driver.window_handles)
        self._application_job_id = job_id
        apply_button.click()
        wait = WebDriverWait(self.driver, 20)
        try:
            wait.until(lambda d: set(d.window_handles) - existing or
                       urlsplit(d.current_url).path.rstrip("/") == f"/job/{job_id}/apply")
            tabs = set(self.driver.window_handles) - existing
            if len(tabs) > 1:
                raise ValueError("多个申请窗口，无法判断当前职位")
            if tabs:
                self.driver.switch_to.window(tabs.pop())
            self._require_application_page()
            # 保留原始职位名称。旧模型只选 A–F 组合，不参与改写。
            if getattr(self, "style", None):
                job_info["selected_document_index"] = self.style
            else:
                selection = self.gpt_answerer.job_info_parser({"detailed_page": job_info["detailed_page"]})
                job_info["selected_document_index"] = selection["selected_document_index"]
            style = job_info["selected_document_index"].strip().upper()
            if style not in DOCUMENT_STYLE:
                raise ValueError("无法识别文档组合")
            job_info["selected_document"] = DOCUMENT_STYLE[style]
            self.cover_letter_operator.load_and_generate(job_info, self.resume_path)
            self._require_application_page()
            self.document_page_control()
            wait.until(lambda d: re.search(r"/apply/(role-requirements?|profile)(?:/|$)",
                                           urlsplit(d.current_url).path))
            self._require_application_page()
            if "/role-requirement" in self.driver.current_url:
                self.fillin_form()
                self.press_continuous_button()
                wait.until(lambda d: urlsplit(d.current_url).path.rstrip("/").endswith("/apply/profile"))
            self.press_continuous_button()
            button = wait.until(EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "button[data-testid='review-submit-application']")))
            return self.submit_review(button)
        finally:
            if self.driver.current_window_handle not in existing:
                self.driver.close()
                self.driver.switch_to.window(main_window)
            if self.driver.current_window_handle == main_window and "/job/" in urlsplit(self.driver.current_url).path:
                self.driver.get(self._listing_url)

    def submit_review(self, button: WebElement) -> str:
        self._require_application_page()
        if urlsplit(self.driver.current_url).path.rstrip("/") != f"/job/{self._application_job_id}/apply/review":
            raise ValueError("尚未到达对应职位的审阅页")
        if not self.allow_submit:
            return "NEEDS_REVIEW"
        job_id = self._application_job_id
        if not self.history.reserve("jobsdb", job_id, self.daily_limit):
            return "SKIPPED"
        button.click()
        try:
            WebDriverWait(self.driver, 15).until(lambda d: success_page(d.current_url, job_id))
        except TimeoutException:
            return "UNKNOWN"
        self.history.resolve("jobsdb", job_id, sent=True)
        return "SUCCESS"

    def _require_application_page(self):
        destination = urlsplit(self.driver.current_url)
        base = f"/job/{self._application_job_id}/apply"
        if (destination.scheme != "https" or destination.netloc != "hk.jobsdb.com"
                or not (destination.path == base or destination.path.startswith(base + "/"))):
            raise ValueError("当前页面不是该职位的 JobsDB 站内申请页")

    def document_page_control(self):
        """
        resume selection and cover letter upload
        """
        self._upload_file(
            "input#resume-fileFile[data-testid='file-input']",
            self.cover_letter_operator.get_resume_path(),
            "resume",
        )
        self._upload_file(
            "input#coverLetter-fileFile[data-testid='file-input']",
            self.cover_letter_operator.get_cover_letter_path(),
            "cover letter",
        )
        
        self.press_continuous_button()

    def _upload_file(self, file_input_selector: str, doc_path: str, label: str) -> None:
        """
        Send a local file to a hidden JobsDB ``<input type=file>`` and confirm it.

        JobsDB hides the real file input (display:none) behind an 'Upload' button;
        Selenium can send_keys() to it directly once it is made interactable.
        """
        if not doc_path or not os.path.exists(doc_path):
            raise Exception(f"{label} file not found: {doc_path}")
        utils.printyellow(f"JobsDB: Uploading {label}: {doc_path}")
        file_input = WebDriverWait(self.driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, file_input_selector))
        )
        self.driver.execute_script(
            """
            const el = arguments[0];
            el.style.display = 'block';
            el.style.visibility = 'visible';
            el.style.opacity = '1';
            el.style.position = 'fixed';
            el.style.left = '-9999px';
            el.style.top = '0';
            el.style.width = '1px';
            el.style.height = '1px';
            el.removeAttribute('hidden');
            """,
            file_input,
        )
        self._require_application_page()
        file_input.send_keys(str(doc_path))
        file_name = os.path.basename(doc_path).lower()
        WebDriverWait(self.driver, 20).until(
            lambda d: file_name in (file_input.get_attribute("value") or "").lower()
        )
        utils.printyellow(f"JobsDB: {label} upload confirmed")

    def fillin_form(self) -> None:
        form = WebDriverWait(self.driver, 10).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "form")))
        self.capture_single_select_problem(form)
        self.capture_dropdown_problem(form)
        if form.find_elements(By.CSS_SELECTOR, 'input[type="checkbox"]'):
            self.capture_multi_select_problem()

    def capture_single_select_problem(self, form: WebElement):
        """
        Capture and answer single select problems (radio button groups) in JobsDB form
        Based on observed structure: fieldset with role='radiogroup' containing question and options
        """
        utils.printyellow("JobsDB: Processing single select problems...")
        
        # Find all fieldset elements with role='radiogroup' (single select problems)
        fieldsets = form.find_elements(By.CSS_SELECTOR, "fieldset[role='radiogroup']")
        
        if not fieldsets:
            utils.printyellow("JobsDB: No single select problems found")
            return
        
        utils.printyellow(f"JobsDB: Found {len(fieldsets)} single select problem(s)")
        
        for i, fieldset in enumerate(fieldsets):
            try:
                utils.printyellow(f"JobsDB: Processing single select problem {i+1}")
                
                # 1. Extract question text from legend element
                question_text = ""
                try:
                    legend = fieldset.find_element(By.CSS_SELECTOR, "legend")
                    question_text = legend.text.strip()
                except:
                    utils.printred(f"JobsDB: Could not find question text for single select {i+1}")
                    raise ValueError("无法可靠解析雇主问题")
                
                if not question_text:
                    utils.printred(f"JobsDB: Empty question text for single select {i+1}")
                    raise ValueError("无法可靠解析雇主问题")
                
                # 2. Extract all radio options
                radio_inputs = fieldset.find_elements(By.CSS_SELECTOR, "input[type='radio']")
                
                if not radio_inputs:
                    utils.printred(f"JobsDB: No radio options found for single select {i+1}")
                    raise ValueError("无法可靠解析雇主问题")
                
                options = {}
                option_elements = {}
                
                for j, radio in enumerate(radio_inputs):
                    try:
                        # Get radio input ID to find corresponding label
                        radio_id = radio.get_attribute("id")
                        if not radio_id:
                            continue
                        
                        # Find label for this radio button
                        label = fieldset.find_element(By.CSS_SELECTOR, f"label[for='{radio_id}']")
                        option_text = label.text.strip()
                        
                        if option_text:
                            option_key = chr(65 + j)  # A, B, C, D...
                            options[option_key] = option_text
                            option_elements[option_key] = radio
                            
                    except Exception as e:
                        utils.printred(f"JobsDB: Error extracting option {j+1}: {str(e)}")
                        raise
                
                if not options:
                    utils.printred(f"JobsDB: No valid options found for single select {i+1}")
                    raise ValueError("无法可靠解析雇主问题")
                
                # 3. Prepare question for AI
                ai_question = {
                    "Question": question_text,
                    "options": options
                }
                
                utils.printyellow(f"JobsDB: Question: {question_text}")
                utils.printyellow(f"JobsDB: Options: {options}")
                
                # 4. Ask AI for answer
                try:
                    ai_answer = self.gpt_answerer.standard_simplified_profile_chain(ai_question)
                    
                    selected_option = ai_answer[0]  # Take first answer from list
                    utils.printyellow(f"JobsDB: AI selected option: {selected_option}")
                    
                    # 5. Select the corresponding radio button
                    inrelation, selected_option = charIsIn(selected_option, option_elements.keys())
                    if inrelation:
                        radio_element = option_elements[selected_option]
                        
                        # Scroll to element and click
                        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", radio_element)
                        time.sleep(0.2)
                        
                        # Click the radio button
                        self._click_with_retry(radio_element)
                        utils.printyellow(f"JobsDB: Successfully selected option {selected_option}: {options[selected_option]}")
                        
                    else:
                        raise Exception(f"JobsDB: AI answer '{selected_option}' not found in available options")
                        
                except Exception as e:
                    utils.printred(f"JobsDB: Error getting AI answer for single select {i+1}: {str(e)}")
                    raise
                    
            except Exception as e:
                utils.printred(f"JobsDB: Error processing single select problem {i+1}: {str(e)}")
                raise
        
        utils.printyellow("JobsDB: Finished processing all single select problems")
            

    def capture_dropdown_problem(self, form: WebElement):
        """
        Capture and answer dropdown problems in JobsDB form
        Based on markdown instructions: find label[for^='question-'] and corresponding select elements
        """
        try:
            utils.printyellow("JobsDB: Processing dropdown problems...")
            
            # Find all question labels and select elements directly
            label_section = form.find_elements(By.CSS_SELECTOR, "label[for^='question-']")
            answer_section = form.find_elements(By.CSS_SELECTOR, "select")
            
            if len(label_section) != len(answer_section) and answer_section:
                raise ValueError("下拉问题与选项数量不匹配")
            if not answer_section:
                utils.printyellow("JobsDB: No dropdown problems found")
                return
            
            utils.printyellow(f"JobsDB: Found {len(label_section)} question labels and {len(answer_section)} select elements")
            
            for i, (asked_question, answers) in enumerate(zip(label_section, answer_section)):
                try:
                    utils.printyellow(f"JobsDB: Processing dropdown problem {i+1}")
                    
                    # Extract options from select element
                    given_options = answers.find_elements(By.CSS_SELECTOR, "option")
                    question_text = asked_question.text.strip()
                    options = {}
                    option_values = {}
                    key_index = 0

                    for j, option in enumerate(given_options):
                        try:
                            option_value = option.get_attribute("value")
                            option_text = option.text.strip()
                            if option_value == "" or option_text.lower() == "":
                                continue
                            
                            option_key = chr(65 + key_index)  # A, B, C, D...
                            options[option_key] = option_text
                            option_values[option_key] = option_value
                            key_index += 1  # Only increment when we add a valid option
                                
                        except Exception as e:
                            utils.printred(f"JobsDB: Error extracting option {j+1}: {str(e)}")
                            raise
                    
                    if not options:
                        utils.printred(f"JobsDB: No valid options found for dropdown {i+1}")
                        raise ValueError("无法可靠解析雇主问题")
                    
                    # Prepare question for AI
                    ai_question = {
                        "Question": question_text,
                        "options": options
                    }
                    
                    utils.printyellow(f"JobsDB: Question: {question_text}")
                    utils.printyellow(f"JobsDB: Options: {options}")
                    
                    # Ask AI for answer
                    try:
                        ai_answer = self.gpt_answerer.standard_simplified_profile_chain(ai_question)
                            
                        selected_option = ai_answer[0]  # Take first answer from list
                        utils.printyellow(f"JobsDB: AI selected option: {selected_option}")
                        
                        # Select the corresponding option in dropdown
                        inrelation, selected_option = charIsIn(selected_option, option_values.keys())
                        if inrelation:
                            option_value = option_values[selected_option]
                            
                            # Scroll to select element
                            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", answers)
                            time.sleep(0.2)
                            
                            # Select the option by value
                            from selenium.webdriver.support.ui import Select
                            select = Select(answers)
                            select.select_by_value(option_value)
                            
                            utils.printyellow(f"JobsDB: Successfully selected option {selected_option}: {options[selected_option]}")
                            
                        else:
                            raise Exception(f"JobsDB: AI answer '{selected_option}' not found in available options")
                            
                    except Exception as e:
                        utils.printred(f"JobsDB: Error getting AI answer for dropdown {i+1}: {str(e)}")
                        raise
                        
                except Exception as e:
                    utils.printred(f"JobsDB: Error processing dropdown problem {i+1}: {str(e)}")
                    raise
            
            utils.printyellow("JobsDB: Finished processing all dropdown problems")
            
        except Exception as e:
            utils.printred(f"JobsDB: Error in capture_dropdown_problem: {str(e)}")
            raise

    def get_question_blocks(self, timeout=10):
        """
        Robust method to extract all questionnaire questions (both checkbox and radio)
        Returns structured data for both single-select and multi-select problems
        """
        # Wait until at least one questionnaire input is present
        WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located(
                (By.XPATH, "//input[(self::input) and (@type='checkbox' or @type='radio') and starts-with(@name,'questionnaire.')]")
            )
        )

        # 1) Collect all inputs belonging to any questionnaire question
        inputs = self.driver.find_elements(
            By.XPATH,
            "//input[(self::input) and (@type='checkbox' or @type='radio') and starts-with(@name,'questionnaire.')]"
        )

        # 2) Group by the 'name' attribute (one question per distinct name)
        grouped = defaultdict(list)
        for inp in inputs:
            grouped[inp.get_attribute("name")].append(inp)

        questions = []

        for name, inps in grouped.items():
            # Representative input for locating the question prompt
            rep = inps[0]

            # 3) Find the closest ancestor DIV that contains a <strong> (the prompt lives there)
            # Then take the first <strong> inside as the prompt text.
            # This avoids brittle class selectors.
            try:
                prompt_el = rep.find_element(
                    By.XPATH,
                    "ancestor::div[.//strong][1]//strong[1]"
                )
                prompt = prompt_el.text.strip()
            except Exception:
                prompt = ""  # fallback if no strong is found

            # 4) Build options: text via <label for=id>, selected via is_selected()
            options = []
            for inp in inps:
                opt_id = inp.get_attribute("id")
                # Find the label tied to this input
                label_text = ""
                label_el = None
                if opt_id:
                    try:
                        label_el = self.driver.find_element(By.CSS_SELECTOR, f"label[for='{opt_id}']")
                        label_text = label_el.text.strip()
                    except Exception:
                        pass
                # Extra fallback: if label not found, try nearby text
                if not label_text:
                    try:
                        label_text = inp.find_element(By.XPATH, "following::label[1]").text.strip()
                    except Exception:
                        label_text = ""

                options.append({
                    "value_id": opt_id,
                    "text": label_text,
                    "selected": inp.is_selected(),  # same as aria-checked == 'true' for checkboxes/radios
                    "aria_checked": inp.get_attribute("aria-checked"),
                    "type": inp.get_attribute("type"),
                    "element": inp,  # Keep reference to the input element
                    "label_element": label_el
                })

            questions.append({
                "name": name,
                "prompt": prompt,
                "options": options
            })

        return questions

    def capture_multi_select_problem(self):
        """
        Improved multi-select checkbox problem handler using robust question block extraction
        Maintains compatibility with existing AI question format and data structures
        """
        print("JobsDB: Processing multi-select problems...")
        
        try:
            # Use the robust method to get all question blocks
            question_blocks = self.get_question_blocks()
            
            if not question_blocks:
                print("JobsDB: No questionnaire problems found")
                return
            
            # Filter for checkbox (multi-select) questions only
            multi_select_questions = [q for q in question_blocks if any(opt["type"] == "checkbox" for opt in q["options"])]
            
            if not multi_select_questions:
                print("JobsDB: No multi-select (checkbox) problems found")
                return
            
            print(f"JobsDB: Found {len(multi_select_questions)} multi-select problem(s)")
            
            for i, question_block in enumerate(multi_select_questions):
                try:
                    print(f"JobsDB: Processing multi-select problem {i+1}")
                    
                    question_text = question_block["prompt"]
                    
                    if not question_text:
                        print(f"JobsDB: Empty question text for multi-select {i+1}")
                        raise ValueError("无法可靠解析雇主问题")
                    
                    # Convert to original format expected by AI
                    options = {}
                    option_elements = {}
                    option_label_elements = {}
                    key_index = 0
                    
                    for option_data in question_block["options"]:
                        if option_data["type"] == "checkbox" and option_data["text"]:
                            option_key = chr(65 + key_index)  # A, B, C, D...
                            options[option_key] = option_data["text"]
                            option_elements[option_key] = option_data["element"]
                            option_label_elements[option_key] = option_data.get("label_element")
                            key_index += 1
                    
                    if not options:
                        print(f"JobsDB: No valid checkbox options found for multi-select {i+1}")
                        raise ValueError("无法可靠解析雇主问题")
                    
                    # 3. Prepare question for AI (maintaining original format)
                    ai_question = {
                        "Question": question_text,
                        "options": options
                    }
                    
                    print(f"JobsDB: Question: {question_text}")
                    print(f"JobsDB: Options: {options}")
                    
                    # 4. Ask AI for answer
                    ai_answer = self.gpt_answerer.standard_simplified_profile_chain(ai_question)
                    if not isinstance(ai_answer, list):
                        ai_answer = [str(ai_answer)]

                    normalized_answer_keys = set()
                    for raw_answer in ai_answer:
                        if raw_answer is None:
                            continue
                        answer_text = str(raw_answer).strip().upper()
                        if not answer_text:
                            continue

                        # Match single-letter options like A/B/C.
                        for token in re.findall(r"\b[A-Z]\b", answer_text):
                            if token in options:
                                normalized_answer_keys.add(token)

                        # Match exact option text as fallback.
                        for option_key, option_text in options.items():
                            if option_text.strip().upper() == answer_text:
                                normalized_answer_keys.add(option_key)

                    utils.printyellow(f"JobsDB: AI selected options(raw): {ai_answer}")
                    utils.printyellow(f"JobsDB: AI selected options(normalized): {sorted(normalized_answer_keys)}")
                    
                    if not normalized_answer_keys:
                        raise ValueError("多选答案无法对应页面选项")
                    # 5. Select only required checkboxes.
                    # JobsDB may remember previous answers, so avoid toggling
                    # already selected options and avoid deselecting by click.
                    for option_key, checkbox_element in option_elements.items():
                        aria_checked = (checkbox_element.get_attribute("aria-checked") or "").strip().lower()
                        is_selected = checkbox_element.is_selected() or aria_checked == "true"
                        should_be_selected = option_key in normalized_answer_keys

                        # Only click when this option should be selected but is not selected yet.
                        if is_selected and not should_be_selected:
                            raise ValueError("旧勾选与当前答案冲突，需人工核实")
                        if should_be_selected and not is_selected:
                            # Scroll to element
                            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox_element)
                            time.sleep(0.2)
                            
                            # First try clicking the input element.
                            self._click_with_retry(checkbox_element)
                            time.sleep(0.2)

                            # Verify using aria-checked; fallback to label click if needed.
                            after_click = checkbox_element.is_selected() or (checkbox_element.get_attribute("aria-checked") or "").strip().lower() == "true"
                            if not after_click:
                                label_el = option_label_elements.get(option_key)
                                if label_el is not None:
                                    self._click_with_retry(label_el)
                                    time.sleep(0.2)
                                    after_click = checkbox_element.is_selected() or (checkbox_element.get_attribute("aria-checked") or "").strip().lower() == "true"

                            if after_click:
                                print(f"JobsDB: Selected option {option_key}: {options[option_key]}")
                            else:
                                raise ValueError("多选框未成功勾选")
                    
                    print(f"JobsDB: Successfully processed multi-select problem {i+1}")
                        
                        
                except Exception as e:
                    print(f"JobsDB: Error processing multi-select problem {i+1}: {str(e)}")
                    raise
            
            print("JobsDB: Finished processing all multi-select problems")
            
        except Exception as e:
            print(f"JobsDB: Error in capture_multi_select_problem: {str(e)}")
            raise
  
    def press_continuous_button(self) -> None:
        button = WebDriverWait(self.driver, 20).until(EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "button[data-testid='continue-button']")))
        self._require_application_page()
        button.click()

    def _discard_application(self) -> None:
        """Discard JobsDB application and return to job listing"""
        try:
            utils.printyellow("JobsDB: Discarding application")
            self._return_to_job_list()
        except Exception as e:
            utils.printred(f"JobsDB: Error discarding application: {str(e)}")
            self.driver.get(self.base_url)
