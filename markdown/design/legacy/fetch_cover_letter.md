> **文档状态：历史文档（写于 2025-11-08，原 task-markdown/fetch_cover_letter.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

Below is a robust, id-agnostic rewrite that matches the DOM you posted and avoids the common flakiness points (clicking a zero‑sized radio input, hidden file input, React not getting events, etc.). It:

- Clicks the label associated to the upload radio (the input itself is likely visually hidden/zero-sized).
- Re-finds elements after UI updates to avoid stale references.
- Makes the hidden file input temporarily interactable and uploads via send_keys (no native dialog).
- Verifies success by checking the file input’s value contains your filename.
- Includes defensive fallbacks (Actions, JS click) and clearer error messages.

Analysis of why your current code times out:
- element_to_be_clickable on the radio input can fail because the real click target is the styled label; the input is hidden or overlaid.
- Triggering only a "change" event may not be necessary for radios; React will handle it when you click the label.
- Your “confirmation” wait looks for text that’s already present before the upload (“Accepted file types”), so it doesn’t confirm anything.
- The file input exists from the start but is display:none; send_keys to hidden inputs throws ElementNotInteractable unless you make it visible.

Drop-in replacement function:

```python
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver import ActionChains
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException
import os
import time

def _wait_true(wait, predicate, timeout_msg):
    return wait.until(lambda d: predicate(), timeout_msg)

def cover_letter_upload(self, timeout=20):
    """Upload cover letter to JobsDB application form (robust against hidden inputs and dynamic IDs)."""
    utils.printyellow("JobsDB: Starting cover letter upload...")
    wait = WebDriverWait(self.driver, timeout, poll_frequency=0.2)

    try:
        # 0) If this section is inside an iframe, switch to it before continuing.
        # Example:
        # self.driver.switch_to.frame(wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "iframe[src*='jobsdb']"))))

        # 1) Wait for the radiogroup to be visible
        group = wait.until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "fieldset[role='radiogroup'][id^='coverLetter-method-']"))
        )

        # 2) Find the "Upload a cover letter" radio and its label (click the label, not the input)
        upload_radio = group.find_element(By.CSS_SELECTOR, "input[type='radio'][data-testid='coverLetter-method-upload']")
        radio_id = upload_radio.get_attribute("id")
        # The ID is dynamic (e.g., ':rv:'), so we target the associated label by [for="<id>"]
        upload_label = group.find_element(By.CSS_SELECTOR, f"label[for='{radio_id}']")

        # Make sure label is on-screen and clickable
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", upload_label)
        time.sleep(0.05)  # tiny settle to avoid intercepts

        # 3) Select the Upload option via label (with fallbacks)
        def is_selected():
            try:
                return upload_radio.is_selected() or upload_radio.get_attribute("aria-checked") == "true"
            except StaleElementReferenceException:
                # Re-acquire references if the UI re-rendered
                grp = self.driver.find_element(By.CSS_SELECTOR, "fieldset[role='radiogroup'][id^='coverLetter-method-']")
                rad = grp.find_element(By.CSS_SELECTOR, "input[type='radio'][data-testid='coverLetter-method-upload']")
                return rad.is_selected() or rad.get_attribute("aria-checked") == "true"

        if not is_selected():
            try:
                # Direct click on label
                upload_label.click()
            except Exception:
                try:
                    # Fallback: Actions click
                    ActionChains(self.driver).move_to_element(upload_label).click().perform()
                except Exception:
                    # Last resort: JS click the input
                    self.driver.execute_script("arguments[0].click();", upload_radio)

            _wait_true(wait, is_selected, "Upload radio did not become selected.")

        utils.printyellow("JobsDB: Selected 'Upload a cover letter' option.")

        # 4) Locate the file input. It exists even before selection but is display:none.
        # Re-find inside group in case of re-render.
        group = self.driver.find_element(By.CSS_SELECTOR, "fieldset[role='radiogroup'][id^='coverLetter-method-']")
        file_input = group.find_element(By.CSS_SELECTOR, "input#coverLetter-fileFile[data-testid='file-input'][type='file']")

        # 5) Make the hidden input interactable (do not rely on site button that opens native dialog)
        if not file_input.is_displayed():
            self.driver.execute_script("""
                const el = arguments[0];
                el.style.display = 'block';
                el.style.visibility = 'visible';
                el.style.opacity = '1';
                el.style.position = 'fixed';
                el.style.left = '-9999px';  // keep it off-screen but interactable
                el.style.top = '0';
                el.style.width = '1px';
                el.style.height = '1px';
                el.removeAttribute('hidden');
            """, file_input)

        # 6) Resolve and validate path
        cover_letter_path = self.cover_letter_operator.get_cover_letter_path()
        if not cover_letter_path:
            raise FileNotFoundError("Cover letter path provider returned empty path.")
        cover_letter_path = os.path.abspath(cover_letter_path)
        if not os.path.exists(cover_letter_path):
            raise FileNotFoundError(f"Cover letter file not found: {cover_letter_path}")

        # 7) If using RemoteWebDriver/Selenium Grid, set a LocalFileDetector so send_keys uploads properly
        try:
            from selenium.webdriver.remote.webdriver import WebDriver as RemoteWebDriver
            if isinstance(self.driver, RemoteWebDriver):
                from selenium.webdriver.remote.file_detector import LocalFileDetector
                self.driver.file_detector = LocalFileDetector()
        except Exception:
            pass  # best-effort; non-remote drivers don't need this

        # 8) Upload via send_keys
        file_name = os.path.basename(cover_letter_path)
        file_input.send_keys(cover_letter_path)
        utils.printyellow(f"JobsDB: Sent file path to input: {cover_letter_path}")

        # 9) Confirm upload: wait until the file input value reflects the file
        # Chrome returns 'C:\\fakepath\\<filename>' — we just check it contains the filename.
        def input_has_filename():
            try:
                val = file_input.get_attribute("value") or ""
                return file_name.lower() in val.lower()
            except StaleElementReferenceException:
                # Re-acquire and re-check
                grp = self.driver.find_element(By.CSS_SELECTOR, "fieldset[role='radiogroup'][id^='coverLetter-method-']")
                fi = grp.find_element(By.CSS_SELECTOR, "input#coverLetter-fileFile[data-testid='file-input'][type='file']")
                val = fi.get_attribute("value") or ""
                return file_name.lower() in val.lower()

        _wait_true(wait, input_has_filename, "File input value did not reflect the selected file.")

        utils.printyellow("JobsDB: Cover letter upload confirmed.")

        # 10) Optional: small settle, in case the app renders a file chip/validation
        time.sleep(0.2)

    except TimeoutException as e:
        utils.printred(f"JobsDB: Cover letter upload failed (timeout): {e.msg}")
        raise
    except Exception as e:
        utils.printred(f"JobsDB: Cover letter upload failed: {e}")
        raise
```

Notes and troubleshooting:
- If this section sits inside an iframe, you must switch into it before interacting; otherwise waits will always time out.
- If a page overlay (e.g., cookie banner, spinner) intercepts clicks, close/wait for it before clicking the label.
- Avoid waiting for generic static text like “Accepted file types”; it’s present even before upload and won’t confirm success.
- If the site replaces the upload area with a “file chip” or filename element after upload, you can add an extra wait for that specific element to appear for stronger confirmation. If you can share that HTML, I can add the exact wait.