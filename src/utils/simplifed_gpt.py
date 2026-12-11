from src.utils.gpt import LoggerChatModel
from langchain_core.messages.ai import AIMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompt_values import StringPromptValue
from langchain_core.prompts import ChatPromptTemplate
from langchain_xai import ChatXAI
import src.utils.strings as strings


COMPANY_BLACKLIST = ["TCL"]
JOB_TITLE_BLACKLIST = ["solution enginner", "manager"]
THRESHOLD = 6

class SimplifedGPT:
    def __init__(self, open_ai_key: str, model_name: str = "grok-3-mini", temperature: float = 0.4):
        self.llm = ChatXAI(
            model=model_name, 
            temperature=temperature, 
        )
        
        self.model = LoggerChatModel(self.llm)
    
    def set_job_application_profile(self, job_application_profile):
        self.job_application_profile = job_application_profile
    
    def _create_chain(self, template: str):
        prompt = ChatPromptTemplate.from_template(template)
        return prompt | self.llm | StrOutputParser()
    
    def standard_simplified_profile_chain(self, question: str):
        chains = {
            "experience_details": self._create_chain(strings.experience_details_template),
            "availability": self._create_chain(strings.availability_template),
            "salary_expectations": self._create_chain(strings.salary_expectations_template),
            "languages": self._create_chain(strings.languages_template),
            "visa_in_hk": self._create_chain(strings.visa_in_hk_template),
            "develop_role": self._create_chain(strings.develop_role_template),
            "programming_languages": self._create_chain(strings.programming_language_template),
        }
        
        section_prompt = """
        You are assisting a bot designed to automatically apply for jobs. The bot receives various questions about job applications and needs to determine the most relevant section of the profile to provide an accurate response.

        For the following question: '{question}', determine which section is most relevant. 
        Respond with exactly one of the following options:
        - Experience Details
        - Availability
        - Salary Expectations
        - Languages
        - Visa In HK
        - Develop Role
        - Programming Languages

        Guidelines for each section:

        1. **Experience Details**: Job positions, companies, responsibilities, skills acquired
        2. **Availability**: Notice period, when you can start
        3. **Salary Expectations**: Expected salary range
        4. **Languages**: Spoken languages and proficiency levels
        5. **Visa In HK**: Hong Kong work authorization and visa status
        6. **Develop Role**: Years of experience in different development roles
        7. **Programming Languages**: Technical programming skills

        Provide only the exact name of the section from the list above with no additional text.
        """
        
        prompt = ChatPromptTemplate.from_template(section_prompt)
        chain = prompt | self.llm | StrOutputParser()
        output = chain.invoke({"question": question})
        section_name = output.lower().replace(" ", "_")
        
        resume_section = getattr(self.job_application_profile, section_name, None)
        if resume_section is None:
            raise ValueError(f"Section '{section_name}' not found in job_application_profile.")
        
        chain = chains.get(section_name)
        if chain is None:
            raise ValueError(f"Chain not defined for section '{section_name}'")
        ai_answer = chain.invoke({"resume_section": resume_section, "question": question})
        
        return ai_answer.split(",")
    
    def job_info_parser(self, job_info):
        """
        job_info expected structure: {
            "company": "Google Inc.",
            "title": "Senior Software Engineer -- top-4 company (high salary)",
            "detailed_page": "We are looking for an experienced software engineer..."
        }
        
        Returns: {
            "title": "Senior Software Engineer",
            "detailed_page": "B"  # Index of selected document style
        }
        """
        
        # Create chains for the two tasks
        job_title_chain = self._create_chain(strings.job_info)
        document_selection_chain = self._create_chain(strings.document_selection)
        
        # Task 1: Job Title Correction
        if "title" in job_info:
            print(f"Correcting job title: {job_info['title']}")
            corrected_title = job_title_chain.invoke({
                "job_info": job_info["title"],
            })
            # Reasoning models (e.g. grok-3-mini) may include chain-of-thought before
            # the final answer.  Extract just the job title text.
            corrected_title = corrected_title.strip()
            # Drop echoed prompt markers (e.g. "## ignore below info" / "Ignored data:").
            for _marker in ("##", "Ignored data:", "## ignore below info", "## Ignore below info"):
                corrected_title = corrected_title.split(_marker)[0].strip()
            if "Final output:" in corrected_title:
                corrected_title = corrected_title.split("Final output:")[-1].strip()
            elif "\n" in corrected_title:
                # Fall back to the last non-empty line
                lines = [l.strip() for l in corrected_title.splitlines() if l.strip()]
                if lines:
                    corrected_title = lines[-1]
            # Strip marketing suffixes like "-- top-4 company (high salary)".
            import re as _re
            corrected_title = _re.split(
                r"\s*(?:--\s*top-4|\(high salary\)|--\s*\(AI education\))",
                corrected_title, maxsplit=1, flags=_re.IGNORECASE
            )[0].strip()
            job_info["title"] = corrected_title
            print(f"Corrected title: {job_info['title']}")

        # Task 2: Document Selection
        if "detailed_page" in job_info:
            print(f"Selecting documents for job description...")
            details: dict = job_info["detailed_page"]
            intros = [key for key in details.keys() if key.startswith("intro")]
            description = set(details.keys()) - set(intros)
            
            job_intro = "\n".join(list(details.values()))
            if len(description):
                job_intro = "\n".join([details[desc] for desc in description]) # for less token input, description contains words with desciptive titles, while intro most of time indicating company history, values etc. less useful info.
            
            selected_document = document_selection_chain.invoke({
                "job_info": job_intro,
                "options": strings.available_documents
            })
            # Handle reasoning model output - extract just the index letter
            selected_document = selected_document.strip()
            if "Final output:" in selected_document:
                selected_document = selected_document.split("Final output:")[-1].strip()
            elif "\n" in selected_document:
                lines = [l.strip() for l in selected_document.splitlines() if l.strip()]
                if lines:
                    selected_document = lines[-1]
            job_info["selected_document_index"] = selected_document.strip()
            print(f"Selected document index is: {job_info['selected_document_index']}")

        return job_info

    def _decide_apply_strategy(self, job_info) -> bool:
        """
        Decide whether to apply for the job based on the job information. LLM should return a str of int value from 1 to 10,
        and now decide when int large than 6, we will apply for the job, otherwise skip.
        """
        apply_decision_chain = self._create_chain(strings.apply_decision_template)
        decision = apply_decision_chain.invoke({
            "job_title": job_info["title"],
            "job_description": job_info["detailed_page"],
            "company_black_list": ", ".join(COMPANY_BLACKLIST),
            "job_title_black_list": ", ".join(JOB_TITLE_BLACKLIST)
        })
        
        score = int(decision.strip())
        print(f"Apply decision score: {score}")
        job_info['apply_decision_score'] = decision.strip()
        job_info['apply_decision'] = score >= THRESHOLD
        return job_info