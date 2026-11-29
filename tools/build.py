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

# The app must work offline: system fonts instead of Google Fonts, and no pinch zoom.
app = re.sub(r'<link rel="stylesheet" href="https://fonts.googleapis.com[^>]*>\n', '', page)
app = app.replace('--font-display:"Bricolage Grotesque","Arial Narrow",system-ui,sans-serif;',
                  '--font-display:ui-rounded,"SF Pro Rounded",system-ui,sans-serif;')
app = app.replace('--font-body:"Instrument Sans",system-ui,-apple-system,"Segoe UI",sans-serif;',
                  '--font-body:system-ui,-apple-system,sans-serif;')
app = app.replace('width=device-width,initial-scale=1,viewport-fit=cover',
                  'width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover')
assert 'googleapis' not in app and 'ui-rounded' in app and 'user-scalable=no' in app
(ROOT / 'ios/VerboteneWoerter/Web/game.html').write_text(app, encoding='utf-8')
print('web/index.html', len(page), '| ios/VerboteneWoerter/Web/game.html', len(app))
