"""One-off: verify replacement selectors against LinkedIn's current job-search DOM.

Run with the bot STOPPED (it locks the Chrome profile):
    .venv\\Scripts\\python.exe inspect_dom.py
"""
import json
import time

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

import src.utils as utils

URL = ("https://www.linkedin.com/jobs/search/?f_E=1,2,3&distance=100&f_JT=F,C,P,T,I"
       "&f_LF=f_AL&f_TPR=r86400&keywords=Backend+Developer&location=India&start=0")

PROBE = r"""
const out = {};
const count = sel => document.querySelectorAll(sel).length;

// Candidate selectors for the fix.
out.counts = {
  'li[data-occludable-job-id]'        : count('li[data-occludable-job-id]'),
  'li.scaffold-layout__list-item'     : count('li.scaffold-layout__list-item'),
  '.jobs-search-results-list (OLD)'   : count('.jobs-search-results-list'),
  '.scaffold-layout__list-container (OLD)': count('.scaffold-layout__list-container'),
  '.jobs-search-results__list-item (OLD)' : count('.jobs-search-results__list-item'),
  'div.scaffold-layout__list'         : count('div.scaffold-layout__list'),
  'a.job-card-container__link'        : count('a.job-card-container__link'),
  '.job-card-list__title--link (NEW)' : count('.job-card-list__title--link'),
  '.job-card-list__title (OLD)'       : count('.job-card-list__title'),
  '.artdeco-entity-lockup__subtitle'  : count('.artdeco-entity-lockup__subtitle'),
  '.artdeco-entity-lockup__caption'   : count('.artdeco-entity-lockup__caption'),
  '.job-card-container__primary-description (OLD)': count('.job-card-container__primary-description'),
  '.job-card-container__metadata-item (OLD)'      : count('.job-card-container__metadata-item'),
  '.job-card-container__metadata-wrapper'         : count('.job-card-container__metadata-wrapper'),
  '.job-card-container__footer-job-state'         : count('.job-card-container__footer-job-state'),
  '.job-card-container__apply-method (OLD)'       : count('.job-card-container__apply-method'),
};

// Walk up from a job tile to find the actual scrollable ancestor.
const li = document.querySelector('li[data-occludable-job-id]');
out.scrollableAncestors = [];
if (li) {
  let e = li.parentElement, depth = 0;
  while (e && depth < 8) {
    if (e.scrollHeight > e.clientHeight + 20) {
      out.scrollableAncestors.push({
        depth: depth, tag: e.tagName,
        cls: (e.className||'').trim().slice(0,110),
        scrollH: e.scrollHeight, clientH: e.clientHeight
      });
    }
    e = e.parentElement; depth++;
  }
}

// What one tile actually yields with the proposed selectors.
if (li) {
  const g = (root, sel) => { const n = root.querySelector(sel); return n ? n.innerText.trim().split('\n')[0] : null; };
  const a = li.querySelector('a.job-card-container__link');
  out.extracted = {
    jobId   : li.getAttribute('data-occludable-job-id'),
    title   : a ? a.innerText.trim().split('\n')[0] : null,
    href    : a ? a.href.split('?')[0] : null,
    company : g(li, '.artdeco-entity-lockup__subtitle'),
    location: g(li, '.artdeco-entity-lockup__caption'),
    metadata: g(li, '.job-card-container__metadata-wrapper'),
    state   : g(li, '.job-card-container__footer-job-state'),
    footer  : [...li.querySelectorAll('.job-card-container__footer-item')].map(n => n.innerText.trim()).slice(0,4)
  };
}
return JSON.stringify(out);
"""


def main():
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=utils.chromeBrowserOptions(),
    )
    try:
        driver.get(URL)
        time.sleep(8)
        url = driver.current_url
        print("landed on :", url[:100])
        print("logged in :", not any(x in url for x in ("authwall", "/login", "/uas/login")))
        driver.execute_script("window.scrollTo(0, 600);")
        time.sleep(3)
        print(json.dumps(json.loads(driver.execute_script(PROBE)), indent=2))
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
