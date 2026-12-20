"""只复用可追溯到本机文件的 JobsDB 简历。网站不会主动去重。"""
from collections import Counter
from pathlib import Path
import re

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import WebDriverWait

from src.preparation.materials import digest


def match_cached(source: Path, archive: Path, names: list[str]) -> Path | None:
    """站内没有内容摘要，用唯一版本名关联历史副本，再与当前简历逐字节比对摘要。"""
    counts = Counter(names)
    checksum = digest(source)
    for name in names:
        match = re.fullmatch(r"Resume-([a-zA-Z0-9_-]+)\.(pdf|docx)", name)
        if not match or counts[name] != 1:
            continue
        candidate = archive / ("job-" + match[1]) / name
        if (candidate.is_file() and not candidate.is_symlink()
                and candidate.resolve().is_relative_to(archive.resolve()) and digest(candidate) == checksum):
            return candidate
    return None


def choose_cached(driver: WebDriver, source: Path, archive: Path) -> Path | None:
    labels = driver.find_elements(By.CSS_SELECTOR, "label[for]")
    names = [label.text.strip() for label in labels]
    chosen = match_cached(source, archive, names)
    if not chosen:
        return None
    label = labels[names.index(chosen.name)]
    radio = driver.find_element(By.ID, label.get_attribute("for"))
    if radio.get_attribute("type") != "radio" or not radio.is_enabled():
        raise ValueError("已保存的简历控件无法选择")
    if not radio.is_selected():
        label.click()
        WebDriverWait(driver, 8).until(lambda _: radio.is_selected())
    return chosen
