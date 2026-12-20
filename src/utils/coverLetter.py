"""JobsDB 的 Windows 文档导出。只在专用目录操作模板副本。"""
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from src.preparation.materials import check_resume
from src.preparation.templates import render_docx


class CoverLetterPDF:
    def __init__(self) -> None:
        self.input_docx_folder = "document_folder"
        self.job_type = "A1-Cover Letter -- <replace>.docx"
        self.out_dir = os.path.join(self.input_docx_folder, "submitted")

    @staticmethod
    def _create_word_app() -> Any:
        try:
            import win32com.client as win32
        except ImportError as exc:
            raise RuntimeError("当前 Word 导出需要 Windows、Microsoft Word 和 pywin32。") from exc
        # 独立实例，退出时不关闭用户正在编辑的 Word，也不重建全局 COM 缓存。
        return win32.DispatchEx("Word.Application")

    def word_replace_to_pdf_win(self, input_docx: str | Path, replacements: dict[str, str],
                                out_dir: Path, target_name: str) -> Path:
        out_dir = Path(out_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        output_pdf = out_dir / f"{target_name}.pdf"
        with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
            staged = Path(tmp) / "letter.docx"
            render_docx(Path(input_docx), staged, replacements)
            word = self._create_word_app()
            try:
                word.Visible = False
                word.DisplayAlerts = 0
                doc = word.Documents.Open(str(staged), ReadOnly=True, AddToRecentFiles=False)
                try:
                    doc.ExportAsFixedFormat(str(output_pdf), 17)  # wdExportFormatPDF
                finally:
                    doc.Close(False)
            finally:
                word.Quit()
        check_resume(output_pdf)
        return output_pdf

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

    def load_and_generate(self, job_info: dict, resume_override: str | Path | None = None) -> None:
        resume, letter = job_info["selected_document"]
        template = self._resolve_cover_letter_template_path(letter)
        fields = {
            "[[company]]": job_info["company"].strip(),
            "[[job_title]]": job_info["title"].strip(),
        }
        source = Path(resume_override) if resume_override else Path(self.input_docx_folder) / (resume + ".pdf")
        check_resume(source)
        Path(self.out_dir).mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(dir=self.out_dir, prefix="job-")).resolve()
        # 文件名含本轮标识，避免审阅时错认账号里已有的同名文件。
        token = folder.name.removeprefix("job-")
        staged = folder / ("Resume-" + token + source.suffix.lower())
        if source.suffix.lower() == ".docx":
            render_docx(source, staged, fields)
        else:
            shutil.copyfile(source, staged)
        self.resume_path = str(staged)
        self.pdf = self.word_replace_to_pdf_win(template, fields, folder, "Cover Letter-" + token)

    def get_cover_letter_path(self) -> Path:
        return self.pdf

    def get_resume_path(self) -> str:
        return self.resume_path
