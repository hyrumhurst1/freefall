'use strict'
const $=id=>document.getElementById(id)
const task=$('task'), run=$('run'), mark=$('mark'), canvas=document.querySelector('canvas')
const context=canvas.getContext('2d'), routes=[...document.querySelectorAll('[name=route]')]
const mode=()=>routes.find(r=>r.checked).value
let cfg={}, state=initial(), source='demo', hits=[], pending=null, busy=false, count=0
function feedback(message,error=false){
  $('feedback').textContent=message
  $('feedback').className=error?'error':''
}
function position(x,y){
  mark.hidden=false
  mark.style.left=x*100/canvas.width+'%'
  mark.style.top=y*100/canvas.height+'%'
  $('tag').hidden=x>canvas.width*.85||y>canvas.height*.87
}
function draw(){
  if(source==='screenshot')return
  hits=scene(context,state,cfg.files)
  $('examples').replaceChildren()
  const samples=source==='folder'?hits.slice(0,3):
    [hits.find(h=>h.label==='Mountains.png'),hits.find(h=>h.label==='Music'),hits.find(h=>h.label==='Downloads')].filter(Boolean)
  for(const h of samples){
    let b=document.createElement('button');b.textContent=h.label
    b.onclick=()=>{task.value='Select '+h.label;clearPreview();task.focus()}
    $('examples').append(b)
  }
}
function clearPreview(){
  if(pending&&!pending.miss)pending.status.textContent='Discarded'
  pending=null
  mark.className=''
  mark.hidden=source==='screenshot'
  $('xy').textContent=canvas.width+' × '+canvas.height
  $('phase').textContent='Ready'
  $('cancel').hidden=true
  $('verb').textContent='Preview click'
  run.disabled=busy
  feedback('')
}
function routeChanged(){
  clearPreview()
  const descriptions={
    demo:'Exact names only. No AI or system clicks. Try a file or folder above.',
    local:(cfg.local_planner?cfg.local_planner+' → ':'')+cfg.local+' on your machine. '+
      (source==='screenshot'?'Point preview only. No mouse input.':source==='folder'?
       'Review before revealing a file in Explorer. Only names, types and sizes are shown.':
       'Your real mouse stays under your control.'),
    hybrid:'OpenRouter plans from your text. The screen stays local with '+cfg.local+'.',
    cloud:'OpenRouter receives your task and the practice screen. Usage charges may apply.'
  }
  $('route').textContent=descriptions[mode()]
  if(['cloud','hybrid'].includes(mode())&&(!cfg.key||!cfg.planner||(mode()==='cloud'&&!cfg.cloud))){
    feedback('Set the OpenRouter key and model names. See Setup guide.',true)
    run.disabled=true
  }
}
function lock(value){
  busy=value
  for (const e of [task, run, $('upload'), $('reset'), ...$('examples').children]) e.disabled=value
  for (const r of routes) r.disabled=value||(source!=='demo'&&r.value!=='local')
  if(!value&&pending?.miss)run.disabled=true
  document.body.classList.toggle('busy',value)
}
function reset(){
  source=cfg.files?'folder':'demo'
  state=initial()
  canvas.width=W;canvas.height=H
  $('viewport').style.maxWidth='100%'
  $('upload').hidden=!!cfg.files
  $('source').textContent=cfg.files?'Windows folder':'Practice desktop'
  if(!cfg.files)routes[0].checked=true
  if(cfg.files)routes[1].checked=true
  task.value='Select '+(cfg.files?.[0].name||'Flight plan.pdf')
  draw();position(852,453);lock(false);routeChanged()
}
async function loadScreen(file){
  if(!file)return
  lock(true);clearPreview()
  try{
    if(file.size>8e6||file.type!=='image/png')throw Error('Choose a PNG up to 8 MB.')
    const hdr=new DataView(await file.slice(0,24).arrayBuffer())
    const w=hdr.getUint32(16),h=hdr.getUint32(20)
    if(w>4096||h>4096||w*h>9e6)throw Error('Use a PNG up to 4096 px per side and 9 megapixels.')
    const img=await createImageBitmap(file)
    if(img.width!==w||img.height!==h){img.close();throw Error('Invalid PNG dimensions.')}
    source='screenshot';hits=[];canvas.width=w;canvas.height=h
    context.drawImage(img,0,0);img.close()
    $('viewport').style.maxWidth=(w/h*60)+'vh'
    mark.hidden=true
    $('examples').replaceChildren()
    $('source').textContent='Local screenshot'
    routes[1].checked=true
    task.value='';task.placeholder='Describe one visible target'
    routeChanged()
  }catch(e){feedback(e.message,true)}
  finally{lock(false)}
}
function approve(message,folder=false){
  const dialog=$('confirm')
  dialog.querySelector('h2').textContent=folder?'Reveal in Explorer?':'Approve this request?'
  $('details').textContent=message
  $('terms').hidden=folder
  $('accept').textContent=folder?'Reveal file':'Send once'
  dialog.returnValue='no'
  return new Promise(resolve=>{
    dialog.addEventListener('close',()=>resolve(dialog.returnValue==='yes'),{once:true})
    dialog.showModal()
  })
}
async function post(path,body){
  const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Freefall':cfg.token},
    body:JSON.stringify(body)})
  const data=await response.json()
  if(!response.ok)throw Error(data.error||'Preview failed.')
  return data
}
function record(result,label){
  if(!count)$('log').replaceChildren()
  const line=document.createElement('div')
  line.className='row'
  line.innerHTML='<svg><use href="#cross"/></svg><div></div><span></span><span></span><span></span>'
  const [,what,route,status,time]=line.children
  what.textContent=label
  const detail=document.createElement('small')
  detail.textContent=mode().toUpperCase()+'  /  '+result.x+', '+result.y
  what.append(detail)
  route.textContent=result.steps?.map(s=>s.model).join(' → ')||result.model
  if(result.steps?.length>1){
    const plan=document.createElement('small')
    plan.textContent='Target: '+result.plan
    route.append(plan)
  }
  time.textContent=mode()==='demo'?'Rules':result.elapsed_ms.toLocaleString()+' ms'
  $('log').prepend(line)
  if($('log').children.length>20)$('log').lastElementChild.remove()
  $('count').textContent=++count
  return status
}
async function preview(){
  if(busy||run.disabled||pending)return
  const goal=task.value.trim(), route=mode()
  if(!goal){feedback('Enter a task first.',true);return}
  if(route==='hybrid'||route==='cloud'){
    const detail=route==='cloud'?' and the practice screen to '+cfg.cloud:''
    if(!await approve('Send “'+goal+'” to '+cfg.planner+detail+' via OpenRouter?'))return
  }
  clearPreview();lock(true)
  $('phase').textContent='Locating'
  $('verb').textContent='Finding target…'
  try{
    const result=route==='demo'?resolveDemo(hits,goal):await post('/preview',{
      task:goal,mode:route,source,width:canvas.width,height:canvas.height,
      image:canvas.toDataURL('image/png').split(',')[1],approve:route==='cloud'||route==='hybrid'
    })
    const {x,y}=result
    const hit=locate(hits,x,y)
    const status=record(result,hit?.label||goal)
    position(x,y);mark.className='lock'
    $('xy').textContent='X '+x+'  Y '+y
    $('ms').textContent=route==='demo'?'Rule match':result.elapsed_ms.toLocaleString()+' ms'
    if(source==='screenshot'){
      $('phase').textContent='Located'
      feedback('Point preview only. Check the marked location before acting.')
      status.textContent='Point only'
      $('verb').textContent='Preview click'
      return
    }
    const miss=!hit||(source==='folder'&&result.name!==hit.label)
    pending={hit,status,result,miss,screen:canvas.toDataURL(),goal}
    $('cancel').hidden=false
    $('phase').textContent=miss?'Missed':'Review'
    status.textContent=miss?'Missed':'Preview'
    feedback(miss?'The model missed the controls. Discard and retry.':'Proposed target: '+hit.label,miss)
    $('verb').textContent=source==='folder'?'Reveal in Explorer':'Apply in demo'
  }catch(e){
    $('phase').textContent='Stopped';feedback(e.message,true)
    $('verb').textContent='Preview click'
  }finally{lock(false)}
}
async function apply(){
  if(!pending||pending.miss||busy)return
  const {result,hit,status,screen,goal}=pending
  if(source==='folder'&&!await approve('Select “'+hit.label+'” in the folder you chose? The file will stay closed.',true))return
  lock(true);$('cancel').disabled=true
  try{
    if(!document.hasFocus()||document.hidden||canvas.toDataURL()!==screen||task.value.trim()!==goal)
      throw Error('The active view changed. Preview again.')
    if(source==='folder')await post('/reveal',{name:hit.label,token:result.token,confirm:true})
    hit.action();draw()
    pending=null;clearPreview()
    mark.className='hit'
    $('phase').textContent=source==='folder'?'Requested':'Selected'
    status.textContent=source==='folder'?'Requested':'Applied'
    feedback(source==='folder'?'Asked Explorer to select '+hit.label:'Selected '+hit.label)
  }catch(e){
    clearPreview();status.textContent='Stopped';feedback(e.message,true)
  }finally{lock(false);$('cancel').disabled=false}
}
$('showHelp').onclick=()=>$('help').showModal()
$('upload').onclick=()=>$('png').click()
$('png').onchange=()=>{loadScreen($('png').files[0]);$('png').value=''}
$('reset').onclick=reset
$('cancel').onclick=clearPreview
task.oninput=routeChanged
for(const r of routes)r.onchange=routeChanged
run.onclick=()=>pending?apply():preview()
document.addEventListener('keydown',e=>{
  if(busy||document.querySelector('dialog[open]'))return
  if(e.key==='Escape'&&pending)clearPreview()
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();preview()}
})
async function init(){
  lock(true)
  try{
    cfg=await (await fetch('/config')).json()
    await document.fonts.load('500 20px Geist').catch(()=>{})
    reset()
  }catch{
    feedback('Start the local Freefall server and reload this tab.',true)
  }
}
init()
