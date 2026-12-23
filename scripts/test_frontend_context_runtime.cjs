// Runs the actual inline application JavaScript in Node with a minimal DOM shim.
// Synthetic bridge events only: no network, credentials, or claim of real Browser E2E.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../frontend/index.html'),'utf8');
const scripts=[...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].map(m=>m[1]).filter(s=>s.trim());
class El {
  constructor(id=''){this.id=id;this.children=[];this._text='';this._html='';this.style={};this.value='';this.selectedIndex=0;this.classList={add(){},remove(){},contains(){return true}};}
  set innerHTML(x){this._html=String(x);this.children=[];}
  get innerHTML(){return this._html;}
  set textContent(x){this._text=String(x);this._html='';this.children=[];}
  get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
  replaceChildren(...xs){this._html='';this._text='';this.children=xs;}
  appendChild(x){this.children.push(x);return x;}
  append(...xs){this.children.push(...xs);}
  insertBefore(x){this.children.unshift(x);}
  querySelectorAll(){return [];}
  querySelector(){return null;}
  addEventListener(){}
  setAttribute(){}
}
const ids=['main-content','merchant-select','role-select','sidebar-nav','sidebar-user-id','role-avatar','modal-root','modal-card','toast-root','btn-mobile-menu','sidebar-backdrop','sidebar'];
const nodes=Object.fromEntries(ids.map(id=>[id,new El(id)]));
const body=new El('body');
Object.values(nodes).forEach(x=>body.appendChild(x));
const find=(node,id)=>node.id===id?node:node.children.map(n=>find(n,id)).find(Boolean);
const document={body,getElementById:id=>find(body,id)||null,createElement:()=>new El(),querySelectorAll:()=>[],addEventListener(){}};
const handlers={};
const parent={postMessage(){}};
const errors=[];
const ctx=vm.createContext({document,window:{parent,addEventListener:(type,cb)=>handlers[type]=cb},lucide:{createIcons(){}},console:{error:(...a)=>errors.push(a.join(' ')),log:()=>{}},setTimeout:()=>{}});
for(const s of scripts)vm.runInContext(s,ctx);
const run=s=>vm.runInContext(s,ctx);
const snap=(mid,n,oid)=>({mode:'api',merchant_id:mid,dashboard:{
  summary:{merchant_id:mid,total_orders:n,expected_revenue_vnd:0,actual_received_vnd:0,match_rate_pct:0},
  orders:[{merchant_id:mid,order_id:oid,status:'NEEDS_REVIEW'}],
  channels:[],exceptions:[],watchlist:[],proposals:[],audit:[],consents:[],
  cash_alerts:[{merchant_id:mid,alert_type:'CASH_TEST',difference_vnd:0}]
},evidence:[]});
const cfg=(mid,cv,payload=snap(mid,17,'ORD-OLD'))=>({mode:'api',role:'ACCOUNTANT',actor_user_id:'USR-001',merchant_id:mid,context_version:cv,ui_payload:payload});
const options=()=>nodes['merchant-select'].children.map(x=>[x.value,x.textContent]);
const send=c=>handlers.message({source:parent,data:{type:'streamlit:render',args:{bridge_config:c}}});
const panel=()=>document.getElementById('niche-verified-backend-panel');
const shown=id=>assert(panel()?.textContent.includes(id),'Expected order '+id);
const hidden=()=>{assert.equal(panel(),null);assert.equal(nodes['sidebar-nav'].innerHTML,'');assert.equal(run('state.activeMerchantId'),null);assert.deepEqual(options(),[]);};
send({...cfg('MCH-018',7),merchant_name:'Live A & Co.'});shown('ORD-OLD');
assert.deepEqual(options(),[['MCH-018','MCH-018 \u2014 Live A & Co.']]);
assert.equal(nodes['merchant-select'].disabled,true);
assert.equal(run('state.merchants["MCH-018"].cashAlert.varianceVnd'),0);
assert.equal(nodes['merchant-select'].value,'MCH-018');
run('openModal("<p>STALE-MODAL</p>")');
send({...cfg('MCH-011',8,snap('MCH-011',3,'ORD-NEW')),merchant_name:'Live B'});shown('ORD-NEW');
assert.deepEqual(options(),[['MCH-011','MCH-011 \u2014 Live B']]);
assert.equal(nodes['merchant-select'].value,'MCH-011');
assert.equal(run('Object.keys(state.merchants).join()'),'MCH-011');
assert.equal(nodes['modal-card'].innerHTML,'');
console.log('PASS tenant switch, cash alert, modal reset');
send(cfg('MCH-018',7));shown('ORD-NEW');console.log('PASS stale context ignored');
send(cfg('MCH-011',8,null));hidden();
send(cfg('MCH-011',8,snap('MCH-011',3,'ORD-NEW')));shown('ORD-NEW');
const missing=cfg('MCH-011',8);delete missing.ui_payload;send(missing);hidden();
console.log('PASS null and omitted snapshot, recovery');
for(const [label,mutate] of [
 ['foreign summary',p=>p.dashboard.summary.merchant_id='MCH-018'],
 ['foreign channel',p=>p.dashboard.channels=[{merchant_id:'MCH-018',channel:'FOREIGN'}]],
 ['foreign cash alert',p=>p.dashboard.cash_alerts[0].merchant_id='MCH-018'],
 ['foreign order',p=>p.dashboard.orders[0].merchant_id='MCH-018'],
 ['foreign evidence',p=>{p.order={merchant_id:'MCH-011',order_id:'ORD-NEW'};p.evidence=[{merchant_id:'MCH-018',order_id:'ORD-NEW',source_found:true}];}],
 ['missing evidence scope',p=>{p.order={merchant_id:'MCH-011',order_id:'ORD-NEW'};p.evidence=[{order_id:'ORD-NEW',source_found:true}];}]
]){
 send(cfg('MCH-011',8,snap('MCH-011',3,'ORD-NEW')));shown('ORD-NEW');
 const p=snap('MCH-011',99,'ORD-FOREIGN');mutate(p);send(cfg('MCH-011',8,p));hidden();console.log('PASS',label);
}
send(cfg('MCH-011',8,snap('MCH-011',3,'ORD-NEW')));shown('ORD-NEW');
assert.deepEqual(errors,[]);
send({mode:'mock',context_version:9,merchant_id:null,ui_payload:null});
assert.equal(run('state.activeMerchantId'),'MCH-018');
assert.equal(run('state.liveMode'),false);
assert.deepEqual(options().map(x=>x[0]),['MCH-018','MCH-011']);
assert.equal(nodes['merchant-select'].disabled,false);
console.log('PASS live merchant label, scoped options, and mock restoration');
console.log('PASS recovery and explicit mock; no runtime errors in DOM shim');
