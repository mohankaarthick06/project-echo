from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from zipfile import ZipFile

from app.errors import AppError


SUPPORTED_TYPES = frozenset({"pdf", "docx", "pptx"})


@dataclass(frozen=True)
class TextSection:
    text: str
    page_number: int | None


class DocumentParser:
    def __init__(self, max_office_uncompressed_bytes: int):
        self.max_office_uncompressed_bytes = max_office_uncompressed_bytes

    def parse(self, file_type: str, content: bytes) -> list[TextSection]:
        if file_type not in SUPPORTED_TYPES:
            raise AppError(415, "unsupported_document", "Supported files are PDF, DOCX and PPTX.")
        if not content:
            raise AppError(422, "empty_document", "The document is empty.")

        try:
            if file_type == "pdf":
                sections = self._pdf(content)
            else:
                with ZipFile(BytesIO(content)) as package:
                    if sum(entry.file_size for entry in package.infolist()) > self.max_office_uncompressed_bytes:
                        raise AppError(413, "document_expansion_limit", "The expanded Office file is too large.")
                sections = self._docx(content) if file_type == "docx" else self._pptx(content)
        except (AppError, ImportError, MemoryError):
            raise
        except Exception as exc:
            raise AppError(422, "malformed_document", "The document could not be read as its declared file type.") from exc

        if not any(section.text.strip() for section in sections):
            raise AppError(422, "empty_document", "The document contains no extractable text.")
        return sections

    @staticmethod
    def _pdf(content: bytes) -> list[TextSection]:
        import pymupdf

        with pymupdf.open(stream=content, filetype="pdf") as document:
            if not document.is_pdf:
                raise AppError(422, "malformed_document", "The file is not a PDF.")
            if document.needs_pass:
                raise AppError(422, "encrypted_document", "Password-protected PDFs are unsupported.")
            return [TextSection(page.get_text(sort=True), page.number + 1) for page in document]

    @staticmethod
    def _docx(content: bytes) -> list[TextSection]:
        from docx import Document
        from docx.text.hyperlink import Hyperlink
        from docx.text.pagebreak import RenderedPageBreak
        from docx.text.paragraph import Paragraph

        def block_text(container) -> Iterator[str | RenderedPageBreak]:
            for block in container.iter_inner_content():
                if isinstance(block, Paragraph):
                    for item in block.iter_inner_content():
                        runs = item.runs if isinstance(item, Hyperlink) else [item]
                        for run in runs:
                            for part in run.iter_inner_content():
                                if isinstance(part, (str, RenderedPageBreak)):
                                    yield part
                    yield "\n"
                else:
                    seen = set()
                    for row in block.rows:
                        for cell in row.cells:
                            if cell._tc not in seen:
                                seen.add(cell._tc)
                                yield from block_text(cell)

        pages: list[str] = []
        fragments: list[str] = []
        for part in block_text(Document(BytesIO(content))):
            if isinstance(part, RenderedPageBreak):
                pages.append("".join(fragments).rstrip("\n"))
                fragments.clear()
            else:
                fragments.append(part)
        last_page = "".join(fragments).rstrip("\n")
        if not pages:
            return [TextSection(last_page, None)]
        pages.append(last_page)
        return [TextSection(text, number) for number, text in enumerate(pages, start=1)]

    @staticmethod
    def _pptx(content: bytes) -> list[TextSection]:
        from pptx import Presentation
        from pptx.shapes.group import GroupShape

        def shape_text(shapes):
            for shape in shapes:
                if isinstance(shape, GroupShape):
                    yield from shape_text(shape.shapes)
                elif shape.has_text_frame:
                    yield shape.text_frame.text
                elif shape.has_table:
                    for cell in shape.table.iter_cells():
                        if not cell.is_spanned:
                            yield cell.text

        presentation = Presentation(BytesIO(content))
        return [TextSection("\n".join(shape_text(slide.shapes)), number)
                for number, slide in enumerate(presentation.slides, start=1)]
