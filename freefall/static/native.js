'use strict'
const $ = id => document.getElementById(id)
const promptBox = $('prompt'), submit = $('submit'), mode = $('mode')
const actions = [...$('actions').children]
const remote = () => ['cloud','hybrid'].includes(mode.value)
const clock = () => new Date().toLocaleTimeString([], {hour12:false})
let cfg, selected, frame, plan, timer, busy = '', paused = false, generation = 0, action = 'append'

// Draw the mark's contour lines without fetching assets or running an idle animation.
function drawRibbon() {
  const canvas = $('ribbon'), c = canvas.getContext('2d')
  const w = canvas.clientWidth, h = canvas.clientHeight
  if (!w || !h) return
  const d = Math.min(2, devicePixelRatio)
  canvas.width = w*d; canvas.height = h*d
  c.scale(d,d)
  const fade = c.createLinearGradient(0,0,w,0)
  for (const [at,hex] of [[0,'#2e6c8c14'],[.21,'#4db2b565'],[.4,'#91fbd2c0'],[.5,'#73e6cf20'],[.6,'#91fbd2c0'],[.79,'#4db2b565'],[1,'#2e6c8c14']]) fade.addColorStop(at,hex)
  c.lineWidth = .8; c.strokeStyle = fade
  for(let i=0; i<46; i++) {
    const v = i/45, p = .17*Math.cos(2.3*v), q = .18*Math.sin(2.2*v)
    c.beginPath()
    c.moveTo(0,h*(.52+p))
    c.bezierCurveTo(w*.15,h*(.12+q),w*.22,h*(.12+v),w*.37,h*(.52-p))
    c.bezierCurveTo(w*.49,h*(.27+q),w*.52,h*(.8-q),w*.63,h*(.5+p))
    c.bezierCurveTo(w*.8,h*(.8-v),w*.87,h*(.8-p),w,h*(.51-q))
    c.stroke()
  }
}
new ResizeObserver(drawRibbon).observe($('ribbon'))

function setMessage(text='',error=false) {
  const feedback = selected ? $('feedback') : $('launchError')
  feedback.textContent = text
  feedback.classList.toggle('error',error)
}
function activity(text) {
  const li=document.createElement('li'), time=document.createElement('time')
  time.textContent=clock()
  li.append(time,document.createTextNode(text))
  const events=$('events')
  events.prepend(li)
  if (events.children.length>24) events.lastChild.remove()
}
async function request(path,data={}) {
  const response = await fetch(path.startsWith('/')?path:'/native/'+path,{
    keepalive:['/voice/stop','unwatch'].includes(path),
    method:'POST',headers:{'Content-Type':'application/json','X-Freefall':cfg.token},
    body:JSON.stringify(data)
  })
  const result=await response.json()
  if (!response.ok) throw Error(result.error || 'Request failed. Try refreshing the window.')
  return result
}
function showWindow(visible) {
  $('preview').hidden=!visible
  $('note').hidden=visible
  $('windowView').setAttribute('aria-pressed',String(visible))
  $('textView').setAttribute('aria-pressed',String(!visible))
  position()
}
function position() {
  const marker=$('pointer')
  marker.hidden=!(plan && action==='point' && Number.isFinite(plan.x) && Number.isFinite(plan.y))
  if (marker.hidden) return
  const {clientWidth:w,clientHeight:h}=$('screen')
  const scale=Math.min(w/frame.width,h/frame.height)
  marker.style.left=(w/2+(plan.x-frame.width/2)*scale)+'px'
  marker.style.top=(h/2+(plan.y-frame.height/2)*scale)+'px'
}
new ResizeObserver(position).observe($('screen'))
function snapshot(result) {
  frame=result
  $('screen').src='data:image/png;base64,'+frame.image
  $('note').textContent=frame.text || '(Blank document)'
  $('size').textContent=frame.width+' × '+frame.height
  $('targetName').textContent=frame.label || selected.label
  $('captured').textContent='Captured at '+clock()
  $('note').scrollTop=0
}
const instructions={
  transfer:['Transform the source before appending','Turn the source into a concise checklist…'],
  append:['Text to add at the end','Type the exact words to add…'],
  replace:['New text for the entire note','Type the replacement…'],
  point:['Target in the editor','Click beside the first line…'],
  find:['Text to select','Enter an exact match…'],
  answer:['Ask about this note','What decisions did we make?'],
  write:['How should the note change?','Turn this into a checklist…']
}
const needsAI=()=>action==='answer'||action==='write'
const literal=()=>['append','replace','find'].includes(action)
const center=()=>action==='point' && mode.value==='direct'
const omitPrompt=()=>center() || (action==='transfer' && mode.value==='direct')
const edited=()=>plan && action==='write' && $('draft').value!==plan.after
function update() {
  const review=!!plan, locked=!!busy||paused
  document.body.toggleAttribute('data-paused',paused)
  document.body.toggleAttribute('data-busy',!!busy)
  $('phase').textContent=busy || (paused?'Paused':review?(plan.token?'Review':'Answer'):'Ready')
  $('command').hidden=review
  $('review').hidden=!review
  $('commandTitle').textContent=review?(plan.token?'Review action':'Answer'):'Task'
  mode.hidden=review
  mode.disabled=locked||literal()
  mode.querySelector('[value=direct]').disabled=needsAI()
  $('change').disabled=locked||review
  $('refresh').disabled=locked||review
  $('pause').disabled=!!busy && !['Planning','Asking','Reading','Searching','Reviewing'].includes(busy)
  $('pause').querySelector('span').textContent=paused?'Resume':'Pause'
  $('stop').disabled=busy==='Stopping'
  $('resumeStart').hidden=!cfg?.native || !cfg.paused
  $('resumeStart').disabled=!!busy
  $('organize').hidden=$('scratch').hidden=$('pick').hidden=!cfg?.native || cfg.paused
  $('organize').disabled=$('scratch').disabled=$('pick').disabled=!!busy || !cfg?.native
  $('scan').disabled=!!busy
  $('draft').disabled=locked
  promptBox.disabled=locked
  for(const button of actions){
    button.disabled=locked
    button.setAttribute('aria-pressed',String(button.value===action))
  }
  const [label,placeholder]=instructions[action]
  promptBox.hidden=$('promptLabel').hidden=omitPrompt()
  promptBox.maxLength=literal()?15000:500
  $('promptLabel').textContent=label
  promptBox.placeholder=placeholder
  const route=mode.value
  const missing=remote()&&(!cfg.key||!cfg.planner||(route==='cloud'&&action==='point'&&!cfg.cloud))
  $('routeInfo').textContent=missing?'OpenRouter needs a key and model IDs. Open Setup guide.':({
    direct:center()?'Preview a click in the center of the editor. No AI required.':
      action==='find'?'Select the first exact match, including capitalization.':'Uses the editor directly. Review the full text before applying.',
    local:'Stays on this computer. '+(needsAI()?(cfg.local_planner||cfg.local):cfg.local)+'.',
    hybrid:needsAI()?'Send the instruction and full note text to OpenRouter.':'OpenRouter planner with local vision. Review what leaves this PC.',
    cloud:needsAI()?'Send the instruction and full note text to OpenRouter.':'OpenRouter handles vision. Review data before sending.'
  })[route]
  if (!missing&&action==='transfer') $('routeInfo').textContent=route==='direct'
    ?'Append the source as written. Both notes are rechecked before the change.'
    :remote()?'Only the instruction and source text go to OpenRouter after review.':'Transform the source on this computer before appending it.'
  const buttonText=review?(edited()?'Preview edits':({
    point:'Approve click',find:'Select match',append:'Approve append',replace:'Approve replacement',
    transfer:'Approve transfer',write:'Approve replacement',answer:'Ask another question'
  })[action]):(action==='answer'?'Get answer':action==='write'?'Generate draft':'Preview action')
  submit.querySelector('span').textContent = busy?busy+'…':paused?'Paused':buttonText
  submit.disabled=locked || !frame || (review ? edited()&&!$('draft').value.trim() :
    missing || (action==='transfer'&&!sourceNote) || (!omitPrompt() && !promptBox.value.trim()))
  $('discard').hidden=!review || locked
  $('discard').textContent=action==='answer'?'Close answer':'Discard'
  syncCompanion(locked,review)
}
function discard() {
  plan=null
  clearTimeout(timer)
  $('draft').value=''
  $('response').textContent=''
  $('summary').textContent=''
  $('pointer').hidden=true
  setMessage()
}
function pickAction(next) {
  if (next!==action) {promptBox.value='';clearSource()}
  action=next
  if (literal()||action==='transfer') mode.value='direct'
  if (needsAI()&&mode.value==='direct') mode.value='local'
  setMessage()
  update()
  if (!omitPrompt() && !miniWindow) promptBox.focus()
}

// Pausing or stopping supersedes a pending read or prediction. Never revive its token.
async function run(label,job,interrupt=false) {
  if (busy&&!interrupt) return
  const seq=++generation, current=()=>seq===generation
  busy=label;setMessage();update()
  try {
    if(!interrupt && ticking) await ticking
    if(current()) await job(current)
  } catch (e) {
    if (!current()) return
    discard()
    if (inFiles()) clearFiles()
    if (action==='transfer') clearSource()
    if($('chooser').open) $('chooser').close()
    setMessage(e.message,true)
    if(selected) activity(e.message)
  } finally {
    if(current()){busy='';update()}
  }
}
function attach(entry) {
  return run('Reading',async current=>{
    const target=entry || await request('scratch')
    if(!current()) return
    const result=await request('observe',{id:target.id})
    if(!current()) return
    selected=target
    clearSource()
    $('welcome').hidden=true; $('working').hidden=false
    $('events').replaceChildren()
    promptBox.value=''; action='append'; mode.value='direct'
    snapshot(result);showWindow(true)
    activity('Read the selected editor. Changes require approval.')
    window.scrollTo(0,0)
  }).then(()=>{if (selected&&!paused&&!busy) promptBox.focus({preventScroll:true})})
}
async function list(forSource=false) {
  $('chooser').querySelector('h2').textContent=forSource?'Choose the source note':'Choose a window'
  $('chooserHint').textContent=forSource?'Select a different note to read its text. The current window is the destination.':'Select a note to see its text and a snapshot here. Avoid private documents.'
  $('scan').onclick=()=>list(forSource)
  const container=$('windows')
  container.textContent='Checking for supported windows…'
  if(!$('chooser').open) $('chooser').showModal()
  await run('Listing',async current=>{
    const result=await request('windows')
    const windows=result.windows.filter(w=>!forSource||w.id!==selected.id)
    if (!current()) return
    container.replaceChildren()
    if(!windows.length) container.textContent=cfg.platform==='darwin'?'No other Freefall notes. Open a new scratchpad first.':forSource?'Open another Notepad window, then refresh the list.':'No supported windows found. Open Notepad or start a scratchpad.'
    for(const item of windows) {
      const option=document.createElement('button')
      option.textContent=item.label
      option.onclick=()=>{$('chooser').close();forSource?readSource(item):attach(item)}
      container.append(option)
    }
  })
}
async function refresh(current) {
  clearSource()
  const result=await request(watchId?'watch':'observe',{id:selected.id})
  if(current()) watchId=result.watch||null
  if(!current())return
  snapshot(result)
  activity('Refreshed the editor snapshot.')
}
async function consent(task) {
  const dialog=$('consent'), image=mode.value==='cloud'&&action==='point'
  $('share').textContent='Send the following text'+(image?' and editor image':'')+' to '+cfg.planner+(image?' and '+cfg.cloud:'')+' via OpenRouter?'
  $('sharedText').textContent=task+(action==='transfer'?'\n\nSource note\n'+sourceNote.text:needsAI()?'\n\nNote\n'+frame.text:'')
  $('sharedScreen').hidden=!image
  if(image) $('sharedScreen').src=$('screen').src
  dialog.returnValue='cancel'
  dialog.showModal()
  return new Promise(resolve=>dialog.addEventListener('close',()=>{
    $('sharedText').textContent='';$('sharedScreen').removeAttribute('src')
    resolve(dialog.returnValue==='allow')
  },{once:true}))
}
async function propose(current) {
  const edit=edited()
  const text=edit?$('draft').value:literal()?promptBox.value:''
  const task=edit||literal()||omitPrompt()?'':promptBox.value.trim()
  if (!edit && remote() && !await consent(task)) return
  if (!current())return
  if(edit) {
    discard(); action='replace'; mode.value='direct'; promptBox.value=text
  }
  const from=action==='transfer'?{source:sourceNote.id,reference:sourceNote.reference}:{}
  const result=await request('plan',{frame:frame.frame,action,mode:mode.value,text,task,approve:remote(),...from})
  if(!current())return
  plan=result
  const showDraft=['transfer','write','append','replace'].includes(action)
  $('draft').hidden=$('draftLabel').hidden=!showDraft
  $('draft').readOnly=action!=='write'
  $('draft').value=showDraft?plan.after:''
  $('draftLabel').textContent=action==='write'?'Full replacement · Editable':'Full text after approval'
  if(action==='append'||action==='transfer') requestAnimationFrame(()=>{$('draft').scrollTop=$('draft').scrollHeight})
  $('response').hidden=showDraft||!plan.answer
  $('response').textContent=showDraft?'':plan.answer||''
  $('summary').textContent=({
    point:'Click at '+plan.x+', '+plan.y+' inside this editor.',
    append:'Add to the end of this note.',
    transfer:'Append from '+plan.sourceLabel+' to '+frame.label+'. Verify and select the addition.',
    find:'Select the first exact match.',
    write:'Replace the entire note. Edit the draft to revise it.',
    replace:'Replace the entire note.', answer:''
  })[action]
  $('expiry').textContent=plan.token?'Review within 90 seconds. Changes to the window invalidate this proposal.':'The note was left unchanged.'
  for (const event of plan.events||[]) activity(event)
  if (action==='point') showWindow(true)
  if (plan.token) timer=setTimeout(()=>{
    if(plan===result&&!busy){
      discard();setMessage('The preview expired. Request a new one.');update()
    }
  },90000)
  if (result.elapsed_ms!=null) activity((result.model||'Preview')+' · '+Math.round(result.elapsed_ms)+' ms')
}
async function apply(current) {
  const token=plan.token
  if(!token || !document.hasFocus() || document.hidden) throw Error('Focus Freefall and preview again.')
  const result=await request('apply',{token,confirm:true})
  if(!current())return
  discard()
  if(!result.verified) throw Error('Could not verify the result. Check the editor and refresh.')
  snapshot(result)
  clearSource()
  promptBox.value=''
  for(const event of result.events||[]) activity(event)
  setMessage(result.events?.at(-1)||'Action verified.')
}
function interrupt(path) {
  resetCompanion(path)
  discard()
  paused=true
  run(({pause:'Pausing',resume:'Resuming',stop:'Stopping'})[path],async current=>{
    const result=await request(path)
    if(!current())return
    if(path==='stop') {
      frame=null;selected=null;paused=false
      $('screen').removeAttribute('src')
      $('targetName').textContent=$('note').textContent=promptBox.value=''
      $('events').replaceChildren()
      $('working').hidden=true; $('welcome').hidden=false
      setMessage('Session stopped. Your note is still open.')
      return
    }
    if(path==='resume'&&!inFiles()) await refresh(current)
    if(!current())return
    paused=result.paused
    activity(paused?'Paused. Any pending preview was discarded.':'Resumed. Ready for a new task.')
  },true)
}
$('guide').onclick=()=>$('help').showModal()
for(const b of document.querySelectorAll('button.close')) b.onclick=()=>b.closest('dialog').close()
$('resumeStart').onclick=()=>run('Resuming',async()=>{
  const result=await request('resume')
  cfg.paused=result.paused
  if (!cfg.paused) setMessage('Resumed. Choose the window again to continue.')
})
$('scratch').onclick=()=>attach()
$('pick').onclick=()=>list()
$('change').onclick=async()=>{
  stopMic()
  if (watchId) await unwatch()
  if(!paused&&!busy&&selected) list()
}
$('refresh').onclick=()=>run('Reading',refresh)
$('windowView').onclick=()=>showWindow(true)
$('textView').onclick=()=>showWindow(false)
$('stop').onclick=()=>interrupt('stop')
$('pause').onclick=()=>interrupt(paused?'resume':'pause')
$('discard').onclick=()=>{discard();update();promptBox.focus()}
for(const button of actions) button.onclick=()=>pickAction(button.value)
mode.onchange=()=>{setMessage();update()}
promptBox.oninput=$('draft').oninput=update
submit.onclick=()=>{
  if(plan&&!plan.token) {discard();update();promptBox.focus();return}
  if(plan&&!edited()) run('Applying',apply)
  else run(action==='answer'?'Asking':'Planning',propose)
}
document.addEventListener('keydown',e=>{
  if(!selected||document.querySelector('dialog[open]')) return
  if(inFiles()){
    if(e.key==='Escape'&&!paused) filePlan?$('cancelMove').click():$('pause').click()
    return
  }
  if(e.key==='Escape'&&!paused) {
    if(plan&&!busy) $('discard').click()
    else if(!$('pause').disabled) $('pause').click()
  }
  if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&!plan&&!e.repeat) {
    e.preventDefault();submit.click()
  }
})
async function init() {
  try {
    cfg=await (await fetch('/config')).json()
    if(cfg.files) return location.replace('/practice')
    if (cfg.native&&cfg.paused) setMessage('Freefall is paused. Resume to work in a window.')
    if (!cfg.native) {
      $('scratch').hidden=$('pick').hidden=true
      $('tryDemo').hidden=false
      $('startHint').textContent='Desktop control requires Windows. Try the playground here to test pointing and screenshots.'
    }
    if(cfg.platform==='darwin'){
      $('startHint').textContent=cfg.native
        ?'Open a native Mac scratchpad or combine two notes. Review each change before it runs.'
        :'Install the Mac runtime with bash Start-Mac.command --install --check. Or try the playground.'
      $('desktopHelp').textContent='This Mac session can read only its own scratchpads. Paste in a copy from TextEdit. Copy anything you want to keep before closing. Click positions the caret inside a selected note.'
      $('voiceHelp').textContent='Float works in browsers with Document Picture-in-Picture. Windows dictation is unavailable on Mac. Type your instructions.'
      $('modelHelp').textContent='Direct uses native Mac text controls. Local AI uses your computer’s model server. See docs/MAC.md for setup.'
      document.querySelector('.voiceBox').hidden=true
      $('showFile').textContent='Show in Finder'
      $('newSource').hidden=false
      const click=document.querySelector('#actions [value=point]')
      click.textContent='Place cursor'
    }
    update()
  } catch {setMessage('Start the local Freefall server and reload this tab.',true)}
}
