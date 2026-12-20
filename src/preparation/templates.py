"""V1 只替换明确的字段。保留文字周围的格式、图片、表格和链接。"""
import re
from pathlib import Path
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from lxml.etree import _Element

TOKEN = re.compile(r"\[\[[^\[\]]+\]\]")
SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def replace_paragraph(paragraph: _Element, fields: dict[str, str]) -> None:
    # Word 可以把一个关键词拆成多个 w:t 文本节点。只写命中的片段，保留 run 样式。
    nodes = [t for t in paragraph.iter(qn("w:t"))
             if next(t.iterancestors(qn("w:p"))) is paragraph and t.text]
    text = "".join(t.text for t in nodes)
    offsets = []
    offset = 0
    for node in nodes:
        offsets.append(offset)
        offset += len(node.text)
    # 从右向左处理，后面的替换不改变前面关键词的原始位置。
    for match in reversed(list(TOKEN.finditer(text))):
        key = match.group()
        if key not in fields or not fields[key].strip():
            raise ValueError(f"模板字段缺少值或不受支持：{key}")
        for start, node in zip(offsets, nodes):
            left, right = match.start() - start, match.end() - start
            if right <= 0 or left >= len(node.text or ""):
                continue
            current = node.text or ""
            prefix = current[:left] + fields[key] if left >= 0 else ""
            node.text = prefix + current[right:]
            node.set(SPACE, "preserve")


def render_docx(source: Path, target: Path, fields: dict[str, str]) -> None:
    if source.suffix.lower() != ".docx" or target.resolve() == source.resolve():
        raise ValueError("请选择 DOCX 模板，并使用不同的输出文件")
    try:
        doc = Document(source)
    except (BadZipFile, PackageNotFoundError, KeyError) as exc:
        raise ValueError(f"无法读取 DOCX 模板 {source.name}") from exc
    for part in doc.part.package.parts:
        if part is doc.part or part.partname.startswith(("/word/header", "/word/footer")):
            for paragraph in part.element.iter(qn("w:p")):
                replace_paragraph(paragraph, fields)
    doc.save(target)
