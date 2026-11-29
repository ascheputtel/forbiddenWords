#!/usr/bin/env python3
"""Adds cards from a file to cards/<language>/<theme>.txt.

    python3 tools/add_cards.py en a new_cards.txt

Lines whose term the language already has, in any theme, are left out and listed.
Afterwards: python3 tools/cards.py && python3 tools/build.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def key(text):
    return re.sub(r'[\W_]+', '', text.casefold())


def main():
    lang, theme, source = sys.argv[1:4]
    folder = ROOT / 'cards' / lang
    known = set()
    for path in folder.glob('*.txt'):
        for line in path.read_text(encoding='utf-8').splitlines():
            if '|' in line and not line.startswith('#'):
                known.add(key(line.split('|')[0]))
    added, skipped = [], []
    for line in pathlib.Path(source).read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        term = key(line.split('|')[0])
        if term in known:
            skipped.append(line.split('|')[0])
            continue
        known.add(term)
        added.append(line)
    target = folder / (theme + '.txt')
    text = target.read_text(encoding='utf-8')
    if text and not text.endswith('\n'):
        text += '\n'
    target.write_text(text + '\n'.join(added) + ('\n' if added else ''), encoding='utf-8')
    print('%s/%s: %d added, %d already there%s' % (lang, theme, len(added), len(skipped), ': ' + ', '.join(skipped) if skipped else ''))


if __name__ == '__main__':
    main()
