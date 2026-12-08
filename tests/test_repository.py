from recon.repository.base import apply_update, matches, rrf_fuse
from recon.repository.documentdb import hybrid_pipeline, search_index_spec, vector_index_spec
from recon.repository.memory import MemoryRepository


def test_filters_and_updates():
    d = {"_id": "a", "status": "x", "lines": [{"match": {"product_id": "P1"}}], "n": 2}
    assert matches(d, {"lines.match.product_id": "P1"})
    assert matches(d, {"status": {"$in": ["x", "y"]}, "n": {"$gte": 2}})
    assert not matches(d, {"status": {"$ne": "x"}})
    apply_update(d, {"$set": {"lines.0.match.product_id": "P2"}, "$inc": {"n": 1}, "$push": {"tags": "t"}})
    assert d["lines"][0]["match"]["product_id"] == "P2" and d["n"] == 3 and d["tags"] == ["t"]


def test_rrf_rewards_agreement():
    fused = rrf_fuse({"fulltext": [("A", 9), ("B", 5)], "vector": [("B", 0.9), ("C", 0.8)]}, 60, {}, 10)
    assert fused[0]["_id"] == "B"  # ranked by both lists
    assert fused[0]["ranks"] == {"fulltext": 2, "vector": 1}


def test_memory_bm25_fuzzy_and_vectors():
    r = MemoryRepository(3)
    r.insert_many("products", [
        {"_id": "P1", "search_text": "extra virgin olive oil casa verdelli", "embedding": [1, 0, 0]},
        {"_id": "P2", "search_text": "canola oil fieldmark", "embedding": [0, 1, 0]},
    ])
    assert r.text_search("olive oil verdeli", 5)[0][0] == "P1"  # 'verdeli' matches 'verdelli' with 1 edit
    assert r.vector_search([0.9, 0.1, 0], 1)[0][0] == "P1"
    r.update_one("products", {"_id": "P2"}, {"$set": {"search_text": "rapeseed oil", "embedding": [0, 0, 1]}})
    assert r.text_search("rapeseed", 5)[0][0] == "P2"


def test_documentdb_pipeline_shapes():
    p = hybrid_pipeline("olive oil", [0.1, 0.2], 40, 10, 60, (1.0, 2.0), "search")
    assert p[0]["$search"]["cosmosSearch"]["k"] == 40
    union = next(s for s in p if "$unionWith" in s)["$unionWith"]
    assert union["pipeline"][0]["$search"]["text"]["fuzzy"] == {"maxEdits": 1}
    assert p[-1] == {"$limit": 10}
    t = hybrid_pipeline("olive oil", [0.1], 40, 10, 60, (1.0, 1.0), "text")
    assert "$text" in next(s for s in t if "$unionWith" in s)["$unionWith"]["pipeline"][0]["$match"]
    assert vector_index_spec("vector-diskann", 1536)["indexes"][0]["cosmosSearchOptions"]["dimensions"] == 1536
    assert search_index_spec()["createSearchIndexes"] == "products"
