'use strict';
// Read-only training feeds. Only an explicit user action may initiate a connection.
// Keep credentials out of workspace saves, HTML attributes, URLs and browser storage.
window.TrainerLink=(()=>{
 const links=new WeakMap(), maxSize=192*1024;
 const states=['training','evaluating','saving','paused','completed','failed','waiting'];
 const metrics=['epoch','total_epochs','step','total_steps','loss','val_loss','accuracy','learning_rate','perplexity'];
 const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const invalid='Expected training metrics. Check the JSON example below.';
 function endpoint(raw){
  let url;
  try{url=new URL(raw.trim())}catch{throw Error('Enter the complete metrics URL.')}
  const local=url.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(url.hostname);
  if((!local&&url.protocol!=='https:')||url.username||url.password||raw.includes('?')||raw.includes('#'))
    throw Error('Use HTTPS or a local loopback URL. Put the key in its own field and omit query strings and fragments.');
  return url.href;
 }
 function parse(data){
  if(!data||typeof data!=='object'||Array.isArray(data))throw Error(invalid);
  const many=Object.hasOwn(data,'history');
  const list=many?data.history:[data];
  if(!Array.isArray(list)||list.length>1000)throw Error(invalid);
  const name=typeof data.name==='string'&&data.name.trim()?data.name.trim().slice(0,80):'Connected trainer';
  const id=typeof data.run_id==='string'?data.run_id.slice(0,100):name;
  const rows=list.slice(-120).map(raw=>{
   if(!raw||typeof raw!=='object'||Array.isArray(raw))throw Error(invalid);
   const x={...raw,step:raw.step??raw.global_step,loss:raw.loss??raw.train_loss,
     val_loss:raw.val_loss??raw.validation_loss,accuracy:raw.accuracy??raw.eval_accuracy};
   const r={status:x.status??'training'};
   if(!states.includes(r.status))throw Error(invalid);
   if(x.updated_at!=null){
    if(typeof x.updated_at!=='string'||!Number.isFinite(Date.parse(x.updated_at)))throw Error(invalid);
    r.at=Date.parse(x.updated_at);
   }
   if(x.checkpoint!=null){
    if(typeof x.checkpoint!=='string'||x.checkpoint.length>100)throw Error(invalid);
    r.checkpoint=x.checkpoint;
   }
   for(const k of metrics)if(x[k]!=null){
    const v=x[k];
    if(!Number.isFinite(v)||(v<0&&!['loss','val_loss'].includes(k))||
      (['step','total_steps','total_epochs'].includes(k)&&!Number.isSafeInteger(v))||
      (k.startsWith('total_')&&!v))throw Error(invalid);
    if(k==='accuracy'&&v>1)throw Error('Use an accuracy fraction from 0 to 1.');
    r[k]=v;
   }
   if(!metrics.some(k=>r[k]!=null)&&!r.checkpoint&&!x.status)throw Error(invalid);
   return r;
  });
  return {name,id,rows,many};
 }
 // The notebook keeps its own credentials. Only request data from the
 // opener the user explicitly accepts, never a sibling frame or an arbitrary tab.
 function readNotebook(source,signal){
  return new Promise((resolve,reject)=>{
   if(!source.peer||source.peer.closed)return reject(Error('Reopen Console from the training notebook.'));
   const channel=new MessageChannel();
   function cleanup(){channel.port1.close();signal.removeEventListener('abort',abort)}
   function abort(){cleanup();reject(Error('No reply. Keep the notebook output and runtime open.'))}
   signal.addEventListener('abort',abort,{once:true});
   channel.port1.onmessage=e=>{
    cleanup();
    try{resolve(parse(e.data))}catch{reject(Error('No valid metrics. Check the training notebook.'))}
   };
   try{source.peer.postMessage('nietzsche-read-v1',source.origin,[channel.port2])}catch{abort()}
  });
 }
 async function read(source,signal){
  if(source.peer)return readNotebook(source,signal);
  const headers={Accept:'application/json'};
  if(source.key)headers.Authorization='Bearer '+source.key;
  const res=await fetch(source.url,{signal,method:'GET',headers,credentials:'omit',redirect:'error',
    referrerPolicy:'no-referrer',cache:'no-store',mode:'cors'});
  if([401,403].includes(res.status))throw Object.assign(Error('Access denied. Check the trainer read key.'),{denied:true});
  if(!res.ok)throw Error('Trainer returned HTTP '+res.status+'.');
  if(!res.body||Number(res.headers.get('Content-Length'))>maxSize)throw Error(invalid);
  const reader=res.body.getReader(),decoder=new TextDecoder();
  let total=0,body='';
  for(;;){
   const {value,done}=await reader.read();
   if(done)break;
   total+=value.byteLength;
   if(total>maxSize){await reader.cancel();throw Error('Send a smaller snapshot with up to 120 recent reports.')}
   body+=decoder.decode(value,{stream:true});
  }
  let data;
  try{data=JSON.parse(body+decoder.decode())}catch{throw Error(invalid)}
  return parse(data);
 }
 const demo=`from nietzsche_monitor import TrainingMonitor
monitor = TrainingMonitor("My model").start()

# Inside your loop, after calculating loss
monitor.log(epoch=epoch, step=step, loss=float(loss))

# After your last epoch
monitor.finish()`;
 const sample='{"name":"My model", "status":"training", "epoch":4, "step":80, "loss":1.32, "accuracy":0.71, "checkpoint":"epoch-3", "updated_at":"2026-12-28T17:30:00Z"}';
 function form(){
  return `<div class="tl-setup">
   <form class="tl-panel" id="tl-form" autocomplete="off">
    <div class="tl-tag">Read-only connection</div><h2>Connect your trainer</h2>
    <p>Read live progress directly from your training process. Only connect to an address you trust.</p>
    <label>Metrics URL<input id="tl-url" type="url" required placeholder="https://example.com/metrics" autocomplete="off" spellcheck="false" maxlength="1500"></label>
    <label>Trainer read key<input id="tl-key" type="password" autocomplete="off" placeholder="Paste the key from your trainer" maxlength="2048" spellcheck="false"></label>
    <p class="tl-fine">Use a dedicated read key. Leave it empty only for a feed that requires no key. Your browser sends the key to the address above.</p>
    <div class="tl-actions"><button class="primary" type="submit">Test &amp; connect</button><button type="button" class="secondary" id="tl-cancel">Cancel</button></div>
    <div class="tl-error" role="alert"></div>
   </form>
   <section class="tl-panel tl-help"><div class="tl-tag">Quick setup</div><h3>Training on this computer?</h3>
    <p class="tl-fine">On Google Colab? <button type="button" class="tl-link" id="tl-colab">Open the starter notebook ↗</button></p>
    <p>Save the helper next to your Python training script. Add these lines at the indicated points, using your loop’s variable names.</p>
    <a class="tl-download" href="nietzsche_monitor.py" download="nietzsche_monitor.py">Download Python helper ↓</a>
    <pre><code>${escape(demo)}</code></pre>
    <p>Paste the URL and key from your terminal. Allow local network access if asked. Keep the script running and the terminal output private.</p>
    <details><summary>Use your own Colab notebook</summary>
     <p>Upload the helper in Colab’s Files panel. Before training, run this in a cell.</p>
     <pre>from nietzsche_monitor import TrainingMonitor
monitor = TrainingMonitor("My model").start_colab()</pre>
     <p>Click <b>Open Training Monitor</b> in the output and accept <b>Connect notebook</b> in the new tab. Keep the output open and call <code>monitor.log(...)</code> inside your loop.</p>
    </details>
    <details><summary>Cloud trainer or another framework</summary>
     <p>Provide an HTTPS GET endpoint that your browser can reach. For a remote Python job, serve <code>monitor.snapshot()</code> behind your existing authentication. A local address inside a cloud notebook is only reachable there.</p>
     <p>Allow <code>https://nietzschesystems.github.io</code> for CORS, including GET, OPTIONS and the Authorization header. Return a JSON object like this with your own timestamp.</p>
     <pre>${escape(sample)}</pre><p>Use a fraction for accuracy. Report only metrics and checkpoint labels. Keep model files and training data out of the response.</p>
    </details>
   </section></div>`;
 }
 function line(rows,key,color){
  const values=rows.map((r,i)=>[i,r[key]]).filter(p=>p[1]!=null);
  if(!values.length)return '';
  const low=Math.min(...values.map(p=>p[1])),high=Math.max(...values.map(p=>p[1])),last=values.at(-1);
  const xy=([i,v])=>[12+536*i/Math.max(1,rows.length-1),high===low?67:122-110*(v-low)/(high-low)];
  const [x,y]=xy(last);
  return `<svg aria-hidden="true" viewBox="0 0 560 134" style="color:${color}"><path stroke="#293545" stroke-dasharray="4 6" d="M0 12h560M0 67h560M0 122h560"/><polyline stroke="currentColor" stroke-width="2.4" fill="none" points="${values.map(pair=>xy(pair).join(',')).join(' ')}"/><circle cx="${x}" cy="${y}" r="4" fill="currentColor"/></svg>`;
 }
 const fmt=v=>v==null?'—':v.toLocaleString(undefined,{maximumSignificantDigits:5});
 const percent=v=>v==null?'—':fmt(v*100)+'%';
 function render(source,issue=''){
  const {rows,name}=source.feed, r=rows.at(-1)||{status:'waiting'};
  const measured=k=>rows.findLast(v=>v[k]!=null)?.[k];
  const age=r.at==null?null:Date.now()-r.at;
  const terminal=['completed','failed','paused'].includes(r.status);
  const stale=!terminal&&age!=null&&(age>120000||age< -60000);
  const status=issue?'Disconnected':stale?(age<0?'Check trainer clock':'Stale report'):r.status==='waiting'?'Waiting for metrics':r.status;
  const duration=(v,total)=>fmt(v)+(total?' / '+fmt(total):'');
  const block=(label,txt)=>`<div class="tl-panel tl-stat"><span>${label}</span><strong>${escape(txt)}</strong></div>`;
  const chart=(k,title,format,color)=>`<div class="tl-panel tl-plot"><h3>${title}</h3><strong>${format(measured(k))}</strong>${line(rows,k,color)||'<p>No values reported yet.</p>'}</div>`;
  const key=measured('accuracy')!=null?'accuracy':'val_loss';
  const time=at=>at==null?'No timestamp':new Date(at).toLocaleString();
  return `<section class="tl-board">
    <div class="tl-head"><div><div class="tl-tag">Connected trainer</div><h2>${escape(name)}</h2></div>
    <span role="status" class="tl-state ${issue||stale||r.status==='failed'?'tl-off':''}">${escape(status)}</span></div>
    ${issue?'<div class="tl-error" role="alert">'+escape(issue)+' Last received values shown.</div>':''}
    <p>Trainer report · ${time(r.at)} &nbsp; / &nbsp; Last successful check · ${time(source.checked)}</p>
    ${rows.length?`<div class="tl-stats">${block('Epoch',duration(r.epoch,r.total_epochs))}${block('Step',duration(r.step,r.total_steps))}${block('Validation loss',fmt(measured('val_loss')))}${block('Last checkpoint',measured('checkpoint')||'—')}</div>
    <div class="tl-plots">${chart('loss','Training loss',fmt,'#f3ca79')}${chart(key,key==='accuracy'?'Accuracy':'Validation loss',key==='accuracy'?percent:fmt,'#76d5b7')}</div>
    <div class="tl-panel tl-log"><h3>Recent reports</h3><p>Latest 12 reports · charts show up to 120 in order received</p>
    <div><table><thead><tr><th>Reported</th><th>Epoch</th><th>Step</th><th>Loss</th><th>Val. loss</th><th>Accuracy</th><th>Learning rate</th><th>Perplexity</th></tr></thead>
    <tbody>${rows.slice(-12).reverse().map(v=>`<tr><td>${time(v.at)}</td><td>${fmt(v.epoch)}</td><td>${fmt(v.step)}</td><td>${fmt(v.loss)}</td><td>${fmt(v.val_loss)}</td><td>${percent(v.accuracy)}</td><td>${fmt(v.learning_rate)}</td><td>${fmt(v.perplexity)}</td></tr>`).join('')}</tbody></table></div></div>`:
    '<div class="tl-panel"><h3>Your trainer is connected</h3><p>Call <code>monitor.log(...)</code> in the training loop to send the first report.</p></div>'}
    </section>`;
 }
 function mount(area,owner,native){
  const shell=document.createElement('div');
  shell.innerHTML='<div class="tl-bar"></div><div class="tl-offer" hidden></div><div class="tl-body"></div>';
  area.append(shell);
  const bar=shell.firstChild,body=shell.lastChild;
  const offer=shell.querySelector('.tl-offer');
  let ignored=false,firstVisit=true;
  function invitation(e){
   if(ignored||!offer.hidden||!active(generation)||links.has(owner)||!window.opener||
      e.source!==window.opener||e.data!=='nietzsche-offer-v1'||!e.origin.startsWith('https://'))return;
   const origin=e.origin,peer=e.source;
   const host=new URL(origin).hostname;
   if(!host.endsWith('.googleusercontent.com')&&!host.endsWith('.colab.google')&&host!=='colab.research.google.com')return;
   offer.innerHTML='<div><strong>Connect this training notebook?</strong><p></p></div><div class="tl-actions"><button class="primary">Connect notebook</button><button class="secondary">Dismiss</button></div>';
   offer.querySelector('p').textContent='Read metrics from '+origin+' only if you opened this tab from your trainer.';
   offer.hidden=false;
   offer.querySelector('.secondary').onclick=()=>{ignored=true;offer.hidden=true};
   offer.querySelector('.primary').onclick=()=>{
    if(!active(generation)||links.has(owner))return;
    ignored=true;offer.hidden=true;change('setup');
    request({peer,origin},generation,true);
   };
  }
  let mode='',generation=0,timer,controller,stopNative=null,closed=false;
  const active=token=>!closed&&token===generation&&session===owner&&!!cloud?.user&&shell.isConnected;
  function stop(){
   generation++;clearTimeout(timer);controller?.abort();controller=null;
   stopNative?.();stopNative=null;
   body.replaceChildren();
  }
  function change(next){
   stop();mode=next;
   const gen=generation;
   const personal=links.get(owner);
   bar.innerHTML=`<div class="tl-actions"><button class="secondary" data-tab="native" aria-pressed="${mode==='native'}">Nietzsche</button>
    <button class="secondary" data-tab="${personal?'live':'setup'}" aria-pressed="${mode!=='native'}">${personal?'My trainer':'+ Connect trainer'}</button></div>
    ${mode==='live'?'<div class="tl-actions"><button class="secondary" data-tab="refresh">Refresh</button><button class="secondary" data-tab="off">Disconnect</button></div>':''}`;
   if(mode==='native'){
    const autoSetup=firstVisit;
    firstVisit=false;
    stopNative=native(body,()=>{
     if(!active(gen)||links.has(owner))return;
     if(autoSetup)queueMicrotask(()=>{if(active(gen))change('setup')});
     else bar.querySelector('[data-tab="setup"]').classList.add('tl-invite');
    });
    return;
   }
   firstVisit=false;
   if(mode==='setup'){
    body.innerHTML=form();
    const f=body.querySelector('form');
    body.querySelector('#tl-colab').onclick=()=>Sites.go('https://colab.research.google.com/github/NietzscheSystems/Nietzsche-Console/blob/main/Training_Monitor_Colab.ipynb');
    f.querySelector('#tl-cancel').onclick=()=>change('native');
    f.querySelector('#tl-url').oninput=()=>{f.querySelector('#tl-key').value=''};
    f.onsubmit=e=>{
     e.preventDefault();
     const msg=f.querySelector('.tl-error'),key=f.querySelector('#tl-key').value.trim();
     msg.textContent='';
     if(controller||!active(gen))return;
     try{
      const url=endpoint(f.querySelector('#tl-url').value);
      if(key&&!/^[\x21-\x7e]{1,2048}$/.test(key))throw Error('Use a key without spaces or line breaks.');
      request({url,key},gen,true);
     }catch(e){msg.textContent=e.message}
    };
    return;
   }
   body.innerHTML=render(personal);
   if(Date.now()-personal.checked>5000)request(personal,gen);
   else schedule(personal,gen);
  }
  function schedule(source,gen){
   clearTimeout(timer);
   if(active(gen)&&!document.hidden&&mode==='live')timer=setTimeout(()=>request(source,gen),10000);
  }
  async function request(source,gen,first=false){
   if(controller||!active(gen)||document.hidden)return;
   const c=new AbortController();controller=c;
   const limit=setTimeout(()=>c.abort(),9000);
   const submit=first?body.querySelector('[type=submit]'):bar.querySelector('[data-tab=refresh]');
   submit.disabled=true;
   if(first)body.querySelectorAll('input').forEach(el=>el.disabled=true);
   if(first)submit.textContent='Testing…';
   try{
    const next=await read(source,c.signal);
    if(!active(gen))return;
    const prior=source.feed;
    if(prior?.id===next.id&&prior.rows.at(-1)?.at!=null&&next.rows.at(-1)?.at!=null&&next.rows.at(-1).at<prior.rows.at(-1).at)
      throw Error('Received an older report.');
    if(!next.many&&prior?.id===next.id){
     const last=next.rows[0],prev=prior.rows.at(-1);
     next.rows=JSON.stringify(prev)===JSON.stringify(last)?prior.rows:[...prior.rows,last].slice(-120);
    }
    source.feed=next;source.checked=Date.now();
    if(first){ignored=true;offer.hidden=true;links.set(owner,source);change('live')}
    else body.innerHTML=render(source);
   }catch(e){
    if(!active(gen))return;
    const msg=e.name==='AbortError'?'The trainer took too long to respond.':
      e instanceof TypeError?'Cannot reach the trainer. Check the address, browser permissions and CORS settings.':e.message;
    if(first){body.querySelector('.tl-error').textContent=msg;if(source.peer)ignored=false}
    else if(e.denied){
     links.delete(owner);change('setup');body.querySelector('.tl-error').textContent=msg;
    }else body.innerHTML=render(source,msg);
   }finally{
    clearTimeout(limit);
    if(controller===c)controller=null;
    if(active(gen)){
     submit.disabled=false;
     if(first){submit.textContent='Test & connect';body.querySelectorAll('input').forEach(el=>el.disabled=false)}
     else schedule(source,gen);
    }
   }
  }
  function visibility(){
   if(document.hidden){clearTimeout(timer);return}
   if(mode==='live'&&active(generation))request(links.get(owner),generation);
  }
  bar.onclick=e=>{
   const next=e.target.closest('[data-tab]')?.dataset.tab;
   if(!next||!active(generation)||next===mode)return;
   if(next==='refresh')return request(links.get(owner),generation);
   if(next==='off'){links.delete(owner);return change('setup')}
   change(next);
  };
  change(links.has(owner)?'live':'native');
  window.addEventListener('message',invitation);
  document.addEventListener('visibilitychange',visibility);
  return {dispose(){closed=true;stop();window.removeEventListener('message',invitation);document.removeEventListener('visibilitychange',visibility);shell.remove()}};
 }
 return {mount,parse,endpoint};
})();
