"""Verify manual import, saved runs and the native monitor using simulated data."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from console_browser import STUB

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://nietzschesystems.github.io/Nietzsche-Console/'
def check(browser):
    context=browser.new_context(viewport={'width':1280,'height':820})
    context.add_init_script(STUB)
    requests,errors=[],[]
    def respond(route):
        u=route.request.url
        requests.append(u)
        if u.startswith(SITE):
            f=ROOT/(urlsplit(u).path[len(urlsplit(SITE).path):] or 'index.html')
            if f.is_file():return route.fulfill(path=f)
        route.abort()
    context.route('**/*',respond)
    p=context.new_page()
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.set_default_timeout(9000)
    p.goto(SITE+'#studio')
    p.wait_for_selector('#lab-runs')
    assert not p.locator('iframe, #studioLive').count()
    # Load a saved copy from a previous release and add a manual evaluation.
    p.evaluate("""() => {
      state.mlRuns=[{id:'saved',projectId:'',name:'Previously saved',status:'Evaluated',
        epoch:8,loss:2.3,checkpoint:'Nietzsche 0.11 · E8',updated:new Date().toISOString()}];
      show('Studio');
    }""")
    original=p.evaluate('state.mlRuns[0]')
    p.set_input_files('#labReport',{'name':'report.json','mimeType':'application/json',
        'buffer':json.dumps({'version':'0.11','epoch':9,'accuracy':0.25,'loss':2.1}).encode()})
    p.click('#labReview')
    assert p.input_value('#runAcc')=='25'
    p.click('#editorForm [type=submit]')
    p.wait_for_function("statusOf()==='Cloud synced'")
    p.reload()
    p.wait_for_selector('.runItem')
    assert p.locator('.runItem').count()==2
    p.click('#dock-compare')
    assert p.locator('#baseRun option').count()==2
    assert 'Previously saved' in p.inner_text('#baseRun')
    assert not p.locator('iframe, #studioLive').count()
    assert not any('studio-training.js' in u or '/read_monitor/' in u for u in requests)
    # Supply illustrative metrics at the dashboard boundary. The Appwrite
    # transport and session handling have separate tests in monitor_page.test.cjs.
    p.evaluate("""() => {
      const mount=window.NietzscheMonitorDashboard.mount;
      window.testMounts=0;
      window.NietzscheMonitorDashboard.mount=(el,request,...args)=>{
        window.testMounts++;
        return mount(el, async path=>{
          const model={version:'0.11',latestWeight:42,weights:1,historyReports:[],tests:{},
            report:{end:42},rows:[{epoch:42,loss:2,accuracy:.375,perplexity:7.39}]};
          const data=path==='/api/snapshot'?{models:[model],errors:[],revision:'a'.repeat(64)}:
            {heartbeat:{version:'0.11',updated_at:new Date().toISOString(),epoch:43,status:'training',step:1,steps:5}};
          return {ok:true,status:200,json:async()=>({status:'success',checkedAt:new Date().toISOString(),...data})};
        },...args);
      };
    }""")
    for link in ['#dock-monitor','#nav [data-page="Training Monitor"]']:
        p.click(link)
        p.get_by_text('37.50%',exact=True).first.wait_for()
        assert p.locator('#monitorViewport .native-monitor-view').count()==1
        assert not p.locator('#monitorViewport iframe').count()
        assert 'E42' in p.inner_text('#modelNote')
        p.click('#nav [data-page="Studio"]')
        p.wait_for_selector('#lab-runs')
        assert not p.locator('iframe, #studioLive').count()
        assert p.locator('#testRun option').count()==2
        assert p.evaluate("state.mlRuns.find(x=>x.id==='saved')")==original
    assert p.evaluate('window.testMounts')==2
    assert not errors,errors
    context.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        for name,key in [('chromium','CHROMIUM_PATH'),('webkit','WEBKIT_PATH')]:
            if name=='webkit' and not os.getenv(key):continue
            browser=getattr(pw,name).launch(executable_path=os.getenv(key))
            try:
                check(browser)
                print(name,'Studio and dedicated monitor checks passed')
            finally:
                browser.close()
