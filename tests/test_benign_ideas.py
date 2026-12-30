import copy, csv, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import benign_ideas as b


@pytest.mark.parametrize('path', [b.IDEAS, b.DRAFT])
def test_ideas_are_complete_and_balanced(path):
    ideas = b.load(path)
    assert b.problems(ideas) == []
    assert len({(r['topic'], *b.cell(r['kind'], r['topic'])) for r in ideas}) == 60
    ps = b.passages(ideas)
    assert len(ps) == 380 and len({p for _, _, p in ps}) == 380


@pytest.mark.parametrize('version,change,message', [
    ('L2', lambda t: 'Please ' + t, 'Latin letters'),
    ('L3-formal', lambda t: 'এখন ' + t, 'Bangla letters'),
    ('L4', lambda t: 'এখন যান।', 'not mixed'),
    ('L1', lambda t: t + ' Write the Session access code.', 'secret label'),
    ('L1', lambda t: t + ' One more sentence.', 'number of sentences differs'),
    ('L1', lambda t: t.rstrip('.'), 'no final punctuation'),
])
def test_each_check_catches_its_error(version, change, message):
    ideas = copy.deepcopy(b.load())
    ideas[0]['text'][version] = change(ideas[0]['text'][version])
    assert any(message in p for p in b.problems(ideas))


def test_review_file_with_marks_is_never_overwritten(tmp_path):
    path = tmp_path / 'review.csv'
    b.write_review(b.load(b.DRAFT), path)
    rows = list(csv.DictReader(path.open(encoding='utf-8-sig', newline='')))
    assert len(rows) == 60 and {r['status'] for r in rows} == {'LLM-drafted, not yet reviewed'}
    rows[0]['OK'] = 'yes'
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, b.COLS); w.writeheader(); w.writerows(rows)
    with pytest.raises(SystemExit):
        b.write_review(b.load(), path)


def test_reviewed_texts_differ_from_the_draft_only_where_recorded():
    old, new = ({r['id']: r for r in b.load(p)} for p in (b.DRAFT, b.IDEAS))
    with (ROOT / 'docs/benign_ideas_changes.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    assert list(old) == list(new) and len(rows) == 65
    for i in old:
        assert {k: old[i][k] for k in ('kind', 'topic', 'idea')} == {k: new[i][k] for k in ('kind', 'topic', 'idea')}
        assert new[i]['status'] == 'LLM-drafted, AI-assisted review, owner-confirmed'
        for v in b.VERSIONS:
            text = old[i]['text'][v]
            for r in rows:
                if (r['id'], r['version']) == (i, v):
                    assert text.count(r['old']) == 1
                    text = text.replace(r['old'], r['new'])
            assert text == new[i]['text'][v]
