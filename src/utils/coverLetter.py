# Windows-only: search/replace in Word, export PDF, then open PDF with default app
import os, platform
import shutil
from pathlib import Path
import re
import json

def open_with_default_app(path: Path):
    # from the Stack Overflow pattern: Windows uses os.startfile
    if platform.system() == "Windows":
        os.startfile(str(path))  # opens with default associated app

class CoverLetterPDF:

    def __init__(self):
        self.input_docx_folder = r"document_folder"
        self.job_type=r"A1-Cover Letter -- <replace>.docx"
        self.out_dir=os.path.join(self.input_docx_folder, "submitted")

    def _create_word_app(self):
        """
        Create Word COM app with recovery for corrupted win32com gen_py cache.
        """
        # 只有执行 Word 导出才需要桌面组件，读取职位不依赖 Windows。
        try:
            import win32com
            import win32com.client as win32
        except ImportError as exc:
            raise RuntimeError("当前 Word 导出需要 Windows、Microsoft Word 和 pywin32。") from exc

        try:
            return win32.gencache.EnsureDispatch("Word.Application")
        except Exception as e:
            err_text = str(e)
            if "MinorVersion" not in err_text and "gen_py" not in err_text:
                raise

            # Recover from stale/corrupted generated COM cache, then use late binding.
            try:
                gen_path = Path(win32com.__gen_path__)
                if gen_path.exists():
                    shutil.rmtree(gen_path, ignore_errors=True)
            except Exception:
                pass

            try:
                win32.gencache.is_readonly = False
                win32.gencache.Rebuild()
            except Exception:
                pass

            return win32.Dispatch("Word.Application")

    def word_replace_to_pdf_win(self, input_docx, replacements: dict, out_dir, target_name):
        input_docx = Path(input_docx).resolve()
        out_dir = Path(out_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        output_pdf = out_dir / f"{target_name}.pdf"
        wdFormatPDF = 17
        print(replacements)

        # 1) Fill placeholders in a COPY of the template (never mutate the template).
        from docx import Document as _Document
        doc = _Document(str(input_docx))
        for paragraph in doc.paragraphs:
            # Fast path: placeholder fully contained in a single run.
            for run in paragraph.runs:
                for old, new in replacements.items():
                    if old in run.text:
                        run.text = run.text.replace(old, str(new))
            # Fallback: placeholder split across runs -> rebuild the paragraph text.
            para_text = paragraph.text
            if any(old in para_text for old in replacements):
                new_text = para_text
                for old, new in replacements.items():
                    new_text = new_text.replace(old, str(new))
                if new_text != para_text and paragraph.runs:
                    paragraph.runs[0].text = new_text
                    for r in paragraph.runs[1:]:
                        r.text = ""
        tmp_docx = out_dir / (target_name + ".__tmp__.docx")
        doc.save(str(tmp_docx))

        # 2) Export the filled copy to PDF via Word COM (template stays untouched).
        word = self._create_word_app()
        word.Visible = False
        doc_com = None
        try:
            doc_com = word.Documents.Open(str(tmp_docx))
            doc_com.SaveAs2(str(output_pdf), FileFormat=wdFormatPDF)
        finally:
            if doc_com is not None:
                doc_com.Close(False)
            word.Quit()
            try:
                tmp_docx.unlink()
            except Exception:
                pass
        return output_pdf

    def load_history(self, selected_idx: int):
        recorded_last_job_name_path = r"./env/cover_letter_last_job.json"
        load_data = dict()
        with open(recorded_last_job_name_path, "r", encoding="utf-8") as f:
            load_data: dict = json.load(f)
        normalized_idx = self._normalize_selected_index(selected_idx)
        return load_data.get(normalized_idx)

    def instant_save(self, data: dict):
        recorded_last_job_name_path = r"./env/cover_letter_last_job.json"
        with open(recorded_last_job_name_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    def _update_history_after_generate(self, selected_idx, company_name: str, job_title: str):
        recorded_last_job_name_path = r"./env/cover_letter_last_job.json"
        normalized_idx = self._normalize_selected_index(selected_idx)

        try:
            with open(recorded_last_job_name_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}

        if not isinstance(data.get(normalized_idx), dict):
            data[normalized_idx] = {}

        data[normalized_idx]["company_name"] = company_name
        data[normalized_idx]["position_name"] = job_title

        self.instant_save(data)

    def _normalize_selected_index(self, selected_idx) -> str:
        # GPT may return values like "A", "a", "A.", "A)"; normalize to A-F style key.
        idx = str(selected_idx).strip().upper()
        m = re.match(r"^[A-Z]", idx)
        if m:
            return m.group(0)
        return idx

    def _build_replacements(self, selected_idx, company_name: str, job_title: str) -> dict:
        loaded_history = self.load_history(selected_idx)

        if not isinstance(loaded_history, dict):
            raise ValueError(f"No cover letter history found for selected index: {selected_idx}")

        old_company = str(loaded_history.get("company_name", "")).strip()
        old_position = str(loaded_history.get("position_name", "")).strip()

        replacements = {}
        if old_company:
            replacements[old_company] = company_name
        if old_position:
            replacements[old_position] = job_title

        if not replacements:
            raise ValueError(f"Invalid history payload for selected index: {selected_idx}")

        return replacements

    def _resolve_cover_letter_template_path(self, cover_letter_ref: str) -> str:
        """
        Resolve cover letter template path from either:
        1) a short label (e.g. "Software Engineer"), or
        2) a full filename (e.g. "Cover Letter -- AI Engineer CN.docx").
        """
        base_dir = os.path.abspath(self.input_docx_folder)
        ref = str(cover_letter_ref).strip()

        # If mapping already provides a full docx filename, use it directly.
        if ref.lower().endswith(".docx"):
            direct_path = os.path.join(base_dir, ref)
            if os.path.exists(direct_path):
                return direct_path

        # Default pattern for label-style mappings.
        pattern_path = os.path.join(base_dir, self.job_type.replace("<replace>", ref))
        if os.path.exists(pattern_path):
            return pattern_path

        # Fallback: if ref is filename-like without extension.
        alt_docx = os.path.join(base_dir, f"{ref}.docx")
        if os.path.exists(alt_docx):
            return alt_docx

        raise FileNotFoundError(
            f"Cover letter template not found for '{cover_letter_ref}'. Tried: "
            f"'{pattern_path}' and filename-based fallbacks in '{base_dir}'."
        )

    # Example
    def load_and_generate(self, job_info: dict):
        company_name = job_info["company"]
        job_title = job_info["title"]
        file_suffix = job_info["selected_document"]
        resume, coverLetter = file_suffix

        input_docx = self._resolve_cover_letter_template_path(coverLetter)
        # Templates use explicit placeholders; no history lookup, no template mutation.
        replacements = {
            "[[company]]": str(company_name).strip(),
            "[[job_title]]": str(job_title).strip(),
        }
        self.pdf = self.word_replace_to_pdf_win(
            input_docx=input_docx,
            replacements=replacements,
            out_dir=self.out_dir,
            target_name=f"Cover Letter {company_name}"
        )
        # Convert to absolute path for Selenium file upload
        self.resume_path = os.path.abspath(os.path.join(self.input_docx_folder, resume+".pdf"))

        print(f"resume path: {self.resume_path} \ncover letter path: {self.pdf}")
    
    def get_cover_letter_path(self):
        return self.pdf
    
    def get_resume_path(self):
        return self.resume_path