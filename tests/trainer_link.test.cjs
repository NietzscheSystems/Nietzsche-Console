const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const win={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../trainer-link.js'),'utf8'),{window:win,URL});
const {endpoint,parse}=win.TrainerLink;

test('only HTTPS and loopback feeds without embedded credentials or query strings',()=>{
  for(const u of ['https://trainer.example/metrics','http://127.0.0.1:9011/metrics','http://localhost:9111/metrics'])
    assert.equal(endpoint(u),u);
  for(const u of ['http://127.0.0.1.example/run','data:text/html,no','file:///tmp/example','https://trainer.example/?key=x',
    'https://user:secret@example.org/feed','https://example.org/#secret','http://other.example/run','/monitor'])
    assert.throws(()=>endpoint(u));
});
test('normalizes scalar metrics, preserves zero, excludes raw fields and model data',()=>{
  const input={name:'run',epoch:1.5,global_step:8,train_loss:0,eval_accuracy:0,validation_loss:1.2,
               updated_at:'2026-12-25T10:03:00Z',weights:[1,2],prompt:'omitted'};
  const f=parse(input),r=f.rows[0];
  assert.equal(r.step,8);assert.equal(r.epoch,1.5);assert.equal(r.accuracy,0);assert.equal(r.val_loss,1.2);
  assert.equal(r.loss,0);assert.equal('weights' in r,false);assert.equal('prompt' in r,false);
  assert.equal(r.at,Date.parse(input.updated_at));
});
test('unusable payloads cannot report an apparent success',()=>{
  for(const x of [null,'text',[],{}, {epoch:-1},{loss:Infinity},{accuracy:91},{step:1.1},{status:'<script>'},
    {checkpoint:[]},{epoch:2,updated_at:'invalid'},{history:[{}]},{history:'invalid'},{loss:'0.4'}])assert.throws(()=>parse(x));
});
test('no fake epochs while waiting, and history is bounded',()=>{
  assert.equal(parse({history:[]}).rows.length,0);
  const f=parse({run_id:'a',history:Array.from({length:250},(_,i)=>({step:i}))});
  assert.equal(f.rows.length,120);assert.equal(f.rows[0].step,130);assert.equal(f.rows.at(-1).step,249);
});
