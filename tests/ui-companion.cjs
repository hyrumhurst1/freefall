// Real Chromium picture-in-picture and UI. All POSTs use synthetic data.
// No native windows, model providers, recorded speech or real file operations.
const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const {mkdirSync}=require('node:fs')
async function main(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.PW_BIN||chromium.executablePath()})
  try{
    const context=await browser.newContext({viewport:{width:1390,height:890}})
    const page=await context.newPage()
    context.setDefaultTimeout(4500)
    const errors=[],requests=[],speech=[]
    const base='http://127.0.0.1:'+(Number(process.env.PW_PORT)||8787)
    const destination={id:'a',label:'Studio notes'}
    const source={id:'b',label:'Release checklist'}
    const image=await page.evaluate(()=>{
      const canvas=document.createElement('canvas')
      canvas.width=800;canvas.height=500
      const c=canvas.getContext('2d')
      c.fillStyle='#101319';c.fillRect(0,0,800,500)
      return canvas.toDataURL().split(',')[1]
    })
    const frame={frame:'frame',label:destination.label,text:'Production notes\n\nTuesday · 10 AM\nReview session with Mira',width:800,height:500,image}
    const subject={reference:'ref',text:'Check the lighting.\nRecord the intro.\nExport the final mix.',label:source.label}
    const files=['HH_0281_voiceover.wav','Take 02.mp4','HH_0279_scratch.wav'].map((name,i)=>({
      id:'item'+i,name,date:'2026-12-14',time:['14:20','13:57','13:36'][i],size:['3.13 MB','82.08 MB','14.23 MB'][i]}))
    const move={token:'file',name:files[0].name,from:'Downloads/'+files[0].name,to:'Downloads/Recordings/2026-12-14/'+files[0].name,
      steps:['Check that the recording is unchanged.','Move it into a folder dated by local modification time.','Verify the move and offer Undo.']}
    let changed=false,paused=false,currentPlan,empty=false,blocked=false,release
    page.on('pageerror',e=>errors.push(String(e)))
    await context.route('**/*',async route=>{
      const r=route.request(),url=new URL(r.url())
      if(url.origin!==base)return route.abort()
      const ok=json=>route.fulfill({json})
      if(url.pathname==='/config')return ok({native:true,key:true,paused,token:'demo',planner:'test',local:'test-model'})
      if(r.method()==='GET')return route.continue()
      assert.equal(r.headers()['x-freefall'],'demo')
      const data=r.postDataJSON()
      requests.push(url.pathname)
      switch(url.pathname){
        case '/native/scratch':return ok(destination)
        case '/native/windows':return ok({windows:[destination,source]})
        case '/native/observe':assert.equal(data.id,'a');return ok(frame)
        case '/native/watch':return ok({...frame,watch:'id'})
        case '/native/tick':
          assert.equal(data.watch,'id')
          if(!changed)return ok({watch:'id',changed:false})
          changed=false
          frame.text+='\nEdited outside Freefall'
          return ok({...frame,watch:'id',changed:true})
        case '/native/unwatch':return ok({paused})
        case '/native/reference':assert.deepEqual(data,{id:'b'});return ok(subject)
        case '/native/plan':
          assert.equal(data.approve,false)
          if(data.action==='transfer'){
            assert.equal(data.reference,'ref')
            assert.equal(data.source,'b')
          }
          currentPlan={after:frame.text+'\n'+(data.action==='transfer'?subject.text:data.text),token:'preview',sourceLabel:source.label}
          if(blocked)await new Promise(resolve=>release=resolve)
          return ok(currentPlan)
        case '/native/apply':
          assert.deepEqual(data,{token:'preview',confirm:true})
          frame.text=currentPlan.after
          return ok({...frame,verified:true})
        case '/native/pause':case '/native/stop':case '/native/resume':
          paused=url.pathname.endsWith('pause')
          return ok({paused})
        case '/voice/start':assert.deepEqual(data,{confirm:true});return ok({id:'test',seconds:45})
        case '/voice/stop':assert.deepEqual(data,{id:'test'});return ok({listening:false})
        case '/voice/poll':
          assert.deepEqual(data,{id:'test'})
          return ok({listening:true,ready:true,seconds:30,phrases:speech.splice(0).map(text=>({confidence:.96,text}))})
        case '/files/scan':return ok({folder:'Downloads',files:empty?[]:files,total:empty?0:files.length,filter:'Yesterday'})
        case '/files/plan':assert.deepEqual(data,{id:'item0'});return ok(move)
        case '/files/cancel':return ok({cancelled:true})
        case '/files/apply':
          assert.deepEqual(data,{token:'file',confirm:true})
          return ok({...move,undo:'receipt',verified:true})
        case '/files/show':assert.deepEqual(data,{undo:'receipt',confirm:true});return ok({shown:true,name:move.name})
        case '/files/undo':
          assert.deepEqual(data,{undo:'receipt',confirm:true})
          return ok({verified:true,from:move.to,to:move.from})
        default:errors.push(url.pathname);return route.abort()
      }
    })
    const click=sel=>page.click(sel),wait=sel=>page.waitForSelector(sel)
    const contains=(sel,text)=>page.locator(sel).filter({hasText:text}).first().waitFor()
    const fit=async tab=>assert(await tab.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    mkdirSync('artifacts',{recursive:true})
    const capture=async(name,tab=page)=>{
      await tab.evaluate(()=>document.fonts.ready)
      await fit(tab)
      await tab.screenshot({path:'artifacts/'+name+'.png'})
    }
    await page.goto(base)
    await wait('#scratch:enabled')
    await capture('home-companion')
    await click('#scratch');await wait('#working');await click('#textView')
    await click('#watch');await wait('#watch[aria-pressed=true]')
    await click('[value=transfer]');await click('#chooseSource')
    await wait('#windows button')
    assert.equal(await page.locator('#windows button').count(),1)
    await click('#windows button')
    await wait('#sourceText')
    await capture('two-notes')
    await page.selectOption('#mode','hybrid')
    await page.fill('#prompt','Summarize this')
    await click('#submit');await wait('#consent[open]')
    assert((await page.innerText('#sharedText')).includes(subject.text))
    assert(!(await page.innerText('#sharedText')).includes(frame.text))
    await page.keyboard.press('Escape')
    await page.selectOption('#mode','direct')
    await click('#submit');await wait('#review')
    changed=true
    await contains('#feedback','Window changed')
    assert(!await page.isVisible('#review'))
    assert(!requests.includes('/native/apply'))
    await click('#watch');await wait('#watch[aria-pressed=false]')
    await click('#refresh')
    await click('#chooseSource');await click('#windows button');await click('#submit');await wait('#review')
    await click('#submit');await contains('#feedback','verified')
    assert.equal(requests.filter(r=>r==='/native/apply').length,1)

    await click('[value=append]')
    assert(!requests.includes('/voice/start'))
    const pinned=context.waitForEvent('page')
    await click('#pin')
    const mini=await pinned
    mini.on('pageerror',e=>errors.push(String(e)))
    await mini.setViewportSize({width:395,height:515})
    await mini.waitForSelector('#miniPrompt')
    await mini.fill('#miniPrompt','Record one more take.')
    assert.equal(await page.inputValue('#prompt'),'Record one more take.')
    await mini.waitForFunction(()=>getComputedStyle(document.body).fontFamily.includes('Geist'))
    await capture('floating-companion',mini)
    await mini.click('#miniPreview')
    await wait('#review')
    await mini.click('#miniPause')
    await wait('body[data-paused]:not([data-busy])')
    await mini.click('#miniPause')
    await wait('#prompt:enabled')
    await mini.click('#miniMic')
    await wait('#listen[aria-pressed=true]')
    speech.push('append Edit the trailer','preview','approve')
    await wait('#review')
    assert.equal(requests.filter(r=>r==='/native/apply').length,1)
    speech.push('pause')
    await wait('body[data-paused]:not([data-busy])')
    assert(requests.includes('/voice/stop'))
    assert(!await page.isVisible('#review'))
    await mini.click('#miniPause');await wait('#prompt:enabled')
    await click('#pin')
    blocked=true
    await click('#listen')
    speech.push('append Draft two','preview')
    await wait('body[data-busy]')
    for(let i=0;i<80&&!release;i++)await page.waitForTimeout(20)
    assert(release)
    speech.push('stop')
    await wait('#welcome')
    release()
    assert(!await page.isVisible('#review'))

    await click('#organize');await click('#search')
    await click('#matches button:first-child');await wait('#moveFile')
    await capture('organizer')
    await click('#cancelMove');await wait('#search:enabled')
    assert(!requests.includes('/files/apply'))
    empty=true
    await click('#chooseFolder');await contains('#feedback','No recordings')
    empty=false
    await click('#search');await click('#matches button:first-child');await click('#moveFile')
    await contains('#feedback','Moved and verified')
    await click('#showFile');await contains('#feedback','Selected')
    await click('#stop');await click('#organize');await click('#undoFile')
    assert(!requests.includes('/files/undo'))
    await click('#moveFile');await contains('#feedback','Restored and verified')
    assert(!await page.isVisible('#undoFile'))
    await page.setViewportSize({width:320,height:720})
    await click('#search');await click('#matches button:first-child')
    await fit(page)
    assert.deepEqual(errors,[])
    console.log('Passed companion, watch, voice, cross-window and recordings UI tests.')
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
