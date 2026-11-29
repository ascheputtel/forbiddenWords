import asyncio, json, pathlib
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        ctx=await b.new_context(viewport={'width':390,'height':844})
        pg=await ctx.new_page(); errs=[]
        pg.on('pageerror',lambda e: errs.append(str(e)))
        await pg.add_init_script("window.__msgs=[];window.webkit={messageHandlers:{game:{postMessage:function(m){window.__msgs.push(m)}}}};")
        await pg.goto(pathlib.Path(__file__).resolve().parent.parent.joinpath('ios/VerboteneWoerter/Web/game.html').as_uri()); await pg.wait_for_timeout(300)
        print('status:',await pg.inner_text('#mic-status'))
        await pg.click('#btn-start'); await pg.click('#btn-go'); await pg.wait_for_timeout(200)
        msgs=await pg.evaluate('window.__msgs'); print('msgs:',json.dumps(msgs,ensure_ascii=False))
        hints=[m for m in msgs if m['cmd']=='hints'][-1]['words']
        await pg.evaluate("window.NativeBridge.onState('listening','Hört zu. Die Erkennung läuft auf dem iPhone. Sag etwas zum Testen.')")
        await pg.evaluate("window.NativeBridge.onReset()")
        await pg.evaluate("t=>window.NativeBridge.onHeard('also das ist so ein Ding',false)")
        print('dialog after harmless text:',await pg.is_hidden('#dlg'))
        await pg.evaluate("w=>window.NativeBridge.onHeard('also das ist so ein Ding mit '+w,false)",hints[2])
        print('dialog hidden after forbidden word:',await pg.is_hidden('#dlg'),'|',(await pg.inner_text('#dlg-box')).replace('\n',' / '))
        score_before=await pg.inner_text('#play-scores')
        await pg.click('#dlg-box .btn:nth-of-type(1)'); await pg.wait_for_timeout(100)
        print('score:',score_before.replace('\n',' '),'->',(await pg.inner_text('#play-scores')).replace('\n',' '))
        msgs=await pg.evaluate('window.__msgs'); h2=[m for m in msgs if m['cmd']=='hints'][-1]['words']
        # stale transcript of the old card must not fire on the new card; then say the new target
        await pg.evaluate("w=>window.NativeBridge.onHeard('also das ist so ein Ding mit '+w,true)",hints[2])
        await pg.evaluate("window.NativeBridge.onReset()")
        print('dialog hidden after stale final:',await pg.is_hidden('#dlg'))
        await pg.evaluate("w=>window.NativeBridge.onHeard('ist es '+w,false)",h2[0])
        print('target dialog:',(await pg.inner_text('#dlg-box')).replace('\n',' / '))
        print('sfx sent:',[m['name'] for m in (await pg.evaluate('window.__msgs')) if m['cmd']=='sfx'],'errors',errs)
        await b.close()
asyncio.run(main())
