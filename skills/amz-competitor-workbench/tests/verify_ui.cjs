// Execute the JS emitted by Python. Supply only an inert DOM around the UI.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const raw = require('node:fs').readFileSync(process.argv[2], 'utf8');
const body = raw.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const model = raw.match(/id="payload">([\s\S]*?)<\/script>/)[1];
const hosts = {payload:{textContent:model}};
const document = {
  getElementById(id) {
    return hosts[id] ??= {classList:{add(){},remove(){}},addEventListener(){},
      querySelector(){return null},replaceChildren(){this.innerHTML='';}};
  },
  addEventListener(){}
};
const window = {addEventListener(){},scrollTo(){}};
const context=vm.createContext({document,window,assert,hosts,URL,requestAnimationFrame:()=>{}});
vm.runInContext(body,context,{timeout:5000});
vm.runInContext(String.raw`
  const allRows=()=>hosts.view.innerHTML;
  const products=getFilteredProducts();
  assert.equal(products[0].isAnchor, true);
  assert.equal((allRows().match(/data-row=/g)||[]).length,2);
  assert.match(allRows(), /运营建议<\/th>/);
  assert.match(allRows(), /1\.5 倍价差/);
  assert.ok(!allRows().includes('High price'));
  assert.match(allRows(),/€29/);
  assert.equal((priceModule(products).match(/分时购物车<\/h2>/g)||[]).length,2);
  assert.ok(!priceModule(products).includes('undefined'));
  assert.match(priceModule(products),/限四件套/);
  assert.match(priceModule(products),/Store A/);
  assert.match(priceModule(products),/FBA-test/);
  assert.match(adModule(products),/2 \/ 12/);
  assert.match(priceModule(products),/12\/30/);
  assert.match(priceModule(products),/01\/02/);
  for (const p of products) {
    for (const [view] of MODULES.slice(1)) {
      switchModule(view, p.asin);
      assert.ok(allRows().includes(p.asin),view);
      assert.ok(!allRows().includes(products.find(q=>q!==p).asin),view);
      assert.doesNotMatch(allRows(),/NaN|undefined|null 次|Infinity/);
    }
    switchModule('overview');
    assert.equal(state.locked,null);
  }
  const prior=keyOf(products[1]);
  state.ds=1;render();
  assert.match(hosts.tools.innerHTML,/未指定本品/);
  assert.notEqual(prior,keyOf(getProducts()[0]));
  assert.match(allRows(),/£29/);
  assert.equal((allRows().match(/data-row=/g)||[]).length,1);
`,context,{timeout:5000});
