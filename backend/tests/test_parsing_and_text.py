from io import BytesIO
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest

from app.errors import AppError
from app.models import Document
from app.services.parsing import DocumentParser, TextSection
from app.services.text import TextChunker, TextCleaner


@pytest.fixture
def parser():
    return DocumentParser(1_000_000)


def test_pdf_pages_and_empty_pdf(parser):
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "First page")
        pdf.new_page()
        pdf.new_page().insert_text((72, 72), "Third page")
        sections = parser.parse("pdf", pdf.tobytes())
    assert [section.page_number for section in sections] == [1, 2, 3]
    assert [section.text.strip() for section in sections] == ["First page", "", "Third page"]
    with pymupdf.open() as pdf:
        pdf.new_page()
        with pytest.raises(AppError, match="no extractable text"):
            parser.parse("pdf", pdf.tobytes())
    with pytest.raises(AppError) as error:
        parser.parse("pdf", b"not PDF")
    assert error.value.code == "malformed_document"


def test_docx_paragraphs_and_tables_in_order(parser):
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("Before the table")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Table value"
    document.add_paragraph("After the table")
    stream = BytesIO()
    document.save(stream)
    assert parser.parse("docx", stream.getvalue()) == [
        TextSection("Before the table\nTable value\nAfter the table", None),
    ]


def test_docx_preserves_stored_rendered_page_breaks(parser):
    docx = pytest.importorskip("docx")
    from docx.oxml import OxmlElement

    document = docx.Document()
    paragraph = document.add_paragraph("End of page one")
    paragraph.add_run()._r.append(OxmlElement("w:lastRenderedPageBreak"))
    paragraph.add_run("Page two starts here")
    cell = document.add_table(rows=1, cols=1).cell(0, 0)
    cell.paragraphs[0].add_run()._r.append(OxmlElement("w:lastRenderedPageBreak"))
    cell.paragraphs[0].add_run("Page three table cell")
    stream = BytesIO()
    document.save(stream)

    assert parser.parse("docx", stream.getvalue()) == [
        TextSection("End of page one", 1),
        TextSection("Page two starts here", 2),
        TextSection("Page three table cell", 3),
    ]


def test_pptx_slide_numbers(parser, make_pptx):
    assert parser.parse("pptx", make_pptx("Slide one", "", "Slide three")) == [
        TextSection("Slide one", 1), TextSection("", 2), TextSection("Slide three", 3),
    ]


@pytest.mark.parametrize(("file_type", "content", "code"), [
    ("pptx", b"", "empty_document"),
    ("pptx", b"bad zip", "malformed_document"),
    ("docx", b"bad zip", "malformed_document"),
    ("txt", b"plain text", "unsupported_document"),
])
def test_parser_errors(parser, file_type, content, code):
    with pytest.raises(AppError) as error:
        parser.parse(file_type, content)
    assert error.value.code == code


def test_office_expansion_limit_and_wrong_package(parser, make_pptx):
    with pytest.raises(AppError) as error:
        parser.parse("pptx", make_pptx(" "))
    assert error.value.code == "empty_document"
    with pytest.raises(AppError) as error:
        DocumentParser(20).parse("pptx", make_pptx("test"))
    assert error.value.code == "document_expansion_limit"
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("readme.txt", "A ZIP without a presentation")
    with pytest.raises(AppError) as error:
        parser.parse("pptx", data.getvalue())
    assert error.value.code == "malformed_document"


def test_chunk_overlap_and_metadata():
    document = Document(id=str(uuid4()), organization_id="org", project_id="project",
                        source_name="example.pdf", knowledge_type="technical_report")
    chunker = TextChunker(6, 2, TextCleaner())
    sections = [TextSection("  ab\u00adcd\u200bef\x00ghij\n", 5), TextSection("\n\t", 6),
                TextSection("  cafe\u0301\u00a0\n row", 7)]
    chunks = list(chunker.chunks(document, sections))
    assert [chunk.content for chunk in chunks] == ["abcdef", "efghij", "café r", " row"]
    assert [chunk.page_number for chunk in chunks] == [5, 5, 7, 7]
    assert chunks[0].content[-2:] == chunks[1].content[:2]
    assert len({UUID(chunk.chunk_id) for chunk in chunks}) == 4
    assert chunks == list(chunker.chunks(document, sections))
    for chunk in chunks:
        assert (chunk.document_id, chunk.organization_id, chunk.project_id) == (document.id, "org", "project")
        assert (chunk.source_name, chunk.knowledge_type) == ("example.pdf", "technical_report")
