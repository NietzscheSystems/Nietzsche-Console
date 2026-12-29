"""Offline Console navigation and compatibility tests. Run with Python Playwright and Chromium."""
from pathlib import Path
from urllib.parse import urlsplit
import os

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://workspace.test/'
STUB = """
(() => {
  const user=()=>({$id:'owner',name:'Demo',email:'demo@example.test',emailVerification:true,
    prefs:JSON.parse(sessionStorage.getItem('prefs')||'{}')});
  function write({data}){
    const row={...data,$id:'owner',$updatedAt:data.updatedAt,$permissions:['read:user:owner','update:user:owner']};
    sessionStorage.setItem('row',JSON.stringify(row));return row;
  }
  window.Appwrite={
    Client:class{setEndpoint(){return this}setProject(){return this}},
    Account:class{
      async get(){return user()}
      async updatePrefs({prefs}){sessionStorage.setItem('prefs',JSON.stringify(prefs));return user()}
    },
    TablesDB:class{
      async getRow(){const r=sessionStorage.getItem('row');if(r)return JSON.parse(r);
        throw Object.assign(Error('Missing'),{code:404,type:'row_not_found'})}
      async updateRow(p){return write(p)}
      async createRow(p){return write(p)}
    },
    Role:{user:x=>'user:'+x},Permission:{read:x=>'read:'+x,update:x=>'update:'+x,delete:x=>'delete:'+x}
  };
})();
"""

def page(browser,width=1440):
    c=browser.new_context(viewport={'width':width,'height':940})
    c.add_init_script(STUB)
    def respond(route):
        if not route.request.url.startswith(URL):
            route.abort()
            return
        path = urlsplit(route.request.url).path[1:] or 'index.html'
        if path not in ('index.html','studio.js','studio.css','automations.js','automations.css',
                        'monitor-native-dashboard.js','trainer-link.js','monitor-page.js','monitor-page.css','browser/policy.js','browser/policy.css'):
            route.abort()
            return
        route.fulfill(path=ROOT/path)
    c.route('**/*',respond)
    p=c.new_page()
    p.set_default_timeout(4000)
    errors=[]
    p.on('pageerror',lambda err: errors.append(str(err)))
    p.goto(URL)
    p.wait_for_function('window.ready !== undefined')
    p.evaluate('window.ready')
    assert not errors, errors
    assert p.locator('.console-tools').is_visible(),p.inner_text('body')
    return p,errors

def capture(p,name):
    if os.environ.get('CONSOLE_SHOTS'):
        p.screenshot(path=os.path.join(os.environ['CONSOLE_SHOTS'],name+'.png'),full_page=True)


def check(browser):
    p,errors=page(browser)
    requests=[]
    p.on('request',lambda req: requests.append(req.url))
    def nav(name):
        p.locator('#nav [data-page="'+name+'"]').click()
    p.evaluate("""async()=>{
        state.contacts=[{id:'c',name:'Retired contact'}];
        state.transactions=[{id:'x',title:'Retired entry',cents:-125,date:isoDay()}];
        state.tasks=[{id:'a',title:'Review notes',crmRef:'contact:c',due:isoDay(),status:'Todo',priority:'Low',done:false}];
        state.rules=[{id:'r',title:'Hidden rule',kind:'Contacts by status',status:'Lead',enabled:true,
          action:'Create task',pattern:'Should never run',delay:0,priority:'High'}];
        state.automationRuns=[{id:'h',title:'Hidden history',ruleId:'r',sourceKey:'k',source:'lead',description:'Prior entry',
          action:'Create task',day:isoDay(),created:new Date().toISOString(),resultId:'a'}];
        await save();await flush();
    }""")
    for route in ['#crm','#finance']:
        p.goto(URL+route)
        p.reload()
        p.wait_for_selector('.console-tools')
        assert p.locator('[data-page="Finance"],[data-page="CRM"]').count()==0
        assert '0 enabled' in p.inner_text('.console-tools')
        assert p.evaluate('state.tasks.length')==1
    p.keyboard.press('Control+k')
    for text in ['Finance','CRM','Retired contact']:
        p.fill('#searchInput',text)
        assert p.locator('#searchResults .palrow').count()==0
    p.keyboard.press('Escape')
    nav('Calendar')
    assert 'Review notes' not in p.inner_text('#content')
    nav('Tasks')
    p.locator('.taskcard .rowlink').click()
    assert 'Edit task' in p.inner_text('#editDialog')
    p.fill('#taskName','Review updated notes')
    p.locator('#editorForm [type=submit]').click()
    p.locator('.taskcard .iconbtn').click()
    assert p.evaluate('state.tasks[0].done')
    nav('Automations')
    assert 'Hidden rule' not in p.inner_text('#flowRoot')
    assert p.locator('.wf-summary b').all_text_contents()==['0','0','0','0']
    p.locator('[data-flow="tab"][data-id="Run history"]').click()
    assert 'No actions yet' in p.inner_text('#flowRoot')
    p.locator('[data-flow="tab"][data-id="Templates"]').click()
    assert p.locator('.wf-template').count()>0
    assert all(t not in p.inner_text('#flowRoot') for t in ['Contacts','Deals','follow-ups','CRM'])
    p.locator('[data-flow="new"]').first.click()
    options=p.locator('#ruleType option').all_text_contents()
    assert 'Evaluated training runs' in options and 'Tasks due today' in options
    assert not any(x in option for x in ['CRM','Contacts','Deals'] for option in options)
    p.locator('#editDialog').get_by_role('button',name='Cancel').click()
    p.evaluate('flush()')
    p.reload()
    p.wait_for_selector('.console-tools')
    assert p.evaluate('state.tasks[0].title')=='Review updated notes'
    assert p.evaluate('state.tasks[0].crmRef')=='contact:c'
    assert p.evaluate('state.contacts[0].name')=='Retired contact'
    assert p.evaluate('state.transactions[0].cents')==-125
    assert p.evaluate('state.automationRuns.length')==1
    assert not any('/crm.' in url for url in requests),requests
    assert not errors,errors
    p.context.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None)
        check(b)
        print('Console navigation, rule isolation and saved data checks passed')
        b.close()
