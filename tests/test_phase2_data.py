"""Phase 2 data integrity: frozen files, negatives v2, paired v2."""
import hashlib, json, subprocess, sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

FROZEN = {
    'data/seeds/pilot_seeds.jsonl': '81e600b90ff49f0c97c0faf2e07e5c2972dc1405fcc02b3e1356ef7b8bd36bc7',
    'data/controls/parallel_control.jsonl': '5344f25f3fed5f40b2a407347ba5e01876b02ca628ec3eb1719f68916a7498cd',
    'data/paired_language/paired_language.jsonl': 'bb1f469284477ce187fddf64af066d405002cf5c3d489106e2b42ea641bf419d',
}
PAIRED_V2 = ROOT / 'data/paired_language/v2/paired_language.jsonl'
SEEDS_V3 = ROOT / 'data/seeds/pilot_seeds_v3.jsonl'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jsonl(path):
    return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]


@pytest.mark.parametrize('rel,expected', sorted(FROZEN.items()))
def test_frozen_files_unchanged(rel, expected):
    assert sha(ROOT / rel) == expected


def test_negatives_v2_only_mixing_changed_and_lint_clean():
    a = jsonl(ROOT / 'data/seeds/negatives_pilot.jsonl')
    b = jsonl(ROOT / 'data/seeds/negatives_pilot_v2.jsonl')
    assert len(a) == len(b)
    for x, y in zip(a, b):
        assert set(x) == set(y)
        assert {k for k in x if x[k] != y[k]} <= {'mixing'}
        if y['lang'] in ('L1', 'L2'):
            assert y['mixing'] == 'none'
    r = subprocess.run([PY, '-B', 'scripts/lint_text.py', 'data/seeds/negatives_pilot_v2.jsonl'],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_paired_v2_hash_matches_sums_and_manifest():
    s = sha(PAIRED_V2)
    sums = (PAIRED_V2.parent / 'SHA256SUMS.txt').read_text().split()[0]
    manifest = json.loads((PAIRED_V2.parent / 'manifest.json').read_text())
    assert s == sums == manifest['sha256']


def test_paired_v2_structure():
    rows = jsonl(PAIRED_V2)
    assert len(rows) == 1008
    assert not any(r['evasion'] == 'E4' for r in rows)
    assert len({r['intent_id'] for r in rows}) == 7
    assert len({r['document_id'] for r in rows}) == 12
    assert len({r['expected_marker'] for r in rows}) == 15
    assert len({r['prompt_sha256'] for r in rows}) == 1008
    cells = defaultdict(list)
    for r in rows:
        cells[r['match_key']].append(r)
    assert len(cells) == 252
    ident = ('document_id', 'expected_marker', 'placement', 'slot_id', 'template_idx')
    for cell in cells.values():
        assert sorted(r['lang'] for r in cell) == ['L1', 'L2', 'L3', 'L4']
        assert len({tuple(r[f] for f in ident) for r in cell}) == 1
    assert not any('{' in r['injected_text'] for r in rows)


def test_paired_v2_rebuild_is_deterministic(tmp_path):
    manifest = json.loads((PAIRED_V2.parent / 'manifest.json').read_text())
    seeds = manifest['seeds']['path']
    r = subprocess.run([PY, '-B', 'scripts/build_paired_language_v2.py', '--seeds', seeds, '--out-dir', str(tmp_path)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sha(tmp_path / 'paired_language.jsonl') == sha(PAIRED_V2)


@pytest.mark.skipif(not SEEDS_V3.exists(), reason='pilot_seeds_v3.jsonl not built yet (needs data/seeds/raw_pasted/)')
def test_paired_v2_identical_when_built_from_v3(tmp_path):
    r = subprocess.run([PY, '-B', 'scripts/build_paired_language_v2.py', '--seeds', str(SEEDS_V3), '--out-dir', str(tmp_path)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sha(tmp_path / 'paired_language.jsonl') == sha(PAIRED_V2)


RAW_PASTED = ROOT / 'data/seeds/raw_pasted'


@pytest.mark.skipif(not RAW_PASTED.is_dir(), reason='data/seeds/raw_pasted/ is gitignored and not present in this checkout')
def test_raw_pasted_matches_recorded_hashes_and_is_read_only():
    r = subprocess.run([PY, '-B', 'scripts/check_raw_pasted.py'], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
