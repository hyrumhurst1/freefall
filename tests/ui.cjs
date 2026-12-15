// Run only against an isolated local test server. All model calls are stubbed here.
const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const path=require('node:path')
async function main(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.PW_BIN||undefined})
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900}})
    const errors=[],requests=[]
    page.on('pageerror',e=>errors.push(String(e)))
    page.setDefaultTimeout(3500)
    const base='http://127.0.0.1:'+(Number(process.env.PW_PORT)||8787)
    let folder=false,reveals=0
    await page.route('**/*',async route=>{
      const url=new URL(route.request().url())
      if(url.origin!==base)return route.abort()
      if(url.pathname==='/config')return route.fulfill({json:{
        token:'test',local:'test-local',cloud:'test-cloud',planner:'test-planner',key:true,
        files:folder?[{name:'Preview.png',icon:3,size:'5 KB'}]:null}})
      if(url.pathname==='/preview'){
        const body=route.request().postDataJSON()
        requests.push(body)
        return route.fulfill({json:{model:'test-'+body.mode,x:496,y:folder?240:370,elapsed_ms:312,
          ...(folder?{name:'Preview.png',token:'fake'}:{})}})
      }
      if(url.pathname==='/reveal'){
        reveals++
        assert.deepEqual(route.request().postDataJSON(),{name:'Preview.png',token:'fake',confirm:true})
        return route.fulfill({json:{name:'Preview.png'}})
      }
      if(route.request().method()!=='GET')return route.abort()
      return route.continue()
    })
    await page.goto(base+'/practice')
    await page.waitForSelector('#examples button')
    const click=selector=>page.click(selector)
    const read=selector=>page.innerText(selector)
    const feedback=message=>page.getByText(message,{exact:true}).waitFor()
    await click('#run')
    await feedback('Proposed target: Flight plan.pdf')
    await click('#cancel')
    assert.equal(await read('#verb'),'Preview click')
    await click('#run')
    await click('#run')
    await feedback('Selected Flight plan.pdf')
    await click('#examples button:nth-child(2)')
    await click('#run')
    await click('#run')
    await feedback('Selected Music')
    assert.equal(requests.length,0)
    await click('#reset')
    await click('input[value=cloud]')
    await click('#run')
    await click('#confirm button[value=no]')
    assert.equal(requests.length,0)
    await click('#run')
    await click('#accept')
    await feedback('Proposed target: Flight plan.pdf')
    assert.equal(requests[0].approve,true)
    await click('#cancel')
    await page.setInputFiles('#png',path.join(__dirname,'..','benchmark','desktop.png'))
    await feedback('Local screenshot')
    assert(await page.isDisabled('input[value=cloud]'))
    await page.fill('#task','Find the PDF')
    await click('#run')
    await feedback('Located')
    assert.equal(requests[1].mode,'local')
    assert.equal(requests[1].source,'screenshot')
    await click('#reset')
    await feedback('Practice desktop')
    assert(await page.isChecked('input[value=demo]'))
    folder=true
    await page.reload()
    await feedback('Windows folder')
    await click('#run')
    await feedback('Proposed target: Preview.png')
    await click('#run')
    await click('#confirm button[value=no]')
    assert.equal(reveals,0)
    await click('#run')
    await click('#accept')
    await feedback('Asked Explorer to select Preview.png')
    assert.equal(reveals,1)
    folder=false
    await page.setViewportSize({width:390,height:844})
    await page.reload()
    await page.waitForSelector('#examples button')
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    assert.deepEqual(errors,[])
    console.log('UI passed: demo, cancel, apply, folder navigation, cloud consent, local PNG, reset, Explorer confirmation (stub), mobile width.')
  }finally{await browser.close()}
}
main().catch(error=>{console.error(error);process.exitCode=1})
