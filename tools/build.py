#!/usr/bin/env python3
"""Builds the two deliverables from src/game.html.

  web/index.html                       standalone page for any HTTPS host
  ios/VerboteneWoerter/Web/game.html   bundled copy for the iOS app (offline, system fonts)

Run from anywhere:  python3 tools/build.py
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESET = (':root{color-scheme:light;padding:env(safe-area-inset-top,0px) 0 env(safe-area-inset-bottom,0px)}'
         'body{margin:0;font:14px system-ui,sans-serif}img{max-width:100%}[hidden]{display:none!important}')

src = (ROOT / 'src/game.html').read_text(encoding='utf-8')
head, body = src.split('<!--/head-->', 1)
page = ('<!doctype html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
        '<style>' + RESET + '</style>\n' + head.strip() + '\n</head>\n<body>\n' + body.strip() + '\n</body>\n</html>\n')
(ROOT / 'web/index.html').write_text(page, encoding='utf-8')

# The app must work offline: the headline font is bundled (Web/fonts, SIL Open Font License),
# the text font is one that ships with iOS, and there is no pinch zoom.
FONTS = [('BarlowCondensed-SemiBold', 'normal', 600),
         ('BarlowCondensed-BoldItalic', 'italic', 700),
         ('BarlowCondensed-ExtraBoldItalic', 'italic', 800)]
faces = ''.join('@font-face{font-family:"Barlow Condensed";font-style:%s;font-weight:%d;'
                'src:url("fonts/%s.ttf") format("truetype")}' % (style, weight, name) for name, style, weight in FONTS)
for name, _, _ in FONTS:
    assert (ROOT / 'ios/VerboteneWoerter/Web/fonts' / (name + '.ttf')).exists(), name
app = re.sub(r'<link rel="stylesheet" href="https://fonts.googleapis.com[^>]*>\n', lambda m: '<style>' + faces + '</style>\n', page)
app = app.replace('--font-body:"Barlow","Avenir Next",system-ui,-apple-system,sans-serif;',
                  '--font-body:"Avenir Next",system-ui,-apple-system,sans-serif;')
app = app.replace('width=device-width,initial-scale=1,viewport-fit=cover',
                  'width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover')
assert 'googleapis' not in app and '"Barlow"' not in app and 'fonts/BarlowCondensed' in app and 'user-scalable=no' in app
(ROOT / 'ios/VerboteneWoerter/Web/game.html').write_text(app, encoding='utf-8')
print('web/index.html', len(page), '| ios/VerboteneWoerter/Web/game.html', len(app))
