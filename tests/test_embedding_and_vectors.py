from uuid import uuid4

import pytest

from app.schemas import Chunk
from app.services.embedding import EmbeddingService
from app.services.vectors import QdrantService


class FakeModel:
    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, texts, **options):
        assert options["normalize_embeddings"] is True
        return [[1, 0] if text == "alpha" else [0, 1] for text in texts]


def test_embedding_batch_and_dimension():
    service = EmbeddingService("local", 2, 2, model=FakeModel())
    assert service.embed(["alpha", "beta"]) == [[1.0, 0.0], [0.0, 1.0]]
    assert service.embed([]) == []
    with pytest.raises(ValueError, match="dimension"):
        EmbeddingService("local", 3, 2, model=FakeModel()).embed(["alpha"])


def test_local_sentence_transformer(tmp_path):
    pytest.importorskip("sentence_transformers")
    from tokenizers import Tokenizer, models, pre_tokenizers
    from transformers import BertConfig, BertModel, PreTrainedTokenizerFast

    words = {"[PAD]": 0, "[UNK]": 1, "alpha": 2, "beta": 3}
    tokenizer = Tokenizer(models.WordLevel(words, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    model_dir = tmp_path / "tiny-bert"
    config = BertConfig(vocab_size=len(words), hidden_size=8, num_hidden_layers=1,
                        num_attention_heads=2, intermediate_size=16)
    BertModel(config).save_pretrained(model_dir)
    PreTrainedTokenizerFast(tokenizer_object=tokenizer, unk_token="[UNK]", pad_token="[PAD]",
                             model_max_length=32).save_pretrained(model_dir)

    embeddings = EmbeddingService(str(model_dir), 8, 2)
    vectors = embeddings.embed(["alpha", "beta"])
    assert len(vectors) == 2
    assert vectors[0] != vectors[1]
    for vector in vectors:
        assert len(vector) == 8
        assert sum(value ** 2 for value in vector) == pytest.approx(1)


def test_qdrant_payload_filtering_pagination_and_replacement():
    qdrant = pytest.importorskip("qdrant_client")
    client = qdrant.QdrantClient(":memory:")
    service = QdrantService(client, "test_chunks", 2)
    document_id = str(uuid4())

    def chunk(org, project, document):
        return Chunk(chunk_id=str(uuid4()), document_id=document, organization_id=org, project_id=project,
                     content="A result", page_number=4, source_name="file.pdf", knowledge_type="technical_report")

    points = [chunk("a", "p", document_id), chunk("a", "p", document_id),
              chunk("a", "other", str(uuid4())), chunk("b", "p", str(uuid4()))]
    service.stage_chunks(points, [[1.0, 0.0]] * len(points))
    assert service.list_chunks("a", "p") == ([], None)
    for point in points:
        service.publish_document(point.organization_id, point.project_id, point.document_id)
    first, cursor = service.list_chunks("a", "p", limit=1)
    remaining, _ = service.list_chunks("a", "p", offset=cursor)
    assert {point.chunk_id for point in first + remaining} == {point.chunk_id for point in points[:2]}
    matches = service.search("a", "p", [1.0, 0.0], document_id=document_id)
    assert {match.chunk.chunk_id for match in matches} == {point.chunk_id for point in points[:2]}
    assert all(match.chunk.page_number == 4 for match in matches)
    service.delete_document("a", "p", document_id)
    assert service.list_chunks("a", "p") == ([], None)
    assert service.list_chunks("b", "p")[0] == [points[-1]]
    with pytest.raises(ValueError, match="dimension"):
        QdrantService(client, "test_chunks", 3).ensure_collection()
    client.close()
