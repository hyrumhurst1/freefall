// Playwright exercises the server's frontend only. Never send native input or model calls.
const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const {mkdirSync}=require('node:fs')
async function main(){
 const browser=await chromium.launch({headless:true,executablePath:process.env.PW_BIN||undefined})
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  page.setDefaultTimeout(3500)
  mkdirSync('artifacts',{recursive:true})
  const base='http://127.0.0.1:'+(Number(process.env.PW_PORT)||8787)
  const errors=[],plans=[],applied=[]
  const label='Freefall Scratchpad'
  const note='Launch notes\n\nFreefall is ready for a test run.\nCheck the target before applying the change.'
  // A single artificial text-only editor surface with no user data.
  const fixture=await page.evaluate(text=>{
   const canvas=document.createElement('canvas')
   canvas.width=900;canvas.height=520
   const c=canvas.getContext('2d')
   c.fillStyle='#0d1013';c.fillRect(0,0,900,520)
   c.fillStyle='#eef2f4';c.font='21px Consolas'
   text.split('\n').forEach((line,i)=>c.fillText(line,28,45+34*i))
   return canvas.toDataURL().split(',')[1]
  },note)
  const frame={frame:'stable',image:fixture,text:note,label,width:900,height:520}
  let pending, hold=false, release, stale=false, paused=false
  page.on('pageerror',e=>errors.push(String(e)))
  await page.route('**/*', async route=>{
   const req=route.request(), url=new URL(req.url())
   if(url.origin!==base) return route.abort()
   if(url.pathname==='/config')return route.fulfill({json:{
    native:true,key:true,paused,token:'sample',planner:'test-planner',cloud:'test-vision',local:'test-local'
   }})
   if(req.method()==='GET'&&!url.pathname.startsWith('/native/'))return route.continue()
   assert.equal(req.headers()['x-freefall'],'sample')
   const body=req.postDataJSON()
   const ok=json=>route.fulfill({json})
   switch(url.pathname){
    case '/native/scratch':return ok({id:'note',label})
    case '/native/windows':return ok({windows:[{id:'note',label}]})
    case '/native/observe':assert.equal(body.id,'note');return ok(frame)
    case '/native/resume':case '/native/pause':case '/native/stop':
     paused=url.pathname.endsWith('pause')
     return ok({paused})
    case '/native/plan':{
     plans.push(body)
     assert.equal(body.frame,frame.frame)
     assert.equal(body.approve,['cloud','hybrid'].includes(body.mode))
     const answer={answer:'<img src=x> is only text',write:'My new title',find:body.text}[body.action]||''
     const after=body.action==='write'?answer:body.action==='append'?frame.text+body.text:body.action==='replace'?body.text:frame.text
     pending={token:body.action==='answer'?null:'proposal',action:body.action,x:317,y:109,before:frame.text,after,answer,
      model:body.mode==='direct'?'Windows':'test-model',events:['Checked the selected editor.']}
     if (hold)await new Promise(done=>release=done)
     return ok(pending)
    }
    case '/native/apply':
     assert.deepEqual(body,{confirm:true,token:'proposal'})
     if(stale)return route.fulfill({status:400,json:{error:'The editor changed. Refresh before continuing.'}})
     applied.push(body)
     frame.text=pending.after
     return ok({...frame,verified:true,events:['Verified the editor.']})
    default:throw Error('Unhandled request '+url.pathname)
   }
  })
  const click=s=>page.click(s), wait=s=>page.waitForSelector(s), read=s=>page.innerText(s)
  const shoot=async name=>{await page.evaluate(()=>document.fonts.ready);await page.screenshot({path:'artifacts/'+name+'.png'})}
  const fit=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  const select=value=>page.selectOption('#mode',value)
  const act=value=>click('#actions [value='+value+']')
  const fill=text=>page.fill('#prompt',text)
  const preview=async()=>{await click('#submit');await wait('#review')}
  await page.goto(base)
  await wait('#scratch:enabled')
  await shoot('desktop')
  await click('#guide')
  await page.keyboard.press('Escape')
  await click('#pick')
  await click('#windows button')
  await wait('#working')
  await click('#textView')
  assert.equal(await read('#note'),note)
  await click('#windowView')
  await fill('\nPrepare a release video.')
  await shoot('editor')
  await page.keyboard.press('Control+Enter')
  await wait('#draft')
  assert.equal(await page.inputValue('#draft'),note+'\nPrepare a release video.')
  await page.keyboard.press('Control+Enter')
  assert.equal(applied.length,0)
  await page.keyboard.press('Escape')
  await preview();await click('#submit')
  await page.getByText('Verified the editor.',{exact:true}).first().waitFor()
  assert.equal(applied.length,1)
  await act('find');await fill('target');await preview();await click('#discard')
  await act('point');await preview()
  await wait('#pointer')
  await shoot('point')
  await click('#pause');await wait('[data-paused]')
  await page.waitForFunction(()=>document.querySelector('#pause span').textContent==='Resume')
  await click('#pause');await wait('#mode:enabled')
  await act('answer')
  assert.equal(await page.inputValue('#mode'),'local')
  await fill('What is the task?')
  await select('hybrid')
  const index=plans.length
  await click('#submit');await wait('#consent[open]')
  assert((await read('#sharedText')).includes(note))
  assert(!(await page.isVisible('#sharedScreen')))
  await page.keyboard.press('Escape')
  assert.equal(plans.length,index)
  await click('#submit');await click('button[value=allow]')
  await wait('#response')
  assert.equal(await read('#response'),'<img src=x> is only text')
  assert.equal(await page.locator('#response img').count(),0)
  await click('#submit')
  await act('write');await fill('Summarize this');await select('cloud')
  await click('#submit');await wait('#consent[open]')
  assert(!(await page.isVisible('#sharedScreen')))
  assert((await read('#sharedText')).includes(note))
  await click('button[value=allow]');await wait('#draft')
  assert.equal(await page.inputValue('#draft'),'My new title')
  await page.fill('#draft','Revised title');await click('#submit')
  await page.waitForFunction(()=>document.querySelector('#draft').readOnly)
  assert.equal(plans.at(-1).mode,'direct')
  assert.equal(plans.at(-1).action,'replace')
  assert.equal(applied.length,1)
  stale=true
  await click('#submit');await page.getByText('The editor changed. Refresh before continuing.').first().waitFor()
  assert.equal(applied.length,1);stale=false
  await click('#refresh');await act('point');await select('cloud')
  await fill('Click the title')
  await click('#submit');await wait('#sharedScreen')
  assert(!(await read('#sharedText')).includes(note))
  await page.keyboard.press('Escape')
  await select('local')
  await fill('Click the title')
  hold=true
  await click('#submit');await wait('[data-busy]')
  for(let i=0;i<100&&!release;i++)await new Promise(r=>setTimeout(r,10))
  assert(release,'A delayed prediction should be in flight')
  await click('#pause')
  await page.waitForFunction(()=>document.querySelector('#pause span').textContent==='Resume')
  release()
  await click('#pause');await wait('#prompt:enabled')
  assert(!(await page.isVisible('#review')))
  await click('#stop');await wait('#welcome')
  assert.equal(await page.locator('#screen').getAttribute('src'),null)
  assert.equal(await page.textContent('#note'),'')
  await page.setViewportSize({width:390,height:844})
  await shoot('start-mobile');await fit()
  await click('#scratch');await wait('#prompt:enabled')
  await fill('Ready to record')
  await shoot('editor-mobile');await fit()
  await page.setViewportSize({width:320,height:640})
  await fit()
  await click('#stop');await wait('#welcome')
  await fit()
  paused=true
  await page.reload()
  await wait('#resumeStart')
  assert(!(await page.isVisible('#scratch')))
  await click('#resumeStart')
  await wait('#scratch:enabled')
  assert(!paused)
  assert.deepEqual(errors,[])
  console.log('Passed Windows UI tests with mocked native endpoints and no external calls.')
 } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
