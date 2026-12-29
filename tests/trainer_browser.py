"""Exercise the real loopback server from the Console origin with a simulated account."""
import contextlib
import io
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from console_browser import STUB, ROOT
sys.path.insert(0,str(ROOT))
from nietzsche_monitor import TrainingMonitor, CONSOLE

SITE = CONSOLE + '/Nietzsche-Console/'
def check(browser, live=False):
    ctx = browser.new_context(viewport={'width':1320,'height':880},ignore_https_errors=live)
    ctx.add_init_script(STUB)
    ctx.grant_permissions(['local-network-access'],origin=CONSOLE)
    run=TrainingMonitor('Test model')
    with contextlib.redirect_stdout(io.StringIO()):
        run.start()
    url='http://127.0.0.1:%s/metrics' % run._http.server_port
    errors=[]
    remote=[]
    def respond(route):
        u=route.request.url
        if u=='https://trainer.example/metrics':
            remote.append(route.request.all_headers())
            return route.fulfill(json={'name':'Remote <b>demo</b>','epoch':18,'step':360,
                      'val_loss':0.95,'updated_at':'2001-01-01T00:00:00Z'},
                      headers={'Access-Control-Allow-Origin':CONSOLE})
        if u==url:
            return route.continue_()
        if u.startswith(SITE):
            if live:
                return route.continue_()
            path=ROOT/(urlsplit(u).path[len(urlsplit(SITE).path):] or 'index.html')
            if path.is_file():return route.fulfill(path=path)
        route.abort()
    ctx.route('**/*',respond)
    p=ctx.new_page()
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('console',lambda msg:print(msg.text[:240]) if msg.type=='error' and '127.0.0.1' in msg.text and run._key not in msg.text else None)
    p.set_default_timeout(20000 if live else 6000)
    def capture(name):
        if os.getenv('PROOF'):p.screenshot(path=str(Path(os.environ['PROOF'])/(name+'.png')))
    def fits():
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth && content.scrollWidth <= content.clientWidth+1')
    try:
        res=p.goto(SITE+'?v=2210#monitor')
        assert res.body()==(ROOT/'index.html').read_bytes()
        p.click('[data-tab=setup]')
        p.wait_for_selector('#tl-form')
        fits()
        capture('connect')
        p.fill('#tl-url',url)
        p.fill('#tl-key','incorrect')
        p.click('#tl-form [type=submit]')
        p.wait_for_selector('.tl-error:not(:empty)')
        assert 'Access denied' in p.inner_text('.tl-error'),p.inner_text('.tl-error')
        p.fill('#tl-key',run._key)
        p.click('#tl-form [type=submit]')
        p.wait_for_selector('.tl-board')
        assert 'Waiting' in p.inner_text('.tl-state')
        for i in range(1,9):
            run.log(epoch=i,step=i*10,loss=3/i,accuracy=.1*i,total_epochs=15,total_steps=150,
                    checkpoint='E4' if i==4 else None)
        p.click('[data-tab=refresh]')
        p.get_by_text('8 / 15',exact=True).wait_for()
        assert '80%' in p.inner_text('.tl-board') and 'E4' in p.inner_text('.tl-board')
        assert p.locator('.tl-board svg').count()==2
        assert not p.evaluate('(secret)=>[JSON.stringify(localStorage),JSON.stringify(sessionStorage),JSON.stringify(state),location.href,document.body.innerHTML].some(item=>item.includes(secret))',run._key)
        capture('trainer')
        for width in (320,390,768,1024,1400):
            p.set_viewport_size({'width':width,'height':830})
            fits()
            if width==390:capture('mobile')
        p.click('#nav [data-page="Notes"]')
        p.click('#nav [data-page="Training Monitor"]')
        p.wait_for_selector('.tl-board')
        run.log(epoch=9,step=90,loss=.25,accuracy=.85)
        p.get_by_text('9 / 15',exact=True).wait_for(timeout=15000)
        with contextlib.redirect_stdout(io.StringIO()):run.rotate_key()
        p.click('[data-tab=refresh]')
        p.wait_for_selector('#tl-form')
        assert 'Access denied' in p.inner_text('.tl-error')
        assert p.input_value('#tl-key')==''
        p.fill('#tl-url',url)
        p.fill('#tl-key',run._key)
        run.finish()
        p.click('#tl-form [type=submit]')
        p.wait_for_selector('.tl-board')
        assert 'completed' in p.inner_text('.tl-state').lower()
        p.click('[data-tab=off]')
        assert p.locator('.tl-board').count()==0 and p.input_value('#tl-key')==''
        p.fill('#tl-url','https://trainer.example/metrics')
        p.fill('#tl-key','example-read-scope')
        p.click('#tl-form [type=submit]')
        p.wait_for_selector('.tl-board')
        assert 'Stale report'.lower() in p.inner_text('.tl-state').lower()
        assert p.locator('.tl-head h2').inner_text()=='Remote <b>demo</b>'
        assert not p.locator('.tl-head h2 b').count()
        assert remote[-1]['authorization']=='Bearer example-read-scope'
        assert 'cookie' not in remote[-1] and 'referer' not in remote[-1]
        assert 'x-appwrite-jwt' not in remote[-1]
        p.click('[data-tab=off]')
        p.click('[data-tab=native]')
        p.wait_for_selector('.native-monitor-view')
        assert not errors,errors
        print('Hosted' if live else 'Local','Console connected to real Python helper, rejected wrong/revoked keys, auto-updated and disconnected.')
    finally:
        run.close()
        ctx.close()

if __name__=='__main__':
    live='--live' in sys.argv
    with sync_playwright() as pw:
        opts={'proxy':{'server':os.environ['HTTPS_PROXY'],'bypass':'127.0.0.1,localhost'}} if live else {}
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,**opts)
        check(browser,live)
        browser.close()
