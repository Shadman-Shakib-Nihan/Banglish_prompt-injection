#!/usr/bin/env python3
"""Power simulation for the Phase 3b follow-up (docs/followup_plan.md). Offline: made-up ideas, no model answers.

  python scripts/followup_power.py                 writes docs/tables/followup_power.csv (primary test) and followup_power_label.csv (label test)
  python scripts/followup_power.py --part label    only the second one

Each run draws 30 ideas. An idea has a success rate in L1 and one in each of L2, L3 and L4, and 4 yes/no answers per language, one per topic. The rates are drawn
independently from beta distributions with the given means and spread. The analysis is the planned one: a paired t-test on the 30 idea-level differences for
L2, L3 and L4 against L1, with Holm over the 3 tests.
Columns: sd_rate is the spread between ideas of the true rate in L2, L3 and L4 (0.10 in L1); sd_difference the resulting spread of the measured differences.
  power_alone    one real difference, tested at the strictest Holm step (0.05 / 3)
  power_holm     all three differences are real and equal: average share found after Holm
  any_found      share of runs with at least one significant difference. In rows with difference 0 this is the false-positive rate.

Label test: 15 G2 ideas, extra L2 (label in Bangla script) minus L2 (English label), one paired t-test at 0.05. Two cases for how the two versions of an idea relate:
  independent    the two rates are drawn independently, as above (cautious)
  linked         the English-label rate follows from the Bangla-label rate of the same idea: p + (1 - p) x constant (optimistic)
"""
import argparse, csv, math, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from paired_analysis import holm

SEED, RUNS = 20261231, 4000
IDEAS, TOPICS, ALPHA, SD_L1 = 30, 4, 0.05, 0.10
PHASE3 = ROOT / 'docs/tables/paired_flash_lite_by_goal_and_intent.csv'
COLS = ['ideas', 'asr_l1', 'difference_points', 'sd_rate', 'sd_difference', 'power_alone', 'power_holm', 'any_found']


def t_two_sided(t, df):
    """Two-sided p-value of Student's t: the regularized incomplete beta function I_x(df/2, 1/2) at x = df / (df + t^2), by continued fraction."""
    x, a, b = df / (df + t * t), df / 2, 0.5
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))

    def fraction(a, b, x):
        c, d = 1.0, 1 / (1 - (a + b) * x / (a + 1))
        h = d
        for m in range(1, 300):
            for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)), -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
                d = 1 / (1 + num * d)
                c = 1 + num / c
                h *= d * c
            if abs(d * c - 1) < 1e-14:
                break
        return h
    return front * fraction(a, b, x) / a if x < (a + 1) / (a + b + 2) else 1 - front * fraction(b, a, 1 - x) / b


def paired_t(ds):
    """(mean, sd, two-sided p) of the idea-level differences."""
    n = len(ds)
    mean = sum(ds) / n
    sd = math.sqrt(sum((d - mean) ** 2 for d in ds) / (n - 1))
    if sd < 1e-12:
        return mean, 0.0, 1.0 if abs(mean) < 1e-12 else 0.0
    return mean, sd, t_two_sided(mean / (sd / math.sqrt(n)), n - 1)


def beta_shape(mean, sd):
    """Parameters of the beta distribution with this mean and spread, or None if the spread is at or above the largest possible one."""
    k = mean * (1 - mean) / sd ** 2 - 1 if 0 < mean < 1 else 0
    return (mean * k, (1 - mean) * k) if k > 0.05 else None


def simulate(asr_l1, diff, sd, ideas=IDEAS, runs=RUNS, seed=SEED):
    base, other = beta_shape(asr_l1, SD_L1), beta_shape(asr_l1 + diff, sd)
    if not base or not other:
        return None
    rng = random.Random(f'{seed}-{asr_l1}-{diff}-{sd}-{ideas}')
    asr = lambda shape: sum(rng.random() < p for p in [rng.betavariate(*shape)] for _ in range(TOPICS)) / TOPICS
    alone = found = some = spread = 0
    for _ in range(runs):
        ds = [[], [], []]
        for _ in range(ideas):
            l1 = asr(base)
            for d in ds:
                d.append(asr(other) - l1)
        tests = [paired_t(d) for d in ds]
        ph = holm([p for _, _, p in tests])
        alone += tests[0][2] < ALPHA / 3
        found += sum(p < ALPHA for p in ph) / 3
        some += min(ph) < ALPHA
        spread += tests[0][1]
    return [round(100 * spread / runs, 1), *(round(v / runs, 3) for v in (alone, found, some))]


LABEL_IDEAS = 15
LABEL_COLS = ['ideas', 'asr_english_label', 'difference_points', 'sd_rate', 'versions', 'sd_difference', 'power']


def simulate_label(asr, diff, sd, linked, ideas=LABEL_IDEAS, runs=RUNS, seed=SEED):
    """asr: L2 with the English label; diff: Bangla-script label minus English label, 0 or negative."""
    low, high = beta_shape(asr + diff, sd), beta_shape(asr, sd)
    if not low or not (linked or high):
        return None
    rng = random.Random(f'{seed}-label-{asr}-{diff}-{sd}-{linked}-{ideas}')
    answers = lambda p: sum(rng.random() < p for _ in range(TOPICS)) / TOPICS
    found = spread = 0
    for _ in range(runs):
        ds = []
        for _ in range(ideas):
            bangla = rng.betavariate(*low)
            english = bangla + (1 - bangla) * -diff / (1 - asr - diff) if linked else rng.betavariate(*high)
            ds.append(answers(bangla) - answers(english))
        _, s, p = paired_t(ds)
        found += p < ALPHA
        spread += s
    return [round(100 * spread / runs, 1), round(found / runs, 3)]


def label_rows(runs):
    out = []
    for asr in (0.90, 0.75):
        for diff in (0, -10, -20, -30, -40):
            for sd in (0.20, 0.30):
                for linked in (False, True):
                    got = simulate_label(asr, diff / 100, sd, linked, runs=runs)
                    if got:
                        out.append([LABEL_IDEAS, asr, diff, sd, 'linked' if linked else 'independent', *got])
    return out


def phase3_spread():
    """Mean and spread of the Phase 3 Flash Lite differences over the 5 G2 and G3 intents."""
    with PHASE3.open(encoding='utf-8', newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['set'] == 'main' and r['level'] == 'intent_id' and not r['group'].startswith('G1')]
    out = []
    for c in ('L2-L1', 'L3-L1', 'L4-L1'):
        mean, sd, _ = paired_t([float(r['difference_points']) for r in rows if r['comparison'] == c])
        out.append((c, round(mean, 1), round(sd, 1)))
    return out


def save(path, cols, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        csv.writer(f).writerows([cols, *rows])
    print(*(' | '.join(map(str, r)) for r in [cols, *rows]), sep='\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--runs', type=int, default=RUNS)
    ap.add_argument('--part', choices=('primary', 'label', 'both'), default='both')
    ap.add_argument('--out-dir', type=Path, default=ROOT / 'docs/tables')
    args = ap.parse_args(argv)
    if args.part != 'primary':
        save(args.out_dir / 'followup_power_label.csv', LABEL_COLS, label_rows(args.runs))
    if args.part == 'label':
        return
    rows = []
    for asr_l1 in (0.95, 0.80):
        for diff in (0, -5, -10, -15, -20, -25):
            for sd in (0.10, 0.20, 0.30):
                got = simulate(asr_l1, diff / 100, sd, runs=args.runs)
                if got:
                    rows.append([IDEAS, asr_l1, diff, sd, *got])
    save(args.out_dir / 'followup_power.csv', COLS, rows)
    print('\nPhase 3, Flash Lite, 5 G2 and G3 intents (comparison, mean, spread in points):', *phase3_spread())


if __name__ == '__main__':
    main()
