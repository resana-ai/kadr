import math

import pytest

from kadr_platform.providers.embeddings import HASH_MODEL, HashingEmbedder, cosine, hash_vector
from kadr_platform.services import vectors


def test_hash_vectors_are_deterministic_unit_length_and_lexically_meaningful() -> None:
    first = hash_vector("کارت پارکینگ را از پذیرش بگیرید")
    assert first == hash_vector("کارت پارکینگ را از پذیرش بگیرید")
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0, rel_tol=1e-9)
    near = cosine(hash_vector("کارت پارکینگ"), first)
    far = cosine(hash_vector("laptop and email account"), first)
    assert near > far
    assert hash_vector("می‌توانم") == hash_vector("میتوانم")
    assert hash_vector("") == [0.0] * len(first)


@pytest.mark.anyio
async def test_hashing_embedder_names_its_model() -> None:
    model, out = await HashingEmbedder().embed(["a b", "c d"])
    assert model == HASH_MODEL
    assert len(out) == 2


def test_chunks_keep_paragraphs_and_split_long_text_with_overlap() -> None:
    assert vectors.chunks("one\n\ntwo") == ["one\n\ntwo"]
    long = " ".join(f"word{i}" for i in range(600))
    pieces = vectors.chunks(long)
    assert len(pieces) > 1
    assert all(len(p) <= vectors.CHUNK_CHARS for p in pieces)
    assert pieces[0].split()[-1] in pieces[1]
    assert vectors.chunks("   \n\n  ") == []
    assert len(vectors.chunks("x " * 200_000)) == vectors.MAX_CHUNKS


def test_collection_names_are_checked() -> None:
    assert vectors.check_collection("handbook.fa") == "handbook.fa"
    with pytest.raises(Exception, match="collection"):
        vectors.check_collection("Hand Book")
