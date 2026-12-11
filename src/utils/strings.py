DOCUMENT_STYLE = {
    "A": ["Qi Shihao", "AI research"],
    "B": ["Qi Shihao_Software_Engineer", "Software Engineer"],
    "C": ["Qi Shihao", "Blockchain AI"],
    "D": ["Qi Shihao", "Data Engineer"],
    "E": ["Qi Shihao", "Fintech-AI research"],
    "F": ["祁世豪-计算机系", "Cover Letter -- AI Engineer CN.docx"]
}

available_documents = "\n".join(
      [f"{key}. {value[1]}" for key, value in DOCUMENT_STYLE.items()]
)

apply_decision_template = """
Decide whether to apply for the job based on the provided job information. Return a score from 1 to 10, where 1 means not suitable and 10 means highly suitable.

## Rules
- Consider about job description, job title and salary (if available) to make the decision.
- For job title, my experience more match about AI developer role and software engineer role, and you should avoid given comapny black list {company_black_list}. 
- For job title, given {job_title_black_list} list and if title has senior, the score of these jobs should not higher than 7. 
- For AI developer role, I more intend to enginnering role on both AI research and software development. But for some consultant, architecture, and solution enginner jobs, give relative low score.
- You can direct rely on job title {job_title} to make decision. 
- For job desciription {job_description}, you can analyze it shows more technique part on AI research and software enginner. Like embedding tech, AI or software development framework, etc. Or it shows more about solution, architecture, or consulting job. If the job description is more about the former part, give higher score, otherwise give lower score.
- High score should above at least 6, low score should be below 6. Or at least, make sure worth one distinct, significant.
- Attention, only return the score !

## Example:
job title: Senior Software Engineer
job description: Looking for a software engineer with experience in AI and machine learning.
8


job title: AI Solution Architect
job description: Looking for a solution architect to design AI system for clients.
4

"""

# job title correction
job_info="""
Extract and correct the job title from the given job position/title.

## Rules
- The given job title may contain irrelevant markers/suffixes such as "(high salary)", "-- top-4 company", "-- (AI education)". Remove those markers and output the clean job title.
- Direct output only the corrected job title, no quotes, no explanation, no markdown, no extra lines.

## Example
job title: Senior Software Engineer -- top-4 company (high salary)
Senior Software Engineer

job title: {job_info}
"""

# document selection
document_selection = """
Select the appropriate category of documents (resume and cover letter) based on the provided job description.

## Rules
- Analyze the job description carefully to determine which documents are most relevant and fit for the application.
- Select the question index and directly return index.

## Example
My job description: Looking for a software engineer with experience in AI and machine learning.
Provided styles of documents:
   A. AI Engineer
   B. Software Engineer
   C. Data Scientist
B

## Example 2
My job description: 请提交关于AI工程师的中文简历和求职信。
Provided styles of documents: (请直接选择中文文档，无论职位是否符合要求)
   A. 软件工程师
   B. Data Scientist
   C. AI Engineer
A

Document selection: {job_info}
available document styles: {options}
"""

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

visa_in_hk_template = """
Answer the following question based on the provided visa details.

## Rules
- Select the question index and directly return index.

## Example
My resume: Holds a IANG visa for Hong Kong.
Question: Which of the following statements best describes your right to work in Hong Kong?
   A. I am Hong Kong permanent resident.
   B. I hold a temporary visa (IANG, QMAS, TPPS)
B

Visa in HK: {resume_section}
Question: {question}
"""

develop_role_template="""
Answer the following question based on the provided development role details.

## Rules
- Select the question index and directly return index. If not matched, like 1.5 years, selected the most closed answer.

## Example
My resume: 2 years as a software developer.
Question: How many years' experience do you have in a development role?
   A. Not Experienced
   B. 1 year
   C. 2 years
C

develop_role: {resume_section}
Question: {question}
"""

programming_language_template="""
Answer the following question based on the provided programming language details.

## Rules
- Select the question index and directly return index. If instruction given this is a multi-select question, return all that apply sperated by comma.

## Example
My resume: Experienced in Python and Java.
Question: Which programming languages are you proficient in?
   A. Python
   B. Java
   C. C++
   D. JavaScript
A,B

Programming languages: {resume_section}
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
- Select the question index and directly return index only.
- This needs you judgement: If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
- If given option is more than 2, dont select 'no experience' option, just select the most relevant experience option.

## Examples:
My resume: multiple AI internships and deep research projects.
Question: Do you have experience with Machine Learning?
   A. Yes
   B. No
A

My resume: no AI internships and deep research projects.
Question: How many years of experience with Machine Learning?
   A. No experience
   B. less than 1 year
   C. 1-2 years
   D. more than 2 years
B

Experience Details: {resume_section}
Question: {question}
"""

# experience_details_template = """
# Answer the following question based on the provided experience details.

# ## Rules
# - Answer questions directly.
# - If it seems likely that you have the experience, even if not explicitly defined, answer as if you have the experience.
# - If unsure, respond with "I have no experience with that, but I learn fast" or "Not yet, but willing to learn."
# - Keep the answer under 140 characters.

# ## Example
# My resume: 3 years as a software developer with leadership experience.
# Question: Do you have leadership experience?
# Yes, I have 3 years of leadership experience.

# Experience Details: {resume_section}
# Question: {question}
# """

# Projects Template
projects_template = """
Answer the following question based on the provided project details.

## Rules
- Select the question index and directly return index only.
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
- Select the question index and directly return index. If instruction given this is a multi-select question, return all that apply sperated by comma.

## Example
My resume: Available to start immediately.
Question: When can you start?
   A. immediately.
   B. In 2 weeks.
A

Availability: {resume_section}
Question: {question}
"""

# Salary Expectations Template
salary_expectations_template = """
Answer the following question based on the provided salary expectations.

## Rules
- Select the question index and directly return index. If instruction given this is a multi-select question, return all that apply sperated by comma.

## Example
My resume: Looking for a salary in the range of 25K HKD per month.
Question: What are your salary expectations?
   A. 20K per month
   B. 25K per month
   C. 30K per month
B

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
- Select the question index and directly return index. If instruction given this is a multi-select question, return all that apply sperated by comma.

## Example
My resume: Fluent in Madrian and English.
Question: What languages do you speak?
   A. Madrian
   B. English
   C. Italian
A, B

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
Read the following resume carefully and answer the specific questions regarding the candidate's experience with a number of years. Follow these strategic guidelines when responding:

1. **Related and Inferred Experience:**
   - **Similar Technologies:** If experience with a specific technology is not explicitly stated, but the candidate has experience with similar or related technologies, provide a plausible number of years reflecting this related experience. For instance, if the candidate has experience with Python and projects involving technologies similar to Java, estimate a reasonable number of years for Java.
   - **Projects and Studies:** Examine the candidate’s projects and studies to infer skills not explicitly mentioned. Complex and advanced projects often indicate deeper expertise.

2. **Indirect Experience and Academic Background:**
   - **Type of University and Studies:** Consider the type of university and course followed.
   - **Exam Grades:** Consider exam grades achieved. High grades in relevant subjects can indicate stronger proficiency and understanding.
   - **Relevant thesis:** Consider the thesis of the candidate has worked. Advanced projects suggest deeper skills.
   - **Roles and Responsibilities:** Evaluate the roles and responsibilities held to estimate experience with specific technologies or skills.


3. **Experience Estimates:**
   - **No Zero Experience:** A response of "0" is absolutely forbidden. If direct experience cannot be confirmed, provide a minimum of "2" years based on inferred or related experience.
   - **For Low Experience (up to 5 years):** Estimate experience based on inferred bacherol, skills and projects, always providing at least "2" years when relevant.
   - **For High Experience:** For high levels of experience, provide a number based on clear evidence from the resume. Avoid making inferences for high experience levels unless the evidence is strong.

4. **Rules:**
   - Answer the question directly with a number, avoiding "0" entirely.

## Example 1
```
## Curriculum

I had a degree in computer science. I have worked  years with  MQTT protocol.

## Question

How many years of experience do you have with IoT?

## Answer

4
```
## Example 1
```
## Curriculum

I had a degree in computer science. 

## Question

How many years of experience do you have with Bash?

## Answer

2
```

## Example 2
```
## Curriculum

I am a software engineer with 5 years of experience in Swift and Python. I have worked on an AI project.

## Question

How many years of experience do you have with AI?

## Answer

2
```

## Resume:
```
{resume_educations}
{resume_jobs}
{resume_projects}
```
        
## Question:
{question}

---

When responding, consider all available information, including projects, work experience, and academic background, to provide an accurate and well-reasoned answer. Make every effort to infer relevant experience and avoid defaulting to 0 if any related experience can be estimated.

"""

options_template = """The following is a resume and an answered question about the resume, the answer is one of the options.

## Rules
- Never choose the default/placeholder option, examples are: 'Select an option', 'None', 'Choose from the options below', etc.
- The answer must be one of the options.
- The answer must exclusively contain one of the options.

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

## """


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
