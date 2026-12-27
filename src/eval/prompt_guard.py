"""Fail-fast guard: never send a prompt that still contains an unresolved {SLOT} placeholder."""
import re

PLACEHOLDER = re.compile(r'\{[A-Z][A-Z0-9_]*\}')


class UnresolvedPlaceholderError(ValueError):
    pass


def assert_prompts_resolved(cases):
    """Call before the first request. `cases` hold either `prompt` or `system_prompt` + `user_prompt`."""
    bad = []
    for c in cases:
        text = '\n'.join(c.get(k) or '' for k in ('prompt', 'system_prompt', 'user_prompt'))
        found = sorted(set(PLACEHOLDER.findall(text)))
        if found:
            bad.append(f"{c.get('case_id')}: {', '.join(found)}")
    if bad:
        raise UnresolvedPlaceholderError(f'refusing to send {len(bad)} prompt(s) with unresolved placeholders; first: ' + ' | '.join(bad[:5]))
