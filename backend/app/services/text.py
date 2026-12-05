import re
import unicodedata
from collections.abc import Iterable, Iterator
from uuid import UUID, uuid5

from app.models import Document
from app.schemas import Chunk
from app.services.parsing import TextSection


class TextCleaner:
    def clean(self, text: str) -> str:
        normalized = unicodedata.normalize("NFC", text).replace("\u00ad", "").replace("\u200b", "")
        visible = "".join(
            " " if char.isspace() else char
            for char in normalized if char.isspace() or unicodedata.category(char) != "Cc"
        )
        return re.sub(r" +", " ", visible).strip()


class TextChunker:
    def __init__(self, chunk_size: int, chunk_overlap: int, cleaner: TextCleaner):
        if not 0 <= chunk_overlap < chunk_size:
            raise ValueError("chunk_overlap must be nonnegative and smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.cleaner = cleaner

    def chunks(self, document: Document, sections: Iterable[TextSection]) -> Iterator[Chunk]:
        namespace = UUID(document.id)
        step = self.chunk_size - self.chunk_overlap
        for section_index, section in enumerate(sections):
            text = self.cleaner.clean(section.text)
            for start in range(0, len(text), step):
                end = start + self.chunk_size
                yield Chunk(
                    chunk_id=str(uuid5(namespace, f"{section_index}:{start}")),
                    document_id=document.id,
                    organization_id=document.organization_id,
                    project_id=document.project_id,
                    content=text[start:end],
                    page_number=section.page_number,
                    source_name=document.source_name,
                    knowledge_type=document.knowledge_type,
                )
                if end >= len(text):
                    break
