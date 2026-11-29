#!/usr/bin/env python3
"""Checks the cards in cards/*.txt and writes them into src/game.html.

One file per category, one card per line:

    Begriff|verboten1,verboten2,verboten3,verboten4,verboten5|ages

ages says which age groups know the term: k (children 8-11), j (teenagers 12-15),
y (young adults 16-25), e (adults from 26). Without ages the card suits everyone.
Lines that start with # are comments.

Run from anywhere:  python3 tools/cards.py   (then python3 tools/build.py)
Whether the microphone can recognise every word is checked by tools/test_logic.js.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATEGORIES = 'aifsneob'
AGE_ORDER = 'kjye'
BEGIN = '/* cards:begin, written by tools/cards.py from cards/*.txt */'
END = '/* cards:end */'

# Words nobody can avoid while explaining. As a forbidden word they would stop the game all the time.
TOO_COMMON = set('''nicht kein keine immer gerne viel viele alle alles nichts nach unter oben unten zwischen
weg erste andere weiter machen haben sein ding sache mensch menschen leute etwas ganz sehr mehr man gibt
beispiel begriff stark hundert sechs antwort ungefähr acht echt beste anfang'''.split())


def key(text):
    return re.sub(r'[^a-z0-9äöüß]+', ' ', text.lower()).strip()


def read_cards():
    cards, problems, seen = {}, [], {}
    for cat in CATEGORIES:
        path = ROOT / 'cards' / (cat + '.txt')
        cards[cat] = []
        for number, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            where = '%s.txt:%d %s' % (cat, number, line.split('|')[0])
            if re.search(r'[`\\$]', line):
                problems.append(where + ': the characters ` \\ $ are not allowed')
                continue
            parts = [part.strip() for part in line.split('|')]
            if len(parts) not in (2, 3) or not parts[0]:
                problems.append(where + ': expected Begriff|five words|ages')
                continue
            target, words = parts[0], [word.strip() for word in parts[1].split(',')]
            ages = parts[2] if len(parts) == 3 else AGE_ORDER
            if len(words) != 5 or not all(words):
                problems.append(where + ': needs exactly five forbidden words, has %d' % len(words))
            if len({key(word) for word in words}) != len(words):
                problems.append(where + ': a forbidden word is listed twice')
            if not ages or ''.join(a for a in AGE_ORDER if a in ages) != ages:
                problems.append(where + ': ages must be letters from "kjye" in this order, got "%s"' % ages)
            for word in words:
                if key(word) == key(target):
                    problems.append(where + ': the target is one of its forbidden words')
                if key(word) in TOO_COMMON:
                    problems.append(where + ': "%s" is too common for a forbidden word' % word)
            if key(target) in seen:
                problems.append(where + ': the target already exists in ' + seen[key(target)])
            seen[key(target)] = where
            cards[cat].append((target, words, ages))
    return cards, problems


def main():
    cards, problems = read_cards()
    for problem in problems:
        print('PROBLEM', problem)
    if problems:
        sys.exit('%d problems, src/game.html was not changed' % len(problems))

    blocks = []
    for cat in CATEGORIES:
        lines = ['|'.join([target, ','.join(words)] + ([ages] if ages != AGE_ORDER else []))
                 for target, words, ages in cards[cat]]
        blocks.append(cat + ':`' + '\n'.join(lines) + '`')
    generated = BEGIN + '\n  var RAW = {\n' + ',\n'.join(blocks) + '\n  };\n  ' + END

    path = ROOT / 'src/game.html'
    src = path.read_text(encoding='utf-8')
    start, stop = src.index(BEGIN), src.index(END) + len(END)
    path.write_text(src[:start] + generated + src[stop:], encoding='utf-8')

    total = sum(len(cards[cat]) for cat in CATEGORIES)
    print('cards', total, ' '.join('%s:%d' % (cat, len(cards[cat])) for cat in CATEGORIES))
    for group in AGE_ORDER:
        print('  knows', group, sum(1 for cat in CATEGORIES for card in cards[cat] if group in card[2]))


if __name__ == '__main__':
    main()
