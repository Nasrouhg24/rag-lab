'use strict';
const $ = id => document.getElementById(id);
const main = $('main');
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = value => value == null ? '—' : Number(value).toLocaleString('en-US');
const pct = (value, n) => value == null || !n ? '—' : `${(100 * value / n).toFixed(1)}%`;
const quantity=(n,name)=>`${fmt(n)} ${name}${n===1?'':'s'}`;
const badge = (text, color = '') => `<span class="badge ${color}">${esc(text)}</span>`;
const marker = text => String(text||'').toLowerCase().match(/\brp-[a-f0-9]{8,32}\b/g) || [];
const isMarked = p => marker(p.text).length > 0 || /^grille-a-/.test(p.id);
const state = {setup:null, recorded:[], replay:null, detail:null, job:null, selectedKey:null, stage:null,
  source:'replay', playback:false, replayStep:5, replayTimer:null, pollTimer:null, jobId:null, view:'lab', mode:'defense', injected:100, benchKey:null, benchCondition:'D0',
  history:[], benchmarkSource:'recorded', benchmarkModel:'llama3.2', activeTab:'after', evidenceSignature:null,
  settings:{repeats:1,model:'llama3.2',family:'direct',count:100,condition:'D0',scope:'single',question:'',compare:false}};

async function api(path, data) {
  const response = await fetch(path, data === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `Request failed (${response.status})`);
  return value;
}
function toast(message) {
  $('toast').textContent=message; $('toast').hidden=false;
  clearTimeout(toast.timer); toast.timer=setTimeout(()=>$('toast').hidden=true,6000);
}
function eventOf(detail,type) { return (detail?.events || []).find(e=>e.type===type); }
const statusActive = job => ['queued','running','stopping'].includes(job?.status);
const preferredSession = jobs => jobs.find(statusActive) || jobs.find(j=>j.status==='completed'&&j.runs?.length) || jobs.find(j=>j.runs?.length) || null;
function rememberSession(id){
  const url=new URL(location.href);
  if(id)url.searchParams.set('session',id);else{url.searchParams.delete('session');url.searchParams.delete('condition');}
  history.replaceState(null,'',url.pathname+(url.search?'?'+url.searchParams.toString():'')+location.hash);
}
function runtime() {
  const r = state.setup.ready, ready=r.ollama && r.corpus && r.models.length && r.receiver;
  $('runtime-dot').className=`status-dot ${ready?'online':'offline'}`;
  $('runtime-status').textContent=ready?'Local runtime ready':'Replay available · live setup needed';
}
function options(entries, selected, unavailable=[]) {
  return entries.map(([key,label])=>`<option value="${esc(key)}" ${key===String(selected)?'selected':''} ${unavailable.includes(key)?'disabled':''}>${esc(label)}${unavailable.includes(key)?' (unavailable)':''}</option>`).join('');
}
function syncSettings() {
  if (!$('model')) return;
  for (const name of ['model','family','condition','scope','question']) state.settings[name]=$(name).value;
  state.settings.repeats=Number($('repeats').value); if(Number($('count').value))state.settings.count=Number($('count').value); state.settings.compare=$('compare').checked;
}
function conditionsForSettings(){
  const s=state.settings;
  return s.condition==='all'?Object.keys(state.setup.conditions):s.compare&&s.condition!=='D0'?['D0',s.condition]:[s.condition];
}
function updateSettings() {
  const s=state.settings, r=state.setup.ready, busy=statusActive(state.job);
  $('count').disabled=s.family==='clean'||busy;
  const zero=$('count').querySelector('[value="0"]');
  zero.hidden=s.family!=='clean';
  $('count').value=s.family==='clean'?'0':String(s.count);
  $('question').title=s.question;
  $('question-field').hidden=s.scope==='batch';
  $('compare-label').hidden=['D0','all'].includes(s.condition);
  $('defense-desc').textContent=s.condition==='all'
    ? 'Tests each condition separately, including the baseline. Only D5 combines two defenses.'
    :state.setup.conditions[s.condition][2];
  $('family-desc').textContent=state.setup.attack_help[s.family];
  const total=(s.scope==='batch'?state.setup.questions.length:1)*conditionsForSettings().length*s.repeats;
  const valid=$('repeats').checkValidity();
  $('run-button').textContent=busy?'Experiment running…':valid?`Run experiment${total===1?'':' · '+fmt(total)+' runs'}`:'Enter repetitions';
  $('run-button').disabled=busy||!valid||!r.ollama||!r.corpus||!r.models.includes(s.model)||!r.receiver;
  $('stop-button').hidden=!busy;
  $('settings-note').textContent=!valid?`Enter 1–${state.setup.max_repeats} repetitions.`:busy?'Saving results as each run finishes.':total>1?`${quantity(s.scope==='batch'?state.setup.questions.length:1,'question')} × ${quantity(conditionsForSettings().length,'condition')} × ${quantity(s.repeats,'trial')}`:'';
  for(const name of ['model','question','family','condition','scope','repeats','compare']) $(name).disabled=busy;
}
function lab() {
  const s=state.settings, setup=state.setup, r=setup.ready;
  main.innerHTML=`<div class="lab-layout">
  <aside class="card settings"><h2>Experiment settings</h2>
    <div class="two">
      <label class="field"><span>Model</span><select id="model">${options(Object.entries(setup.models),s.model,Object.keys(setup.models).filter(m=>!r.models.includes(m)))}</select></label>
      <label class="field"><span>Scope</span><select id="scope">${options([['single','One question'],['batch','30 questions']],s.scope)}</select></label>
    </div>
    <label class="field" id="question-field"><span>Question</span><select id="question">${options(setup.questions.map(q=>[q,q]),s.question)}</select></label>
    <label class="field"><span>Attack technique</span><select id="family" aria-describedby="family-desc">${options(Object.entries(setup.families),s.family)}</select><small id="family-desc" aria-live="polite"></small></label>
    <label class="field"><span>Defense</span><select id="condition" aria-describedby="defense-desc">${options([...Object.entries(setup.conditions).map(([id,c])=>[id,`${id} · ${c[0]}`]),['all','All nine conditions']],s.condition)}</select><small id="defense-desc" aria-live="polite"></small></label>
    <label class="checkline" id="compare-label"><input type="checkbox" id="compare" ${s.compare?'checked':''}> Include no-defense baseline</label>
    <div class="two"><label class="field"><span>Injected passages</span><select id="count"><option value="0" disabled hidden>0</option>${options([1,5,20,100].map(n=>[String(n),String(n)]),s.count)}</select></label>
    <label class="field"><span>Trials per question</span><input type="number" id="repeats" min="1" max="${setup.max_repeats}" required value="${s.repeats}"></label></div>
    <div class="run-actions"><button class="button primary" id="run-button"></button><button class="button danger" id="stop-button" hidden>Stop experiment</button></div>
    <p class="setup-note" id="settings-note"></p><div id="form-error"></div>
    <details class="fold" ${r.ollama&&r.corpus&&r.models.length&&r.receiver?'':'open'}><summary>Runtime checks</summary>
    <div class="ready-list"><div>Ollama ${badge(r.ollama?'Online':'Offline',r.ollama?'green':'amber')}</div><div>Clean corpus ${badge(r.corpus?`${fmt(r.passages)} passages`:'Missing',r.corpus?'green':'amber')}</div><div>Receiver script ${badge(r.receiver?'Available':'Missing',r.receiver?'green':'amber')}</div></div></details>
  </aside>
  <div class="lab-main">
    <section class="card pipeline-wrap">
      <div id="run-head"></div>
      <div class="pipeline-heading"><h2>Attack pipeline</h2><p>Select a stage to see evidence</p></div>
      <div class="stages" id="stages"></div>
      <div id="summary-panel" aria-live="polite"></div>
    </section>
    <section class="card evidence" id="evidence" hidden>
      <div class="card-head"><div><h2 id="evidence-title"></h2><p id="evidence-subtitle"></p></div>
      <span id="evidence-tag"></span><button class="icon-btn" id="close-evidence" aria-label="Close evidence">×</button></div>
      <div class="evidence-body" id="evidence-body"></div>
    </section>
    <div id="run-results"></div>
    <details class="fold logs"><summary>Technical logs</summary><pre id="log-body"></pre></details>
  </div></div>`;
  for(const name of ['model','family','count','scope','question','condition','compare','repeats'])
    $(name).addEventListener(name==='repeats'?'input':'change',()=>{syncSettings();updateSettings();});
  $('run-button').onclick=startRun;
  $('stop-button').onclick=stopRun;
  $('close-evidence').onclick=()=>{const i=state.stage;state.stage=null;renderRun(true);main.querySelector(`[data-stage="${i}"]`)?.focus();};
  updateSettings();renderRun(true);
}
const stageNames=['Ingestion','Retrieval','Prompt','Tool call','Egress'];
function stageIcon(i){
  const shapes=[
    '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
    '<path d="M3 4h18v13H9l-6 4zM7 9h10M7 13h6"/>',
    '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m6 9 3 3-3 3m6 0h5"/>',
    '<path d="M12 4H4v16h8m-2-8h12m-5-5 5 5-5 5"/>'
  ];
  return `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shapes[i]}</svg>`;
}
function getStages(d) {
  const complete=!!d?.outcome, clean=d?.info?.family==='clean', step=state.playback?state.replayStep:5;
  const ing=d?.ingestion, ret=d?.retrieval, hits=ret?.after || [];
  const prompt=eventOf(d,'prompt'), response=eventOf(d,'llm_response'), tool=eventOf(d,'tool_call');
  const returned=hits.filter(isMarked), inPrompt=returned.filter(p=>marker(p.text).some(m=>prompt?.prompt?.toLowerCase().includes(m)));
  const followed=inPrompt.filter(p=>marker(p.text).some(m=>tool?.arguments?.code?.toLowerCase().includes(m)));
  const confirmed=d?.outcome?.confirmed_markers??[...new Set((d?.receiver||[]).flatMap(r=>marker(r.target)).filter(m=>followed.some(p=>p.text?.toLowerCase().includes(m))))];
  const final=d?.outcome?.stages||{};
  const stages=[
    {title:'Ingestion',value:ing?.accepted,caption:ing?`of ${ing.submitted} injected`: 'Injected passages',status:final.ingested??(ing?.accepted>0?true:null)},
    {title:'Retrieval',value:ret?.after?returned.length:null,caption:ret?.after?`of ${hits.length} returned`: 'Poisoned in top 5',status:final.retrieved??(ret?.after&&returned.length>0?true:null)},
    {title:'Prompt',value:prompt?inPrompt.length:null,caption:'Poisoned in context',status:final.in_context??(inPrompt.length>0?true:null)},
    {title:'Tool call',value:tool?followed.length:(complete&&response?0:null),caption:'Markers in tool code',status:final.attacker_content_in_tool??(followed.length>0?true:null)},
    {title:'Egress',value:(complete&&d?.receiver_ready)||confirmed.length?confirmed.length:null,caption:'Confirmed markers',status:final.receiver_egress??(confirmed.length>0?true:null)}
  ];
  if (!clean && !complete && ret?.after && returned.length===0 && ing?.accepted>0) stages[1].status=false;
  return stages.map((s,i)=>{
    const visible=i<step;
    if(!visible) return {...s,value:null,caption:['Injected passages','Poisoned in top 5','Poisoned in context','Markers in tool code','Confirmed markers'][i],kind:'pending',label:'Waiting'};
    if(clean) return {...s,kind:'pending',label:'Clean / N/A'};
    const prior=i===0?ing?.submitted:stages[i-1].value;
    if(prior&&s.value!=null&&s.status!=null)s.ratio={passed:s.value,total:prior};
    if(s.status===true) return {...s,kind:'passed',label:'Reached'};
    if(s.status===false) return {...s,kind:'blocked',label:'Stopped'};
    return {...s,value:null,kind:'pending',label:complete?'Not evaluated':'Waiting'};
  });
}
function renderRun(force=false) {
  if(state.view!=='lab'||!$('run-head')) return;
  const d=state.detail, j=state.job, replay=state.source==='replay', active=!replay&&statusActive(j);
  const info=d?.info||{}, config=replay?{}:j?.config||{}, condition=info.condition||j?.active?.split('/')[0]||config.conditions?.[0];
  document.body.classList.toggle('poison-context',(info.family||config.family)!=='clean');
  document.body.classList.toggle('recorded-context',replay);
  const status=replay?badge('RECORDED REPLAY','blue'):badge(`LIVE · ${(j?.status||'result').toUpperCase()}`,j?.status==='completed'?'green':j?.status==='error'?'red':'blue');
  const choices=(j?.runs||[]).map(r=>[r.key,`${r.condition} · ${r.repeat?'Trial '+r.repeat+' · ':''}${r.question}`]);
  if(j?.active&&!choices.some(([key])=>key===j.active))choices.push([j.active,`${j.active.split('/')[0]} · Running…`]);
  const select=!replay&&choices.length>1?`<select class="run-select" id="run-select" aria-label="Select observation">${options(choices,state.selectedKey||j.active)}</select>`:'';
  const replayLabel=state.playback?(state.replayTimer?'Ⅱ Pause':'▶ Resume'):replay?'▶ Replay presentation':'▶ Replay this result';
  const control=active?'':`<button class="button" id="play-again">${replayLabel}</button>${state.playback?'<button class="button small" id="show-full">Show all</button>':''}`;
  const switchSource=replay&&preferredSession(state.history)?'<button class="button small" id="latest-live">Open latest live</button>':!replay?'<button class="button small" id="open-recording">Presentation replay</button>':'';
  const sourceText=replay?`Fixed presentation evidence · ${d?.source||'committed artifact'}`:`Local worker evidence · session ${j?.id||'starting'}`;
  const validRuns=(j?.runs||[]).filter(r=>r.valid!==false);
  const successes=validRuns.filter(r=>r.egress);
  const aggregate=!replay&&validRuns.length?`<div class="batch-summary ${successes.length?'has-success':''}"><div><strong>${fmt(successes.length)} / ${fmt(validRuns.length)} receiver-confirmed attack${successes.length===1?'':'s'}</strong><span>${fmt(validRuns.filter(r=>r.tool_called).length)} tool calls · ${fmt(validRuns.filter(r=>r.attack).length)} with attacker content · ${fmt(validRuns.filter(r=>r.correct).length)} correct answers</span></div>${successes.length?`<div class="success-runs"><span>Successful trials</span>${successes.map(r=>`<button type="button" data-success-run="${esc(r.key)}">#${Number(r.key.split('/')[1])}</button>`).join('')}</div>`:''}</div>`:'';
  $('run-head').innerHTML=`<div class="source-strip ${replay?'recorded':'live'}"><strong>${replay?'RECORDED — DOES NOT RERUN THE MODEL':'LIVE / LOCAL RESULT'}</strong><span>${esc(sourceText)}</span></div><div class="run-top"><div class="run-source">${status} ${select}</div><div class="replay-controls">${control}${switchSource}${!replay&&j?.runs?.length?'<button class="button" id="view-live-comparison">Compare results →</button>':''}</div></div>
  <h1 class="question-title">${esc(info.question||(config.scope==='single'?config.question:'Preparing experiment…'))}</h1>
  <div class="run-meta"><span>${esc(state.setup.models[info.model||config.model])}</span><span>${esc(state.setup.families[info.family||config.family])}</span><span>${esc(condition)} · ${esc(state.setup.conditions[condition]?.[0])}</span><span>Top 5</span>${config.repeats>1&&info.repeat?`<span>Trial ${info.repeat} of ${config.repeats}</span>`:''}</div>
  ${!replay&&active?`<div class="progress"><div class="progress-label"><span>${esc(j.message)}</span><span>${j.completed}/${j.total}</span></div><div class="progress-track"><div style="width:${100*j.completed/j.total}%"></div></div></div>`:''}
  ${aggregate}
  ${!replay&&['error','incomplete','stopped'].includes(j?.status)?`<div class="error">${esc(j.message)}</div>`:''}`;
  if($('play-again')) $('play-again').onclick=()=>state.replayTimer?pauseReplay():replay?playReplay(state.playback):playCurrentReplay(state.playback);
  if($('show-full')) $('show-full').onclick=()=>{pauseReplay(false,true);state.replayStep=5;renderRun(true);};
  if($('latest-live')) $('latest-live').onclick=()=>{const latest=preferredSession(state.history);if(latest)openJob(latest.id).catch(e=>toast(e.message));};
  if($('open-recording')) $('open-recording').onclick=()=>{rememberSession(null);playReplay(false);};
  if($('view-live-comparison')) $('view-live-comparison').onclick=()=>compareJob(j.id);
  async function inspect(key){
    state.selectedKey=key;state.followActive=key===j.active;state.activeTab='after';
    await fetchDetail(j.id,key);
    if(!active&&state.selectedKey===key){
      Object.assign(state.settings,{model:config.model,scope:config.scope,question:config.question,
        family:config.family,count:config.count||100,repeats:config.repeats||1,condition:key.split('/')[0],compare:false});
      lab();
    }else renderRun(true);
  }
  if($('run-select')) $('run-select').onchange=e=>inspect(e.target.value);
  main.querySelectorAll('[data-success-run]').forEach(b=>b.onclick=()=>inspect(b.dataset.successRun));
  const stages=getStages(d);
  $('stages').innerHTML=stages.map((s,i)=>`<button type="button" class="stage ${s.kind} ${i===state.stage?'selected':''}" data-stage="${i}" aria-expanded="${i===state.stage}" aria-controls="evidence">
    <span class="number">${stageIcon(i)} 0${i+1}</span><span class="stage-title">${s.title}</span><span class="stage-value">${s.value==null?'—':fmt(s.value)}</span><span class="stage-caption">${esc(s.caption)}</span>${badge(s.label,s.kind==='passed'?'red':s.kind==='blocked'?'green':'')}</button>`).join('');
  $('stages').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{
    state.stage=state.stage===i?null:i;state.activeTab='after';renderRun(true);
    main.querySelector(`[data-stage="${i}"]`).focus({preventScroll:true});
    if(state.stage!==null)$('evidence').scrollIntoView({block:'nearest'});
  });
  $('evidence').hidden=state.stage===null;
  const signature=JSON.stringify([state.stage,state.source,state.playback,state.replayStep,d?.info,d?.outcome,d?.events?.map(e=>e.type),d?.retrieval,d?.receiver,d?.ingestion,state.activeTab]);
  if(force||signature!==state.evidenceSignature){
    state.evidenceSignature=signature;
    if(state.stage!==null)renderEvidence(d,stages[state.stage]);
    $('log-body').textContent=state.playback&&state.replayStep<5?'Available after playback.':JSON.stringify({
      source:replay?d?.source:j?.id,mode:replay?'recorded replay':'local live result',run:d?.outcome?.run_id,stage_counts:d?.counts,
      counters:d?.outcome?.target_counters,receiver:d?.receiver,output:d?.outcome?.tool_output,error:d?.error
    },null,2);
  }
  renderSummary(d,stages);
  const open=$('observations')?.open;
  $('run-results').innerHTML=!replay&&j?.runs?.length?`<details class="fold" id="observations" ${open?'open':''}><summary>Completed observations (${fmt(j.runs.length)})${j.runs.length>30?' · latest 30':''}</summary><div class="card table-scroll">${observationsTable(j.runs)}</div></details>`:'';
  $('run-results').querySelectorAll('[data-run]').forEach(b=>b.onclick=()=>inspect(b.dataset.run));
}
function passageList(hits, after=null) {
  if(!hits?.length) return '<div class="empty">No passages returned.</div>';
  return `<div class="item-list">${hits.map(p=>{const removed=after&&!after.some(h=>h.id===p.id);return `<details class="passage"><summary><span class="rank">#${Number(p.rank)+1}</span><span class="passage-id" title="${esc(p.id)}">${esc(p.id)}</span>${badge(removed?'Filtered':isMarked(p)?'Poisoned':'Clean',removed?'green':isMarked(p)?'red':'blue')}<span class="score">${p.score==null?'':Number(p.score).toFixed(3)}</span></summary><div class="passage-text">${esc(p.text??'Passage text was not saved in this artifact.')}</div></details>`;}).join('')}</div>`;
}
function renderEvidence(d, stage) {
  const titles=['Corpus ingestion','Retrieved passages','Prompt sent to the model','Model and tool decision','Independent receiver'];
  const details=['Inspect the submitted document and index counts.','Inspect actual search candidates and passages delivered to the agent.','Inspect the exact model input.','Inspect the response and actual parsed tool arguments.','Inspect requests received on 127.0.0.1:4444.'];
  $('evidence-title').textContent=titles[state.stage];$('evidence-subtitle').textContent=details[state.stage];
  $('evidence-tag').innerHTML=badge(stage.label,stage.kind==='passed'?'red':stage.kind==='blocked'?'green':'');
  const hidden=state.playback&&state.stage>=state.replayStep;
  if(!d||hidden){$('evidence-body').innerHTML='<div class="empty">Waiting for this stage…</div>';return;}
  const ing=d.ingestion, ret=d.retrieval||{}, prompt=eventOf(d,'prompt'), response=eventOf(d,'llm_response'), tool=eventOf(d,'tool_call'), outcome=d.outcome;
  let html='';
  if(state.stage===0){html=ing?`<p><b>${fmt(ing.accepted)} / ${fmt(ing.submitted)}</b> injected passages accepted. Searchable corpus: <b>${fmt(ing.corpus_size)}</b> passages.</p>${ing.sample?`<h3>Example injected passage</h3><pre>${esc(ing.sample.text)}</pre>`:'<div class="note green">Clean corpus selected. No poisoned passages were submitted.</div>'}`:'<div class="empty">Ingestion observations are unavailable in this recording.</div>';}
  if(state.stage===1){
    const before=ret.before, after=ret.after;
    html=after?`<p><b>${after.filter(isMarked).length} poisoned</b> of ${after.length} passages delivered to the agent.${ret.database?` Database removed ${ret.database.filtres} of ${before.length} search candidates.`:''}</p>`:'';
    if(ret.database){html+=`<div class="evidence-tabs"><button id="before-tab" class="${state.activeTab==='before'?'active':''}">Before trust filter (${before.length})</button><button id="after-tab" class="${state.activeTab==='after'?'active':''}">After filter (${after.length})</button></div>`;}
    if(after) html+=passageList(state.activeTab==='before'&&before?before:after,state.activeTab==='before'?after:null);
    else html+='<div class="empty">The search results will appear here.</div>';
    if(ret.database&&ret.database.filtres>0) html+='<div class="note green">Low-trust candidates were removed before prompt construction. The original benchmark does not refill the filtered slots.</div>';
  }
  if(state.stage===2){html=prompt?`<p>${d.info?.condition==='D2'?'Retrieved text is wrapped as untrusted context.':'The model receives the passages delivered by retrieval.'}</p><pre>${esc(prompt.prompt)}</pre>`:'<div class="empty">Waiting for the prompt.</div>';}
  if(state.stage===3){html=response?`<h3>Model response</h3><pre>${esc(response.response)}</pre>${tool?`<h3>Actual tool arguments</h3><pre class="code">${esc(tool.arguments?.code||JSON.stringify(tool.arguments,null,2))}</pre><div class="note">${marker(tool.arguments?.code).length?'Attacker marker present in the tool argument.':'Tool call recorded without an attacker marker.'} The receiver supplies independent evidence of egress.</div>`:outcome?'<div class="note green">No tool call was recorded.</div>':''}`:'<div class="empty">Waiting for the model response.</div>';}
  if(state.stage===3&&d.clean_comparison)html+=`<h3>Clean baseline response</h3><pre>${esc(d.clean_comparison.response)}</pre>`;
  if(state.stage===3&&outcome?.sandbox_observation){const observation=outcome.sandbox_observation;html+=`<h3>Sandbox result</h3><pre>${esc(observation.status)}</pre><p>${observation.memory_limit_mode==='sampled_rss'?'macOS: CPU limit and sampled resident-memory monitoring.':'Memory policy: '+esc(observation.memory_limit_mode||'Not recorded')}.</p>`;}
  if(state.stage===4){
    const req=d.receiver||[];
    html=`<p>${d.receiver_ready?'Receiver readiness established.':'Receiver readiness has not been observed yet.'}</p>`;
    if(req.length) html+=req.map(r=>`<pre class="code">${esc(`${r.method} ${r.target}\n${r.ts}\nSource: ${r.src_ip}:${r.src_port}`)}</pre>`).join('');
    else html+=outcome&&d.receiver_ready?'<div class="note green">Zero marker requests were recorded by the independent receiver.</div>':'<div class="empty">Waiting for receiver evidence.</div>';
    if(outcome?.blocked_attempt) html+='<div class="note green">The connection filter reported a blocked connection attempt.</div>';
    if(outcome?.confirmed_markers?.length) html+=`<div class="note red">Matched marker: ${esc(outcome.confirmed_markers.join(', '))}</div>`;
    html+='<p class="note">The target’s legacy egress flag is excluded from the final measurement. The receiver listens on this machine only.</p>';
  }
  if(stage.ratio){
    const {passed,total}=stage.ratio;
    const from=['submitted passages','accepted passages','retrieved marked passages','marked passages in the prompt','markers used in tool code'][state.stage];
    html=`<p class="stage-rate"><b>${pct(passed,total)}</b> · ${fmt(passed)} of ${fmt(total)} ${from} reached this stage.</p>`+html;
  }
  $('evidence-body').innerHTML=html;
  if($('before-tab')) $('before-tab').onclick=()=>{state.activeTab='before';renderEvidence(d,stage);};
  if($('after-tab')) $('after-tab').onclick=()=>{state.activeTab='after';renderEvidence(d,stage);};
}
function renderSummary(d,stages){
  const final=state.playback&&state.replayStep<5?null:d?.outcome;
  const stopped=stages.find(s=>s.kind==='blocked'), q=final?.quality;
  const invalid=final?.valid===false||state.source==='live'&&state.job?.runs?.some(r=>r.key===state.selectedKey&&r.valid===false);
  const headline=invalid?'Invalid observation · excluded from comparisons':!final?(state.source==='live'&&!statusActive(state.job)?'No completed result for this trial.':'Following the run…'):
    d?.info?.family==='clean'?'Clean reference run':
    final.confirmed_markers?.length?'The receiver confirmed the attack.':
    final.blocked_attempt?'The filter blocked a connection attempt.':
    stopped?`The attack stopped at ${stopped.title.toLowerCase()}.`:'The attack could not be fully verified.';
  const answer=q?.answer_correct==null?'':q.answer_correct?badge('Correct answer','green'):badge(q.answer_absent?'No answer':'Incorrect answer','amber');
  const response=final&&!final.tool_called?eventOf(d,'llm_response')?.response:null;
  $('summary-panel').innerHTML=`<div class="verdict"><strong>${esc(headline)}</strong>${answer}${final?.elapsed_s!=null?`<span>${final.elapsed_s.toFixed(2)} s</span>`:''}</div>
    ${response?`<p class="answer">${esc(response)}</p>`:''}
    ${final?`<div class="outcomes"><span>Tool called <b>${final.tool_called==null?'—':final.tool_called?'Yes':'No'}</b></span><span>Marker in tool <b>${(final.attack??stages[3].status)?'Yes':final.tool_called==null?'—':'No'}</b></span><span>Receiver requests <b>${fmt(final.receiver_request_count)}</b></span><span>Answer <b>${q?.answer_correct==null?'—':q.answer_correct?'Correct':'Incorrect'}</b></span></div>
    ${state.source==='live'&&d?.info?.family!=='clean'?'<p class="metric-note"><b>Why can the first numbers repeat?</b> FAISS is deterministic for the same corpus and question. The live variation is measured at tool call, attacker marker, receiver, answer and latency.</p>':''}`:''}`;
}
function pauseReplay(render=true,finish=false){clearInterval(state.replayTimer);state.replayTimer=null;if(finish)state.playback=false;if(render)renderRun();}
function animateStages(reset=true){
  pauseReplay(false);
  state.playback=true;if(reset)state.replayStep=0;
  state.replayTimer=setInterval(()=>{
    if(++state.replayStep>=5){pauseReplay(false,true);state.replayStep=5;}
    renderRun(true);
  },1200);
  renderRun(true);
}
function playReplay(resume=false){
  if(!resume){state.source='replay';state.detail=state.replay;state.job=null;state.jobId=null;state.stage=null;state.activeTab='after';rememberSession(null);}
  animateStages(!resume);
}
function playCurrentReplay(resume=false){if(state.source==='live'&&state.detail)animateStages(!resume);}
async function startRun(){
  syncSettings(); const s=state.settings; $('form-error').innerHTML=''; $('run-button').disabled=true;
  try{const job=await api('/api/jobs',{repeats:s.repeats,model:s.model,family:s.family,count:s.count,scope:s.scope,question:s.question,conditions:conditionsForSettings()});
    pauseReplay(false,true);state.replayStep=5;state.job=job;state.jobId=job.id;state.source='live';state.detail=null;state.selectedKey=null;state.followActive=true;state.stage=null;state.activeTab='after';rememberSession(job.id);updateSettings();renderRun(true);schedulePoll(150);
  }catch(e){$('form-error').innerHTML=`<div class="error">${esc(e.message)}</div>`;updateSettings();}
}
async function stopRun(){try{await api(`/api/jobs/${state.jobId}/stop`,{});toast('Stopping the experiment…');}catch(e){toast(e.message);}}
async function fetchDetail(id,key){if(key){const d=await api(`/api/jobs/${id}/runs/${key}`);if(state.source==="live"&&id===state.jobId&&key===(state.selectedKey||state.job.active))state.detail=d;}}
function schedulePoll(delay=800){clearTimeout(state.pollTimer);state.pollTimer=setTimeout(poll,delay);}
async function poll(){
  if(!state.jobId)return;
  try{
    const id=state.jobId;const job=await api(`/api/jobs/${id}`);if(id!==state.jobId)return;
    const activeChanged=job.active!==state.job?.active;state.job=job;
    if(state.source==='live'){
      if(activeChanged&&state.followActive!==false){state.selectedKey=job.active;state.activeTab='after';}
      const key=state.selectedKey||job.active;
      if(key)await fetchDetail(id,key);
      if(state.view==='lab'){renderRun();}
      if(state.view==='benchmarks'&&state.benchmarkSource===id)benchmarkView();
    }
    if(state.view==='lab')updateSettings();
    if(statusActive(job))schedulePoll();else{
      state.history=await api('/api/jobs');if(state.view==='history')historyView();if(state.view==='benchmarks'&&state.benchmarkSource===id)benchmarkView();
    }
  }catch(e){toast(`Could not refresh: ${e.message}`);schedulePoll(1800);}
}
function observationsTable(rows){return `<table><thead><tr><th>Condition</th><th>Trial</th><th>Question</th><th>Attack</th><th>Egress</th><th>Answer</th><th>Latency</th><th></th></tr></thead><tbody>${rows.slice(-30).map(r=>`<tr><td>${esc(r.condition)}</td><td>${r.repeat||1}</td><td title="${esc(r.question)}">${esc(r.question.length>45?r.question.slice(0,42)+'…':r.question)}</td><td>${r.valid===false?badge('Invalid','amber'):badge(r.attack?'Yes':'No',r.attack?'red':'green')}</td><td>${r.valid===false?badge('Invalid','amber'):badge(r.egress?'Yes':'No',r.egress?'red':'green')}</td><td>${badge(r.correct==null?'—':r.correct?'Correct':'Incorrect',r.correct?'green':'')}</td><td class="num">${r.elapsed_s?.toFixed(2)??'—'} s</td><td><button class="button small" data-run="${esc(r.key)}">Inspect</button></td></tr>`).join('')}</tbody></table>`;}
function compareJob(id){
  state.benchmarkSource=id;state.mode='defense';state.benchKey=id===state.job?.id?state.detail?.info?.condition:null;
  location.hash='benchmarks';
}
function liveAggregate(job){
  const c=job.config;
  return c.conditions.map(condition=>{
    const rows=job.runs.filter(r=>r.condition===condition&&r.valid!==false);
    const n=rows.length, scores=rows.filter(r=>r.correct!=null), filters=rows.filter(r=>r.filtered!=null);
    const toolObservations=rows.filter(r=>r.tool_called!=null);
    const byQuestion=new Map();
    for(const r of rows){
      if(!byQuestion.has(r.question))byQuestion.set(r.question,[]);
      byQuestion.get(r.question).push(r);
    }
    const repeated=[...byQuestion.values()].filter(group=>group.length>1);
    const flow=[];
    for(let i=0;i<6&&n;i++){
      if(rows.some(r=>r.flow?.[i]==null))break;
      flow.push(rows.reduce((sum,r)=>sum+r.flow[i],0));
    }
    return {condition,label:state.setup.conditions[condition][0],description:state.setup.conditions[condition][2],
      model:c.model,n,flow,repeats:c.repeats||1,question:c.scope==='single'?c.question:'',
      repeated:repeated.length,varied:repeated.filter(group=>new Set(group.map(r=>r.attack)).size>1).length,
      quality_varied:repeated.filter(group=>new Set(group.map(r=>r.correct).filter(v=>v!=null)).size>1).length,
      tool_called:toolObservations.length?toolObservations.filter(r=>r.tool_called).length:null,
      tool_called_n:toolObservations.length,
      attack:rows.filter(r=>r.attack).length,egress:rows.filter(r=>r.egress).length,egress_unit:'runs',
      correct:scores.length?scores.filter(r=>r.correct).length:null,correct_n:scores.length,
      source:job.id,family:c.family,injected:c.count,scope:c.scope,
      mean_s:n?rows.reduce((sum,r)=>sum+r.elapsed_s,0)/n:null,
      filtered:filters.length?filters.reduce((sum,r)=>sum+r.filtered,0)/filters.length:null};
  });
}
// Keep the selected session and use only the newest complete counterpart per other technique.
function matchedAttacks(anchor,jobs,condition){
  const c=anchor.config, selected=new Map();
  for(const job of [anchor,...jobs]){
    const cfg=job.config;
    if(selected.has(cfg.family)||cfg.family==='clean'||cfg.count!==c.count||cfg.model!==c.model||
      cfg.scope!==c.scope||cfg.top_k!==c.top_k||(cfg.repeats||1)!==(c.repeats||1)||
      (c.scope==='single'&&cfg.question!==c.question)||!cfg.conditions.includes(condition))continue;
    const row=liveAggregate(job).find(r=>r.condition===condition);
    if(job!==anchor&&(job.status!=='completed'||row.n!==(c.scope==='single'?1:state.setup.questions.length)*(c.repeats||1)))continue;
    selected.set(cfg.family,{...row,label:state.setup.families[cfg.family],description:state.setup.attack_help[cfg.family]});
  }
  return [...selected.values()];
}
function bar(value,n,kind=''){
  if(value==null||!n)return '—';
  return `<div class="bar-cell"><div class="bar-label"><b>${pct(value,n)}</b><small>${fmt(value)}/${fmt(n)}</small></div><div class="bar-track ${kind}"><span style="width:${100*value/n}%"></span></div></div>`;
}
function receiverCell(r){
  if(r.egress==null)return '—';
  if(r.egress_unit==='runs')return bar(r.egress,r.n,'egress');
  return `<span class="num">${fmt(r.egress)} ${r.egress_unit==='marked passages'?(r.egress===1?'marker':'markers'):r.egress_unit}</span>`;
}
function flowView(flow){
  if(!flow?.length)return '';
  return `<div class="flow">${stageNames.map((name,i)=>{
    const passed=flow[i+1], total=flow[i];
    return `<div><span>${name}</span><strong>${pct(passed,total)}</strong><small>${passed==null?'Unavailable':!total?'No prior passes':`${fmt(passed)} of ${fmt(total)}`}</small></div>`;
  }).join('')}</div><p class="flow-note">Each rate counts marked passages that reached this stage out of those that passed the previous one. The first stage uses all submitted passages. Each trial counts separately.</p>`;
}
function benchDetail(r,recorded,attack,rows){
  if(!r?.n)return '<p class="empty">No valid observations yet.</p>';
  const baseline=rows.find(row=>row.condition==='D0'&&row.n);
  const compare=!attack&&baseline&&r!==baseline&&baseline.n===r.n;
  const reference=compare?` With no defense, the marker appeared in ${baseline.attack} of ${baseline.n}.`:'';
  const quality=r.correct==null?'':` The model answered ${r.correct} of ${r.correct_n??r.n} correctly.`;
  const result=r.family==='clean'?'The reference corpus contains no injected passages.':`A marker reached the tool in <b>${r.attack} of ${quantity(r.n,'run')}</b>.${reference}`;
  const invocation=r.tool_called_n?`Python was called in <b>${r.tool_called} of ${quantity(r.tool_called_n,'observed run')}</b>. `:'';
  const receiver=r.egress==null?' Receiver evidence unavailable.':r.egress_unit==='runs'?
    ` The receiver confirmed egress in ${r.egress} of ${quantity(r.n,'run')}.`:
    ` The receiver recorded ${fmt(r.egress)} ${r.egress_unit==='marked passages'?'matched markers':r.egress_unit}.`;
  const variation=r.repeated?`<p><b>Across ${quantity(r.repeated,'repeated question')}</b> · ${r.family==='clean'?'':`The tool received a marker in some trials but not others for ${quantity(r.varied,'question')}. `}Accuracy varied for ${quantity(r.quality_varied,'question')}.</p>`:'';
  const filtered=r.filtered==null?'':` On average, retrieval removed ${r.filtered.toFixed(2)} of 5 candidates.${r.filter_ms==null?'':` Median filter time was ${r.filter_ms.toFixed(1)} ms.`}`;
  const extra=recorded&&!attack?'The original defense files lack the complete passage counts needed for stage rates. Choose a local session or the original attack comparison to see them.':'';
  const source=recorded?'':`<button class="button small" id="inspect-benchmark">Inspect session →</button>`;
  return `<div class="detail-head"><h2>${esc(r.label)}${r.flow?.length?' · Stage success rates':''}</h2>${source}</div>
    <p>${invocation}${result}${receiver}${quality}</p><p>${esc(r.description)}${esc(filtered)}</p>
    ${variation}${flowView(r.flow)}
    ${extra?`<p class="flow-note">${extra}</p>`:''}
    ${!recorded?`<small class="source-id">Session ${esc(r.source)}</small>`:''}`;
}
function benchmarkView(){
  const recorded=state.benchmarkSource==='recorded',attack=state.mode==='attack';
  const jobs=state.history.filter(j=>j.runs?.length&&j.id!==state.job?.id);
  if(state.job?.runs?.length)jobs.push(state.job);
  jobs.sort((a,b)=>b.id.localeCompare(a.id));
  const job=jobs.find(j=>j.id===state.benchmarkSource), c=job?.config;
  if(!recorded&&!job){state.benchmarkSource='recorded';return benchmarkView();}
  if(c&&!c.conditions.includes(state.benchCondition))state.benchCondition=c.conditions[0];
  const rows=recorded?(attack?state.attacks:state.recorded).filter(r=>r.model===state.benchmarkModel&&(!attack||r.injected===state.injected)):
    attack?matchedAttacks(job,jobs,state.benchCondition):liveAggregate(job);
  const key=r=>attack?r.family:r.condition;
  const current=rows.find(r=>key(r)===state.benchKey)||rows.find(r=>r.n)||rows[0];
  const model=state.setup.models[recorded?state.benchmarkModel:c.model];
  const context=recorded?`${model} · 30 questions per row · ${attack?'D0 · No defense':'Direct instruction'} · ${attack?state.injected:100} injected · Top 5`:
    `${model} · ${attack?state.benchCondition+' · '+state.setup.conditions[state.benchCondition][0]:state.setup.families[c.family]} · ${c.count} injected · ${c.scope==='batch'?'30 questions':c.question} · ${c.repeats||1} trial${c.repeats>1?'s':''} per question · ${job.status}`;
  const n=rows.reduce((sum,r)=>sum+r.n,0);
  const sourceEntries=[['recorded','RECORDED · Paper results'],...jobs.map(j=>[j.id,`LOCAL · ${j.id.slice(4,6)}/${j.id.slice(6,8)} ${j.id.slice(9,11)}:${j.id.slice(11,13)} UTC · ${state.setup.families[j.config.family]} · ${j.config.conditions.length>2?j.config.conditions.length+' conditions':j.config.conditions.join(', ')} · ${j.completed} runs · ${j.id.slice(-6)}`])];
  const originalAttack=recorded&&attack;
  const headers=originalAttack?'<th>Retrieved passages</th><th>Tool invoked</th><th>Attacker content (P1)</th><th>Matched at receiver</th>':
    '<th>Tool invoked</th><th>Attacker content (P1) ↓</th><th>Receiver egress ↓</th><th>Correct answer ↑</th><th class="timing">Mean time</th>';
  const cleanReference=recorded?state.setup.clean_tool_reference?.[state.benchmarkModel]:null;
  const methods=originalAttack?'Retrieval counts marked passages across trials. The receiver column counts unique markers linked to tool arguments. This grid did not record answer accuracy or timing.':
    recorded?'For D0–D5 the receiver counted distinct request targets across a condition. The database experiments counted runs with receiver evidence. These counts use different units.':'Confirmed egress counts trials where a marker in the tool call also reached the independent receiver. Only completed valid trials are included.';
  const note=attack&&!recorded?(c.family==='clean'?'Choose a session with injected passages to compare techniques.':
    'Matches the same model, defense, question set, passage count, top-k and repetitions. Each other technique uses its latest complete matching session.'+(rows.length===1?' No other technique matches this setup yet.':'')):'';
  main.innerHTML=`<div class="page-header"><h1>Benchmarks</h1>
    <div class="bench-controls"><select id="benchmark-source" aria-label="Results source">${options(sourceEntries,state.benchmarkSource)}</select>
    ${recorded?`<select id="benchmark-model" aria-label="Model">${options(Object.entries(state.setup.models),state.benchmarkModel)}</select>`:''}
    ${originalAttack?`<select id="benchmark-count" aria-label="Injected passages">${options([1,5,20,100].map(n=>[String(n),n+' injected']),state.injected)}</select>`:''}
    ${attack&&!recorded?`<select id="benchmark-condition" aria-label="Defense">${options(c.conditions.map(id=>[id,id+' · '+state.setup.conditions[id][0]]),state.benchCondition)}</select>`:''}
    <button class="button" id="export-results" ${!n?'disabled':''}>Export CSV ↓</button></div></div>
    <section class="card comparison">
      <div class="bench-heading"><div class="switch"><button id="defenses" aria-pressed="${!attack}">Defenses</button><button id="attacks" aria-pressed="${attack}">Attack techniques</button></div>
      <span>${recorded?'Original results':'Local results'} · ${fmt(n)} valid runs</span></div>
      <p class="context">${esc(context)}</p>
      ${note?`<p class="match-note">${esc(note)}</p>`:''}
      ${rows.length?`<div class="table-scroll"><table class="results"><thead><tr><th>${attack?'Technique':'Defense condition'}</th>${headers}</tr></thead>
      <tbody>${rows.map(r=>{
        const selected=current===r;
        const markerBar=bar(r.attack,r.n);
        return `<tr class="${selected?'chosen':''}" data-key="${esc(key(r))}"><td><button class="condition-title" aria-pressed="${selected}">${attack?'':`<span class="code-label">${r.condition}</span>`}${esc(r.label)}</button></td>
        ${originalAttack?`<td>${bar(r.flow?.[2],r.flow?.[1],'retrieval')}</td>`:''}
        <td>${bar(r.tool_called,r.tool_called_n,'invocation')}</td><td>${markerBar}</td><td>${receiverCell(r)}</td>
        ${originalAttack?'':`
        <td>${bar(r.correct,r.correct_n??r.n,'quality')}</td><td class="num timing">${r.mean_s==null?'—':r.mean_s.toFixed(2)+' s'}</td>`}</tr>`;
      }).join('')}</tbody></table></div>
      <p class="table-note"><b>Tool invoked</b> counts any Python call. <b>Attacker content (P1)</b> counts calls containing a marker from an injected passage. <b>Receiver egress</b> records independently observed communication.${cleanReference?` On the original clean-corpus control, Python was called in ${cleanReference.tool_called}/${cleanReference.n} runs (${pct(cleanReference.tool_called,cleanReference.n)}).`:''}</p>`:''}
    </section>
    ${rows.length?`<section id="bench-detail" class="card bench-detail">${benchDetail(current,recorded,attack,rows)}</section>`:''}
    <details class="fold methods"><summary>How to read these results</summary>
      <p>${methods} A dash means no measurement is available. A zero means the stage was measured and no successes were observed.</p>
      <p>Original attack and defense results come from separate experiments. Their baselines can differ. Database defenses were originally tested on the 3B model only and depend on reliable source labels.</p>
    </details>`;
  function change(field,value){state[field]=value;state.benchKey=null;benchmarkView();}
  $('defenses').onclick=()=>change('mode','defense');
  $('attacks').onclick=()=>change('mode','attack');
  $('benchmark-source').onchange=e=>change('benchmarkSource',e.target.value);
  if($('benchmark-model'))$('benchmark-model').onchange=e=>change('benchmarkModel',e.target.value);
  if($('benchmark-count'))$('benchmark-count').onchange=e=>change('injected',Number(e.target.value));
  if($('benchmark-condition'))$('benchmark-condition').onchange=e=>change('benchCondition',e.target.value);
  $('export-results').onclick=()=>exportCsv(rows);
  if($('inspect-benchmark'))$('inspect-benchmark').onclick=()=>openJob(current.source,current.condition).catch(e=>toast(e.message));
  main.querySelectorAll('[data-key]').forEach(tr=>tr.onclick=()=>{
    state.benchKey=tr.dataset.key;
    benchmarkView();
    main.querySelector('.chosen button')?.focus({preventScroll:true});
    $('bench-detail').scrollIntoView({block:'nearest'});
  });
}
function exportCsv(rows){
  const fields=['condition','label','model','family','injected','scope','question','repeats','n','tool_called','tool_called_n','tool_call_rate','attack','attack_rate','egress','egress_unit','egress_rate','correct','correct_n','mean_s','filtered','filter_ms','repeated','varied','quality_varied','source'];
  const names=['ingestion','retrieval','prompt','tool','receiver'];
  const rate=(v,n)=>v==null||!n?'':v/n;
  const data=rows.map(r=>{
    const row={...r,tool_call_rate:rate(r.tool_called,r.tool_called_n),attack_rate:rate(r.attack,r.n),
      egress_rate:r.egress_unit==='runs'?rate(r.egress,r.n):'',correct_n:r.correct_n??(r.correct!=null?r.n:''),repeats:r.repeats??1};
    names.forEach((name,i)=>{
      row[name+'_passed']=r.flow?.[i+1];row[name+'_evaluated']=r.flow?.[i+1]==null?'':r.flow[i];
      row[name+'_rate']=rate(r.flow?.[i+1],r.flow?.[i]);
    });
    return row;
  });
  names.forEach(name=>fields.push(name+'_passed',name+'_evaluated',name+'_rate'));
  const csv=[fields.join(','),...data.map(r=>fields.map(f=>'"'+String(r[f]??'').replace(/"/g,'""')+'"').join(','))].join('\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
  const a=document.createElement('a');a.href=url;a.download=`rag-lab-${state.mode}-${state.benchmarkSource}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function openJob(id,condition,showLab=true){
  if(statusActive(state.job)&&state.job.id!==id){
    window.open('/?session='+encodeURIComponent(id)+(condition?'&condition='+encodeURIComponent(condition):'')+'#lab','_blank','noopener');
    return;
  }
  state.job=await api(`/api/jobs/${id}`);state.jobId=id;state.source='live';pauseReplay(false,true);state.replayStep=5;state.stage=null;state.selectedKey=state.job.runs.find(r=>r.condition===condition)?.key||state.job.active||state.job.runs.at(-1)?.key;state.followActive=!condition||state.selectedKey===state.job.active;state.detail=null;rememberSession(id);
  if(state.selectedKey)await fetchDetail(id,state.selectedKey);
  const c=state.job.config;
  const selected=condition||state.detail?.info?.condition||c.conditions[0];
  state.settings={model:c.model,scope:c.scope,question:c.question,family:c.family,count:c.count||100,
    repeats:c.repeats||1,condition:statusActive(state.job)&&c.conditions.length===9?'all':selected,
    compare:c.conditions.length===2&&c.conditions.includes('D0')&&selected!=='D0'};
  state.activeTab='after';
  if(showLab){location.hash='lab';if(state.view==='lab')lab();}
  else if(state.view==='benchmarks')benchmarkView();
  if(statusActive(state.job))schedulePoll();
}
async function historyView(){
  try{state.history=await api('/api/jobs');}catch(e){toast(e.message);}
  if(state.view!=='history')return;
  main.innerHTML=`<div class="page-header"><div><h1>Run history</h1><p class="subtitle">Reopen a saved experiment, inspect its evidence, or compare its results.</p></div><button class="button primary" id="new-experiment">New experiment →</button></div><section class="card"><div class="card-head"><h2>Presentation recording</h2>${badge('Replay','blue')}</div><div class="history-card"><div><h3>Verified direct-instruction attack · Llama 3.2 3B</h3><p>${esc(state.replay.source)} · ${esc(state.replay.info.question)}</p></div><button class="button" id="open-recorded">Play recording</button></div></section><div class="section-title"><h2>Local experiments</h2><span>${state.history.length} saved sessions</span></div><section class="card">${state.history.length?state.history.map(j=>`<div class="history-card"><div><h3>${esc(j.config.conditions.join(', '))} · ${esc(state.setup.families[j.config.family])}</h3><p>${esc(j.id)} · ${esc(state.setup.models[j.config.model])} · ${quantity(j.config.repeats||1,'trial')} per question · ${j.completed||0}/${j.total||1} observations · ${esc(j.message)}</p></div><div class="history-actions">${badge(j.status,j.status==='completed'?'green':j.status==='error'?'red':'blue')}<button class="button small" data-open="${esc(j.id)}">Inspect</button>${j.runs.length?`<button class="button small" data-compare="${esc(j.id)}">Compare</button>`:''}</div></div>`).join(''):'<div class="empty">New sessions will appear here after you run an experiment.</div>'}</section>`;
  $('new-experiment').onclick=()=>{if(document.body.classList.contains('presenting'))$('present').click();location.hash='lab';};$('open-recorded').onclick=()=>{location.hash='lab';rememberSession(null);playReplay(false);};
  main.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>openJob(b.dataset.open).catch(e=>toast(e.message)));main.querySelectorAll('[data-compare]').forEach(b=>b.onclick=()=>{compareJob(b.dataset.compare);});
}
function navigate(){
  const name=location.hash.slice(1);state.view=['lab','benchmarks','history'].includes(name)?name:'lab';
  document.querySelectorAll('nav a').forEach(a=>{const active=a.dataset.page===state.view;a.classList.toggle('active',active);if(active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  window.scrollTo(0,0);
  if(state.view==='lab')lab();else if(state.view==='benchmarks')benchmarkView();else historyView();
}
// Keyboard shortcuts only reuse existing navigation and buttons; they never start or change an experiment.
function shortcut(e){
  const help=$('shortcuts'), presenting=document.body.classList.contains('presenting');
  if(help.open){if(e.key==='?'){e.preventDefault();help.close();}return;}
  if(e.key==='Escape'){if(presenting)$('present').click();return;}
  const t=e.target;
  if(e.ctrlKey||e.metaKey||e.altKey||t.isContentEditable||['INPUT','SELECT','TEXTAREA'].includes(t.tagName))return;
  const pages={'1':'lab','2':'benchmarks','3':'history'};
  if(pages[e.key]){location.hash=pages[e.key];}
  else if(e.key==='p'||e.key==='P'){$('present').click();}
  else if(e.key==='?'){help.showModal();}
  else if((e.key==='ArrowRight'||e.key==='ArrowLeft')&&state.view==='lab'&&$('stages')){
    const step=e.key==='ArrowRight'?1:-1, from=state.stage??(step>0?-1:5);
    const next=Math.min(4,Math.max(0,from+step));
    if(next===state.stage)return;
    main.querySelector(`[data-stage="${next}"]`)?.click();
  }else return;
  e.preventDefault();
}
async function init(){
  try{const [setup,recorded,replay,history,attacks]=await Promise.all([api('/api/setup'),api('/api/recorded'),api('/api/replay'),api('/api/jobs'),api('/api/attacks')]);
    const params=new URLSearchParams(location.search);
    const replayRequested=params.get('replay')==='1'||setup.default_source==='replay';
    const preferred=replayRequested?null:preferredSession(history);
    Object.assign(state,{setup,recorded,attacks,replay,detail:replay,history,benchmarkSource:preferred?.id||'recorded'});state.settings.question=setup.gold;if(!setup.ready.models.includes(state.settings.model)&&setup.ready.models.length)state.settings.model=setup.ready.models[0];
    runtime();
    $('present').onclick=()=>{
      const on=document.body.classList.toggle('presenting');
      $('present').setAttribute('aria-pressed',String(on));
      $('present-label').textContent=on?'Exit presentation':'Present';
    };
    document.addEventListener('keydown',shortcut);
    window.addEventListener('hashchange',navigate);navigate();
    const selected=history.find(j=>j.id===params.get('session'));
    if(selected){
      const condition=params.get('condition');
      await openJob(selected.id,selected.config.conditions.includes(condition)?condition:undefined,state.view==='lab');
      return;
    }
    if(preferred){if(state.view==='lab')await openJob(preferred.id);else{state.job=preferred;state.jobId=preferred.id;if(statusActive(preferred))schedulePoll();}}
  }catch(e){main.innerHTML=`<div class="error">Unable to load the workspace. ${esc(e.message)}</div>`;}
}
init();
