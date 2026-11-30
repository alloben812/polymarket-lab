from latency.tape_sweep.interim import select_prefix


def test_first_partial_rank_excludes_even_finished_higher_ranks():
    sample = [
        {"fam": family, "rank": rank, "cid": (family, rank)}
        for rank in range(1, 4)
        for family in ("a", "b")
    ]
    closed = {m["cid"] for m in sample} - {("a", 2)}
    assert select_prefix(sample, closed) == sample[:2]
    assert select_prefix(sample, closed - {("b", 1)}) == []
    assert select_prefix(sample, {m["cid"] for m in sample}) == sample
