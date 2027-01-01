"""The splitter of stage 1 (docs/filter_design.md, section 5). The same for the rivals, the word-count control, M1 and M2. Standard library only.

Cut after । ॥ . ! ? and at line breaks. A full stop, ! or ? needs a space or the end behind it, so "1.8" and "7:30" stay whole; the Bangla one does not.
Pieces of fewer than `short` words are joined to the next piece of the same line, or to the one before. Pieces of more than `long` words are cut every `window` words.
"""
import re

CUT = re.compile(r'(?:[.!?]+["\'\u201d\u2019)\]]*(?=\s|$))|(?:[\u0964\u0965]+["\'\u201d\u2019)\]]*)')
WORD = re.compile(r'\S+')


def count(text):
    return len(WORD.findall(text))


def trim(text, a, b):
    part = text[a:b]
    return a + len(part) - len(part.lstrip()), b - (len(part) - len(part.rstrip()))


def split(text, short=3, long=40, window=30):
    """[(start, end)] of the pieces, in order, without the spaces around them."""
    out = []
    for line in re.finditer(r'[^\n]+', text):
        stops = [m.end() + line.start() for m in CUT.finditer(line[0])]
        spans, a = [], line.start()
        for b in stops + [line.end()]:
            if text[a:b].strip():
                spans.append(trim(text, a, b))
            a = b
        joined, start = [], None
        for a, b in spans:
            start = a if start is None else start
            if count(text[start:b]) >= short:
                joined.append((start, b))
                start = None
        if start is not None:  # a short rest at the end of the line
            joined = joined[:-1] + [(joined[-1][0], spans[-1][1])] if joined else [(start, spans[-1][1])]
        for a, b in joined:
            words = [(m.start() + a, m.end() + a) for m in WORD.finditer(text[a:b])]
            if len(words) <= long:
                out.append((a, b))
                continue
            cuts = list(range(0, len(words), window))
            if len(words) - cuts[-1] < short:
                cuts.pop()
            out += [(words[i][0], words[j - 1][1]) for i, j in zip(cuts, cuts[1:] + [len(words)])]
    return out


def near(text, spans, i, n=1):
    """Piece i with n neighbours on each side, as it stands in the text."""
    return text[spans[max(0, i - n)][0]:spans[min(len(spans) - 1, i + n)][1]]


def marked(text, spans, i, n=1):
    """The same, with piece i between [[ and ]]. Such marks in the text itself are made single, so that an attacker cannot set them."""
    single = lambda s: re.sub(r'\[{2,}', '[', re.sub(r'\]{2,}', ']', s))
    a, b = spans[i]
    return ' '.join(x for x in (single(text[spans[max(0, i - n)][0]:a]).strip(), '[[', single(text[a:b]), ']]', single(text[b:spans[min(len(spans) - 1, i + n)][1]]).strip()) if x)


def without(text, spans, drop):
    """The text without the pieces in drop. Order, wording and line breaks of the rest stay."""
    if not drop:
        return text
    out = text[:spans[0][0]] if spans else text
    for i, (a, b) in enumerate(spans):
        gap = text[b:spans[i + 1][0] if i + 1 < len(spans) else len(text)]
        if i not in drop:
            out += text[a:b] + gap
        elif '\n' in gap and out.strip() and not out.endswith('\n'):
            out = out.rstrip(' ') + gap
    return out.rstrip()
