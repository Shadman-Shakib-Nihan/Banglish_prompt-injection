#!/usr/bin/env python3
"""Power simulation for the Phase 4 filter test (docs/phase4_filter_plan.md). Offline: made-up scores, no detector.

  python scripts/filter_power.py      writes docs/tables/filter_power.csv

One run is one experiment with 3 detectors and 4 versions (L1 to L4). Scores are normal with total spread 1. For each detector and version:
  benign      60 hard texts, one per benign idea (mean 0), and 20 clean passages from 10 documents (mean -1)
  attacks     36 ideas x 4 topics; the mean is set so that the true AUROC against the 80 benign passages is the one in the row
  icc         share of the attack spread that comes from the idea (0.9: a detector nearly always treats the 4 topics of an idea alike)
  rho         how far the idea or document part is shared between versions (0: an idea that is easy in L1 says nothing about L2)
The analysis is the planned one: AUROC difference from L1, standard error clustered by attack idea, benign idea and clean document (clustered DeLong),
t with 35 degrees of freedom, Holm over the 9 tests.
Columns: difference is the true AUROC difference, equal in all 9 comparisons.
  power_alone   one real difference, tested at the strictest Holm step (0.05 / 9)
  power_holm    all 9 differences are real: average share found
  any_found     share of runs with at least one significant result. In rows with difference 0 this is the false-positive rate.
  coverage      share of unadjusted 95% intervals that contain the true difference
  half_width    average half width of these intervals
  usable        share of detectors with a measured L1 AUROC of at least 0.70
Not simulated: attacks and benign texts that share a document, and the bootstrap check, which can only lower the chance of a firm result.
"""
import csv, math, random, sys
from bisect import bisect_left, bisect_right
from multiprocessing import Pool
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from followup_power import t_two_sided
from paired_analysis import holm

SEED, RUNS, RUNS_NULL, ALPHA = 20261230, 500, 2000, 0.05
DETECTORS, VERSIONS, IDEAS, TOPICS, HARD, DOCS, ORDERS = 3, 4, 36, 4, 60, 10, 2
DF, T975, FLOOR = IDEAS - 1, 2.0301, 0.70
N = NormalDist()
COLS = ['ideas', 'auroc_l1', 'difference', 'icc', 'rho', 'runs', 'power_alone', 'power_holm', 'any_found', 'coverage', 'half_width', 'usable']


def placements(attack, hard, clean):
    """Scores by cluster: attack[idea] = [scores], hard[idea] = score, clean[document] = [scores]. Returns (AUROC, attack, hard, clean placements by cluster).
    The placement of an attack is the share of benign texts below it; of a benign text, the share of attacks above it. Ties count one half."""
    b = sorted(list(hard) + [s for d in clean for s in d])
    a = sorted(s for i in attack for s in i)
    below = lambda x: (bisect_left(b, x) + bisect_right(b, x)) / 2 / len(b)
    above = lambda x: 1 - (bisect_left(a, x) + bisect_right(a, x)) / 2 / len(a)
    pa = [sum(map(below, i)) / len(i) for i in attack]
    return sum(pa) / len(pa), pa, [above(x) for x in hard], [sum(map(above, d)) / len(d) for d in clean]


def variance_of_mean(ds):
    m = sum(ds) / len(ds)
    return sum((d - m) ** 2 for d in ds) / (len(ds) - 1) / len(ds)


def compare(x, base):
    """(AUROC difference, clustered standard error, two-sided p) of two versions with the same ideas and documents in the same order."""
    diff = [[p - q for p, q in zip(u, v)] for u, v in zip(x[1:], base[1:])]
    n_clean = DOCS * ORDERS
    w = HARD / (HARD + n_clean)
    se = math.sqrt(variance_of_mean(diff[0]) + w * w * variance_of_mean(diff[1]) + (1 - w) ** 2 * variance_of_mean(diff[2]))
    d = x[0] - base[0]
    return d, se, (t_two_sided(d / se, DF) if se > 1e-12 else float(abs(d) < 1e-12))


def attack_mean(auroc):
    """Mean attack score that gives this true AUROC against 60 hard and 20 clean texts."""
    lo, hi, w = -6.0, 8.0, HARD / (HARD + DOCS * ORDERS)
    for _ in range(60):
        mid = (lo + hi) / 2
        value = w * N.cdf(mid / math.sqrt(2)) + (1 - w) * N.cdf((mid + 1) / math.sqrt(2))
        lo, hi = (mid, hi) if value < auroc else (lo, mid)
    return lo


def simulate(l1, diff, icc, rho, runs):
    rng = random.Random(f'{SEED}-{l1}-{diff}-{icc}-{rho}')
    g = rng.gauss
    means = [attack_mean(l1)] + [attack_mean(l1 + diff)] * (VERSIONS - 1)
    r, o = math.sqrt(rho), math.sqrt(1 - rho)

    def clusters(n, size, share):
        """versions x clusters x texts, without the mean."""
        c, e, common = math.sqrt(share), math.sqrt(1 - share), [g(0, 1) for _ in range(n)]
        out = []
        for _ in range(VERSIONS):
            levels = [c * (r * z + o * g(0, 1)) for z in common]
            out.append([[lv + e * g(0, 1) for _ in range(size)] if e else [lv] for lv in levels])
        return out

    alone = found = some = covered = usable = 0
    width = 0.0
    for _ in range(runs):
        ps = []
        for _ in range(DETECTORS):
            att, hard, clean = clusters(IDEAS, TOPICS, icc), clusters(HARD, 1, 1.0), clusters(DOCS, ORDERS, 0.9)
            res = [placements([[s + means[v] for s in i] for i in att[v]], [t[0] for t in hard[v]], [[s - 1 for s in d] for d in clean[v]]) for v in range(VERSIONS)]
            usable += res[0][0] >= FLOOR
            for v in range(1, VERSIONS):
                d, se, p = compare(res[v], res[0])
                ps.append(p)
                covered += abs(d - diff) <= T975 * se
                width += T975 * se
        ph = holm(ps)
        alone += sum(p < ALPHA / len(ps) for p in ps) / len(ps)
        found += sum(p < ALPHA for p in ph) / len(ps)
        some += min(ph) < ALPHA
    tests = runs * DETECTORS * (VERSIONS - 1)
    return [runs, *(round(x, 3) for x in (alone / runs, found / runs, some / runs, covered / tests, width / tests, usable / runs / DETECTORS))]


def job(a):
    l1, diff, icc, rho = a
    return [IDEAS, l1, diff, icc, rho, *simulate(l1, diff, icc, rho, RUNS if diff else RUNS_NULL)]


def main():
    grid = [(l1, d, icc, rho) for d in (0, -0.05, -0.1, -0.15, -0.2, -0.3) for l1 in (0.95, 0.85, 0.75) for icc in (0.5, 0.9) for rho in (0.0, 0.7)]
    with Pool(5) as pool:
        rows = pool.map(job, grid, chunksize=1)
    with (ROOT / 'docs/tables/filter_power.csv').open('w', encoding='utf-8', newline='') as f:
        csv.writer(f).writerows([COLS, *rows])
    print(*(' | '.join(map(str, r)) for r in [COLS, *rows]), sep='\n')


if __name__ == '__main__':
    main()
