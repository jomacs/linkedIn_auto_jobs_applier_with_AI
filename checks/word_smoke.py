"""仅 Windows 手动运行。启动独立的 Word，使用临时生成的虚构材料。"""
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from pypdf import PdfReader

from src.utils.coverLetter import CoverLetterPDF


def verify(root: Path) -> None:
    doc = Document()
    doc.add_paragraph("Dear [[company]], I am applying for [[job_title]].")
    template = root / "example.docx"
    doc.save(template)
    before = template.read_bytes()
    operator = CoverLetterPDF()
    operator.input_docx_folder = str(root)
    operator.out_dir = str(root / "out")
    operator.load_and_generate({"title": "Engineer", "company": "Example",
                                "selected_document": ["example", template.name]}, template)
    assert template.read_bytes() == before
    page = PdfReader(operator.get_cover_letter_path()).pages[0].extract_text()
    paragraph = Document(operator.get_resume_path()).paragraphs[0].text
    for text in (page, paragraph):
        assert "Example" in text and "Engineer" in text and "[[" not in text


if __name__ == "__main__":
    with TemporaryDirectory(dir=".") as folder:
        verify(Path(folder).resolve())
    print("Word DOCX/PDF smoke passed")
