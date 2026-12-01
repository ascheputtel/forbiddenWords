#!/usr/bin/env python3
"""Plays the game on two simulated devices (game device and table device) in a browser.

The native part (the connection between the devices) is replaced by a small relay in this script, so
this checks the game's own behaviour, not the iOS code. Needs Playwright.

Run from anywhere:  python3 tools/test_table.py [screenshot-directory]
"""
import asyncio
import json
import pathlib
import tempfile
import re
import sys

from playwright.async_api import async_playwright

PAGE = pathlib.Path(__file__).resolve().parent.parent.joinpath('ios/VerboteneWoerter/Web/game.html').as_uri()
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
# The app as the page sees it. The store says "owned" unless a test sets window.__locked first.
FAKE = ("try{localStorage.setItem('forbiddenWords.intro','true');"
        "if(!window.__locked)localStorage.setItem('forbiddenWords.premium','true')}catch(e){}"
        "window.__out=[];window.__sfx=[];window.webkit={messageHandlers:{game:{postMessage:function(m){"
        "if(m.cmd==='sfx')window.__sfx.push(m.name);window.__out.push(JSON.parse(JSON.stringify(m)));"
        "if(m.cmd==='qrCode')setTimeout(function(){window.NativeBridge&&window.NativeBridge.onQrCode("
        "'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')},0);"
        "if(m.cmd==='storeInfo')setTimeout(function(){window.NativeBridge&&window.NativeBridge.onStore("
        "{owned:!window.__locked,price:'9,99\u00a0€',ready:true})},0)}}}};")
# true when the forbidden words of a card lie inside the card, below its band
INSIDE = "(card => { var c = document.querySelector(card), box = c.querySelector('.nogo').getBoundingClientRect(), band = c.querySelector('.band').getBoundingClientRect(), label = c.querySelector('.nogo .label').getBoundingClientRect(), items = [...c.querySelectorAll('.nogo-list li')].map(l => l.getBoundingClientRect()); return items.length > 0 && label.top >= band.bottom - 1 && items.every(r => r.top >= label.bottom - 1 && r.bottom <= box.bottom + 1 && r.right <= box.right + 1); })"
failed = []


class Text(str):
    """Page text, compared without regard to case because CSS sets headings in capitals."""

    def __contains__(self, needle):
        return str.__contains__(self.casefold(), str(needle).casefold())


async def text(page, selector):
    return Text(await page.inner_text(selector))


def check(name, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + name + (' | ' + str(detail) if detail and not ok else ''))
    if not ok:
        failed.append(name)


class Relay:
    """Stands in for PeerLink.swift: a table device asks to join, and the game device has to say yes."""

    def __init__(self, game, table):
        self.pages = {'game': game, 'table': table}
        self.roles = {}
        self.linked = False
        self.hold = False       # keeps the connection down for a test step
        self.commands = set()   # every kind of command the pages sent to the app
        self.card = {}          # what the table device sent with its last start: code and token
        self.asked = None       # id of the request the game device has not answered
        self.requests = 0       # how often the table device asked
        self.answers = []       # what the game device answered
        self.states = []        # every state the game device sent to the table device

    async def pump(self, rounds=4):
        for _ in range(rounds):
            for name, page in self.pages.items():
                other = self.pages['table' if name == 'game' else 'game']
                for msg in await page.evaluate("window.__out.splice(0)"):
                    cmd = msg.get('cmd')
                    self.commands.add(cmd)
                    if cmd == 'peerStart':
                        self.roles[name] = msg['role']
                        self.asked = None
                        if name == 'table':
                            self.card = {'code': msg.get('code'), 'token': msg.get('token')}
                    elif cmd == 'peerStop':
                        self.roles.pop(name, None)
                        self.asked = None
                    elif cmd == 'peerAnswer' and name == 'game':
                        self.answers.append(msg.get('accept'))
                        if msg.get('id') == self.asked:
                            self.asked = None
                            if msg.get('accept') is True and not self.hold:
                                await self.link(True)
                    elif cmd == 'peerSend' and self.linked:
                        if name == 'game' and msg['data'].get('t') == 'state':
                            self.states.append(msg['data'])
                        await other.evaluate("m => window.NativeBridge.onPeerMessage('peer', m)", msg['data'])
            want = self.roles.get('game') == 'game' and self.roles.get('table') == 'table'
            if self.linked and not want:
                await self.link(False)
            elif want and not self.linked and not self.hold and self.asked is None:
                self.requests += 1
                self.asked = 'request-%d' % self.requests
                await self.pages['game'].evaluate("r => window.NativeBridge.onPeerRequest(r)", dict(self.card, id=self.asked))

    async def link(self, on):
        self.linked = on
        await self.pages['game'].evaluate("l => window.NativeBridge.onPeers(l)", [{'id': 't', 'name': 'iPad'}] if on else [])
        await self.pages['table'].evaluate("l => window.NativeBridge.onPeers(l)", [{'id': 'g', 'name': 'iPhone'}] if on else [])


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        errors = []
        pages = []
        for size in ({'width': 390, 'height': 844}, {'width': 820, 'height': 1180}):
            ctx = await browser.new_context(viewport=size, locale='de-DE')       # separate storage per device
            page = await ctx.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            await page.add_init_script(FAKE)
            await page.goto(PAGE)
            pages.append(page)
        game, table = pages
        relay = Relay(game, table)

        async def shot(page, name):
            if SHOTS:
                await page.screenshot(path=str(SHOTS / (name + '.png')))

        async def score():
            return (await text(game, '#play-scores')).replace('\n', ' ')

        async def on_card():
            await relay.pump()
            return await game.evaluate("document.getElementById('target').textContent"), \
                await game.evaluate("[...document.querySelectorAll('#forbidden-list li')].map(l => l.textContent)")

        # --- team names are drawn at random on every start; the test gives the teams fixed names
        drawn = [await game.input_value('#name-0'), await game.input_value('#name-1')]
        pool = await game.evaluate("GameText.de.team_names")
        check('teams start with two different names from the list', drawn[0] in pool and drawn[1] in pool and drawn[0] != drawn[1], drawn)
        check('there is no button to roll new names; a name is changed by typing', await game.locator('#btn-reroll').count() == 0)
        await game.fill('#name-0', 'Team Blau')
        await game.fill('#name-1', 'Team Orange')

        # --- connect
        await game.click('#tile-more')
        check('settings box is shown in the app', await game.is_visible('#grp-table'))
        await game.check('#table-on')
        await table.click('#tile-more')
        await table.click('#table-be')
        await relay.pump()
        # --- the table device shows a code; nothing reaches it before the game device has said yes
        code = await text(table, '#tb-code')
        check('the table device shows a four-digit code and says what to do with it',
              re.fullmatch(r'\d{4}', code) is not None and 'bestätige dort diesen Code' in await text(table, '#tb-text'), code)
        question = await text(game, '#dlg-box')
        check('the game device asks before it lets the table device in, with that code',
              await game.is_visible('#dlg') and ('Tischgerät %s verbinden?' % code) in question and 'Vergleiche den Code' in question, question)
        check('until then the two are not connected and nothing was sent',
              not relay.linked and not relay.states and relay.answers == [] and 'Suche Spielgerät' in await text(table, '#tb-title'))
        await shot(game, 'game-join')
        await shot(table, 'table-code')
        await game.click('#dlg-box .btn:has-text("Verbinden")')
        await relay.pump()
        check('a yes connects the two, and the code leaves the screen',
              relay.linked and relay.answers == [True] and await table.is_hidden('#tb-code'))
        check('game device shows the connection', 'Verbunden mit: iPad' in await text(game, '#table-status'))
        await game.click('#sheet-done')
        check('the settings close again', await game.is_hidden('#sheet') and await game.is_visible('#btn-start'))
        check('table device is connected', 'eingestellt' in await text(table, '#tb-text'), await text(table, '#scr-table'))

        # --- player names: entered on the game device, listed on both
        for team_index, names in ((0, ['Lena', 'Tom']), (1, ['Mia'])):
            for name in names:
                await game.fill(f'#player-add-{team_index}', name)
                await game.press(f'#player-add-{team_index}', 'Enter')
        check('names are listed in the settings',
              'Lena' in await text(game, '#players-0') and 'Tom' in await text(game, '#players-0') and 'Mia' in await text(game, '#players-1'))
        await asyncio.sleep(1.1)
        await relay.pump()
        # --- a player tag can be dragged: within the team and into the other team
        async def drag(page, source, target, side):
            await page.locator(source).scroll_into_view_if_needed()
            a = await page.locator(source).bounding_box()
            b = await page.locator(target).bounding_box()
            await page.mouse.move(a['x'] + 12, a['y'] + a['height'] / 2)
            await page.mouse.down()
            x = b['x'] + (b['width'] * side)
            await page.mouse.move(x, b['y'] + b['height'] / 2, steps=8)
            if SHOTS and side == 0.9:
                await page.screenshot(path=str(SHOTS / 'game-drag.png'))
            await page.mouse.up()

        async def players():
            return await game.evaluate("[0, 1].map(n => [...document.querySelectorAll('#players-' + n + ' .nm')].map(e => e.textContent))")

        await drag(game, '#players-0 .pchip >> nth=1', '#players-0 .pchip >> nth=0', 0.1)
        check('dragging changes the order in a team', await players() == [['Tom', 'Lena'], ['Mia']], await players())
        await drag(game, '#players-0 .pchip >> nth=0', '#players-1 .pchip >> nth=0', 0.9)
        check('a tag can move into another team', await players() == [['Lena'], ['Mia', 'Tom']], await players())
        await drag(game, '#players-1 .pchip >> nth=1', '#players-0 .pchip >> nth=0', 0.9)
        check('and back again', await players() == [['Lena', 'Tom'], ['Mia']], await players())
        await game.click('#players-0 .pchip >> nth=0')
        check('a tap alone moves nothing', await players() == [['Lena', 'Tom'], ['Mia']], await players())
        await asyncio.sleep(1.1)
        await relay.pump()
        sent = json.dumps(relay.states[-1] if relay.states else {}, ensure_ascii=False)
        check('before a game no player name leaves the game device',
              relay.states and not any(n in sent for n in ('Lena', 'Tom', 'Mia')) and await table.locator('#tb-roster').count() == 0, sent)
        await shot(game, 'game-names')
        await shot(table, 'table-waiting')

        await shot(game, 'game-settings')
        check('no microphone in the settings', await game.locator('#mic-on, #mic-test, #table-cal').count() == 0)

        # --- a turn
        await game.click('#btn-start')
        await relay.pump()
        check('game device names the explainer', 'Lena erklärt' in await text(game, '#hand-player') and 'Gib Lena das Handy' in await text(game, '#hand-text'))
        check('table shows who is next in the headline', 'Lena' in await text(table, '#tb-title') and 'gleich dran' in await text(table, '#tb-text'),
              await text(table, '#scr-table'))
        await shot(game, 'game-hand')
        await game.click('#btn-go')
        await relay.pump()
        check('table shows the running turn', 'Lena erklärt' in await text(table, '#tb-title'))
        check('table shows who follows', 'Danach: Mia, Team Orange' in await text(table, '#tb-text'), await text(table, '#tb-text'))
        sent = json.dumps(relay.states[-1], ensure_ascii=False)
        check('of the names the table device gets who explains and who is next, nobody else',
              'Lena' in sent and 'Mia' in sent and 'Tom' not in sent and 'players' not in sent, sent)
        check('card names the explainer', 'Lena erklärt · Team Blau' in await text(game, '#card-team'))
        check('buzzer is enabled', await table.is_enabled('#tb-buzz'))
        await shot(table, 'table-play')

        # --- pause from the table device: both devices show the pause menu, either may continue
        await table.click('#tb-pause')
        await relay.pump()
        menu = await text(table, '#dlg-box')
        check('table pause stops the game on both devices',
              await game.is_visible('#dlg') and await table.is_visible('#dlg') and 'Kurz angehalten' in await text(game, '#dlg-box') and 'Kurz angehalten' in menu and 'Sekunden übrig' in menu, menu)
        check('table menu continues, ending stays with the handheld',
              'Weiterspielen' in menu and 'beenden' not in menu and 'Spracherkennung' not in menu and 'Spiel beenden' in await text(game, '#dlg-box'), menu)
        await table.click('#dlg-box .btn:has-text("Weiterspielen")')
        await relay.pump()
        check('table continues the game', await game.is_hidden('#dlg') and await table.is_hidden('#dlg') and await table.is_enabled('#tb-buzz'))
        await game.click('#btn-pause')
        await relay.pump()
        check('pause on the handheld shows on the table too', await table.is_visible('#dlg') and 'Kurz angehalten' in await text(table, '#dlg-box'))
        await game.click('#dlg-box .btn:has-text("Weiterspielen")')
        await relay.pump()
        check('continuing on the handheld closes the menu on the table', await table.is_hidden('#dlg') and await game.is_hidden('#dlg'))

        # --- buzzer: the time stops and the table decides whether the buzz was justified
        target, words = await on_card()
        await table.click('#tb-buzz')
        await relay.pump()
        left = await text(game, '#t-num')
        check('buzzer stops the game without a deduction', 'Team Blau 0' in await score() and 'Die Zeit steht' in await text(game, '#dlg-box'), await score())
        check('game device has no buttons while the table decides', await game.locator('#dlg-box .btn').count() == 0)
        asked = await text(table, '#dlg-box')
        check('table asks for the decision with all three answers',
              'Gebuzzert' in asked and 'Verstoß von Lena: 1 Punkt Abzug' in asked and 'Richtig geraten: 1 Punkt' in asked and 'Nichts, weiterspielen' in asked, asked)
        await shot(table, 'table-buzzed')
        await asyncio.sleep(1.2)
        await relay.pump()
        check('time stands still while the table decides', left == await text(game, '#t-num') and left == await text(table, '#tb-num'))
        shown = [re.search(r'(\d+)\s*Sekunden? übrig', await text(page, '#dlg-box')) for page in (game, table)]
        check('both devices show the remaining time while stopped', all(m and m.group(1) == str(left) for m in shown), (left, await text(table, '#dlg-box')))
        await table.click('#dlg-box .btn:has-text("Nichts, weiterspielen")')
        await relay.pump()
        check('rejected buzz: no deduction, same card, game goes on',
              'Team Blau 0' in await score() and target == (await on_card())[0] and await game.is_hidden('#dlg') and await table.is_enabled('#tb-buzz'), await score())
        await table.click('#tb-buzz')
        await relay.pump()
        await table.click('#dlg-box .btn:has-text("Verstoß von Lena")')
        await relay.pump()
        check('accepted buzz costs a point and brings a new card', 'Team Blau -1' in await score() and target != (await on_card())[0], await score())
        check('table follows to the new card', (await on_card())[0] in await text(table, '#tb-target'))
        check('table shows the new score', 'Team Blau -1' in (await text(table, '#tb-scores')).replace('\n', ' '))
        await asyncio.sleep(0.9)

        # --- the card stays on the table device, next to the buzzer, and can be hidden
        target, words = await on_card()
        card = await text(table, '#tb-card')
        check('table shows the card of the turn all the time',
              await table.is_visible('#tb-card') and await table.is_visible('#tb-buzz') and target in card and all(w in card for w in words), card)
        await shot(table, 'table-card')
        await table.click('#tb-peek')
        check('card can be hidden', await table.is_hidden('#tb-card') and await table.is_visible('#tb-buzz') and 'Karte zeigen' in await text(table, '#tb-peek'))
        await table.click('#tb-peek')
        check('and shown again', await table.is_visible('#tb-card') and 'Karte verbergen' in await text(table, '#tb-peek'))

        # --- the table device on a wide screen and on a folding phone that is half open
        async def box(page, selector):
            return await page.evaluate("s => { var r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }", selector)
        await table.set_viewport_size({'width': 1000, 'height': 700})
        await table.wait_for_function("document.getElementById('app').classList.contains('cols')")
        card_box, buzz_box = await box(table, '#tb-card'), await box(table, '#tb-buzz')
        check('wide table device: the card on the left, the buzzer on the right', card_box[2] <= buzz_box[0] and buzz_box[2] - buzz_box[0] > 400, (card_box, buzz_box))
        await shot(table, 'table-wide')
        await table.evaluate("window.NativeBridge.onFold({posture:'half', fold:[488, 0, 24, 700]})")
        card_box, buzz_box = await box(table, '#tb-card'), await box(table, '#tb-buzz')
        check('table device held like a book: nothing lies across the fold', card_box[2] <= 488 and buzz_box[0] >= 512, (card_box, buzz_box))
        await shot(table, 'table-book')
        await table.set_viewport_size({'width': 700, 'height': 1000})
        await table.evaluate("window.NativeBridge.onFold({posture:'half', fold:[0, 488, 700, 24]})")
        card_box, buzz_box, time_box = await box(table, '#tb-card'), await box(table, '#tb-buzz'), await box(table, '#tb-timer')
        check('table device standing like a laptop: score, time and card above the fold, the buzzer fills the half below',
              card_box[3] <= 488 and time_box[3] <= 488 and buzz_box[1] >= 512 and buzz_box[3] <= 1000 and buzz_box[3] - buzz_box[1] > 300, (card_box, time_box, buzz_box))
        await shot(table, 'table-laptop')
        # a lower upper half, and a card with long words: nothing is cut off, the words are set smaller
        await table.set_viewport_size({'width': 620, 'height': 700})
        await table.evaluate("window.NativeBridge.onFold({posture:'half', fold:[0, 338, 620, 24]})")
        await table.evaluate("(() => { var ul = document.getElementById('tb-list'); ul.textContent = '';"
                             " ['heiß', 'Bauchschmerzen', 'Gummi', 'Bett', 'Wasser'].forEach(w => { var li = document.createElement('li'); li.textContent = w; ul.append(li); });"
                             " document.getElementById('tb-target').textContent = 'Wärmflasche'; window.dispatchEvent(new Event('resize')); })()")
        check('a card on a low half is not cut off: every forbidden word is inside it, below the term',
              await table.evaluate(INSIDE + "('#tb-card')"), await table.evaluate("document.getElementById('tb-list').style.zoom"))
        await shot(table, 'table-laptop-low')
        await table.set_viewport_size({'width': 700, 'height': 1000})
        await table.evaluate("window.NativeBridge.onFold({posture:'open', fold:null})")
        await table.set_viewport_size({'width': 820, 'height': 1180})
        check('opened flat and upright again, the table device is one column',
              await table.evaluate("!/cols|rows|folded/.test(document.getElementById('app').className)"))

        # --- an open question: the buzzer was pressed
        await asyncio.sleep(0.9)                # the buzzer is locked for a moment after the last press
        await table.click('#tb-buzz')
        await relay.pump()
        check('the question is open on the table', 'Gebuzzert' in await text(table, '#dlg-box'))

        # --- the connection drops while the question is open
        relay.hold = True
        await relay.link(False)
        await relay.pump()
        check('game device takes over the question', await game.locator('#dlg-box .btn').count() == 3)
        check('table device searches again and drops the question',
              'Suche Spielgerät' in await text(table, '#tb-title') and await table.is_hidden('#dlg'))
        await game.click('#dlg-box .btn:has-text("Nichts, weiterspielen")')
        relay.hold = False
        await relay.pump()
        check('table is back in the turn', 'erklärt' in await text(table, '#tb-title') and await table.is_hidden('#dlg'))
        check('a table device that was confirmed comes back without a question, even in a turn',
              relay.requests == 2 and relay.answers == [True, True] and await game.is_hidden('#dlg'), (relay.requests, relay.answers))
        await game.evaluate("window.NativeBridge.onPeerRequest({id:'second', code:'1234', token:'ab'.repeat(16)})")
        await relay.pump()
        check('a second table device is turned away while one is connected',
              relay.answers == [True, True, False] and await game.is_hidden('#dlg') and relay.linked, relay.answers)

        # --- timers agree
        left_game = int(await text(game, '#t-num'))
        left_table = int(await text(table, '#tb-num'))
        check('both devices show the same time', abs(left_game - left_table) <= 1, (left_game, left_table))

        # --- a buzz can also end in a point: the team guessed and nobody pressed the button
        await asyncio.sleep(0.9)
        before = int(re.search(r'Team Blau (-?\d+)', await score()).group(1))
        target = (await on_card())[0]
        await table.click('#tb-buzz')
        await relay.pump()
        await table.click('#dlg-box .btn:has-text("Richtig geraten")')
        await relay.pump()
        after = int(re.search(r'Team Blau (-?\d+)', await score()).group(1))
        check('buzz with a correct guess gives a point and a new card', after == before + 1 and target != (await on_card())[0], (before, after))

        # --- end of the turn: the table shows who is up next, large
        in_play = (await on_card())[0]
        await game.click('#btn-pause')
        await game.click('#dlg-box .btn:has-text("Runde beenden")')
        await relay.pump()
        # --- the card that was in play when the turn ended is listed, uncounted, and can still be settled
        read = lambda t: int(re.search(r'Team Blau (-?\d+)', t.replace('\n', ' ')).group(1))
        before = read(await text(game, '#sum-scores'))
        last = await text(game, '#sum-list li >> nth=-1')
        check('the card in play at the end of the turn is listed as open',
              in_play in last and 'offen' in last and await game.locator('#sum-list li.open').count() == 1, last)
        await game.click('#sum-list li.open .logrow')
        choices = await text(game, '#dlg-box')
        check('it can be settled: guessed, a foul, or left open',
              in_play in choices and 'Richtig geraten' in choices and 'Verstoß' in choices and 'Offen: kein Punkt' in choices and 'Übersprungen' not in choices, choices)
        await game.click('#dlg-box .btn:has-text("Richtig geraten")')
        check('guessed in the last second is worth a point', read(await text(game, '#sum-scores')) == before + 1 and 'erraten' in await text(game, '#sum-list li >> nth=-1'))
        await game.click('#sum-list li >> nth=-1 >> .logrow')
        await game.click('#dlg-box .btn:has-text("Verstoß")')
        check('a forbidden word in the last second costs one', read(await text(game, '#sum-scores')) == before - 1)
        await game.click('#sum-list li >> nth=-1 >> .logrow')
        await game.click('#dlg-box .btn:has-text("Offen: kein Punkt")')
        check('and it can be left open again', read(await text(game, '#sum-scores')) == before and await game.locator('#sum-list li.open').count() == 1)
        await relay.pump()
        # --- before the next team starts, a decision of the turn can be corrected
        read = lambda t: int(re.search(r'Team Blau (-?\d+)', t.replace('\n', ' ')).group(1))
        before = read(await text(game, '#sum-scores'))
        check('summary invites corrections', 'Wertung zu ändern' in await text(game, '#sum-hint'))
        await game.click('#sum-list li.foul .logrow >> nth=0')
        check('correction asks what should count', 'Wertung ändern' in await text(game, '#dlg-box') and 'Nichts ändern' in await text(game, '#dlg-box'))
        await game.click('#dlg-box .btn:has-text("Richtig geraten")')
        await relay.pump()
        after = read(await text(game, '#sum-scores'))
        check('a foul corrected to a correct guess is worth two points', after == before + 2 and f'{after:+d}' in await text(game, '#sum-title'), (before, after, await text(game, '#sum-title')))
        check('table shows the corrected score', read(await text(table, '#tb-scores')) == after)
        await shot(game, 'game-summary')
        check('after the turn the headline is the next player',
              'Mia' in await text(table, '#tb-title') and 'Als Nächstes' in await text(table, '#tb-eyebrow') and 'Team Orange' in await text(table, '#tb-text'),
              await text(table, '#scr-table'))
        await shot(table, 'table-next')
        await game.click('#btn-next')
        await relay.pump()
        check('at the handover the headline stays the next player',
              'Mia' in await text(table, '#tb-title') and 'Team Orange' in await text(table, '#tb-eyebrow') and 'gleich dran' in await text(table, '#tb-text'))
        await shot(table, 'table-handover')

        # --- the end of the game: the winners are celebrated on both devices
        blue = read((await text(game, '#hand-scores')))
        winner, heroes = ('Team Blau', ['Lena', 'Tom']) if blue > 0 else ('Team Orange', ['Mia'])
        await game.click('#btn-quit')
        await relay.pump()
        await asyncio.sleep(1.2)
        await relay.pump()
        won = await text(game, '#scr-end')
        named = await text(game, '#end-heroes')
        check('handheld celebrates the winning team by name',
              winner in await text(game, '#end-title') and 'Weltgeschichte' in won and all(h in named for h in heroes), won)
        check('confetti and rays run on the handheld', await game.is_visible('#confetti') and await game.is_visible('#rays') and await game.inner_text('#end-caption') != '')
        check('the fanfare plays', await game.evaluate("window.__sfx.includes('win')"))
        check('the others get a consolation', any(r in won for r in ('anwesend', 'teilgenommen', 'Dabei sein', 'nächstes Mal')), won)
        named = await text(table, '#tb-heroes')
        check('table device celebrates too',
              winner in await text(table, '#tb-title') and await table.is_visible('#confetti') and all(h in named for h in heroes),
              await text(table, '#scr-table'))
        check('at the end the table device gets the names of the winners, no others',
              relay.states[-1].get('heroes') == heroes and not any('players' in team for team in relay.states[-1]['teams']), relay.states[-1])
        await shot(game, 'game-win')
        await shot(table, 'table-win')
        await game.click('#btn-setup')
        await relay.pump()
        check('the party ends with the game', await game.is_hidden('#confetti') and await table.is_hidden('#confetti') and await table.is_hidden('#tb-caption'))

        # --- leaving table mode
        await table.click('#tb-leave')
        await relay.pump()
        check('table device returns to the settings', await table.is_visible('#scr-setup'))
        check('game device searches for a table device again', 'Suche Tischgerät' in Text(await game.text_content('#table-status')), await game.text_content('#table-status'))

        # --- a device nobody knows: the game device may say no, and is then left alone
        first_code = code
        await table.evaluate("localStorage.setItem('forbiddenWords.tableId', 'c'.repeat(32))")
        await table.click('#tile-more')
        await table.click('#table-be')
        asked, answered = relay.requests, len(relay.answers)
        await relay.pump()
        code = await text(table, '#tb-code')
        check('an unknown table device is asked about again, with a new code',
              await game.is_visible('#dlg') and code in await text(game, '#dlg-box') and code != first_code and not relay.linked, await text(game, '#dlg-box'))
        await game.click('#dlg-box .btn:has-text("Ablehnen")')
        await relay.pump()
        await relay.pump()
        await game.wait_for_timeout(400)
        check('a no keeps it out, and its next requests bother nobody',
              not relay.linked and relay.answers[answered:] == [False] and relay.requests > asked + 1 and await game.is_hidden('#dlg')
              and 'Suche Spielgerät' in await text(table, '#tb-title'), (relay.requests - asked, relay.answers[answered:]))
        await game.click('#tile-more')
        await game.uncheck('#table-on')
        await game.check('#table-on')
        await relay.pump()
        check('switching the table device off and on asks again', await game.is_visible('#dlg') and code in await text(game, '#dlg-box'))
        await game.click('#dlg-box .btn:has-text("Verbinden")')
        await relay.pump()
        check('and a yes lets it in', relay.linked and 'Verbunden mit: iPad' in await text(game, '#table-status'))
        await game.click('#sheet-done')
        await table.click('#tb-leave')
        await relay.pump()


        # --- the players of a team take turns
        await game.click('#btn-start')
        check('first turn: first player of the first team', 'Lena erklärt' in await text(game, '#hand-player'))
        seen = []
        for expected_next in ('Weiter: Mia, Team Orange', 'Weiter: Tom, Team Blau', 'Weiter: Mia, Team Orange'):
            await game.click('#btn-go')
            await game.click('#btn-pause')
            await game.click('#dlg-box .btn:has-text("Runde beenden")')
            seen.append((await text(game, '#sum-eyebrow'), await text(game, '#btn-next')))
            check('summary offers ' + expected_next, expected_next in seen[-1][1], seen[-1])
            await game.click('#btn-next')
        check('summary names who explained', 'Lena hat erklärt' in seen[0][0] and 'Mia hat erklärt' in seen[1][0] and 'Tom hat erklärt' in seen[2][0], seen)
        check('second turn of team Blau: second player', 'Mia erklärt' in await text(game, '#hand-player'))

        # --- age groups, themes and the order of the cards (one device, settings from an older version)
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='de-DE')
        solo = await ctx.new_page()
        solo.on('pageerror', lambda e: errors.append(str(e)))
        await solo.add_init_script(FAKE)
        await solo.add_init_script("if(!localStorage.getItem('forbiddenWords.cfg'))"
                                   "localStorage.setItem('forbiddenWords.cfg',JSON.stringify({cats:['a','i']}))")
        await solo.goto(PAGE)
        stats = await solo.evaluate("""() => {
            const L = GameLogic, count = ages => L.CARDS.de.filter(c => L.suits(c, ages)).length;
            return {jye: count(['j','y','e']), kjye: count(['k','j','y','e']), e: count(['e'])}; }""")

        async def toggle(box):
            await solo.evaluate("id => document.getElementById(id).click()", box)

        async def chosen(host):
            return await solo.evaluate("h => [...document.querySelectorAll(h + ' input')].filter(i => i.checked).map(i => i.id.slice(4)).sort().join('')", host)

        check('older settings keep their themes and get the new ones', await chosen('#cats') == 'abeino', await chosen('#cats'))
        check('teenagers, young adults and adults are preselected', await chosen('#ages') == 'ejy', await chosen('#ages'))
        await toggle('cat-f')
        await toggle('cat-s')
        check('all themes: number of cards in play', 'Im Spiel: %d Karten' % stats['jye'] in Text(await solo.text_content('#pool-count')), Text(await solo.text_content('#pool-count')))
        if SHOTS:
            await solo.screenshot(path=str(SHOTS / 'setup-ages.png'), full_page=True)
        await toggle('age-k')
        check('with children only the cards all four groups know', 'Im Spiel: %d Karten' % stats['kjye'] in Text(await solo.text_content('#pool-count'))
              and stats['kjye'] < stats['jye'], Text(await solo.text_content('#pool-count')))
        for group in 'kjy':
            await toggle('age-' + group)
        check('adults only: more cards again', 'Im Spiel: %d Karten' % stats['e'] in Text(await solo.text_content('#pool-count')) and stats['e'] > stats['jye'])
        await toggle('age-e')
        check('without an age group the game cannot start', await solo.is_disabled('#btn-start') and 'Altersgruppe' in await text(solo, '#btn-start'))
        await toggle('age-k')
        check('with an age group it can', await solo.is_enabled('#btn-start') and 'Spiel starten' in await text(solo, '#btn-start'))

        plan = await solo.evaluate("""() => {
            const L = GameLogic, pool = L.CARDS.de.filter(c => L.suits(c, ['k'])).map(c => c.t);
            const used = pool.slice(3);
            localStorage.setItem('forbiddenWords.used', JSON.stringify(used));
            return {pool, fresh: pool.slice(0, 3), oldest: used.slice(0, 40)}; }""")
        await solo.click('#btn-start')
        await solo.click('#btn-go')
        drawn = []
        for _ in range(8):
            drawn.append(await solo.evaluate("document.getElementById('target').textContent"))
            await solo.click('#btn-ok')
        memory = await solo.evaluate("JSON.parse(localStorage.getItem('forbiddenWords.used.de'))")
        # --- a turn may pass on three cards, at no cost
        before = (await text(solo, '#play-scores')).replace('\n', ' ')
        check('three skips are offered', 'noch 3' in await text(solo, '#btn-skip') and await solo.is_enabled('#btn-skip'), await text(solo, '#btn-skip'))
        for _ in range(3):
            await solo.click('#btn-skip')
        check('after three skips the button is off and nothing was deducted',
              await solo.is_disabled('#btn-skip') and 'noch 0' in await text(solo, '#btn-skip') and before == (await text(solo, '#play-scores')).replace('\n', ' '), await text(solo, '#btn-skip'))
        check('no question about the cost of a skip in the settings', await solo.locator('#seg-skip').count() == 0)
        check('cards nobody has seen come first', sorted(drawn[:3]) == sorted(plan['fresh']), drawn)
        check('then the cards that were played longest ago', all(t in plan['oldest'] for t in drawn[3:]), drawn)
        check('no card comes twice', len(set(drawn)) == len(drawn), drawn)
        check('only cards that children know', all(t in plan['pool'] for t in drawn), drawn)
        check('played cards move to the end of the memory', memory[-9:-1] == drawn and len(set(memory)) == len(memory), memory[-9:])

        # --- languages: the texts and the cards change, a device in another language starts in it
        await solo.click('#btn-pause')
        await solo.click('#dlg-box .btn:has-text("Spiel beenden")')
        await solo.click('#btn-setup')
        for group in 'jye':
            await toggle('age-' + group)
        seen = {}
        for code, start, theme in (('en', 'Start game', 'Food & drink'), ('fr', 'Lancer la partie', 'Manger et boire'),
                                   ('es', 'Empezar partida', 'Comer y beber'), ('it', 'Inizia la partita', 'Mangiare e bere')):
            await toggle('lang-' + code)
            pool = await solo.evaluate("c => GameLogic.CARDS[c].length", code)
            names = await solo.evaluate("c => GameText[c].team_names", code)
            page_text = Text(await solo.text_content('#cats'))
            check('language ' + code + ': texts, themes, team names and its own cards',
                  start in await text(solo, '#btn-start') and theme in page_text and await solo.input_value('#name-0') in names
                  and pool >= 280 and int(re.search(r'\d+', Text(await solo.text_content('#pool-count'))).group()) >= 250, (await text(solo, '#btn-start'), pool))
            await solo.click('#btn-start')
            await solo.click('#btn-go')
            seen[code] = await solo.evaluate("document.getElementById('target').textContent")
            check('language ' + code + ': a card of this language is drawn', await solo.evaluate("([c, w]) => GameLogic.CARDS[c].some(k => k.t === w)", [code, seen[code]]), seen[code])
            if SHOTS:
                await solo.screenshot(path=str(SHOTS / ('play-' + code + '.png')))
            await solo.click('#btn-pause')
            await solo.click('#dlg-box .btn >> nth=2')
            await solo.click('#btn-setup')
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='fr-FR')
        french = await ctx.new_page()
        french.on('pageerror', lambda e: errors.append(str(e)))
        await french.goto(PAGE)
        # --- first start: the introduction with an example card, then the rules; afterwards only on request
        check('first start shows the introduction in the language of the device',
              await french.is_visible('#info') and 'Comment ça marche' in await text(french, '#info-box') and 'Pizza' in await text(french, '#info-box'), await text(french, '#info-box'))
        if SHOTS:
            await french.screenshot(path=str(SHOTS / 'intro-fr.png'))
        await french.click('#info-box .btn')
        check('then the six rules', await french.locator('#info-box .rules li').count() == 6 and 'trois cartes' in await text(french, '#info-box'), await text(french, '#info-box'))
        await french.click('#info-box .btn')
        check('and the start screen', await french.is_hidden('#info') and await french.is_visible('#btn-start'))
        await french.reload()
        check('the introduction comes only once', await french.is_hidden('#info'))
        check('the rules button sits in the header, named for screen readers',
              await french.locator('.brand #btn-rules').count() == 1 and await french.get_attribute('#btn-rules', 'aria-label') == 'Règles du jeu',
              await french.get_attribute('#btn-rules', 'aria-label'))
        await french.click('#btn-rules')
        check('the rules can be opened from the start screen', await french.is_visible('#info') and 'Règles du jeu' in await text(french, '#info-box'))
        await french.click('#info-box .btn')
        await french.click('#tile-themes')
        check('every theme has a drawing', await french.locator('#cats svg').count() == 8)
        if SHOTS:
            await french.screenshot(path=str(SHOTS / 'themes-fr.png'))
        await french.click('#sheet-done')
        check('a French device starts in French', 'Lancer la partie' in await text(french, '#btn-start') and await french.is_checked('#lang-fr'))
        if SHOTS:
            await french.screenshot(path=str(SHOTS / 'setup-fr.png'), full_page=True)
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='ja-JP')
        other = await ctx.new_page()
        await other.goto(PAGE)
        check('an unknown language falls back to English', 'Start game' in await text(other, '#btn-start'))

        # --- telling others: a button on the result screen once the app has an address in the App Store
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(PAGE[len('file://'):]).read_text(encoding='utf-8')
            target = re.findall(r"var SHARE_URL = '([^']*)';", source)
            check('the page has the place for the address in the App Store, empty or the page of the app',
                  len(target) == 1 and re.fullmatch(r'(https://apps\.apple\.com/app/id\d{6,12})?', target[0]) is not None, target)
            constant = "var SHARE_URL = '%s';" % (target[0] if target else '')
            none = pathlib.Path(folder, 'none.html')
            none.write_text(source.replace(constant, "var SHARE_URL = '';"), encoding='utf-8')
            path = pathlib.Path(folder, 'share.html')
            path.write_text(source.replace(constant, "var SHARE_URL = 'https://apps.apple.com/app/id0000000000';"), encoding='utf-8')
            ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='de-DE', device_scale_factor=2)
            teller = await ctx.new_page()
            teller.on('pageerror', lambda e: errors.append(str(e)))
            await teller.add_init_script(FAKE)
            async def to_result(address):
                await teller.goto(address)
                await teller.wait_for_timeout(150)
                await teller.click('#btn-start')
                await teller.click('#btn-go')
                await teller.click('#btn-ok')
                await teller.click('#btn-pause')
                await teller.click('#dlg-box .btn:has-text("Spiel beenden")')

            await to_result(none.as_uri())
            check('without an address there is no button to tell others', await teller.is_visible('#btn-setup') and await teller.is_hidden('#btn-share'))
            await to_result(path.as_uri())
            row = await teller.evaluate("""() => { const r = id => document.getElementById(id).getBoundingClientRect();
                return [r('btn-setup').top, r('btn-share').top, r('btn-setup').right, r('btn-share').left, r('btn-share').right, r('btn-share').bottom, innerWidth, innerHeight]; }""")
            check('the result screen offers to tell others, next to the way back to the settings',
                  await teller.is_visible('#btn-share') and 'Weitersagen' in await text(teller, '#btn-share')
                  and abs(row[0] - row[1]) < 2 and row[2] <= row[3] and row[4] <= row[6] and row[5] <= row[7], row)
            if SHOTS:
                await teller.wait_for_timeout(600)
                await teller.screenshot(path=str(SHOTS / 'end-share.png'))
            await teller.click('#btn-share')
            await teller.wait_for_timeout(100)
            sent = await teller.evaluate("window.__out.filter(m => m.cmd === 'qrCode').map(m => m.text)")
            check('the app draws the code for the address, and the page shows it with a word about scanning',
                  sent == ['https://apps.apple.com/app/id0000000000'] and await teller.is_visible('#share-qr img')
                  and (await teller.get_attribute('#share-qr img', 'src')).startswith('data:image/png;base64,')
                  and 'NoGo weitersagen' in await text(teller, '#info-box') and 'Kamera' in await text(teller, '#info-box'), await text(teller, '#info-box'))
            await teller.evaluate("window.NativeBridge.onQrCode('javascript:alert(1)'); window.NativeBridge.onQrCode('data:image/svg+xml;base64,AAAA')")
            check('only a PNG from the app becomes the code', (await teller.get_attribute('#share-qr img', 'src')).startswith('data:image/png;base64,iVBOR'))
            await teller.click('#share-link')
            shared = await teller.evaluate("window.__out.filter(m => m.cmd === 'share')")
            check('sharing the link is the business of the app: the address and one sentence about the game',
                  len(shared) == 1 and shared[0]['url'] == 'https://apps.apple.com/app/id0000000000' and 'verbotenen Wörter' in shared[0]['text'], shared)
            await teller.click('#share-done')
            check('the sheet closes again', await teller.is_hidden('#info') and await teller.is_visible('#btn-again'))

        # --- who may join: never a question in the middle of a turn, and only requests that look like one
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='de-DE')
        joiner = await ctx.new_page()
        joiner.on('pageerror', lambda e: errors.append(str(e)))
        await joiner.add_init_script("try{localStorage.setItem('forbiddenWords.cfg',JSON.stringify({table:true}))}catch(e){}")
        await joiner.add_init_script(FAKE)
        await joiner.goto(PAGE)
        await joiner.wait_for_timeout(150)

        async def knock(request):
            await joiner.evaluate("r => window.NativeBridge.onPeerRequest(r)", request)

        async def answers():
            return await joiner.evaluate("window.__out.filter(m => m.cmd === 'peerAnswer').map(m => [m.id, m.accept])")

        token = 'ab' * 16
        for bad in ({'id': 'a', 'code': '12', 'token': token}, {'id': 'b', 'code': '12a4', 'token': token},
                    {'id': 'c', 'code': '1234', 'token': '<b>x</b>'}, {'id': '', 'code': '1234', 'token': token}, None, 'x'):
            await knock(bad)
        check('a request that does not look like one is ignored', await joiner.is_hidden('#dlg') and await answers() == [], await answers())
        await joiner.click('#btn-start')
        await joiner.click('#btn-go')
        await knock({'id': 'r1', 'code': '4821', 'token': token})
        await joiner.wait_for_timeout(450)
        check('nobody is asked in the middle of a turn', await joiner.is_hidden('#dlg') and await answers() == [])
        await joiner.click('#btn-pause')
        await joiner.click('#dlg-box .btn:has-text("Runde beenden")')
        await joiner.wait_for_timeout(450)
        check('the question comes once the turn is over',
              await joiner.is_visible('#dlg') and 'Tischgerät 4821 verbinden?' in await text(joiner, '#dlg-box'), await text(joiner, '#dlg-box'))
        await knock({'id': 'r2', 'code': '7777', 'token': 'cd' * 16})
        check('while the question is open, another device cannot slip in under the code on screen',
              '4821' in await text(joiner, '#dlg-box') and '7777' not in await text(joiner, '#dlg-box'))
        await joiner.click('#dlg-box .btn:has-text("Verbinden")')
        known = await joiner.evaluate("JSON.parse(localStorage.getItem('forbiddenWords.tables') || '[]').map(k => k.id)")
        check('the yes goes to the device whose code was on screen, and the game device remembers it',
              await answers() == [['r1', True]] and known == [token], (await answers(), known))
        await joiner.wait_for_timeout(450)
        await knock({'id': 'r3', 'code': '0001', 'token': token})
        check('a known device gets in without a question', await answers() == [['r1', True], ['r3', True]] and await joiner.is_hidden('#dlg'), await answers())
        await joiner.evaluate("""() => { const list = JSON.parse(localStorage.getItem('forbiddenWords.tables'));
            list[0].at = Date.now() - 13 * 3600 * 1000; localStorage.setItem('forbiddenWords.tables', JSON.stringify(list)); }""")
        await knock({'id': 'r4', 'code': '0002', 'token': token})
        check('after twelve hours the game device asks again, and the old entry is deleted',
              await joiner.is_visible('#dlg') and '0002' in await text(joiner, '#dlg-box') and len(await answers()) == 2
              and await joiner.evaluate("localStorage.getItem('forbiddenWords.tables')") == '[]')

        # --- free and premium: a taster of every theme is free, a purchase in the app opens all cards
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='de-DE')
        free = await ctx.new_page()
        free.on('pageerror', lambda e: errors.append(str(e)))
        await free.add_init_script("window.__locked = true;")
        await free.add_init_script(FAKE)
        await free.goto(PAGE)
        await free.wait_for_timeout(150)
        counts = await free.evaluate("""() => { const L = GameLogic, ok = c => L.suits(c, ['j','y','e']), taste = L.taster('de', 20);
            return {free: taste.filter(ok).length, all: L.CARDS.de.filter(ok).length, terms: taste.map(c => c.t),
                    taste: taste.length, total: L.CARDS.de.length, per: L.CATS.map(c => L.CARDS.de.filter(k => k.c === c).length),
                    themes: L.CATS.map(c => taste.filter(k => k.c === c).length),
                    a: [taste.filter(c => c.c === 'a' && ok(c)).length, L.CARDS.de.filter(c => c.c === 'a' && ok(c)).length],
                    again: L.taster('de', 20).map(c => c.t).join() === taste.map(c => c.t).join(),
                    sizes: Object.keys(L.CARDS).map(l => [['k','j','y','e'], ['j','y','e'], ['y','e'], ['e'], ['k']].map(g => L.taster(l, 20).filter(c => L.suits(c, g)).length))}; }""")

        def de(n):
            return '{:,}'.format(n).replace(',', '.')

        async def pool():
            return Text(await free.text_content('#pool-count'))

        async def to_app():
            return await free.evaluate("window.__out.map(m => m.cmd)")

        check('the taster holds twenty cards of each theme, the same ones every time',
              counts['themes'] == [20] * 8 and counts['taste'] == 160 and counts['again'], counts['themes'])
        check('the taster is the same size whoever plays, in every language: 160 cards that all age groups know',
              all(row == [160] * 5 for row in counts['sizes']) and len(counts['sizes']) == 5 and counts['free'] == 160, counts['sizes'])
        check('without the purchase every theme is in play', 'alle 8' in await text(free, '#val-themes'), await text(free, '#val-themes'))
        await free.click('#tile-themes')
        check('only the cards of the taster count', 'Kostprobe: %d Karten im Spiel' % counts['free'] in await pool(), await pool())
        check('a theme says how much of it the taster holds, and none is locked',
              '%d von %d Karten' % tuple(counts['a']) in await text(free, '#cats label:has(#cat-a)')
              and await free.locator('#cats button').count() == 0 and await free.is_enabled('#cat-a') and await free.is_visible('#btn-unlock'),
              await text(free, '#cats'))
        if SHOTS:
            await free.screenshot(path=str(SHOTS / 'themes-taster.png'))
        await free.click('#btn-unlock')
        offer = await text(free, '#info-box')
        check('the offer shows the price of the store and all eight themes',
              await free.is_visible('#info') and '9,99' in await text(free, '#shop-buy') and await free.locator('#info-box .perks li').count() == 8, offer)
        shown = await free.evaluate("[...document.querySelectorAll('#info-box .perks li small')].map(e => parseInt(e.textContent, 10))")
        check('the offer counts terms, taster against full game, and shows every theme with all its cards',
              (await text(free, '#shop-versus')).split()[0] == '160' and de(counts['total']) in await text(free, '#shop-versus')
              and shown == counts['per'] and sum(shown) == counts['total'] and ' von ' not in await text(free, '#info-box .perks')
              and 'verbotene' not in offer and 'kein Abo' in offer, (shown, offer))
        if SHOTS:
            await free.screenshot(path=str(SHOTS / 'shop.png'), full_page=True)
        await free.click('#shop-later')
        check('the offer can be put off', await free.is_hidden('#info'))
        await free.click('#btn-unlock')
        await free.click('#shop-buy')
        check('buying is the business of the app', 'storeBuy' in await to_app() and await free.is_disabled('#shop-buy'), await to_app())
        await free.evaluate("window.NativeBridge.onStoreProblem('pending')")
        check('a purchase that waits for approval says so', 'Bestätigung' in await text(free, '#shop-note') and await free.is_enabled('#shop-buy'))
        await free.click('#shop-restore')
        await free.evaluate("window.NativeBridge.onStoreProblem('nothing')")
        check('restoring without a purchase says so', 'storeRestore' in await to_app() and 'Kein früherer Kauf' in await text(free, '#shop-note'))
        await free.click('#shop-buy')
        await free.evaluate("window.NativeBridge.onStoreProblem('cancelled')")
        check('a cancelled purchase needs no words', await free.locator('#shop-note').count() == 0 and await free.is_enabled('#shop-buy'))
        await free.click('#shop-buy')
        await free.evaluate("window.NativeBridge.onStore({owned:true, price:'9,99 €', ready:true})")
        check('after the purchase every card is open',
              await free.is_hidden('#info') and await free.is_hidden('#btn-unlock')
              and 'Im Spiel: %d Karten' % counts['all'] in await pool()
              and '%d Karten' % counts['a'][1] in await text(free, '#cats label:has(#cat-a)') and 'von' not in await text(free, '#cats'), await pool())
        await free.reload()
        await free.wait_for_timeout(150)
        await free.click('#tile-themes')
        check('the app has the last word: without the purchase the taster is back', 'Kostprobe: %d Karten' % counts['free'] in await pool(), await pool())
        await free.click('#sheet-done')

        async def one_game(cards=4):
            drawn = []
            await free.click('#btn-start' if await free.is_visible('#btn-start') else '#btn-again')
            await free.click('#btn-go')
            for _ in range(cards):
                drawn.append(str(await free.text_content('#target')))
                await free.click('#btn-ok')
            await free.click('#btn-pause')
            await free.click('#dlg-box .btn:has-text("Runde beenden")')
            await free.click('#btn-next')
            await free.click('#btn-quit')
            return drawn

        drawn = await one_game()
        check('a free game draws from the taster only', all(term in counts['terms'] for term in drawn), drawn)
        check('the first game ends without a word about buying', await free.is_visible('#scr-end') and await free.is_hidden('#end-offer'))
        await one_game(2)
        check('so does the second', await free.is_hidden('#end-offer') and await free.evaluate("localStorage.getItem('forbiddenWords.games')") == '2')
        asked = await free.evaluate("window.__out.filter(m => m.cmd === 'askReview').length")
        await free.wait_for_timeout(2700)
        check('after the second game the app asks Apple for the question for stars, once, a moment after the result',
              asked == 0 and await free.evaluate("window.__out.filter(m => m.cmd === 'askReview').length") == 1
              and await free.evaluate("localStorage.getItem('forbiddenWords.played')") == '2')
        await one_game(2)
        hint = await text(free, '#end-offer')
        check('the third game ends with a pointer to the full game',
              await free.is_visible('#end-offer') and de(counts['total'] - 160) + ' weitere Begriffe' in hint and 'kein Abo' in hint, hint)
        if SHOTS:
            await free.wait_for_timeout(600)
            await free.screenshot(path=str(SHOTS / 'end-offer.png'))
        box = await free.evaluate("""() => { const r = id => document.getElementById(id).getBoundingClientRect();
            return [r('end-list').bottom, r('end-offer').top, r('end-offer').bottom, r('btn-again').top, r('btn-setup').bottom, innerHeight]; }""")
        check('the pointer sits between the result and the buttons, all on screen',
              box[0] <= box[1] and box[2] <= box[3] and box[4] <= box[5], box)
        await free.click('#end-offer')
        check('the pointer opens the offer', await free.is_visible('#info') and '9,99' in await text(free, '#shop-buy'))
        await free.click('#shop-later')
        # every card of the taster has been played: the next result says that they repeat from now on
        await free.evaluate("""() => { localStorage.setItem('forbiddenWords.games', '0');
            localStorage.setItem('forbiddenWords.used.de', JSON.stringify(GameLogic.taster('de', 20).map(c => c.t))); }""")
        await one_game(2)
        check('once the taster is played through, the pointer comes at once and says so',
              await free.is_visible('#end-offer') and 'wiederholen' in await text(free, '#end-offer'), await text(free, '#end-offer'))
        await free.click('#end-offer')
        await free.click('#shop-buy')
        await free.evaluate("window.NativeBridge.onStore({owned:true, price:'9,99 €', ready:true})")
        check('bought from the result screen, the pointer is gone', await free.is_hidden('#info') and await free.is_hidden('#end-offer'))
        await one_game(2)
        check('the full game never points to the store', await free.is_hidden('#end-offer'))

        # --- legal pages: no link without a target; in the app a link goes to the browser
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='de-DE', device_scale_factor=2)
        legal = await ctx.new_page()
        legal.on('pageerror', lambda e: errors.append(str(e)))
        await legal.add_init_script(FAKE)
        await legal.goto(PAGE)
        check('legal links are off the start screen', await legal.is_hidden('#legal'))
        await legal.click('#tile-more')
        check('help and legal links are directly before the Done button',
              await legal.is_visible('#grp-legal') and await text(legal, '#legal-title') == 'Hilfe & Rechtliches'
              and await legal.locator('#grp-legal + #sheet-done').count() == 1)
        # the targets are constants in the page, so the test changes them in a copy
        source = pathlib.Path(PAGE[len('file://'):]).read_text(encoding='utf-8')
        found = re.findall(r'var LINKS = \{.*?\n\};', source, re.S)
        check('the page has the place for the targets', len(found) == 1)
        empty = found[0] if found else ''
        own = await legal.evaluate("[document.getElementById('link-privacy').href, document.getElementById('link-imprint').href]")
        check('the app links to its own privacy policy and legal notice, in German on a German phone',
              own == ['https://foxley.eu/nogo/datenschutz.html', 'https://foxley.eu/nogo/impressum.html'] and await legal.is_visible('#legal'), own)
        await legal.click('#btn-support')
        support = await legal.evaluate("window.__out.filter(m => m.cmd === 'openSupport')")
        check('the support button asks the app to open a draft in the game language',
              support == [{'cmd': 'openSupport', 'lang': 'de'}], support)
        check('there is a page for each of the five languages',
              all(found[0].count('-%s.html' % lang) == 2 for lang in ('en', 'fr', 'es', 'it')) and found[0].count('https://foxley.eu/nogo/') == 10 if found else False)
        check('the page keeps the screen edges clear once, not twice',
              '--safe-top:env(safe-area-inset-top' in source and 'padding:env(safe-area-inset-top' not in source)
        with tempfile.TemporaryDirectory() as folder:
            def copy(name, links):
                path = pathlib.Path(folder, name)
                path.write_text(source.replace(empty, 'var LINKS = ' + links + ';'), encoding='utf-8')
                return path.as_uri()
            await legal.goto(copy('none.html', "{ privacy: '', imprint: '' }"))
            await legal.click('#tile-more')
            check('support stays visible when the legal links have no target',
                  await legal.is_visible('#btn-support') and await legal.is_hidden('#link-privacy')
                  and await legal.is_hidden('#link-imprint'))
            with_links = copy('links.html', "{ privacy: {de:'https://example.com/datenschutz', en:'https://example.com/privacy'},"
                                            " imprint: 'https://example.com/impressum' }")
            await legal.goto(with_links)
            await legal.click('#tile-more')
            check('legal links show once they have a target',
                  await legal.is_visible('#link-privacy') and await legal.is_visible('#link-imprint')
                  and (await text(legal, '#legal')).split() == ['Support', 'Datenschutz', 'Impressum'], await text(legal, '#legal'))
            if SHOTS:
                await legal.screenshot(path=str(SHOTS / 'legal-links.png'))
            await legal.evaluate("window.__out.length = 0")
            await legal.click('#link-privacy')
            opened = await legal.evaluate("window.__out.filter(m => m.cmd === 'openLink').map(m => m.url)")
            check('in the app a legal link opens in the browser, in the language on screen',
                  opened == ['https://example.com/datenschutz'] and 'example.com' not in legal.url, opened)
            await french.goto(with_links)
            await french.click('#tile-more')
            check('on the web a legal link is a plain link, with the English page as the fallback',
                  await french.get_attribute('#link-privacy', 'href') == 'https://example.com/privacy'
                  and await french.get_attribute('#link-privacy', 'target') == '_blank'
                  and await french.is_hidden('#btn-support')
                  and (await text(french, '#legal')).split() == ['Confidentialité', 'Mentions', 'légales'], await text(french, '#legal'))
            await legal.goto(copy('unsafe.html', "{ privacy: 'https://example.com/privacy', imprint: 'javascript:alert(1)' }"))
            await legal.click('#tile-more')
            check('a target that is not https is not shown',
                  await legal.is_visible('#link-privacy') and await legal.is_hidden('#link-imprint'))

        # --- handover on a narrow phone: a long word in the team name is not broken
        ctx = await browser.new_context(viewport={'width': 320, 'height': 568}, locale='de-DE')
        narrow = await ctx.new_page()
        narrow.on('pageerror', lambda e: errors.append(str(e)))
        await narrow.add_init_script(FAKE)
        await narrow.goto(PAGE)
        await narrow.click('#tile-more')
        check('the language picker fits the settings sheet on a narrow phone',
              await narrow.locator('#sheet').evaluate('(sheet) => sheet.scrollWidth === sheet.clientWidth'))
        await narrow.click('#sheet-done')
        await narrow.fill('#name-0', 'Die Schweigeminuten')
        await narrow.click('#btn-start')
        fits = await narrow.evaluate("(() => { var h = document.querySelector('#scr-hand .bigname'); h.style.overflowWrap = 'normal';"
                                     " var ok = h.scrollWidth <= h.clientWidth + 1; h.style.overflowWrap = ''; return ok; })()")
        check('a long team name fits the handover without a break inside a word', fits)
        check('the handover shows the score on top and the start at the bottom',
              await narrow.evaluate("(() => { var top = id => document.getElementById(id).getBoundingClientRect().top;"
                                    " return top('hand-scores') < top('hand-team') && top('hand-team') < top('btn-go'); })()"))
        if SHOTS:
            await narrow.screenshot(path=str(SHOTS / 'hand-narrow.png'))

        # --- shuffle the players over the teams
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, locale='de-DE', device_scale_factor=2)
        mixer = await ctx.new_page()
        mixer.on('pageerror', lambda e: errors.append(str(e)))
        await mixer.add_init_script(FAKE)
        await mixer.goto(PAGE)
        async def teams():
            return await mixer.evaluate("[...document.querySelectorAll('#team-names .players')].map(l => [...l.querySelectorAll('.pchip .nm')].map(c => c.textContent))")
        crowd = ['Nadin', 'Nana', 'Lian', 'Robert', 'Vinci']
        for i, name in enumerate(crowd):
            await mixer.fill('#player-add-0', name)
            await mixer.press('#player-add-0', 'Enter')
            if i == 1:
                check('with two names there is nothing to shuffle', await mixer.is_hidden('#btn-mix'))
        check('from three names on the shuffle button is there, named for screen readers',
              await mixer.is_visible('#btn-mix') and await mixer.get_attribute('#btn-mix', 'aria-label') == 'Teams mischen')
        if SHOTS:
            await mixer.screenshot(path=str(SHOTS / 'mix-before.png'))
        await mixer.click('#btn-mix')
        first = await teams()
        check('shuffling deals all names evenly to the teams',
              sorted(len(l) for l in first) == [2, 3] and sorted(n for l in first for n in l) == sorted(crowd), first)
        check('a note offers the way back', await mixer.is_visible('#toast') and (await text(mixer, '#toast')).split() == ['Teams', 'neu', 'gemischt', 'Rückgängig'], await text(mixer, '#toast'))
        if SHOTS:
            await mixer.wait_for_timeout(600)
            await mixer.screenshot(path=str(SHOTS / 'mix-after.png'))
        seen = set()
        for _ in range(6):
            before = await teams()
            await mixer.click('#btn-mix')
            after = await teams()
            seen.add(tuple(sorted(after[0])) != tuple(sorted(before[0])))
        check('every further shuffle gives other teams than before', seen == {True}, seen)
        last = await teams()
        await mixer.click('#btn-mix')
        await mixer.click('#toast-act')
        check('undo brings back the teams as they were, and the note goes', await teams() == last and await mixer.is_hidden('#toast'), (await teams(), last))
        # (the test browser sometimes drops the storage of a file page on reload, so the storage is read directly)
        stored = await mixer.evaluate("JSON.parse(localStorage.getItem('forbiddenWords.cfg')).players.slice(0, 2)")
        check('the teams are saved as they stand', stored == last, (stored, last))
        await mixer.click('#btn-mix')
        await mixer.fill('#player-add-1', 'Horst')
        await mixer.press('#player-add-1', 'Enter')
        check('after a change by hand there is nothing to undo any more', await mixer.is_hidden('#toast') and sum(len(l) for l in await teams()) == 6)
        await mixer.click('#tile-rounds')
        await mixer.evaluate("document.getElementById('teams-3').click()")
        await mixer.click('#sheet-done')
        await mixer.click('#btn-mix')
        three = await teams()
        check('with three teams every team gets two of six', [len(l) for l in three] == [2, 2, 2], three)
        if SHOTS:
            await mixer.wait_for_timeout(600)
            await mixer.screenshot(path=str(SHOTS / 'mix-three.png'))

        # --- the game device on a wide screen and on a folding phone that is half open
        ctx = await browser.new_context(viewport={'width': 1000, 'height': 700}, locale='de-DE')
        duo = await ctx.new_page()
        duo.on('pageerror', lambda e: errors.append(str(e)))
        await duo.add_init_script(FAKE)
        await duo.goto(PAGE)
        async def rect(selector):
            return await duo.evaluate("s => { var r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }", selector)
        names_box, start_box = await rect('#team-names'), await rect('#btn-start')
        check('wide start screen: the teams on the left, settings and start on the right',
              names_box[2] <= start_box[0] and (await rect('#tile-time'))[0] >= names_box[2], (names_box, start_box))
        check('the app is asked where the fold is', 'foldInfo' in await duo.evaluate("window.__out.map(m => m.cmd)"))
        # a tablet shows the same picture, larger; a phone and a folded phone stay as they are
        ROOT = "parseFloat(getComputedStyle(document.documentElement).fontSize)"
        check('a screen of 1000 by 700 is not enlarged', await duo.evaluate(ROOT) == 16)
        await duo.set_viewport_size({'width': 1366, 'height': 1024})
        await duo.wait_for_function(ROOT + " > 16")
        big = await duo.evaluate(ROOT)
        names_box, start_box = await rect('#team-names'), await rect('#btn-start')
        check('a tablet lying sideways: two panes, everything about a third larger, and the content uses the width',
              21 < big < 23 and names_box[2] <= start_box[0] and start_box[2] > 1250 and names_box[0] < 60, (big, names_box, start_box))
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'ipad-start-landscape.png'))
        await duo.set_viewport_size({'width': 1024, 'height': 1366})
        await duo.wait_for_function("!document.getElementById('app').classList.contains('cols')")
        big, start_box = await duo.evaluate(ROOT), await rect('#btn-start')
        check('a tablet standing upright: one column, larger, and wider than a phone', 24 < big <= 25.6 and start_box[2] - start_box[0] > 700, (big, start_box))
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'ipad-start-portrait.png'))
        await duo.set_viewport_size({'width': 1000, 'height': 700})
        await duo.wait_for_function(ROOT + " == 16")
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'duo-start-wide.png'))
        await duo.evaluate("window.NativeBridge.onFold({posture:'half', fold:[488, 0, 24, 700]})")
        await duo.click('#tile-themes')
        check('held like a book: a dialog stays on one side of the fold', (await rect('#sheet .dlgbox'))[0] >= 512, await rect('#sheet .dlgbox'))
        await duo.click('#sheet-done')
        await duo.click('#btn-start')
        await duo.click('#btn-go')
        card_box, actions_box = await rect('#scr-play .card'), await rect('#scr-play .actions')
        check('held like a book: the card on one side of the fold, the buttons on the other', card_box[2] <= 490 and actions_box[0] >= 512, (card_box, actions_box))
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'duo-play-book.png'))
        await duo.set_viewport_size({'width': 700, 'height': 1000})
        await duo.evaluate("window.NativeBridge.onFold({posture:'half', fold:[0, 488, 700, 24]})")
        card_box, actions_box, time_box = await rect('#scr-play .card'), await rect('#scr-play .actions'), await rect('#scr-play .timer')
        check('standing like a laptop: the card above the fold; time and buttons below, down to the edge',
              card_box[3] <= 490 and time_box[1] >= 512 and actions_box[1] >= 512 and 940 <= actions_box[3] <= 1000, (card_box, time_box, actions_box))
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'duo-play-laptop.png'))
        # a sheet is longer than half a screen: it starts at the top, and nothing in it lies across the fold
        ACROSS = ("(id => [...document.querySelectorAll(id + ' :is(h2, .seg, .optbox, .legal, .cats > *, .rules > li, .btn, p)')]"
                  ".map(e => e.getBoundingClientRect()).filter(r => r.height && r.top < 512 && r.bottom > 488).length)")
        await duo.evaluate("document.getElementById('btn-pause').click()")
        await duo.evaluate("[...document.querySelectorAll('#dlg-box .btn')].pop().click()")      # end the game
        if await duo.is_visible('#dlg'):
            await duo.evaluate("document.querySelector('#dlg-box .btn').click()")
        await duo.click('#btn-setup')
        for tile, name in (('#tile-more', 'more'), ('#tile-themes', 'themes')):
            await duo.click(tile)
            await duo.wait_for_timeout(120)
            first = await rect('#sheet .group:not([hidden])')
            check('standing like a laptop, the sheet "%s" starts in the upper half and keeps the fold clear' % name,
                  first[1] < 200 and await duo.evaluate(ACROSS + "('#sheet')") == 0, (first, await duo.evaluate(ACROSS + "('#sheet')")))
            if SHOTS:
                await duo.screenshot(path=str(SHOTS / ('duo-sheet-%s-laptop.png' % name)))
            await duo.click('#sheet-done')
        await duo.click('#btn-rules')
        await duo.wait_for_timeout(120)
        check('the rules keep the fold clear as well', await duo.evaluate(ACROSS + "('#info')") == 0 and (await rect('#info-box h2'))[1] < 200)
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'duo-rules-laptop.png'))
        await duo.click('#info-box .btn')
        await duo.click('#btn-start')
        await duo.click('#btn-go')
        await duo.set_viewport_size({'width': 620, 'height': 620})
        await duo.evaluate("window.NativeBridge.onFold({posture:'half', fold:[0, 298, 620, 24]})")
        await duo.evaluate("(() => { var ul = document.getElementById('forbidden-list'); ul.textContent = '';"
                           " ['Bauchschmerzen', 'Kirschkernkissen', 'Wärmeempfinden', 'Gummiverschluss', 'Wasserkocher'].forEach(w => { var li = document.createElement('li'); li.textContent = w; ul.append(li); });"
                           " document.getElementById('target').textContent = 'Wärmflasche';"
                           " window.dispatchEvent(new Event('resize')); })()")
        check('the card of a turn on a low half is not cut off either', await duo.evaluate(INSIDE + "('#scr-play .card')"),
              await duo.evaluate("document.getElementById('forbidden-list').style.zoom"))
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'duo-play-laptop-low.png'))
        await duo.set_viewport_size({'width': 700, 'height': 1000})
        await duo.evaluate("window.NativeBridge.onFold({posture:'half', fold:[0, 488, 700, 24]})")
        await duo.evaluate("window.NativeBridge.onFold({posture:'closed', fold:null})")
        await duo.set_viewport_size({'width': 390, 'height': 560})
        order = [(await rect(s))[1] for s in ('#scr-play .playtop', '#scr-play .timer', '#scr-play .card', '#scr-play .actions')]
        check('closed, on the small outer screen: one column again, in the order score, time, card, buttons',
              order == sorted(order) and await duo.evaluate("!/cols|rows|folded/.test(document.getElementById('app').className)"), order)
        check('a fold report that makes no sense is ignored',
              await duo.evaluate("(() => { window.NativeBridge.onFold({posture:'half', fold:['x', 0, 1, 2]}); window.NativeBridge.onFold({posture:'half'}); window.NativeBridge.onFold(null);"
                                 " return !/folded/.test(document.getElementById('app').className); })()"))
        if SHOTS:
            await duo.screenshot(path=str(SHOTS / 'duo-play-closed.png'))

        # --- the app is never asked for the microphone
        await relay.pump()
        sent = relay.commands | set(await solo.evaluate("window.__out.map(m => m.cmd)")) | set(await to_app())
        check('only sound, connection, store, fold and link commands go to the app',
              sent <= {'sfx', 'peerStart', 'peerStop', 'peerSend', 'peerAnswer', 'askReview', 'qrCode', 'share', 'storeInfo', 'storeBuy', 'storeRestore', 'foldInfo', 'openLink'} and 'sfx' in sent, sent)

        check('no script errors', not errors, errors)
        await browser.close()
    print('failed:', len(failed))
    sys.exit(1 if failed else 0)


asyncio.run(main())
