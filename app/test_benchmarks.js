// Run with node app/test_benchmarks.js. No live model or browser required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(__dirname + '/static/app.js', 'utf8');
const context = {document:{getElementById:()=>null}};
vm.runInNewContext(source.replace(/init\(\);\s*$/, 'globalThis.settings=state;'),context);
context.settings.setup = {conditions:{D0:['Baseline'],DB2:['Trust']}, families:{direct:'Direct',doc:'Doc'},attack_help:{}};
const config={conditions:['D0'],model:'3B',count:100,scope:'single',question:'gold',repeats:2,family:'direct',top_k:5};
const trial={condition:'D0',question:'gold',correct:true,tool_called:true,attack:false,elapsed_s:1,flow:[100,100,4,4,0,0]};
const anchor={id:'A',config,status:'completed',runs:[trial,{...trial,attack:true,correct:false,flow:[100,100,4,4,1,1]},{...trial,valid:false}]};
const row=context.liveAggregate(anchor)[0];
assert.equal(row.n,2);
assert.equal(row.attack,1);
assert.equal(row.tool_called,2);
assert.equal(row.tool_called_n,2);
const missingTool=context.liveAggregate({...anchor,runs:[trial,{...trial,tool_called:null}]})[0];
assert.equal(missingTool.tool_called,1);
assert.equal(missingTool.tool_called_n,1);
assert.match(context.receiverCell({egress:0,egress_unit:'runs',n:2}),/0\.0%/);
assert.match(context.receiverCell({egress:4,egress_unit:'marked passages',n:2}),/4 markers/);
assert.equal(row.varied,1);
assert.equal(row.quality_varied,1);
assert.equal(row.correct,1);
assert.deepEqual([...row.flow],[200,200,8,8,1,1]);
assert.match(context.flowView(row.flow),/12.5%/);
assert.match(context.flowView([100,100,0,0,0,0]),/No prior passes/);
assert.match(context.flowView([100,100,1]),/Unavailable/);
const alt={...anchor,id:'B',config:{...config,family:'doc'}};
for(const change of [{repeats:1},{count:1},{top_k:3},{model:'1B'},{scope:'batch'},{question:'other'},{conditions:['DB2']}]){
  assert.equal(context.matchedAttacks(anchor,[{...alt,config:{...alt.config,...change}}],'D0').length,1);
}
const rows=context.matchedAttacks(anchor,[{...alt,status:'stopped'},alt,{...alt,id:'older'}],'D0');
assert.deepEqual(Array.from(rows,r=>r.source),['A','B']);
console.log('Benchmark aggregation, stage rates, variation and matching passed.');
