'use strict'
// Desktop session helpers share state with native.js. Only the main review
// buttons can apply changes. Dictation and the companion can stage previews.
let sourceNote=null, watchId=null, ticking=null, miniWindow=null, mic=null
let fileScan=null, filePlan=null, receipt=null
const inFiles=()=>!!selected?.files
const setPressed=(el,value)=>el.setAttribute('aria-pressed',String(!!value))
const put=(el,value)=>{if(el.textContent!==value)el.textContent=value}

function syncCompanion(locked,review) {
  const files=inFiles()
  $('fileDesk').hidden=!files
  $('editorDesk').hidden=files
  $('change').hidden=files
  $('pin').hidden=files
  $('sourcePanel').hidden=action!=='transfer'
  $('newSource').disabled=$('chooseSource').disabled=locked
  $('watch').disabled=locked||(!watchId&&review)
  setPressed($('watch'),watchId)
  put($('watch').querySelector('span'),watchId?'Watching':'Watch')
  $('listen').disabled=!mic&&(locked||review||document.hidden)
  setPressed($('listen'),mic)
  put($('listen').querySelector('span'),mic?'Mic off':'Listen')
  if(files) syncFiles(locked)
  syncMini()
}

function clearSource() {
  sourceNote=null
  $('sourceText').textContent=''
  $('sourceText').hidden=true
  $('chooseSource').querySelector('span').textContent='Choose source note'
}
function readSource(entry){
  clearSource()
  return run('Reading',async current=>{
    const ref=await request('reference',{id:entry.id})
    if(!current())return
    sourceNote={...ref,id:entry.id}
    $('sourceText').textContent=ref.text
    $('sourceText').hidden=false
    $('chooseSource').querySelector('span').textContent=ref.label
    activity('Read the source. Only the destination can change.')
  })
}
$('chooseSource').onclick=()=>list(true)
$('newSource').onclick=()=>run('Opening',async current=>{
  clearSource()
  const note=await request('scratch')
  if(current())setMessage('Type or paste your source into '+note.label+', then choose it as the source note.')
})

function unwatch() {
  watchId=null
  clearSource()
  discard()
  frame=null
  return run('Reading',async current=>{
    await request('unwatch')
    if(current()) setMessage('Watch stopped. Refresh before your next action.')
  })
}
$('watch').onclick=()=>{
  if(watchId) return unwatch()
  run('Reading',async current=>{
    const result=await request('watch',{id:selected.id})
    if(!current())return
    if(document.hidden) {await request('unwatch');frame=null;return}
    clearSource()
    snapshot(result)
    watchId=result.watch
    activity('Watching this window locally for up to 20 minutes. Click Watching to stop.')
  })
}
async function tick(id) {
  try {
    const result=await request('tick',{watch:id})
    if(id!==watchId||!result.changed)return
    discard()
    clearSource()
    snapshot(result)
    setMessage('Window changed. Check the new snapshot and preview again.')
  } catch(e) {
    if(id!==watchId)return
    watchId=null
    frame=null
    discard()
    clearSource()
    setMessage(e.message+' Refresh to continue.',true)
  } finally {ticking=null;update()}
}
setInterval(()=>{
  if(watchId&&!busy&&!paused&&!document.hidden&&!ticking&&!document.querySelector('dialog[open]'))
    ticking=tick(watchId)
},1500)

// Windows dictation is local and bounded. No spoken phrase, including
// "approve", is ever routed to the confirmation or sharing controls.
function heard(text) {
  put($('heard'),text)
  syncMini()
}
function stopMic(message='Local dictation · 45s') {
  const session=mic
  if(!session)return
  mic=null
  clearTimeout(session.timer)
  if(session.id)request('/voice/stop',{id:session.id}).catch(()=>{})
  heard(message)
  update()
}
function interpret({text,confidence}) {
  const phrase=text.trim()
  const command=phrase.replace(/[.!?,]+$/,'').toLowerCase()
  if(['stop','stop freefall','pause','pause freefall'].includes(command)){
    if(!paused)interrupt(command.startsWith('stop')?'stop':'pause')
    return
  }
  if(['mic off','stop listening','microphone off'].includes(command))return stopMic()
  if(command==='cancel'||command==='discard'){
    if(busy) interrupt('pause')
    else {discard();stopMic();update()}
    return
  }
  if(plan||busy||paused||document.querySelector('dialog[open]'))return
  if(confidence<.48)return heard('Unclear. Try again or type your task.')
  if(command==='preview'){
    if(remote())return heard('Review sharing in the main window.')
    if(!submit.disabled)run(action==='answer'?'Asking':'Planning',propose)
    return
  }
  const match=phrase.match(/^(append|find|rewrite|ask)\s+(.+)$/i)
  if(match)pickAction(({ask:'answer',rewrite:'write'})[match[1].toLowerCase()]||match[1].toLowerCase())
  if(omitPrompt())return heard('Choose a task with a text field.')
  const words=match?match[2]:[promptBox.value.trim(),phrase].filter(Boolean).join(' ')
  promptBox.value=words.slice(0,promptBox.maxLength)
  heard(words.length>promptBox.maxLength?'Task limit reached. Check the text.':'Say “preview”, “pause” or “mic off”.')
  update()
}
async function pollMic(session) {
  try {
    const result=await request('/voice/poll',{id:session.id})
    if(session!==mic)return
    if(!result.listening)return stopMic('Mic off. Check your task before continuing.')
    if(result.ready&&!session.ready){
      session.ready=true
      heard('Try “append launch notes”, then “preview”.')
    }
    put($('listen').querySelector('span'),'Mic off · '+result.seconds+'s')
    for(const phrase of result.phrases) {
      if(session!==mic)return
      interpret(phrase)
    }
    if(session===mic) session.timer=setTimeout(()=>pollMic(session),350)
  } catch(e){if(session===mic)stopMic(e.message)}
}
$('listen').onclick=async()=>{
  if(mic)return stopMic()
  if(document.hidden||paused||!selected||inFiles()||busy||plan)return
  const session=mic={}
  heard('Starting local Windows dictation…')
  update()
  try {
    const {id}=await request('/voice/start',{confirm:true})
    if(mic!==session)return request('/voice/stop',{id}).catch(()=>{})
    session.id=id
    pollMic(session)
  } catch(e){if(mic===session)stopMic(e.message)}
}
function hideCapture(){
  stopMic()
  if(!watchId)return
  watchId=null
  clearSource()
  if(!busy){discard();frame=null;setMessage('Watching stopped while hidden. Refresh to continue.')}
  else if(!['Applying','Stopping','Pausing'].includes(busy)){interrupt('pause');return}
  request('unwatch').catch(()=>{})
  update()
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)hideCapture()})
window.addEventListener('pagehide',hideCapture)

// Browser document picture-in-picture keeps this secondary view above other
// windows without installing another app or mirroring approval buttons.
function syncMini(){
  if(!miniWindow||miniWindow.closed)return
  const get=id=>miniWindow.document.getElementById(id)
  const msg=$('feedback')
  const review=!!plan, locked=!!busy||paused
  const needsMain=review||remote()||(action==='transfer'&&!sourceNote)||$('consent').open
  miniWindow.document.body.toggleAttribute('data-busy',!!busy)
  miniWindow.document.body.toggleAttribute('data-paused',paused)
  put(get('miniPhase'),$('phase').textContent)
  put(get('miniTarget'),$('targetName').textContent)
  put(get('miniText'),plan?.answer||plan?.after||frame?.text||'(Blank document)')
  get('miniAction').disabled=locked||review
  get('miniAction').value=action
  const box=get('miniPrompt')
  box.hidden=review||omitPrompt()
  box.disabled=locked
  box.placeholder=promptBox.placeholder
  box.maxLength=promptBox.maxLength
  if(box.value!==promptBox.value)box.value=promptBox.value
  put(get('miniHeard'),$('heard').textContent)
  put(get('miniStatus'),msg.textContent||$('summary').textContent||$('routeInfo').textContent)
  get('miniStatus').classList.toggle('error',msg.classList.contains('error'))
  setPressed(get('miniMic'),mic)
  get('miniMic').hidden=cfg.platform==='darwin'
  get('miniHeard').hidden=cfg.platform==='darwin'
  get('miniMic').disabled=$('listen').disabled
  put(get('miniMic'),mic?'Mic off':'Listen')
  put(get('miniPreview'),needsMain?'Review in Freefall':$('submit').querySelector('span').textContent)
  get('miniPreview').disabled=!needsMain&&submit.disabled
  get('miniPreview').onclick=()=>{
    if(needsMain){miniWindow.close();window.focus();return}
    if(!plan&&!remote()&&!submit.disabled)run(action==='answer'?'Asking':'Planning',propose)
  }
  put(get('miniPause'),paused?'Resume':'Pause')
  get('miniPause').disabled=$('pause').disabled
  get('miniStop').disabled=$('stop').disabled
}
$('pin').onclick=async()=>{
  if(miniWindow&&!miniWindow.closed){miniWindow.close();return}
  if(!window.documentPictureInPicture){
    setMessage('Float requires a desktop browser with Document Picture-in-Picture. Try Chrome or Edge.',true)
    return
  }
  try {
    const floating=await window.documentPictureInPicture.requestWindow({width:395,height:515})
    if(!selected||inFiles()){floating.close();return}
    const doc=floating.document
    doc.title='Freefall'
    // Reuse the loaded local styles. Some Chromium versions leave stylesheet
    // links in a picture-in-picture document unresolved at about:blank.
    doc.adoptedStyleSheets=Array.from(document.styleSheets,sheet=>{
      const copy=new floating.CSSStyleSheet({baseURL:sheet.href})
      copy.replaceSync(Array.from(sheet.cssRules,r=>r.type===CSSRule.FONT_FACE_RULE?'':r.cssText).join('\n'))
      return copy
    })
    for(const face of document.fonts){
      if(face.family==='Geist'&&face.status==='loaded')doc.fonts.add(face)
    }
    doc.body.className='mini'
    doc.body.append(doc.importNode($('mini').content,true))
    const get=id=>doc.getElementById(id)
    for(const btn of actions)get('miniAction').append(new Option(btn.textContent,btn.value))
    get('miniAction').onchange=e=>pickAction(e.target.value)
    get('miniPrompt').oninput=e=>{promptBox.value=e.target.value;update()}
    get('miniMic').onclick=()=>$('listen').click()
    get('miniPause').onclick=()=>$('pause').click()
    get('miniStop').onclick=()=>$('stop').click()
    doc.addEventListener('keydown',e=>{
      if(e.key==='Escape'&&!paused)$('pause').click()
      if(e.key==='Enter'&&e.ctrlKey&&!plan)get('miniPreview').click()
    })
    floating.addEventListener('pagehide',()=>{
      if(miniWindow!==floating)return
      miniWindow=null
      stopMic()
      put($('pin').querySelector('span'),'Float')
    },{once:true})
    miniWindow=floating
    put($('pin').querySelector('span'),'Close float')
    syncMini()
  } catch {
    setMessage('Could not open a floating window. Try Float again in desktop Chrome or Edge.',true)
  }
}
// File operations are independent of the model routes. The chooser and the
// shell stay native, and the UI only sends opaque IDs back to the backend.
function clearFiles(){
  fileScan=filePlan=null
  $('matches').replaceChildren()
  $('fileSteps').replaceChildren()
  $('fileFrom').textContent=$('fileTo').textContent=''
  $('folderInfo').textContent='Only filenames, dates and sizes are listed. Files stay on this computer.'
  $('resultCount').textContent=''
  $('recordingIntro').hidden=false
}
function syncFiles(locked){
  const review=!!filePlan
  $('fileReview').hidden=!review
  $('searchFields').hidden=review
  $('showFile').hidden=$('undoFile').hidden=!receipt||review
  for(const b of $('fileDesk').querySelectorAll('button,textarea'))b.disabled=locked
  for(const b of $('matches').children){
    b.disabled=locked||review
    setPressed(b,filePlan?.name===b.dataset.name)
  }
  $('search').disabled=locked||!$('query').value.trim()
  $('phase').textContent=busy||(paused?'Paused':review?'Review':'Ready')
  $('downloads').disabled=$('chooseFolder').disabled=locked||review
  put($('fileHeading'),review?(filePlan.undo?'Restore recording':'Review move'):'Organize a recording')
  put($('moveFile'),filePlan?.undo?'Approve undo':'Approve move')
}
$('organize').onclick=()=>{
  selected={files:true}
  $('targetName').textContent='Recordings'
  $('welcome').hidden=true
  $('working').hidden=false
  $('events').replaceChildren()
  setMessage()
  update()
  activity('Choose Downloads or select a local folder to search.')
}
function reviewFile(info) {
  filePlan=info
  $('fileFrom').textContent=info.from
  $('fileTo').textContent=info.to
  $('fileSteps').replaceChildren(...info.steps.map(text=>{
    const li=document.createElement('li')
    li.textContent=text
    return li
  }))
  update()
}
function scanFiles(source){
  clearFiles()
  setPressed($('downloads'),source==='downloads')
  setPressed($('chooseFolder'),source==='choose')
  run('Searching',async current=>{
    const result=await request('/files/scan',{source,task:$('query').value.trim()})
    if(!current())return
    fileScan=result
    const count=result.files.length
    $('resultCount').textContent=count+' of '+result.total
    $('folderInfo').textContent=result.folder+' · '+result.filter+' · Ordered by last modification'
    $('recordingIntro').hidden=!!count
    if(!count)setMessage('No recordings matched. Try a different date or folder.')
    for(const item of result.files){
      const b=document.createElement('button')
      const name=document.createElement('strong'), info=document.createElement('span')
      name.textContent=item.name
      info.textContent=item.date+'   '+item.time+'   /   '+item.size
      b.dataset.name=item.name
      b.append(name,info)
      b.onclick=()=>run('Reviewing',async valid=>{
        const proposal=await request('/files/plan',{id:item.id})
        if(valid)reviewFile(proposal)
      })
      $('matches').append(b)
    }
    activity('Found '+result.total+' matching recordings in '+result.folder+'.')
  })
}
$('downloads').onclick=$('search').onclick=()=>scanFiles('downloads')
$('chooseFolder').onclick=()=>scanFiles('choose')
$('query').oninput=()=>{clearFiles();update()}
for(const b of $('filters').children)b.onclick=()=>{
  $('query').value=b.textContent
  $('query').oninput()
}
$('cancelMove').onclick=()=>run('Cancelling',async current=>{
  clearFiles()
  await request('/files/cancel')
  if(current())setMessage('Move cancelled. Nothing changed.')
})
$('undoFile').onclick=()=>{
  clearFiles()
  setMessage()
  reviewFile({...receipt,from:receipt.to,to:receipt.from,steps:[
    'Confirm the recording still matches the last move.',
    'Return it to its original folder and verify the result.'
  ]})
}
$('showFile').onclick=()=>run('Locating',async current=>{
  const result=await request('/files/show',{undo:receipt.undo,confirm:true})
  if(current()&&result.shown)setMessage('Selected '+result.name+(cfg.platform==='darwin'?' in Finder.':' in Explorer.'))
})
$('moveFile').onclick=()=>run('Moving',async current=>{
  if(!filePlan||!document.hasFocus()||document.hidden)throw Error('Focus Freefall and preview again.')
  const {undo,token}=filePlan
  const result=await request(undo?'/files/undo':'/files/apply',undo?{undo,confirm:true}:{token,confirm:true})
  if(!current())return
  clearFiles()
  if(!result.verified)throw Error('The move could not be verified. Check your folder before retrying.')
  receipt=undo?null:result
  for(const event of result.events||[])activity(event)
  setMessage((undo?'Restored and verified · ':'Moved and verified · ')+result.to)
})
function resetCompanion(path){
  watchId=null
  stopMic()
  clearSource()
  clearFiles()
  if($('consent').open)$('consent').close('cancel')
  if($('chooser').open)$('chooser').close()
  if(path==='stop'){
    miniWindow?.close()
    $('query').value="Find yesterday's recording"
  }
}
init()
