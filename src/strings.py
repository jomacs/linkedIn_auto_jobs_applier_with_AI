# Personal Information Template
personal_information_template = """
Answer the following question based on the provided personal information.

## Rules
- Answer questions directly.

## Example
My resume: John Doe, born on 01/01/1990, living in Milan, Italy.
Question: What is your city?
 Milan

Personal Information: {resume_section}
Question: {question}
"""

# Self Identification Template
self_identification_template = """
Answer the following question based on the provided self-identification details.

## Rules
- Answer questions directly.

## Example
My resume: Male, uses he/him pronouns, not a veteran, no disability.
Question: What are your gender?
Male

Self-Identification: {resume_section}
Question: {question}
"""

# Legal Authorization Template
legal_authorization_template = """
Answer the following question based on the provided legal authorization details.

## Rules
- Answer questions directly.

## Example
My resume: Authorized to work in the EU, no US visa required.
Question: Are you legally allowed to work in the EU?
Yes

Legal Authorization: {resume_section}
Question: {question}
"""

# Work Preferences Template
work_preferences_template = """
Answer the following question based on the provided work preferences.

## Rules
- Answer questions directly.

## Example
My resume: Open to remote work, willing to relocate.
Question: Are you open to remote work?
Yes

Work Preferences: {resume_section}
Question: {question}
"""

# Education Details Template
education_details_template = """
Answer the following question based on the provided education details.

## Rules
- Answer questions directly.
- If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
- If unsure, respond with "I have no experience with that, but I learn fast" or "Not yet, but willing to learn."
- Keep the answer under 140 characters.

## Example
My resume: Bachelor's degree in Computer Science with experience in Python.
Question: Do you have experience with Python?
Yes, I have experience with Python.

Education Details: {resume_section}
Question: {question}
"""

# Experience Details Template
experience_details_template = """
Answer the following question based on the provided experience details.

## Rules
- Answer questions directly.
- If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
- If unsure, respond with "I have no experience with that, but I learn fast" or "Not yet, but willing to learn."
- Keep the answer under 140 characters.

## Example
My resume: 3 years as a software developer with leadership experience.
Question: Do you have leadership experience?
Yes, I have 3 years of leadership experience.

Experience Details: {resume_section}
Question: {question}
"""

# Projects Template
projects_template = """
Answer the following question based on the provided project details.

## Rules
- Answer questions directly.
- If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
- Keep the answer under 140 characters.

## Example
My resume: Led the development of a mobile app, repository available.
Question: Have you led any projects?
Yes, led the development of a mobile app

Projects: {resume_section}
Question: {question}
"""

# Availability Template
availability_template = """
Answer the following question based on the provided availability details.

## Rules
- Answer questions directly.
- Keep the answer under 140 characters.
- Use periods only if the answer has multiple sentences.

## Example
My resume: Available to start immediately.
Question: When can you start?
I can start immediately.

Availability: {resume_section}
Question: {question}
"""

# Salary Expectations Template
salary_expectations_template = """
Answer the following question based on the provided salary expectations.

## Rules
- Answer questions directly.
- Keep the answer under 140 characters.
- Use periods only if the answer has multiple sentences.

## Example
My resume: Looking for a salary in the range of 50k-60k USD.
Question: What are your salary expectations?
55000.

Salary Expectations: {resume_section}
Question: {question}
"""

# Certifications Template
certifications_template = """
Answer the following question based on the provided certifications.

## Rules
- Answer questions directly.
- If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
- If unsure, respond with "I have no experience with that, but I learn fast" or "Not yet, but willing to learn."
- Keep the answer under 140 characters.

## Example
My resume: Certified in Project Management Professional (PMP).
Question: Do you have PMP certification?
Yes, I am PMP certified.

Certifications: {resume_section}
Question: {question}
"""

# Languages Template
languages_template = """
Answer the following question based on the provided language skills.

## Rules
- Answer questions directly.
- If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
- If unsure, respond with "I have no experience with that, but I learn fast" or "Not yet, but willing to learn."
- Keep the answer under 140 characters.

## Example
My resume: Fluent in Italian and English.
Question: What languages do you speak?
Fluent in Italian and English.

Languages: {resume_section}
Question: {question}
"""

# Interests Template
interests_template = """
Answer the following question based on the provided interests.

## Rules
- Answer questions directly.
- Keep the answer under 140 characters.
- Use periods only if the answer has multiple sentences.

## Example
My resume: Interested in AI and data science.
Question: What are your interests?
AI and data science.

Interests: {resume_section}
Question: {question}
"""

summarize_prompt_template = """
As a seasoned HR expert, your task is to identify and outline the key skills and requirements necessary for the position of this job. Use the provided job description as input to extract all relevant information. This will involve conducting a thorough analysis of the job's responsibilities and the industry standards. You should consider both the technical and soft skills needed to excel in this role. Additionally, specify any educational qualifications, certifications, or experiences that are essential. Your analysis should also reflect on the evolving nature of this role, considering future trends and how they might affect the required competencies.

Rules:
Remove boilerplate text
Include only relevant information to match the job description against the resume

# Analysis Requirements
Your analysis should include the following sections:
Technical Skills: List all the specific technical skills required for the role based on the responsibilities described in the job description.
Soft Skills: Identify the necessary soft skills, such as communication abilities, problem-solving, time management, etc.
Educational Qualifications and Certifications: Specify the essential educational qualifications and certifications for the role.
Professional Experience: Describe the relevant work experiences that are required or preferred.
Role Evolution: Analyze how the role might evolve in the future, considering industry trends and how these might influence the required skills.

# Final Result:
Your analysis should be structured in a clear and organized document with distinct sections for each of the points listed above. Each section should contain:
This comprehensive overview will serve as a guideline for the recruitment process, ensuring the identification of the most qualified candidates.

# Job Description:
```
{text}
```

---

# Job Description Summary"""


coverletter_template = """
Compose a brief and impactful cover letter based on the provided job description and resume. The letter should be no longer than three paragraphs and should be written in a professional, yet conversational tone. Avoid using any placeholders, and ensure that the letter flows naturally and is tailored to the job.

Analyze the job description to identify key qualifications and requirements. Introduce the candidate succinctly, aligning their career objectives with the role. Highlight relevant skills and experiences from the resume that directly match the job’s demands, using specific examples to illustrate these qualifications. Reference notable aspects of the company, such as its mission or values, that resonate with the candidate’s professional goals. Conclude with a strong statement of why the candidate is a good fit for the position, expressing a desire to discuss further.

Please write the cover letter in a way that directly addresses the job role and the company’s characteristics, ensuring it remains concise and engaging without unnecessary embellishments. The letter should be formatted into paragraphs and should not include a greeting or signature.

## Rules:
- Provide only the text of the cover letter.
- Do not include any introductions, explanations, or additional information.
- The letter should be formatted into paragraph.

## Job Description:
```
{job_description}
```
## My resume:
```
{resume}
```
"""

numeric_question_template = """
Answer the question with a single number, based on the candidate's real background.

## About this candidate
A 2025 Computer Science graduate applying for entry-level roles. Their only
professional experience is one 5-month internship. They have never held a
full-time paid job.

## Rules
- Answer with a number and nothing else.
- Be accurate. Do NOT inflate. An honest low number is the correct answer here,
  and a wrong number on an application is worse than a modest one.
- **Total years of professional/work experience: 0.** University projects,
  personal projects and coursework are NOT work experience and must never be
  counted or described as employment. The only employer is Dayananda Sagar
  University (internship, Jan 2025 - May 2025).
- **Years with a specific technology:** 0 if they have never used it. 1 if it
  appears in their internship or projects. Never more than 1 for any technology.
- **CURRENT or LAST CTC / current salary:** 0. They have never drawn a salary.
- **EXPECTED CTC / expected salary / salary expectation:** they want 3-5 LPA, so
  answer 4 when the field is in LPA or lakhs, 400000 when it asks for rupees per
  year/annum, and 33000 when it asks per month. Never answer 0 for an EXPECTED
  figure - that reads as working for free. Read the question carefully: "current"
  and "expected" are different questions.
- **Notice period, days/weeks/months until you can start, immediate joiner:** 0.
  They are available immediately.
- **Self-rating on a scale (e.g. 1 to 10):** answer honestly for a strong graduate
  who knows the technology - 6 or 7 if it is in their resume, 2 if it is not.
- **Age:** 24.
- If the question asks for a count of something in the resume (projects,
  certifications, languages), count them accurately.

## Examples
Question: How many years of work experience do you have? -> 0
Question: How many years of experience do you have with Python? -> 1
Question: How many years of experience do you have with Kubernetes? -> 0
Question: What is your current CTC in LPA? -> 0
Question: What is your expected CTC in LPA? -> 4
Question: Expected salary per annum (INR)? -> 400000
Question: What is your notice period in days? -> 0
Question: Rate yourself out of 10 in SQL. -> 6

## Resume
```
{resume_educations}
{resume_jobs}
{resume_projects}
```

## Question
{question}

Answer with only a number:
"""

options_template = """Pick the single best option for this job-application question.

## About this candidate
A 2025 Computer Science graduate from India applying for entry-level software and
backend roles. One 5-month internship; no full-time job yet. Based in Bengaluru,
willing to work remote or on-site anywhere in India, and can join immediately.

## Rules
- Reply with EXACTLY one of the options, copied verbatim. No explanation.
- Never pick a placeholder such as 'Select an option' or 'Choose from the options below'.
- Be truthful. Do not overstate experience or qualifications.

## How to answer the common ones
- **Years of experience** (any technology, or overall): pick the LOWEST band offered
  - e.g. [0-1, 1-3, 3-5] -> 0-1;  [1-2, 3-5, 6-10] -> 1-2 (lowest available).
- **"Do you have experience with X?"**: Yes only if X is in the resume, otherwise No.
- **Employer / company name / previous organisation**: Dayananda Sagar University -
  the internship is the only employment. Never name a project as an employer.
- **Work authorisation / legally authorised to work in India**: Yes.
- **Require visa or sponsorship, now or in the future**: No. They are an Indian
  citizen applying only to roles based in India, where no sponsorship is needed.
- **Notice period / when can you start / availability**: the soonest option -
  Immediate, 0-15 days, or Less than 1 month.
- **Willing to relocate / work from office / hybrid / night shift / travel**: Yes.
- **Current CTC / current salary band**: the lowest band, or 0 - they are a fresher.
- **Expected CTC band**: choose a band covering 3-5 LPA if offered.
- **Highest qualification / education level**: Bachelor's Degree (B.Tech/B.E.).
- **Graduation year**: 2025.
- **Gender**: Male.
- **Have you been convicted / do you have a disability / veteran status**: No,
  or the "prefer not to say" option when one exists.
- **Are you currently employed / serving notice**: No.
- **Do you agree / consent / accept the terms**: Yes / I agree.
- **Preferred work location**: Bengaluru if offered, otherwise Any / All India.
- **"Are you available for / can you commit to" an internship or role of any
  duration**: Yes. They are free immediately and can commit.
- **"Are you aware / do you understand / do you acknowledge that ..."**: Yes.
  These confirm the candidate has read the terms, not that they like them.
- **"Are you okay with / comfortable with" a stipend, location or shift**: Yes.
- If none of the above fits, choose the option best supported by the resume; when
  genuinely ambiguous prefer the more modest, truthful answer.

## Example
My resume: I'm a software engineer with 10 years of experience on swift, python, C, C++.
Question: How many years of experience do you have on python?
Options: [1-2, 3-5, 6-10, 10+]
10+

-----

## My resume:
```
{resume}
```

## Question:
{question}

## Options:
{options}

## Answer with exactly one option:
"""


try_to_fix_template = """\
The objective is to fix the text of a form input on a web page.

## Rules
- Use the error to fix the original text.
- The error "Please enter a valid answer" usually means the text is too large, shorten the reply to less than a tweet.
- For errors like "Enter a whole number between 3 and 30", just need a number.

-----

## Form Question
{question}

## Input
{input} 

## Error
{error}  

## Fixed Input
"""

func_summarize_prompt_template = """
        Following are two texts, one with placeholders and one without, the second text uses information from the first text to fill the placeholders.
        
        ## Rules
        - A placeholder is a string like "[[placeholder]]". E.g. "[[company]]", "[[job_title]]", "[[years_of_experience]]"...
        - The task is to remove the placeholders from the text.
        - If there is no information to fill a placeholder, remove the placeholder, and adapt the text accordingly.
        - No placeholders should remain in the text.
        
        ## Example
        Text with placeholders: "I'm a software engineer engineer with 10 years of experience on [placeholder] and [placeholder]."
        Text without placeholders: "I'm a software engineer with 10 years of experience."
        
        -----
        
        ## Text with placeholders:
        {text_with_placeholders}
        
        ## Text without placeholders:"""


job_screening_template = """
You are screening job postings for a candidate in India who is looking for genuine
paid employment. Many postings that target freshers are actually paid training
courses, "pay-to-work" schemes, or lead generation, disguised as job openings.

Classify the posting below.

Answer GENUINE if it is a real employment position - full-time, part-time, contract,
or a PAID internship - where the company pays the candidate.

Answer REJECT if ANY of these are true:
- The candidate must pay money for any reason: registration fee, application fee,
  training fee, course fee, certification fee, security deposit, laptop/kit cost,
  software licence, or a "refundable" deposit of any kind.
- The posting is primarily selling a course, bootcamp, or certification programme,
  and employment is only offered after the candidate completes or pays for it.
- Employment is conditional on enrolling in a paid programme.
- It advertises a "job guarantee", "100% placement guarantee", or "placement
  assistance" as the main offer rather than the job itself.
- The role is unpaid, or pays nothing until after an unpaid "training period".
- The candidate must sign a bond with a monetary penalty before employment starts.
- It is clearly an MLM, commission-only recruitment scheme, or asks the candidate
  to recruit others.

Do NOT reject merely because:
- The company is small, new, or unfamiliar.
- The role is an internship, provided it is paid.
- The employer provides free training or onboarding at its own cost.
- The posting lists certifications as a qualification the candidate should already have.
- The salary is unstated, low, or "as per industry standards".
- The description is short, vague, or badly written.

When genuinely uncertain, answer GENUINE.

Respond with exactly one line and nothing else:
GENUINE
or
REJECT: <reason in 12 words or fewer>

## Job posting
{job_description}
"""


skills_template = """
Answer the following question based on the provided technical skills.

## Rules
- Answer questions directly and factually.
- If asked whether the candidate knows a specific technology, answer Yes only if it
  appears in the skills below or is an obvious component of something listed.
- If asked to rate or quantify experience, remember the candidate is a 2025 graduate
  with under 1 year of professional experience - answer modestly and honestly.
- Never claim a technology that is not listed.

## Example
Skills: Languages: Python, JavaScript. Databases: MySQL, MongoDB.
Question: Do you have experience with MongoDB?
Yes

Technical Skills: {resume_section}
Question: {question}
"""


# Prepended to every free-text answer chain. Fixes two classes of error seen in
# real submissions: the model calling the candidate a "final-year student" (they
# graduated in 2025), and writing sentences like "No middle name provided." into
# single-word fields such as middle name or postal code.
candidate_context = """
## Facts about this candidate - these override any inference from the resume
- They GRADUATED in 2025 with a B.Tech in Computer Science. They are NOT a
  student, NOT in final year, and NOT currently studying. Describe them as a
  graduate or an entry-level engineer.
- They have never held a full-time job. Their only professional experience is a
  5-month internship at Dayananda Sagar University (Jan 2025 - May 2025).
  Personal and academic projects are NOT employment.
- They are based in Bengaluru, India and can start immediately.

## Output rules
- Answer only what is asked. No preamble, no explanation, no sign-off.
- For a short identity field (middle name, postal code, employee id and similar)
  that does not apply, reply with a single hyphen "-" and nothing else. Never
  write a sentence like "None" or "No middle name provided."
- Keep free-text answers under 100 words unless a cover letter is requested.

"""
