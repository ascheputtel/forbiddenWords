#!/usr/bin/env python3
"""Plays the game on two simulated devices (game device and table device) in a browser.

The native parts (connection, microphone) are replaced by a small relay in this script, so
this checks the game's own behaviour, not the iOS code. Needs Playwright.

Run from anywhere:  python3 tools/test_table.py [screenshot-directory]
"""
import asyncio
import pathlib
import re
import sys

from playwright.async_api import async_playwright

PAGE = pathlib.Path(__file__).resolve().parent.parent.joinpath('ios/VerboteneWoerter/Web/game.html').as_uri()
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
FAKE = ("window.__out=[];window.__sfx=[];window.webkit={messageHandlers:{game:{postMessage:function(m){"
        "if(m.cmd==='sfx')window.__sfx.push(m.name);window.__out.push(JSON.parse(JSON.stringify(m)))}}}};")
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
    """Stands in for PeerLink.swift and SpeechListener.swift."""

    def __init__(self, game, table):
        self.pages = {'game': game, 'table': table}
        self.roles = {}
        self.linked = False
        self.hold = False       # keeps the connection down for a test step
        self.meter = {}         # last microphone command of each device
        self.listening = {}     # is speech recognition running on a device

    async def pump(self, rounds=4):
        for _ in range(rounds):
            for name, page in self.pages.items():
                other = self.pages['table' if name == 'game' else 'game']
                for msg in await page.evaluate("window.__out.splice(0)"):
                    cmd = msg.get('cmd')
                    if cmd == 'peerStart':
                        self.roles[name] = msg['role']
                    elif cmd == 'peerStop':
                        self.roles.pop(name, None)
                    elif cmd == 'peerSend' and self.linked:
                        await other.evaluate("m => window.NativeBridge.onPeerMessage('peer', m)", msg['data'])
                    elif cmd == 'meter':
                        self.meter[name] = bool(msg.get('on'))
                        if msg.get('on'):
                            await page.evaluate("window.NativeBridge.onMeter(true, '')")
                    elif cmd == 'start':
                        self.listening[name] = True
                        await page.evaluate("window.NativeBridge.onState('listening', 'Hört zu.')")
                    elif cmd == 'hints':
                        # the app starts a fresh transcript for every card
                        await page.evaluate("window.NativeBridge.onReset()")
                    elif cmd == 'stop':
                        self.listening[name] = False
                        await page.evaluate("window.NativeBridge.onState('ready', '')")
            want = self.roles.get('game') == 'game' and self.roles.get('table') == 'table'
            if want != self.linked and not self.hold:
                await self.link(want)

    async def link(self, on):
        self.linked = on
        await self.pages['game'].evaluate("l => window.NativeBridge.onPeers(l)", [{'id': 't', 'name': 'iPad'}] if on else [])
        await self.pages['table'].evaluate("l => window.NativeBridge.onPeers(l)", [{'id': 'g', 'name': 'iPhone'}] if on else [])

    async def levels(self, game_db, table_db, ms):
        """Both microphones report a level ten times per second."""
        for _ in range(ms // 100):
            await self.pages['game'].evaluate("d => window.NativeBridge.onLevel(d)", game_db)
            await self.pages['table'].evaluate("d => window.NativeBridge.onLevel(d)", table_db)
            await self.pump(1)
            await asyncio.sleep(0.1)


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        errors = []
        pages = []
        for size in ({'width': 390, 'height': 844}, {'width': 820, 'height': 1180}):
            ctx = await browser.new_context(viewport=size)       # separate storage per device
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

        async def hints():
            await relay.pump()
            return await game.evaluate("document.getElementById('target').textContent"), \
                await game.evaluate("[...document.querySelectorAll('#forbidden-list li')].map(l => l.textContent)")

        # --- connect
        check('settings box is shown in the app', await game.is_visible('#grp-table'))
        await game.check('#table-on')
        await table.click('#table-be')
        await relay.pump()
        check('game device shows the connection', 'Verbunden mit: iPad' in await text(game, '#table-status'))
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
        roster = await text(table, '#tb-roster')
        check('table lists the teams with their players', 'Lena, Tom' in roster and 'Mia' in roster, roster)
        await shot(game, 'game-names')
        await shot(table, 'table-waiting')

        # --- calibration: table microphone is 6 dB less sensitive
        await game.click('#table-cal')
        await relay.levels(-30, -36, 5000)
        check('calibration result', 'Abgleich: +6 dB' in await text(game, '#table-levels'), await text(game, '#table-levels'))
        await shot(game, 'game-settings')

        # --- the general switch in the settings: no recognition, and the table microphone goes off too
        await game.uncheck('#mic-on')
        await asyncio.sleep(1.1)
        await relay.pump()
        check('switch off: table device stops measuring', relay.meter.get('table') is False and 'ausgeschaltet' in await text(table, '#tb-mic'), relay.meter)
        await game.check('#mic-on')
        await asyncio.sleep(1.1)
        await relay.pump()
        check('switch on: table device measures again', relay.meter.get('table') is True and 'misst hier nur die Lautstärke' in await text(table, '#tb-mic'), relay.meter)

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
        check('card names the explainer', 'Lena erklärt · Team Blau' in await text(game, '#card-team'))
        check('buzzer is enabled', await table.is_enabled('#tb-buzz'))
        await shot(table, 'table-play')

        # --- pause from the table device: both devices show the pause menu, either may continue
        await table.click('#tb-pause')
        await relay.pump()
        menu = await text(table, '#dlg-box')
        check('table pause stops the game on both devices',
              await game.is_visible('#dlg') and await table.is_visible('#dlg') and 'Kurz angehalten' in await text(game, '#dlg-box') and 'Kurz angehalten' in menu and 'Sekunden übrig' in menu, menu)
        check('table menu continues and switches recognition, ending stays with the handheld',
              'Weiterspielen' in menu and 'Spracherkennung ausschalten' in menu and 'beenden' not in menu and 'Spiel beenden' in await text(game, '#dlg-box'), menu)
        await table.click('#dlg-box .btn:has-text("Weiterspielen")')
        await relay.pump()
        check('table continues the game', await game.is_hidden('#dlg') and await table.is_hidden('#dlg') and await table.is_enabled('#tb-buzz'))
        await game.click('#btn-pause')
        await relay.pump()
        check('pause on the handheld shows on the table too', await table.is_visible('#dlg') and 'Kurz angehalten' in await text(table, '#dlg-box'))
        await game.click('#dlg-box .btn:has-text("Weiterspielen")')
        await relay.pump()
        check('continuing on the handheld closes the menu on the table', await table.is_hidden('#dlg') and await game.is_hidden('#dlg'))

        # --- the recognition switch on the table device
        await table.click('#tb-listen')
        await relay.pump()
        check('table switches recognition off', relay.listening.get('game') is False and 'einschalten' in await text(table, '#tb-listen'), relay.listening)
        await table.click('#tb-listen')
        await relay.pump()
        check('table switches recognition on again', relay.listening.get('game') is True and 'ausschalten' in await text(table, '#tb-listen'), relay.listening)

        # --- buzzer: the time stops and the table decides whether the buzz was justified
        target, words = await hints()
        await table.click('#tb-buzz')
        await relay.pump()
        left = await text(game, '#t-num')
        check('buzzer stops the game without a deduction', 'Team Blau 0' in await score() and 'Die Zeit steht' in await text(game, '#dlg-box'), await score())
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
              'Team Blau 0' in await score() and target == (await hints())[0] and await game.is_hidden('#dlg') and await table.is_enabled('#tb-buzz'), await score())
        await table.click('#tb-buzz')
        await relay.pump()
        await table.click('#dlg-box .btn:has-text("Verstoß von Lena")')
        await relay.pump()
        check('accepted buzz costs a point and brings a new card', 'Team Blau -1' in await score() and target != (await hints())[0], await score())
        check('table follows to the new card', (await hints())[0] in await text(table, '#tb-target'))
        check('table shows the new score', 'Team Blau -1' in (await text(table, '#tb-scores')).replace('\n', ' '))
        await asyncio.sleep(0.9)

        # --- the card stays on the table device, next to the buzzer, and can be hidden
        target, words = await hints()
        card = await text(table, '#tb-card')
        check('table shows the card of the turn all the time',
              await table.is_visible('#tb-card') and await table.is_visible('#tb-buzz') and target in card and all(w in card for w in words), card)
        await shot(table, 'table-card')
        await table.click('#tb-peek')
        check('card can be hidden', await table.is_hidden('#tb-card') and await table.is_visible('#tb-buzz') and 'Karte zeigen' in await text(table, '#tb-peek'))
        await table.click('#tb-peek')
        check('and shown again', await table.is_visible('#tb-card') and 'Karte verbergen' in await text(table, '#tb-peek'))

        # --- forbidden word, loud on the game device: the table decides
        await relay.levels(-28, -44, 800)
        await game.evaluate("w => window.NativeBridge.onHeard('das ist so ein Ding mit ' + w, false)", words[0])
        await relay.pump()
        check('game device waits for the table', 'Tischgerät' in await text(game, '#dlg-box'))
        check('game device has no buttons', await game.locator('#dlg-box .btn').count() == 0)
        asked = await text(table, '#dlg-box')
        check('table asks the question by name', words[0] in asked and 'Wer hat es gesagt?' in asked and 'Verstoß von Lena' in asked, asked)
        await shot(table, 'table-question')
        await table.click('#dlg-box .btn:has-text("Verstoß von Lena")')
        await relay.pump()
        check('answer costs a point and closes both dialogs',
              'Team Blau -2' in await score() and await game.is_hidden('#dlg') and await table.is_hidden('#dlg'), await score())

        # --- forbidden word, loud on the table device: still the same as a buzz, the levels are only a hint
        await asyncio.sleep(1.7)
        target, words = await hints()
        await relay.levels(-44, -24, 800)
        await game.evaluate("w => window.NativeBridge.onHeard('ist es vielleicht ' + w, false)", words[1])
        await relay.pump()
        asked = await text(table, '#dlg-box')
        check('forbidden word always stops the game and asks the table',
              words[1] in asked and 'Am Tisch war es lauter' in asked and 'Richtig geraten: 1 Punkt' in asked
              and 'Die Zeit steht' in await text(game, '#dlg-box'), asked)
        await table.click('#dlg-box .btn:has-text("Nichts, weiterspielen")')
        await relay.pump()
        check('rejected word: no deduction, same card',
              'Team Blau -2' in await score() and target == (await hints())[0] and await game.is_hidden('#dlg'), await score())
        await relay.levels(-44, -24, 600)

        # --- target word, loud on the table device: the table is asked, the team gets the point
        await game.evaluate("window.NativeBridge.onReset()")
        await game.evaluate("w => window.NativeBridge.onHeard('ist es ' + w, false)", target)
        await relay.pump()
        check('nothing is counted before the answer', 'Team Blau -2' in await score(), await score())
        asked = await text(table, '#dlg-box')
        check('table is asked with the hint from the levels', target in asked and 'Am Tisch war es lauter' in asked, asked)
        await shot(table, 'table-target')
        await table.click('#dlg-box .btn:has-text("Richtig geraten")')
        await relay.pump()
        check('point for the team', 'Team Blau -1' in await score() and await game.is_hidden('#dlg'), await score())

        # --- the same again, but the table says the explainer said it
        await asyncio.sleep(0.2)
        target, words = await hints()
        await relay.levels(-44, -24, 600)
        await game.evaluate("window.NativeBridge.onReset()")
        await game.evaluate("w => window.NativeBridge.onHeard(w, false)", target)
        await relay.pump()
        await table.click('#dlg-box .btn:has-text("Verstoß von Lena")')
        await relay.pump()
        check('foul of the person explaining', 'Team Blau -2' in await score() and await table.is_hidden('#dlg'), await score())

        # --- target word, loud on the game device: the explainer may have said it
        await asyncio.sleep(1.7)
        target, words = await hints()
        await relay.levels(-26, -45, 800)
        await game.evaluate("window.NativeBridge.onReset()")
        await game.evaluate("w => window.NativeBridge.onHeard('das heisst ' + w, false)", target)
        await relay.pump()
        asked = await text(table, '#dlg-box')
        check('table is asked who said the word, without a remark about the handheld',
              'Wer hat es gesagt' in asked and 'Spielgerät' not in asked and 'lauter' not in asked, asked)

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

        # --- timers agree
        left_game = int(await text(game, '#t-num'))
        left_table = int(await text(table, '#tb-num'))
        check('both devices show the same time', abs(left_game - left_table) <= 1, (left_game, left_table))

        # --- a buzz can also end in a point: the microphone missed a correct guess
        before = int(re.search(r'Team Blau (-?\d+)', await score()).group(1))
        target = (await hints())[0]
        await table.click('#tb-buzz')
        await relay.pump()
        await table.click('#dlg-box .btn:has-text("Richtig geraten")')
        await relay.pump()
        after = int(re.search(r'Team Blau (-?\d+)', await score()).group(1))
        check('buzz with a correct guess gives a point and a new card', after == before + 1 and target != (await hints())[0], (before, after))

        # --- the switch in the pause menu: off during a turn, the game goes on without recognition
        target, words = await hints()
        await game.click('#btn-pause')
        await game.click('#dlg-box .btn:has-text("Spracherkennung ausschalten")')
        await relay.pump()
        check('pause menu switches recognition off', relay.listening.get('game') is False and await game.is_hidden('#mic-live'), relay.listening)
        await asyncio.sleep(0.9)                # the buzzer is locked for a moment after the last press
        check('and the turn goes on', await game.is_hidden('#dlg') and await table.is_enabled('#tb-buzz'))
        await game.evaluate("w => window.NativeBridge.onHeard('das ist ' + w, false)", words[0])
        await relay.pump()
        check('a late result does not stop the game any more', await game.is_hidden('#dlg') and await table.is_hidden('#dlg'))
        await game.click('#btn-pause')
        await game.click('#dlg-box .btn:has-text("Spracherkennung einschalten")')
        await relay.pump()
        check('pause menu switches recognition on again', relay.listening.get('game') is True and await game.is_visible('#mic-live'))

        # --- end of the turn: the table shows who is up next, large
        await game.click('#btn-pause')
        await game.click('#dlg-box .btn:has-text("Runde beenden")')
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
        await shot(game, 'game-win')
        await shot(table, 'table-win')
        await game.click('#btn-setup')
        await relay.pump()
        check('the party ends with the game', await game.is_hidden('#confetti') and await table.is_hidden('#confetti') and await table.is_hidden('#tb-caption'))

        # --- leaving table mode
        await table.click('#tb-leave')
        await relay.pump()
        check('table device returns to the settings', await table.is_visible('#scr-setup'))
        check('game device searches for a table device again', 'Suche Tischgerät' in await text(game, '#table-status'), await text(game, '#table-status'))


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
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844})
        solo = await ctx.new_page()
        solo.on('pageerror', lambda e: errors.append(str(e)))
        await solo.add_init_script(FAKE)
        await solo.add_init_script("if(!localStorage.getItem('forbiddenWords.cfg'))"
                                   "localStorage.setItem('forbiddenWords.cfg',JSON.stringify({cats:['a','i']}))")
        await solo.goto(PAGE)
        stats = await solo.evaluate("""() => {
            const L = GameLogic, count = ages => L.CARDS.filter(c => L.suits(c, ages)).length;
            return {jye: count(['j','y','e']), kjye: count(['k','j','y','e']), e: count(['e'])}; }""")

        async def toggle(box):
            await solo.evaluate("id => document.getElementById(id).click()", box)

        async def chosen(host):
            return await solo.evaluate("h => [...document.querySelectorAll(h + ' input')].filter(i => i.checked).map(i => i.id.slice(4)).sort().join('')", host)

        check('older settings keep their themes and get the new ones', await chosen('#cats') == 'abeino', await chosen('#cats'))
        check('teenagers, young adults and adults are preselected', await chosen('#ages') == 'ejy', await chosen('#ages'))
        await toggle('cat-f')
        await toggle('cat-s')
        check('all themes: number of cards in play', 'Im Spiel: %d Karten' % stats['jye'] in await text(solo, '#pool-count'), await text(solo, '#pool-count'))
        if SHOTS:
            await solo.screenshot(path=str(SHOTS / 'setup-ages.png'), full_page=True)
        await toggle('age-k')
        check('with children only the cards all four groups know', 'Im Spiel: %d Karten' % stats['kjye'] in await text(solo, '#pool-count')
              and stats['kjye'] < stats['jye'], await text(solo, '#pool-count'))
        for group in 'kjy':
            await toggle('age-' + group)
        check('adults only: more cards again', 'Im Spiel: %d Karten' % stats['e'] in await text(solo, '#pool-count') and stats['e'] > stats['jye'])
        await toggle('age-e')
        check('without an age group the game cannot start', await solo.is_disabled('#btn-start') and 'Altersgruppe' in await text(solo, '#btn-start'))
        await toggle('age-k')
        check('with an age group it can', await solo.is_enabled('#btn-start') and 'Spiel starten' in await text(solo, '#btn-start'))

        plan = await solo.evaluate("""() => {
            const L = GameLogic, pool = L.CARDS.filter(c => L.suits(c, ['k'])).map(c => c.t);
            const used = pool.slice(3);
            localStorage.setItem('forbiddenWords.used', JSON.stringify(used));
            return {pool, fresh: pool.slice(0, 3), oldest: used.slice(0, 40)}; }""")
        await solo.click('#btn-start')
        await solo.click('#btn-go')
        drawn = []
        for _ in range(8):
            drawn.append(await solo.evaluate("document.getElementById('target').textContent"))
            await solo.click('#btn-skip')
        memory = await solo.evaluate("JSON.parse(localStorage.getItem('forbiddenWords.used'))")
        check('cards nobody has seen come first', sorted(drawn[:3]) == sorted(plan['fresh']), drawn)
        check('then the cards that were played longest ago', all(t in plan['oldest'] for t in drawn[3:]), drawn)
        check('no card comes twice', len(set(drawn)) == len(drawn), drawn)
        check('only cards that children know', all(t in plan['pool'] for t in drawn), drawn)
        check('played cards move to the end of the memory', memory[-9:-1] == drawn and len(set(memory)) == len(memory), memory[-9:])

        check('no script errors', not errors, errors)
        await browser.close()
    print('failed:', len(failed))
    sys.exit(1 if failed else 0)


asyncio.run(main())
