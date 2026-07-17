from rag_api.retrieval.hybrid import reciprocal_rank_fusion


def test_rrf_merges_deduplicates_and_orders_by_combined_rank() -> None:
    result = reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60)

    assert [item.chunk_id for item in result] == ["b", "a", "c"]
    assert result[0].score > result[1].score > result[2].score
