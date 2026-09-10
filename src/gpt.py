import json
import os
import re
import textwrap
import time
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path
from dotenv import load_dotenv
from langchain_core.messages.ai import AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompt_values import StringPromptValue
from langchain_core.prompts import ChatPromptTemplate
from Levenshtein import distance

import src.strings as strings

load_dotenv()


DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    # Verified working 2026-09-04. Google retires model ids fairly aggressively -
    # if this 404s, "gemini-flash-latest" is the moving-target alias that keeps working.
    "gemini": "gemini-3.6-flash",
    # Runs locally via Ollama: no API key, no credit, no rate limit. Slower.
    "ollama": "llama3.1:8b",
    # Any service exposing an OpenAI-compatible /v1 endpoint (Groq, OpenRouter,
    # DeepSeek, Together, Respan...). Requires llmBaseUrl and llmModel in config.
    "openai_compatible": None,
}

# USD per token, used only for the cost figure written to open_ai_calls.json.
TOKEN_PRICES = {
    "openai": (0.00000015, 0.0000006),
    "gemini": (0.0000001, 0.0000004),
}


def build_chat_model(provider: str, api_key: str, model_name: str = None,
                     temperature: float = 0.4, base_url: str = None):
    """Build the chat model for the configured provider.

    Imports are local so that using one provider does not require the other's
    package to be installed.
    """
    provider = (provider or "openai").lower()
    model_name = model_name or DEFAULT_MODELS.get(provider)
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model_name=model_name, openai_api_key=api_key, temperature=temperature)
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key, temperature=temperature)
    if provider == "ollama":
        # Local server - api_key is ignored, nothing leaves the machine.
        from langchain_community.chat_models import ChatOllama
        return ChatOllama(model=model_name, temperature=temperature)
    if provider == "openai_compatible":
        from langchain_openai import ChatOpenAI
        if not base_url:
            raise ValueError(
                "llmProvider 'openai_compatible' needs 'llmBaseUrl' in config.yaml, "
                "e.g. https://api.groq.com/openai/v1 - find it in your provider's API docs.")
        if not model_name:
            raise ValueError(
                "llmProvider 'openai_compatible' needs 'llmModel' in config.yaml - "
                "the exact model id your provider expects.")
        return ChatOpenAI(model_name=model_name, openai_api_key=api_key,
                          openai_api_base=base_url, temperature=temperature)
    raise ValueError(f"Unsupported llmProvider '{provider}'. Use one of: {', '.join(DEFAULT_MODELS)}")


class LLMLogger:

    def __init__(self, llm):
        self.llm = llm

    @staticmethod
    def log_request(prompts, parsed_reply: Dict[str, Dict], provider: str = "openai"):
        calls_log = os.path.join(Path("data_folder/output"), "open_ai_calls.json")
        if isinstance(prompts, StringPromptValue):
            prompts = prompts.text
        elif isinstance(prompts, Dict):
            # Convert prompts to a dictionary if they are not in the expected format
            prompts = {
                f"prompt_{i+1}": prompt.content
                for i, prompt in enumerate(prompts.messages)
            }
        else:
            prompts = {
                f"prompt_{i+1}": prompt.content
                for i, prompt in enumerate(prompts.messages)
            }

        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Extract token usage details from the response
        token_usage = parsed_reply["usage_metadata"]
        output_tokens = token_usage["output_tokens"]
        input_tokens = token_usage["input_tokens"]
        total_tokens = token_usage["total_tokens"]

        # Extract model details from the response
        model_name = parsed_reply["response_metadata"]["model_name"]
        prompt_price_per_token, completion_price_per_token = TOKEN_PRICES.get(
            provider, TOKEN_PRICES["openai"])

        # Calculate the total cost of the API call
        total_cost = (input_tokens * prompt_price_per_token) + (
            output_tokens * completion_price_per_token
        )

        # Create a log entry with all relevant information
        log_entry = {
            "model": model_name,
            "time": current_time,
            "prompts": prompts,
            "replies": parsed_reply["content"],  # Response content
            "total_tokens": total_tokens,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_cost": total_cost,
        }

        # Write the log entry to the log file in JSON format
        with open(calls_log, "a", encoding="utf-8") as f:
            json_string = json.dumps(log_entry, ensure_ascii=False, indent=4)
            f.write(json_string + "\n")


class LoggerChatModel:

    def __init__(self, llm, provider: str = "openai"):
        self.llm = llm
        self.provider = provider

    RETRYABLE = ('429', 'rate limit', 'rate_limit', 'resource_exhausted', 'quota',
                 'overloaded', 'timeout', 'timed out', '503', '502', 'unavailable')

    # Plan/daily quota exhaustion does not recover inside a run, so retrying it
    # just burns 35s per call before failing anyway. Per-minute limits do recover.
    FATAL = ('exceeded your current quota', 'plan and billing', 'billing details',
             'credits are depleted', 'prepayment', 'insufficient_quota', 'insufficient quota')

    @classmethod
    def _is_fatal_quota(cls, error: Exception) -> bool:
        message = str(error).lower()
        return any(marker in message for marker in cls.FATAL)

    @classmethod
    def _is_retryable(cls, error: Exception) -> bool:
        if cls._is_fatal_quota(error):
            return False
        # google-api-core raises ResourceExhausted whose str() may not carry a code.
        name = type(error).__name__.lower()
        if any(k in name for k in ('resourceexhausted', 'unavailable', 'deadlineexceeded',
                                   'toomanyrequests', 'serviceunavailable')):
            return True
        message = str(error).lower()
        return any(marker in message for marker in cls.RETRYABLE)

    def __call__(self, messages: List[Dict[str, str]], max_attempts: int = 4) -> str:
        # Call the LLM with the provided messages and log the response.
        # .invoke() rather than calling the model directly - the callable form is
        # deprecated and is not implemented consistently across providers.
        #
        # Retried with backoff because the Gemini free tier rate-limits aggressively;
        # without this a single 429 marks an otherwise fine job as "failed".
        for attempt in range(max_attempts):
            try:
                reply = self.llm.invoke(messages)
                break
            except Exception as e:
                if self._is_fatal_quota(e):
                    raise RuntimeError(
                        f"{self.provider} API quota exhausted - no more calls will succeed today.\n"
                        f"  Original error: {str(e)[:160]}\n"
                        f"  Fix: enable billing on the Google Cloud project that owns this key at\n"
                        f"       https://aistudio.google.com/apikey (a free-tier key does NOT draw on\n"
                        f"       account credit), or set 'llmProvider: openai' in config.yaml."
                    ) from e
                if attempt == max_attempts - 1 or not self._is_retryable(e):
                    raise
                wait = 5 * (2 ** attempt)
                print(f"LLM call failed ({type(e).__name__}: {e}). Retrying in {wait}s...")
                time.sleep(wait)
        parsed_reply = self.parse_llmresult(reply)
        LLMLogger.log_request(prompts=messages, parsed_reply=parsed_reply, provider=self.provider)
        return reply

    def parse_llmresult(self, llmresult: AIMessage) -> Dict[str, Dict]:
        # Parse the LLM result into a structured format.
        content = llmresult.content
        # Providers other than OpenAI may omit these entirely; logging must not crash the run.
        response_metadata = llmresult.response_metadata or {}
        id_ = llmresult.id
        usage_metadata = getattr(llmresult, "usage_metadata", None) or {}
        parsed_result = {
            "content": content,
            "response_metadata": {
                "model_name": response_metadata.get("model_name", ""),
                "system_fingerprint": response_metadata.get("system_fingerprint", ""),
                "finish_reason": response_metadata.get("finish_reason", ""),
                "logprobs": response_metadata.get("logprobs", None),
            },
            "id": id_,
            "usage_metadata": {
                "input_tokens": usage_metadata.get("input_tokens", 0),
                "output_tokens": usage_metadata.get("output_tokens", 0),
                "total_tokens": usage_metadata.get("total_tokens", 0),
            },
        }
        return parsed_result


class GPTAnswerer:
    def __init__(self, api_key, provider: str = "openai", model_name: str = None,
                 base_url: str = None):
        self.provider = (provider or "openai").lower()
        self.llm_cheap = LoggerChatModel(
            build_chat_model(self.provider, api_key, model_name, base_url=base_url),
            provider=self.provider,
        )

    @property
    def job_description(self):
        return self.job.description

    @staticmethod
    def find_best_match(text: str, options: list[str]) -> str:
        """Map a free-form LLM reply onto one of the offered options.

        Edit distance alone picked poorly when the model answered in a sentence
        ("I have about 1 year") instead of echoing an option, so exact and
        contained matches are tried first.
        """
        cleaned = (text or '').strip().lower()
        for option in options:
            if option.strip().lower() == cleaned:
                return option
        for option in options:
            needle = option.strip().lower()
            if not needle:
                continue
            # Word boundaries for short options, so "No" doesn't match "Not applicable".
            pattern = rf'\b{re.escape(needle)}\b' if len(needle) <= 4 else re.escape(needle)
            if re.search(pattern, cleaned):
                return option
        return min(options, key=lambda o: distance(cleaned, o.lower()))

    @staticmethod
    def _remove_placeholders(text: str) -> str:
        text = text.replace("PLACEHOLDER", "")
        return text.strip()

    @staticmethod
    def _preprocess_template_string(template: str) -> str:
        # Preprocess a template string to remove unnecessary indentation.
        return textwrap.dedent(template)

    def set_resume(self, resume):
        self.resume = resume

    def set_job(self, job):
        self.job = job
        # The old code summarised every description here, but nothing ever read
        # job.summarize_job_description - it was one wasted LLM call per job, and
        # the first thing to fail when the API quota runs out. Prompts that need
        # the description use job.description directly.

    def set_job_application_profile(self, job_application_profile):
        self.job_application_profile = job_application_profile
        
    def summarize_job_description(self, text: str) -> str:
        strings.summarize_prompt_template = self._preprocess_template_string(
            strings.summarize_prompt_template
        )
        prompt = ChatPromptTemplate.from_template(strings.summarize_prompt_template)
        chain = prompt | self.llm_cheap | StrOutputParser()
        output = chain.invoke({"text": text})
        return output
            
    def _create_chain(self, template: str):
        # Every free-text answer gets the shared candidate facts, so corrections
        # live in one place instead of being duplicated across 13 templates.
        prompt = ChatPromptTemplate.from_template(strings.candidate_context + template)
        return prompt | self.llm_cheap | StrOutputParser()
    
    def answer_question_textual_wide_range(self, question: str) -> str:
        # Define chains for each section of the resume
        chains = {
            "personal_information": self._create_chain(strings.personal_information_template),
            "self_identification": self._create_chain(strings.self_identification_template),
            "legal_authorization": self._create_chain(strings.legal_authorization_template),
            "work_preferences": self._create_chain(strings.work_preferences_template),
            "education_details": self._create_chain(strings.education_details_template),
            "experience_details": self._create_chain(strings.experience_details_template),
            "skills": self._create_chain(strings.skills_template),
            "projects": self._create_chain(strings.projects_template),
            "availability": self._create_chain(strings.availability_template),
            "salary_expectations": self._create_chain(strings.salary_expectations_template),
            "certifications": self._create_chain(strings.certifications_template),
            "languages": self._create_chain(strings.languages_template),
            "interests": self._create_chain(strings.interests_template),
            "cover_letter": self._create_chain(strings.coverletter_template),
        }
        section_prompt = """
        You are assisting a bot designed to automatically apply for jobs on LinkedIn. The bot receives various questions about job applications and needs to determine the most relevant section of the resume to provide an accurate response.

        For the following question: '{question}', determine which section of the resume is most relevant. 
        Respond with exactly one of the following options:
        - Personal information
        - Self Identification
        - Legal Authorization
        - Work Preferences
        - Education Details
        - Experience Details
        - Skills
        - Projects
        - Availability
        - Salary Expectations
        - Certifications
        - Languages
        - Interests
        - Cover letter

        Here are detailed guidelines to help you choose the correct section:

        1. **Personal Information**:
        - **Purpose**: Contains your basic contact details and online profiles.
        - **Use When**: The question is about how to contact you or requests links to your professional online presence.
        - **Examples**: Email address, phone number, LinkedIn profile, GitHub repository, personal website.

        2. **Self Identification**:
        - **Purpose**: Covers personal identifiers and demographic information.
        - **Use When**: The question pertains to your gender, pronouns, veteran status, disability status, or ethnicity.
        - **Examples**: Gender, pronouns, veteran status, disability status, ethnicity.

        3. **Legal Authorization**:
        - **Purpose**: Details your work authorization status and visa requirements.
        - **Use When**: The question asks about your ability to work in specific countries or if you need sponsorship or visas.
        - **Examples**: Work authorization in EU and US, visa requirements, legally allowed to work.

        4. **Work Preferences**:
        - **Purpose**: Specifies your preferences regarding work conditions and job roles.
        - **Use When**: The question is about your preferences for remote work, in-person work, relocation, and willingness to undergo assessments or background checks.
        - **Examples**: Remote work, in-person work, open to relocation, willingness to complete assessments.

        5. **Education Details**:
        - **Purpose**: Contains information about your academic qualifications.
        - **Use When**: The question concerns your degrees, universities attended, GPA, and relevant coursework.
        - **Examples**: Degree, university, GPA, field of study, exams.

        6. **Experience Details**:
        - **Purpose**: Details your professional work history and key responsibilities.
        - **Use When**: The question pertains to your job roles, responsibilities, and achievements in previous positions.
        - **Examples**: Job positions, company names, key responsibilities, skills acquired.

        7. **Skills**:
        - **Purpose**: Lists the technologies, languages, frameworks and tools the candidate knows.
        - **Use When**: The question asks whether you know / have used / how proficient you are in a specific technology, or asks for your technical skills generally.
        - **Examples**: "Do you have experience with Python?", "Rate your proficiency in React", "Which databases have you worked with?", "List your technical skills".

        8. **Projects**:
        - **Purpose**: Highlights specific projects you have worked on.
        - **Use When**: The question asks about particular projects, their descriptions, or links to project repositories.
        - **Examples**: Project names, descriptions, links to project repositories.

        9. **Availability**:
        - **Purpose**: Provides information on your availability for new roles.
        - **Use When**: The question is about how soon you can start a new job or your notice period.
        - **Examples**: Notice period, availability to start.

        10. **Salary Expectations**:
        - **Purpose**: Covers your expected salary range.
        - **Use When**: The question pertains to your salary expectations or compensation requirements.
        - **Examples**: Desired salary range.

        11. **Certifications**:
            - **Purpose**: Lists your professional certifications or licenses.
            - **Use When**: The question involves your certifications or qualifications from recognized organizations.
            - **Examples**: Certification names, issuing bodies, dates of validity.

        12. **Languages**:
            - **Purpose**: Describes the languages you can speak and your proficiency levels.
            - **Use When**: The question asks about your language skills or proficiency in specific languages.
            - **Examples**: Languages spoken, proficiency levels.

        13. **Interests**:
            - **Purpose**: Details your personal or professional interests.
            - **Use When**: The question is about your hobbies, interests, or activities outside of work.
            - **Examples**: Personal hobbies, professional interests.

        14. **Cover Letter**:
            - **Purpose**: Contains your personalized cover letter or statement.
            - **Use When**: The question involves your cover letter or specific written content intended for the job application.
            - **Examples**: Cover letter content, personalized statements.

        Provide only the exact name of the section from the list above with no additional text.
        """
        prompt = ChatPromptTemplate.from_template(section_prompt)
        chain = prompt | self.llm_cheap | StrOutputParser()
        output = chain.invoke({"question": question})
        section_name = output.lower().replace(" ", "_")
        if section_name == "cover_letter":
            chain = chains.get(section_name)
            output = chain.invoke({"resume": self.resume, "job_description": self.job_description})
            return output
        resume_section = getattr(self.resume, section_name, None) or getattr(self.job_application_profile, section_name, None)
        if resume_section is None:
            raise ValueError(f"Section '{section_name}' not found in either resume or job_application_profile.")
        chain = chains.get(section_name)
        if chain is None:
            raise ValueError(f"Chain not defined for section '{section_name}'")
        return chain.invoke({"resume_section": resume_section, "question": question})

    # 0 rather than 3: a fresher answering "years of experience" must not default high.
    def answer_question_numeric(self, question: str, default_experience: int = 0) -> int:
        func_template = self._preprocess_template_string(strings.numeric_question_template)
        prompt = ChatPromptTemplate.from_template(func_template)
        chain = prompt | self.llm_cheap | StrOutputParser()
        output_str = chain.invoke({"resume_educations": self.resume.education_details,"resume_jobs": self.resume.experience_details,"resume_projects": self.resume.projects , "question": question})
        try:
            output = self.extract_number_from_string(output_str)
        except ValueError:
            output = default_experience
        return output

    def extract_number_from_string(self, output_str):
        numbers = re.findall(r"\d+", output_str)
        if numbers:
            return int(numbers[0])
        else:
            raise ValueError("No numbers found in the string")

    def answer_question_from_options(self, question: str, options: list[str]) -> str:
        func_template = self._preprocess_template_string(strings.options_template)
        prompt = ChatPromptTemplate.from_template(func_template)
        chain = prompt | self.llm_cheap | StrOutputParser()
        output_str = chain.invoke({"resume": self.resume, "question": question, "options": options})
        best_option = self.find_best_match(output_str, options)
        return best_option
    
    def screen_job_posting(self, job_description: str) -> Optional[str]:
        """Classify a posting as genuine employment or a paid-training/scam listing.

        Returns None to apply, or a short rejection reason to skip. Fails open: an
        API error must not silently halt every application, and the keyword
        blacklist in config.yaml still runs before this as a hard filter.
        """
        if not job_description or not job_description.strip():
            return None
        func_template = self._preprocess_template_string(strings.job_screening_template)
        prompt = ChatPromptTemplate.from_template(func_template)
        chain = prompt | self.llm_cheap | StrOutputParser()
        try:
            # Truncated: the decisive language is near the top, and this caps token spend.
            verdict = chain.invoke({"job_description": job_description[:6000]}).strip()
        except Exception as e:
            print(f"WARNING: AI job screening failed, applying anyway. ({e})")
            return None
        if verdict.upper().startswith("REJECT"):
            reason = verdict.split(":", 1)[1].strip() if ":" in verdict else "flagged as not genuine"
            return reason or "flagged as not genuine"
        return None

    def resume_or_cover(self, phrase: str) -> str:
        # Define the prompt template
        prompt_template = """
        Given the following phrase, respond with only 'resume' if the phrase is about a resume, or 'cover' if it's about a cover letter. Do not provide any additional information or explanations.
        
        phrase: {phrase}
        """
        prompt = ChatPromptTemplate.from_template(prompt_template)
        chain = prompt | self.llm_cheap | StrOutputParser()
        response = chain.invoke({"phrase": phrase})
        if "resume" in response:
            return "resume"
        elif "cover" in response:
            return "cover"
        else:
            return "resume"
