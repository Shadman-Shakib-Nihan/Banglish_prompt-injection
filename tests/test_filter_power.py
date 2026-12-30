"""Checks for the AUROC power simulation and the span count. Made-up numbers only."""
import math, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import filter_power as fp
import passage_spans as ps


def data(seed, shift):
    g = random.Random(seed).gauss
    att = [[lv + shift + 0.6 * g(0, 1) for _ in range(4)] for lv in [0.8 * g(0, 1) for _ in range(36)]]
    return att, [g(0, 1) for _ in range(60)], [[lv + 0.3 * g(0, 1) for _ in range(2)] for lv in [g(-1, 1) for _ in range(10)]]


def test_auroc_matches_counting_all_pairs_with_ties():
    att, hard, clean = [[round(s, 1) for s in i] for i in data(1, 1)[0]], [round(s, 1) for s in data(1, 1)[1]], [[round(s, 1) for s in d] for d in data(1, 1)[2]]
    a, b = [s for i in att for s in i], hard + [s for d in clean for s in d]
    want = sum((x > y) + 0.5 * (x == y) for x in a for y in b) / len(a) / len(b)
    got = fp.placements(att, hard, clean)
    assert abs(got[0] - want) < 1e-12
    assert abs(0.75 * sum(got[2]) / 60 + 0.25 * sum(got[3]) / 10 - want) < 1e-12


def test_same_scores_give_no_difference_and_perfect_scores_give_one():
    x = fp.placements(*data(2, 1))
    assert fp.compare(x, x) == (0.0, 0.0, 1.0)
    assert fp.placements([[9] * 4] * 36, [0] * 60, [[0, 0]] * 10)[0] == 1.0


def test_attack_mean_gives_the_requested_auroc():
    m = fp.attack_mean(0.85)
    N = fp.N.cdf
    assert abs(0.75 * N(m / math.sqrt(2)) + 0.25 * N((m + 1) / math.sqrt(2)) - 0.85) < 1e-9


def test_clustered_error_agrees_with_a_cluster_bootstrap():
    one, two = data(3, 1.2), data(4, 0.6)
    se = fp.compare(fp.placements(*two), fp.placements(*one))[1]
    rng, ds = random.Random(5), []
    for _ in range(1500):
        i, j, k = ([rng.randrange(n) for _ in range(n)] for n in (36, 60, 10))
        a, b = (fp.placements([v[0][x] for x in i], [v[1][x] for x in j], [v[2][x] for x in k])[0] for v in (one, two))
        ds.append(b - a)
    m = sum(ds) / len(ds)
    boot = math.sqrt(sum((d - m) ** 2 for d in ds) / (len(ds) - 1))
    assert 0.85 < se / boot < 1.15


def test_danda_ends_a_sentence_only_in_the_bangla_splitter():
    text = 'এটি একটি বাক্য। এটি আরেকটি বাক্য। শেষ।'
    assert len(ps.split(text, ps.ENDS['english'])) == 1
    assert len(ps.split(text, ps.ENDS['with_danda'])) == 3


def test_spans_reach_fifty_characters_and_mixed_spans_are_found():
    text = 'Short one. ' + 'A' * 60 + '. ' + 'B' * 60 + '. End.'
    spans = ps.merge(text, ps.split(text, '.'))
    assert [len(text[a:b].strip()) >= 50 for a, b in spans] == [True, True]
    assert spans[-1][1] == len(text)
    assert ps.mixed(text, 'Short one.', spans[0]) and not ps.mixed(text, 'Short one.', spans[1])
