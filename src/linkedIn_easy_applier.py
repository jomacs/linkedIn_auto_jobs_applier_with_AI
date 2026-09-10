import base64
import json
import os
import random
import re
import tempfile
import time
import traceback
from datetime import date
from typing import List, Optional, Any, Tuple
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver import ActionChains
import src.utils as utils

class SkipJob(Exception):
    """Raised when a job should be passed over without counting as a failure."""


class LinkedInEasyApplier:
    def __init__(self, driver: Any, resume_dir: Optional[str], set_old_answers: List[Tuple[str, str, str]], gpt_answerer: Any, resume_generator_manager,
                 description_blacklist: Optional[List[str]] = None,
                 preferred_location: str = "",
                 location_aliases: Optional[List[str]] = None,
                 ai_job_screening: bool = False,
                 max_years_experience: Optional[int] = None):
        if resume_dir is None or not os.path.exists(resume_dir):
            resume_dir = None
        self.driver = driver
        self.resume_path = resume_dir
        self.set_old_answers = set_old_answers
        self.gpt_answerer = gpt_answerer
        self.resume_generator_manager = resume_generator_manager
        self.description_blacklist = [p.strip().lower() for p in (description_blacklist or []) if p]
        self.preferred_location = preferred_location
        self.location_aliases = [a.strip().lower() for a in (location_aliases or []) if a]
        self.ai_job_screening = ai_job_screening
        self.max_years_experience = max_years_experience
        self.all_data = self._load_questions_from_json()

    def _load_questions_from_json(self) -> List[dict]:
        output_file = 'answers.json'
        try:
            try:
                with open(output_file, 'r') as f:
                    try:
                        data = json.load(f)
                        if not isinstance(data, list):
                            raise ValueError("JSON file format is incorrect. Expected a list of questions.")
                    except json.JSONDecodeError:
                        data = []
            except FileNotFoundError:
                data = []
            return data
        except Exception:
            tb_str = traceback.format_exc()
            raise Exception(f"Error loading questions data from JSON file: \nTraceback:\n{tb_str}")

    @staticmethod
    def _job_pane_url(link: str) -> str:
        """Open a job in the search page's right-hand pane rather than standalone.

        LinkedIn rebuilt /jobs/view/<id> with fully hashed CSS class names (verified
        2026-09-07: zero `jobs-*`/`artdeco-*` classes on that page). The search
        page's detail pane still uses the semantic markup this bot depends on.
        """
        match = re.search(r'/jobs/view/(\d+)', link or '')
        if match:
            return f"https://www.linkedin.com/jobs/search/?currentJobId={match.group(1)}"
        return link

    def job_apply(self, job: Any):
        self.driver.get(self._job_pane_url(job.link))
        time.sleep(random.uniform(3, 5))
        try:
            easy_apply_button = self._find_easy_apply_button()
            job.set_job_description(self._get_job_description())
            self._screen_job(job)
            job.set_recruiter_link(self._get_job_recruiter())
            # JS click rather than a real mouse click: LinkedIn's overlays sit on
            # top of this button often enough that ActionChains fails outright.
            self.driver.execute_script("arguments[0].click();", easy_apply_button)
            self._wait_for_modal()
            self.gpt_answerer.set_job(job)
            self._fill_application_form(job)
        except SkipJob:
            raise
        except Exception as e:
            self._discard_application()
            # Concise message so failed.json records a usable reason; the original
            # exception stays attached as __cause__ for the full traceback.
            detail = str(e).strip().splitlines()
            detail = detail[0][:200] if detail else ''
            raise Exception(f"{type(e).__name__}: {detail}") from e

    # "4-6 years", "5+ yrs", "minimum 3 years", "at least 4 years"...
    _YEARS_RANGE = re.compile(r'(\d{1,2})\s*(?:\+|plus)?\s*(?:[-–—]|to)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)')
    _YEARS_MIN = re.compile(r'(?:minimum|min\.?|at\s*least|atleast)\s*(?:of\s*)?(\d{1,2})\s*\+?\s*(?:years?|yrs?)')
    _YEARS_PLUS = re.compile(r'(\d{1,2})\s*\+\s*(?:years?|yrs?)')
    # "Yrs Exp: 6-9" / "Experience - 3 to 5" - unit written before the number.
    _EXP_PREFIX = re.compile(r'\bexp[a-z.]*\s*[:\-–]\s*(\d{1,2})')

    @classmethod
    def required_years(cls, description: str) -> Optional[int]:
        """Lowest number of years' experience the posting demands, or None.

        Takes the minimum across all mentions, so "2-4 years" plus "5+ preferred"
        reads as 2 - deliberately permissive, since a wrong skip costs a real
        application while a wrong apply only costs one wasted submission.
        Only counts numbers written near the word "experience".
        """
        text = re.sub(r'\s+', ' ', (description or '').lower())
        found = []
        for pattern, group in ((cls._YEARS_RANGE, 1), (cls._YEARS_MIN, 1),
                               (cls._YEARS_PLUS, 1), (cls._EXP_PREFIX, 1)):
            for match in pattern.finditer(text):
                context = text[max(0, match.start() - 60):match.end() + 60]
                # \bexp covers "experience", "exp:", "exp.", "exp -", "yrs exp".
                if re.search(r'\bexp', context):
                    found.append(int(match.group(group)))
        return min(found) if found else None

    def _screen_job(self, job: Any) -> None:
        """Reject paid-training and pay-to-work listings before anything is submitted.

        Runs before the Easy Apply button is clicked, so a rejected job leaves no
        trace on LinkedIn. Keyword blacklist first - it is free and catches the
        blatant cases without spending an LLM call.
        """
        description = (job.description or "").lower()
        for phrase in self.description_blacklist:
            if phrase in description:
                raise SkipJob(f"description contains blacklisted phrase '{phrase}'")

        # LinkedIn's experience-level filter is set by the poster and is often wrong -
        # a "4-6 years" role still shows up under Entry level. Read the description.
        if self.max_years_experience is not None:
            required = self.required_years(job.description)
            if required is not None and required > self.max_years_experience:
                raise SkipJob(f"needs {required}+ years experience "
                              f"(limit is {self.max_years_experience})")

        if self.ai_job_screening:
            reason = self.gpt_answerer.screen_job_posting(job.description)
            if reason:
                raise SkipJob(f"AI screening rejected this posting - {reason}")

    # Verified against LinkedIn's live markup on 2026-09-07.
    MODAL_SELECTOR = '.jobs-easy-apply-modal'
    MODAL_CONTENT_SELECTOR = '.jobs-easy-apply-modal__content'
    # Replaces '.jobs-easy-apply-form-section__grouping' and '.pb4', both now 0 matches.
    FORM_SECTION_SELECTOR = '.fb-dash-form-element'

    def _dismiss_message_overlay(self) -> None:
        """Hide the floating messaging widget.

        It overlaps the Apply button and swallows real mouse clicks - observed as
        ElementClickInterceptedException naming msg-s-message-group__profile-link.
        """
        self.driver.execute_script(
            "document.querySelectorAll('aside.msg-overlay-container, .msg-overlay-list-bubble')"
            "        .forEach(e => e.style.display = 'none');")

    def _find_easy_apply_button(self) -> WebElement:
        # '#jobs-apply-button-id' is stable and unambiguous. The old class-based
        # XPath also matched the "Easy Apply" *filter pill* in the search toolbar.
        for attempt in range(2):
            self._dismiss_message_overlay()
            buttons = self.driver.find_elements(By.CSS_SELECTOR, '#jobs-apply-button-id')
            if not buttons:
                buttons = self.driver.find_elements(
                    By.XPATH, '//button[contains(@class, "jobs-apply-button") and contains(., "Easy Apply")]')
            for button in buttons:
                if button.is_displayed():
                    return button
            if attempt == 0:
                self.driver.refresh()
                time.sleep(4)
        raise Exception(f"No 'Easy Apply' button found. URL: {self.driver.current_url}")

    def _wait_for_modal(self, timeout: int = 12) -> None:
        """Wait for the Easy Apply dialog to render after clicking Apply.

        The modal is not instant. This used to be masked by an LLM call sitting
        between the click and the first lookup; without an explicit wait the
        lookup fires too early and reports "modal not found".
        """
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, self.MODAL_SELECTOR)))
            time.sleep(random.uniform(0.8, 1.5))  # let the first step's fields populate
        except TimeoutException:
            raise Exception(
                f"Easy Apply modal did not open within {timeout}s of clicking Apply. "
                f"URL: {self.driver.current_url}")

    def _get_modal(self) -> WebElement:
        modals = (self.driver.find_elements(By.CSS_SELECTOR, self.MODAL_SELECTOR)
                  or self.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"]'))
        if not modals:
            raise Exception(f"Easy Apply modal not found. URL: {self.driver.current_url}")
        return modals[0]
    
    # Verified 2026-09-07. The old '.jobs-description-content__text' and the
    # aria-label="Click to see more description" button both match zero elements now.
    DESCRIPTION_SELECTORS = ('#job-details', '.jobs-description__content', '.jobs-box__html-content')

    def _get_job_description(self) -> str:
        # Expanding is best-effort: the pane usually renders the full text already,
        # so a missing "see more" button is not a failure.
        for button in self.driver.find_elements(By.CSS_SELECTOR, 'button.inline-show-more-text__button'):
            try:
                ActionChains(self.driver).move_to_element(button).click().perform()
                time.sleep(1)
                break
            except Exception:
                continue
        for selector in self.DESCRIPTION_SELECTORS:
            for element in self.driver.find_elements(By.CSS_SELECTOR, selector):
                text = element.text.strip()
                if text:
                    return text
        raise Exception(
            f"Could not read the job description - none of {self.DESCRIPTION_SELECTORS} "
            f"matched. LinkedIn may have changed the page again. URL: {self.driver.current_url}")

    def _get_job_recruiter(self):
        # Optional metadata. Most postings have no hiring-team block, so this is a
        # plain lookup rather than a 10s WebDriverWait burned on every single job.
        try:
            sections = self.driver.find_elements(By.XPATH, '//h2[contains(., "Meet the hiring team")]')
            if not sections:
                return ""
            recruiter_element = sections[0].find_element(
                By.XPATH, './/following::a[contains(@href, "linkedin.com/in/")]')
            return recruiter_element.get_attribute('href')
        except Exception:
            return ""

    def _scroll_page(self) -> None:
        scrollable_element = self.driver.find_element(By.TAG_NAME, 'html')
        utils.scroll_slow(self.driver, scrollable_element, step=300, reverse=False)
        utils.scroll_slow(self.driver, scrollable_element, step=300, reverse=True)

    def _fill_application_form(self, job):
        # Bounded: without a cap, a form that never reaches a submit step loops forever.
        for _ in range(12):
            self.fill_up(job)
            if self._next_or_submit():
                return
        raise Exception("Easy Apply form did not reach a submit step within 12 pages.")

    def _next_or_submit(self):
        # Scoped to the modal: there are ~7 '.artdeco-button--primary' elements on
        # the page, and the unscoped lookup grabbed whichever came first in the DOM.
        modal = self._get_modal()
        buttons = [b for b in modal.find_elements(By.CSS_SELECTOR, 'button.artdeco-button--primary')
                   if b.is_displayed()]
        if not buttons:
            raise Exception("No Next/Review/Submit button found inside the Easy Apply modal.")
        next_button = buttons[-1]
        button_text = next_button.text.lower()
        if 'submit application' in button_text:
            self._unfollow_company()
            time.sleep(random.uniform(1.5, 2.5))
            self.driver.execute_script("arguments[0].click();", next_button)
            time.sleep(random.uniform(2.0, 3.0))
            return True
        time.sleep(random.uniform(1.5, 2.5))
        self.driver.execute_script("arguments[0].click();", next_button)
        time.sleep(random.uniform(3.0, 5.0))
        self._check_for_errors()

    def _unfollow_company(self) -> None:
        try:
            follow_checkbox = self.driver.find_element(
                By.XPATH, "//label[contains(.,'to stay up to date with their page.')]")
            follow_checkbox.click()
        except Exception as e:
            pass

    def _check_for_errors(self) -> None:
        error_elements = self.driver.find_elements(By.CLASS_NAME, 'artdeco-inline-feedback--error')
        if error_elements:
            raise Exception(f"Failed answering or file upload. {str([e.text for e in error_elements])}")

    def _discard_application(self) -> None:
        """Close a part-filled Easy Apply modal without leaving it hanging.

        Matches the confirm button by text: the old code clicked
        '.artdeco-modal__confirm-dialog-btn'[0], and on LinkedIn's
        "Save this application?" prompt the first button is *Save*, not Discard -
        which is how half-finished applications ended up stuck.
        """
        for _ in range(2):
            try:
                dismiss = self.driver.find_elements(By.CSS_SELECTOR, 'button.artdeco-modal__dismiss')
                if dismiss:
                    self.driver.execute_script("arguments[0].click();", dismiss[0])
                    time.sleep(random.uniform(1.0, 1.8))
                for button in self.driver.find_elements(
                        By.CSS_SELECTOR, '[role="alertdialog"] button, .artdeco-modal button'):
                    if button.text.strip().lower().startswith('discard'):
                        self.driver.execute_script("arguments[0].click();", button)
                        break
                time.sleep(random.uniform(1.0, 1.8))
            except Exception:
                pass
            if not self.driver.find_elements(By.CSS_SELECTOR, self.MODAL_SELECTOR):
                return
            # Still open - fall back to Escape and try once more.
            try:
                self.driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
                time.sleep(1)
            except Exception:
                pass
        if self.driver.find_elements(By.CSS_SELECTOR, self.MODAL_SELECTOR):
            utils.printred("  WARNING: could not close the Easy Apply modal; "
                           "this application may be left part-filled on LinkedIn.")

    def fill_up(self, job) -> None:
        # One pass over the modal: uploads first, then every question section.
        # (The old code re-walked all sections once per '.pb4' block.)
        modal = self._get_modal()
        if modal.find_elements(By.XPATH, ".//input[@type='file']"):
            self._handle_upload_fields(modal, job)
        self._fill_additional_questions()

    def _handle_upload_fields(self, element: WebElement, job) -> None:
        # Scoped to the modal so unrelated file inputs elsewhere on the page are ignored.
        file_upload_elements = element.find_elements(By.XPATH, ".//input[@type='file']")
        for element in file_upload_elements:
            parent = element.find_element(By.XPATH, "..")
            self.driver.execute_script("arguments[0].classList.remove('hidden')", element)
            output = self.gpt_answerer.resume_or_cover(parent.text.lower())
            if 'resume' in output:
                if self.resume_path is not None and self.resume_path.resolve().is_file():
                    element.send_keys(str(self.resume_path.resolve()))
                else:
                    self._create_and_upload_resume(element, job)
            elif 'cover' in output:
                self._create_and_upload_cover_letter(element)

    def _create_and_upload_resume(self, element, job):
        folder_path = 'generated_cv'
        os.makedirs(folder_path, exist_ok=True)
        try:
            file_path_pdf = os.path.join(folder_path, f"CV_{random.randint(0, 9999)}.pdf")
            with open(file_path_pdf, "xb") as f:
                f.write(base64.b64decode(self.resume_generator_manager.pdf_base64(job_description_text=job.description)))
            element.send_keys(os.path.abspath(file_path_pdf))
            job.pdf_path = os.path.abspath(file_path_pdf)
            time.sleep(2)
        except Exception:
            tb_str = traceback.format_exc()
            raise Exception(f"Upload failed: \nTraceback:\n{tb_str}")

    def _create_and_upload_cover_letter(self, element: WebElement) -> None:
        cover_letter = self.gpt_answerer.answer_question_textual_wide_range("Write a cover letter")
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as temp_pdf_file:
            letter_path = temp_pdf_file.name
            c = canvas.Canvas(letter_path, pagesize=letter)
            _, height = letter
            text_object = c.beginText(100, height - 100)
            text_object.setFont("Helvetica", 12)
            text_object.textLines(cover_letter)
            c.drawText(text_object)
            c.save()
            element.send_keys(letter_path)

    def _fill_additional_questions(self) -> None:
        for section in self.driver.find_elements(By.CSS_SELECTOR, self.FORM_SECTION_SELECTOR):
            try:
                self._process_form_section(section)
            except Exception as e:
                # One unanswerable question shouldn't abort the whole application;
                # _check_for_errors catches anything genuinely required.
                utils.printred(f"  could not fill a form field: {type(e).__name__}: {e}")

    def _section_question(self, section: WebElement) -> str:
        """The question text for a section, preferring <legend> then <label>.

        For radio groups the first <label> is an *option*, so the fieldset legend
        has to win or every radio question gets misidentified.
        """
        for legend in section.find_elements(By.TAG_NAME, 'legend'):
            if legend.text.strip():
                return legend.text.strip().lower()
        labels = section.find_elements(By.TAG_NAME, 'label')
        if labels and labels[0].text.strip():
            return labels[0].text.strip().lower()
        text = section.text.strip()
        return text.split('\n')[0].lower() if text else ''

    def _label_for(self, field: WebElement) -> Optional[WebElement]:
        field_id = field.get_attribute('id')
        if field_id:
            # IDs contain URNs with dots/colons, so escape for the CSS selector.
            labels = self.driver.find_elements(By.XPATH, f"//label[@for={json.dumps(field_id)}]")
            if labels:
                return labels[0]
        try:
            return field.find_element(By.XPATH, "./following-sibling::label[1]")
        except NoSuchElementException:
            return None

    def _click_input(self, field: WebElement) -> None:
        label = self._label_for(field)
        try:
            (label if label is not None else field).click()
        except Exception:
            self.driver.execute_script("arguments[0].click();", field)
            

    def _process_form_section(self, section: WebElement) -> None:
        if self._handle_checkboxes(section):
            return
        if self._find_and_handle_radio_question(section):
            return
        # Typeahead must be checked before the plain textbox handler: a city field is
        # also an <input>, but typing into it without picking a suggestion fails validation.
        if self._find_and_handle_typeahead_question(section):
            return
        if self._find_and_handle_textbox_question(section):
            return
        if self._find_and_handle_date_question(section):
            return
        if self._find_and_handle_dropdown_question(section):
            return

    def _handle_checkboxes(self, element: WebElement) -> bool:
        """Tick every consent/acknowledgement checkbox in the section.

        LinkedIn only ever puts opt-in boxes (terms, privacy, GDPR consent,
        willingness declarations) in Easy Apply, so ticking all of them is safe.
        The 'follow this company' box is left alone - _unfollow_company owns it.
        """
        checkboxes = element.find_elements(By.XPATH, ".//input[@type='checkbox']")
        if not checkboxes:
            return False
        clicked = False
        for checkbox in checkboxes:
            try:
                label = self._label_for(checkbox)
                label_text = (label.text if label is not None else "").lower()
                if 'stay up to date with their page' in label_text or 'follow' in label_text:
                    continue
                if checkbox.is_selected():
                    clicked = True
                    continue
                (label if label is not None else checkbox).click()
                clicked = True
            except Exception:
                continue
        return clicked

    def _find_and_handle_typeahead_question(self, section: WebElement) -> bool:
        typeahead_inputs = section.find_elements(
            By.XPATH, ".//input[@role='combobox' or @aria-autocomplete='list']")
        if not typeahead_inputs:
            return False
        field = typeahead_inputs[0]
        try:
            question_text = section.find_element(By.TAG_NAME, 'label').text.lower()
        except NoSuchElementException:
            question_text = section.text.lower()

        is_location = bool(self.preferred_location) and any(
            term in question_text for term in self.LOCATION_TERMS)

        # The form is re-walked on every step, so don't refill a field that is already
        # correct. A location LinkedIn pre-filled from the profile *is* overwritten
        # unless it already resolves to Bengaluru.
        current_value = (field.get_attribute('value') or "").strip()
        if current_value and (self._matches_preferred_location(current_value) if is_location else True):
            return True

        answer = self.preferred_location if is_location else \
            self.gpt_answerer.answer_question_textual_wide_range(question_text)
        self._enter_text(field, answer)
        time.sleep(random.uniform(1.5, 2.5))
        if not self._select_typeahead_suggestion():
            # No dropdown appeared - fall back to keyboard selection of the first hit.
            field.send_keys(Keys.ARROW_DOWN)
            time.sleep(0.5)
            field.send_keys(Keys.ENTER)
        time.sleep(random.uniform(0.5, 1.0))
        return True

    LOCATION_TERMS = ['location', 'city', 'town', 'where are you', 'based', 'reside', 'address']

    def _matches_preferred_location(self, text: str) -> bool:
        return any(alias in text.lower() for alias in self.location_aliases)

    def _select_typeahead_suggestion(self) -> bool:
        """Click the suggestion that matches the preferred location.

        LinkedIn offers several variants ("Bengaluru, Karnataka, India",
        "Greater Bengaluru Area", "Bangalore Urban, ..."). Aliases are tried in
        config order, so the most specific match wins instead of an arbitrary one.
        """
        options = self.driver.find_elements(
            By.XPATH, "//*[@role='listbox']//*[@role='option'] | //div[contains(@class, 'basic-typeahead__triggered-content')]//div[@role='option']")
        options = [o for o in options if o.is_displayed() and o.text.strip()]
        if not options:
            return False
        for alias in self.location_aliases:
            for option in options:
                if alias in option.text.lower():
                    option.click()
                    return True
        options[0].click()
        return True

    def _find_and_handle_radio_question(self, section: WebElement) -> bool:
        # Semantic HTML rather than '.fb-text-selectable__option', which no longer exists.
        radios = section.find_elements(By.XPATH, ".//input[@type='radio']")
        if not radios:
            return False
        question_text = self._section_question(section)
        options = []
        for radio in radios:
            label = self._label_for(radio)
            text = (label.text.strip() if label is not None else '') or (radio.get_attribute('value') or '')
            options.append(text.lower())

        for item in self.all_data:
            if self._sanitize_text(question_text) in item['question'] and item['type'] == 'radio':
                self._select_radio(radios, options, item['answer'])
                return True
        answer = self.gpt_answerer.answer_question_from_options(question_text, options)
        self._save_questions_to_json({'type': 'radio', 'question': question_text, 'answer': answer})
        self._select_radio(radios, options, answer)
        return True

    def _find_and_handle_textbox_question(self, section: WebElement) -> bool:
        text_fields = section.find_elements(
            By.XPATH, ".//input[@type='text' or @type='tel' or @type='email' or @type='number']")
        text_fields += section.find_elements(By.TAG_NAME, 'textarea')
        if not text_fields:
            return False
        text_field = text_fields[0]
        question_text = self._section_question(section)
        question_type = 'numeric' if self._is_numeric_field(text_field) else 'textbox'

        # Check the cache *before* calling the LLM - the original asked first and
        # then threw the answer away whenever a cached one existed.
        for item in self.all_data:
            if ('cover' not in item['question']
                    and item['question'] == self._sanitize_text(question_text)
                    and item['type'] == question_type):
                self._enter_text(text_field, self._normalise(text_field, item['answer']))
                return True

        if question_type == 'numeric':
            answer = self.gpt_answerer.answer_question_numeric(question_text)
        else:
            answer = self.gpt_answerer.answer_question_textual_wide_range(question_text)
        self._save_questions_to_json({'type': question_type, 'question': question_text, 'answer': answer})
        self._enter_text(text_field, self._normalise(text_field, answer))
        return True

    def _normalise(self, field: WebElement, answer: Any) -> Any:
        """LinkedIn keeps the dialling code in its own field, so the number field
        must not repeat it - a value like '+91 XXXXXXXXXX' fails validation."""
        if 'nationalnumber' in (field.get_attribute('id') or '').lower():
            digits = re.sub(r'\D', '', str(answer))
            return digits[-10:] if len(digits) > 10 else digits
        return answer

    def _find_and_handle_date_question(self, section: WebElement) -> bool:
        date_fields = section.find_elements(By.CLASS_NAME, 'artdeco-datepicker__input ')
        if date_fields:
            date_field = date_fields[0]
            question_text = section.text.lower()
            answer_date = self.gpt_answerer.answer_question_date()
            answer_text = answer_date.strftime("%Y-%m-%d")

            existing_answer = None
            for item in self.all_data:
                if  self._sanitize_text(question_text) in item['question'] and item['type'] == 'date':
                    existing_answer = item
                    self._enter_text(date_field, existing_answer['answer'])
                    return True

            self._save_questions_to_json({'type': 'date', 'question': question_text, 'answer': answer_text})
            self._enter_text(date_field, answer_text)
            return True
        return False

    # LinkedIn's first <option> is a prompt, not an answer. Selecting it leaves the
    # field empty and blocks Next. "None" is deliberately absent - it is a real
    # answer to questions like "how many certifications do you hold".
    PLACEHOLDER_OPTIONS = {'select an option', 'please select', 'choose an option',
                           'select', 'choose', '-', '--', 'n/a'}

    def _find_and_handle_dropdown_question(self, section: WebElement) -> bool:
        selects = section.find_elements(By.TAG_NAME, 'select')
        if not selects:
            return False
        dropdown = selects[0]
        question_text = self._section_question(section)
        options = [o.text for o in Select(dropdown).options
                   if o.text.strip() and o.text.strip().lower() not in self.PLACEHOLDER_OPTIONS]
        if not options:
            return False

        for item in self.all_data:
            if self._sanitize_text(question_text) in item['question'] and item['type'] == 'dropdown':
                self._select_dropdown_option(dropdown, item['answer'])
                return True
        answer = self.gpt_answerer.answer_question_from_options(question_text, options)
        self._save_questions_to_json({'type': 'dropdown', 'question': question_text, 'answer': answer})
        self._select_dropdown_option(dropdown, answer)
        return True

    def _is_numeric_field(self, field: WebElement) -> bool:
        field_type = field.get_attribute('type').lower()
        if 'numeric' in field_type:
            return True
        class_attribute = field.get_attribute("id")
        return class_attribute and 'numeric' in class_attribute

    def _enter_text(self, element: WebElement, text: str) -> None:
        element.clear()
        # answer_question_numeric returns an int, which send_keys rejects.
        element.send_keys(str(text))

    def _select_radio(self, radios: List[WebElement], options: List[str], answer: str) -> None:
        answer = (answer or '').strip().lower()
        for radio, text in zip(radios, options):
            if answer and answer in text:
                self._click_input(radio)
                return
        self._click_input(radios[-1])

    def _select_dropdown_option(self, element: WebElement, text: str) -> None:
        select = Select(element)
        wanted = (text or '').strip().lower()
        try:
            select.select_by_visible_text(text)
        except NoSuchElementException:
            # Exact match failed - try case-insensitive, then substring, before giving up.
            match = next((o for o in select.options if o.text.strip().lower() == wanted), None)
            if match is None and wanted:
                match = next((o for o in select.options if wanted in o.text.strip().lower()), None)
            if match is None:
                raise NoSuchElementException(
                    f"No dropdown option matching {text!r}. Options: {[o.text for o in select.options]}")
            select.select_by_visible_text(match.text)
        # LinkedIn's Ember forms listen for input/change. Selenium's Select sets the
        # value without always firing them, so the field looks filled but validates
        # as empty - which is what blocks the Next button.
        self.driver.execute_script(
            "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));"
            "arguments[0].dispatchEvent(new Event('change', {bubbles:true}));", element)

    def _save_questions_to_json(self, question_data: dict) -> None:
        output_file = 'answers.json'
        question_data['question'] = self._sanitize_text(question_data['question'])
        try:
            try:
                with open(output_file, 'r') as f:
                    try:
                        data = json.load(f)
                        if not isinstance(data, list):
                            raise ValueError("JSON file format is incorrect. Expected a list of questions.")
                    except json.JSONDecodeError:
                        data = []
            except FileNotFoundError:
                data = []
            data.append(question_data)
            with open(output_file, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception:
            tb_str = traceback.format_exc()
            raise Exception(f"Error saving questions data to JSON file: \nTraceback:\n{tb_str}")

    def _sanitize_text(self, text: str) -> str:
        sanitized_text = text.lower()
        sanitized_text = sanitized_text.strip()
        sanitized_text = sanitized_text.replace('"', '')
        sanitized_text = sanitized_text.replace('\\', '')
        sanitized_text = re.sub(r'[\x00-\x1F\x7F]', '', sanitized_text)
        sanitized_text = sanitized_text.replace('\n', ' ').replace('\r', '')
        sanitized_text = sanitized_text.rstrip(',')
        return sanitized_text
