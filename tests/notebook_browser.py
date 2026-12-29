"""Browser integration with a simulated Colab port proxy and a real helper server."""
import os
import sys
import types
from urllib.parse import urlsplit
from urllib.request import Request,urlopen
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from console_browser import STUB, ROOT
sys.path.insert(0,str(ROOT))
from nietzsche_monitor import TrainingMonitor, CONSOLE

SITE = CONSOLE+'/Nietzsche-Console/'
NOTEBOOK='https://notebook.test/'
KERNEL='https://example-colab.googleusercontent.com'

def check(browser,live=False):
    frame={}
    def panel(port,path,**opts):
        assert not opts['cache_in_notebook']
        frame.update(port=port,path=path)
    colab=types.ModuleType("google.colab")
    colab.output=types.SimpleNamespace(serve_kernel_port_as_iframe=panel)
    with patch.dict(sys.modules,{"google.colab":colab}):
        run=TrainingMonitor('Colab test').start_colab()
    run.log(epoch=11,step=220,loss=.93)
    ctx=browser.new_context(ignore_https_errors=live)
    ctx.add_init_script(STUB)
    requests=[]
    def serve(route):
        u=route.request.url
        if u==NOTEBOOK:
            return route.fulfill(content_type='text/html',body='<iframe width="650" height="220" src="'+KERNEL+frame['path']+'"></iframe>')
        if u.startswith(KERNEL+'/'):
            path=urlsplit(u).path
            headers={}
            if path=='/metrics':
                requests.append(path)
                headers['X-Trainer-Key']=route.request.headers['x-trainer-key']
            with urlopen(Request('http://127.0.0.1:'+str(frame['port'])+path,headers=headers),timeout=3) as response:
                return route.fulfill(content_type=response.headers['Content-Type'],body=response.read())
        if u.startswith(SITE):
            if live:return route.continue_()
            path=ROOT/(urlsplit(u).path[len(urlsplit(SITE).path):] or 'index.html')
            if path.is_file():return route.fulfill(path=path)
        return route.abort()
    ctx.route('**/*',serve)
    try:
        page=ctx.new_page()
        page.goto(NOTEBOOK)
        box=page.frame_locator('iframe')
        with ctx.expect_page() as popup:
            box.get_by_text('Open Training Monitor',exact=False).click()
        app=popup.value
        app.set_default_timeout(22000 if live else 8000)
        app.bring_to_front()
        app.wait_for_selector('.tl-offer:not([hidden])')
        assert not requests
        assert KERNEL in app.inner_text('.tl-offer')
        app.get_by_role('button',name='Connect notebook').click()
        app.wait_for_selector('.tl-board')
        assert 'Colab test' in app.inner_text('.tl-board')
        assert app.locator('.tl-stat strong').first.inner_text()=='11'
        run.log(epoch=12,step=240,loss=.84,accuracy=.43)
        app.click('[data-tab=refresh]')
        app.get_by_text('43%',exact=True).first.wait_for()
        assert len(requests)>=2
        assert run._key not in app.content()
        app.click('[data-tab=off]')
        assert not app.locator('.tl-board').count()
        box.get_by_text('Stop sharing').click()
        print('Simulated Colab port with real kernel helper passed consent, metrics, refresh and disconnect.')
    finally:
        ctx.close()
        run.close()

if __name__=='__main__':
    live='--live' in sys.argv
    with sync_playwright() as pw:
        opts={'proxy':{'server':os.environ['HTTPS_PROXY']}} if live else {}
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,**opts)
        check(browser,live)
        browser.close()
