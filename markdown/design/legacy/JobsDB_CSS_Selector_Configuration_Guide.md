> **文档状态：历史文档（写于 2025-09-08，原 task-markdown\finished/JobsDB_CSS_Selector_Configuration_Guide.md）** — 仅作设计/排错参考，不代表当前代码。
> 当前事实源：[交接入口](../../README.md) · [架构](../architecture.md) · [JobsDB 流程](../jobsdb-apply-pipeline.md) · [环境](../environment-and-runtime.md)
> 2026-12-20 迁移，原文未改动。

# JobsDB CSS Selector Configuration Guide

## Overview
This guide will help you identify and configure the correct CSS selectors for JobsDB web scraping. You'll need to inspect the JobsDB website manually to find the exact selectors used by their current page structure.

## Target Website
**JobsDB Hong Kong:** https://hk.jobsdb.com

## Key Areas That Need Manual Configuration

### 1. Job List Container Selectors
**Location in code:** `get_job_list_elements()` method (lines 83-110)

**Current selectors to verify/replace:**
```python
job_selectors = [
    '[data-automation="job-list-item"]',  # Primary selector
    '.job-item',                          # Alternative selector  
    '.search-result',                     # Fallback selector
    '[class*="job-card"]',               # Class contains job-card
    '[class*="job-item"]'                # Class contains job-item
]
```

**What to do:**
1. Go to https://hk.jobsdb.com
2. Search for any job (e.g., "software engineer")
3. Right-click on a job listing and select "Inspect Element"
4. Find the HTML element that wraps each individual job listing
5. Look for attributes like `data-automation`, `class`, or `id`

**Examples of what you might find:**
- `<div class="jobCard">`
- `<article data-testid="job-card">`
- `<div class="JobCard__container">`

### 2. Job Information Extractors
**Location in code:** `extract_job_information_from_tile()` method (lines 112-165)

#### A. Job Title Selectors
**Current selectors to verify:**
```python
title_selectors = [
    '[data-automation="job-title"]',
    '.job-title',
    'h2 a',
    'h3 a', 
    '.title a',
    '[class*="title"]'
]
```

#### B. Company Name Selectors
**Current selectors to verify:**
```python
company_selectors = [
    '[data-automation="job-company"]',
    '.company-name',
    '.company',
    '[class*="company"]',
    '.employer'
]
```

#### C. Location Selectors
**Current selectors to verify:**
```python
location_selectors = [
    '[data-automation="job-location"]',
    '.location',
    '.job-location',
    '[class*="location"]'
]
```

#### D. Job Link Selectors
**Current selectors to verify:**
```python
link_selectors = [
    'a[href*="/job/"]',
    'a[href*="jobs"]',
    'h2 a',
    'h3 a',
    '.job-title a',
    '[data-automation="job-title"] a'
]
```

### 3. Apply Button/Method Selectors
**Location in code:** `_extract_apply_method()` method (lines 222-245)

**Current selectors to verify:**
```python
apply_selectors = [
    '[data-automation="job-apply"]',
    '.apply-btn',
    '.quick-apply',
    '[class*="apply"]'
]
```

### 4. Additional Information Selectors (Optional)
**Location in code:** `extract_job_information_from_tile()` method

#### Salary Selectors
```python
salary_selectors = [
    '.salary',
    '[data-automation="job-salary"]',
    '[class*="salary"]'
]
```

#### Job Type Selectors
```python
job_type_selectors = [
    '.job-type',
    '[data-automation="job-type"]',
    '[class*="job-type"]'
]
```

## Step-by-Step Inspection Process

### Step 1: Access JobsDB
1. Open your browser and go to: https://hk.jobsdb.com
2. Perform a job search (e.g., search for "developer" or "engineer")
3. Wait for the results page to load completely

### Step 2: Inspect Job Listings
1. **Right-click** on the first job listing
2. Select **"Inspect Element"** or **"Inspect"**
3. The developer tools will open and highlight the HTML element

### Step 3: Identify Container Elements
Look for the HTML element that contains the entire job listing. Common patterns:
```html
<!-- Example patterns you might see -->
<div class="JobCard" data-testid="job-card">
<article class="job-item">
<div class="search-result-item">
<div data-automation="job-list-item">
```

### Step 4: Find Information Elements
Within each job container, look for elements containing:

#### Job Title
```html
<!-- Examples -->
<h3 class="JobTitle">Software Engineer</h3>
<a data-automation="job-title">Python Developer</a>
<span class="title-text">Full Stack Developer</span>
```

#### Company Name
```html
<!-- Examples -->
<span class="CompanyName">Tech Company Ltd</span>
<div data-automation="job-company">ABC Corporation</div>
<a class="company-link">XYZ Technologies</a>
```

#### Location
```html
<!-- Examples -->
<span class="Location">Hong Kong</span>
<div data-automation="job-location">Central, Hong Kong</div>
<span class="location-text">Kowloon</span>
```

#### Apply Button/Link
```html
<!-- Examples -->
<button class="apply-button">Quick Apply</button>
<a data-automation="job-apply">Apply Now</a>
<span class="apply-link">Easy Apply</span>
```

### Step 5: Test Your Selectors
Use the browser console to test your selectors:
```javascript
// Test if selector finds elements
document.querySelectorAll('YOUR_SELECTOR_HERE').length

// Test specific selector
document.querySelector('.JobCard') // Should return first job element
document.querySelectorAll('[data-automation="job-title"]') // Should return job titles
```

## Configuration Template

Once you find the correct selectors, update the code using this template:

```python
# In get_job_list_elements() method
job_selectors = [
    'YOUR_PRIMARY_JOB_CONTAINER_SELECTOR',    # e.g., '.JobCard'
    'YOUR_ALTERNATIVE_SELECTOR',              # e.g., '[data-testid="job-card"]'
    'YOUR_FALLBACK_SELECTOR'                  # e.g., '.search-result'
]

# In extract_job_information_from_tile() method
title_selectors = [
    'YOUR_JOB_TITLE_SELECTOR',               # e.g., '.JobTitle'
    'YOUR_ALTERNATIVE_TITLE_SELECTOR'        # e.g., '[data-automation="job-title"]'
]

company_selectors = [
    'YOUR_COMPANY_SELECTOR',                 # e.g., '.CompanyName'
    'YOUR_ALTERNATIVE_COMPANY_SELECTOR'      # e.g., '[data-automation="company"]'
]

location_selectors = [
    'YOUR_LOCATION_SELECTOR',                # e.g., '.Location'
    'YOUR_ALTERNATIVE_LOCATION_SELECTOR'     # e.g., '[data-automation="location"]'
]

apply_selectors = [
    'YOUR_APPLY_BUTTON_SELECTOR',            # e.g., '.apply-button'
    'YOUR_ALTERNATIVE_APPLY_SELECTOR'        # e.g., '[data-automation="apply"]'
]
```

## Common Pitfalls to Avoid

1. **Dynamic Class Names**: Some websites use generated class names that change. Look for `data-` attributes instead.
2. **Multiple Elements**: Make sure your selector returns the correct element, not parent/child elements.
3. **Hidden Elements**: Some elements might be hidden by CSS. Check if `element.text` returns empty.
4. **Nested Structures**: Job information might be nested deeply in the HTML structure.

## Testing Your Configuration

After updating the selectors, test them by running:
```bash
python main.py
```

Monitor the console output for messages like:
- `JobsDB: Found X jobs using selector: YOUR_SELECTOR`
- `JobsDB: Could not find Job Title` (indicates wrong selector)

## Backup Strategy

If you can't find specific selectors, you can also use these generic approaches:
```python
# Find by text content
driver.find_element(By.XPATH, "//button[contains(text(), 'Apply')]")

# Find by partial class name
driver.find_element(By.CSS_SELECTOR, "[class*='apply']")

# Find by tag and attributes
driver.find_element(By.CSS_SELECTOR, "a[href*='job']")
```

## Need Help?

If you're having trouble finding the selectors, you can:
1. Take screenshots of the developer tools showing the HTML structure
2. Copy the HTML source of a job listing
3. Use the browser's "Copy selector" feature (right-click → Copy → Copy selector)

Remember: Web selectors can change when websites update, so this configuration might need periodic updates.
