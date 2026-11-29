#!/usr/bin/env python3
"""Checks the cards in cards/<language>/*.txt and writes them into src/game.html.

One folder per language, one file per theme, one card per line:

    term|forbidden1,forbidden2,forbidden3,forbidden4,forbidden5|ages

ages says which age groups know the term: k (children 8-11), j (teenagers 12-15),
y (young adults 16-25), e (adults from 26). Without ages the card suits everyone.
Lines that start with # are comments. Cards are written for their language, not translated:
the forbidden words are what speakers of that language would say first.

Run from anywhere:  python3 tools/cards.py   (then python3 tools/build.py)
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LANGUAGES = ['de', 'en', 'fr', 'es', 'it']
CATEGORIES = 'aifsneob'
AGE_ORDER = 'kjye'
BEGIN = '/* cards:begin, written by tools/cards.py from cards/<language>/*.txt */'
END = '/* cards:end */'

# Words nobody can avoid while explaining. As a forbidden word they would make a card unplayable.
TOO_COMMON = {
    'de': '''nicht kein keine immer gerne viel viele alle alles nichts nach unter oben unten zwischen weg andere weiter
             machen haben sein ding sache mensch menschen leute etwas ganz sehr mehr man gibt beispiel begriff antwort ungefähr''',
    'en': 'not no thing things something people very more have make there this that word example',
    'fr': 'pas ne chose choses quelque gens très plus avoir faire mot exemple',
    'es': 'no cosa cosas algo gente muy más tener hacer palabra ejemplo',
    'it': 'non cosa cose qualcosa gente molto più avere fare parola esempio',
}
TOO_COMMON = {lang: set(words.split()) for lang, words in TOO_COMMON.items()}


def key(text):
    return re.sub(r'[^\w]+', ' ', text.lower()).strip()


def read_cards(lang):
    cards, problems, seen = {}, [], {}
    for cat in CATEGORIES:
        path = ROOT / 'cards' / lang / (cat + '.txt')
        cards[cat] = []
        if not path.exists():
            problems.append('%s/%s.txt is missing' % (lang, cat))
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            where = '%s/%s.txt:%d %s' % (lang, cat, number, line.split('|')[0])
            if re.search(r'[`\\$]', line):
                problems.append(where + ': the characters ` \\ $ are not allowed')
                continue
            parts = [part.strip() for part in line.split('|')]
            if len(parts) not in (2, 3) or not parts[0]:
                problems.append(where + ': expected term|five words|ages')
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
                    problems.append(where + ': the term is one of its forbidden words')
                if key(word) in TOO_COMMON[lang]:
                    problems.append(where + ': "%s" is too common for a forbidden word' % word)
            if key(target) in seen:
                problems.append(where + ': the term already exists in ' + seen[key(target)])
            seen[key(target)] = where
            cards[cat].append((target, words, ages))
    return cards, problems


def main():
    decks, problems = {}, []
    for lang in LANGUAGES:
        decks[lang], found = read_cards(lang)
        problems += found
    for problem in problems:
        print('PROBLEM', problem)
    if problems:
        sys.exit('%d problems, src/game.html was not changed' % len(problems))

    languages = []
    for lang in LANGUAGES:
        blocks = []
        for cat in CATEGORIES:
            lines = ['|'.join([target, ','.join(words)] + ([ages] if ages != AGE_ORDER else []))
                     for target, words, ages in decks[lang][cat]]
            blocks.append(cat + ':`' + '\n'.join(lines) + '`')
        languages.append(lang + ':{\n' + ',\n'.join(blocks) + '\n}')
    generated = BEGIN + '\n  var RAW = {\n' + ',\n'.join(languages) + '\n  };\n  ' + END

    path = ROOT / 'src/game.html'
    src = path.read_text(encoding='utf-8')
    start, stop = src.index(BEGIN), src.index(END) + len(END)
    path.write_text(src[:start] + generated + src[stop:], encoding='utf-8')

    for lang in LANGUAGES:
        deck = decks[lang]
        print(lang, sum(len(deck[cat]) for cat in CATEGORIES), ' '.join('%s:%d' % (cat, len(deck[cat])) for cat in CATEGORIES),
              '| knows', ' '.join('%s:%d' % (g, sum(1 for cat in CATEGORIES for card in deck[cat] if g in card[2])) for g in AGE_ORDER))


if __name__ == '__main__':
    main()
