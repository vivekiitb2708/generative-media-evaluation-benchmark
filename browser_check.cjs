// Integration test on a loopback static server with real Chromium and U²-NetP.
const assert=require('node:assert/strict')
const fs=require('node:fs')
const http=require('node:http')
const {chromium}=require('playwright-core')
const types={js:'text/javascript',mjs:'text/javascript',wasm:'application/wasm',html:'text/html',png:'image/png'}
const requests=[]
const server=http.createServer((req,res)=>{
 const path=req.url==='/'?'index.html':req.url.slice(1)
 requests.push([req.method,path])
 if(!/^(index\.html|catalogue\.js|model\.js|web-assets\/[\w.-]+)$/.test(path)||!fs.existsSync(path)){
  res.writeHead(404);res.end();return
 }
 res.setHeader('Content-Type',types[path.split('.').pop()]||'application/octet-stream')
 fs.createReadStream(path).pipe(res)
})
async function test(){
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
  const page=await browser.newPage()
  page.setDefaultTimeout(60000)
  page.on('pageerror',e=>console.error(e.message))
  const url='http://127.0.0.1:'+server.address().port
  const network=[]
  page.on('request',r=>{if(/^https?:/.test(r.url()))network.push([r.method(),new URL(r.url()).origin])})
  await page.goto(url)
  assert(!requests.some(([,path])=>path.startsWith('web-assets/')))
  await page.fill('#category','Rings & watches')
  await page.fill('#timing','Next week')
  await page.click('#brief button')
  assert((await page.getAttribute('#email','href')).includes('Rings%20%26%20watches'))
  await page.fill('#qty','8')
  assert(await page.isHidden('#draft'))
  await page.click('#photoDemo')
  await page.waitForSelector('#result:visible, #err:not(:empty)')
  assert.equal(await page.textContent('#err'),'')
  assert.equal(await page.textContent('#method'),'U²-NetP')
  assert.equal(await page.textContent('#badge'),'REVIEW')
  console.log('Photo demo',await page.textContent('#area'))
  await page.click('#start')
  const pair=page.locator('#uploads input')
  await pair.nth(0).setInputFiles('runs/coffee/coffee.png')
  await pair.nth(1).setInputFiles('runs/coffee/outside.png')
  await page.selectOption('#mode','ai')
  await page.click('#run')
  await page.waitForSelector('#result:visible, #err:not(:empty)')
  assert.equal(await page.textContent('#err'),'')
  assert.equal(await page.textContent('#badge'),'PASS')
  const files=names=>names.map((name,i)=>({name:i+'.png',mimeType:'image/png',buffer:fs.readFileSync('runs/coffee/'+name+'.png')}))
  await page.setInputFiles('#masters',files(['coffee','coffee']))
  await page.setInputFiles('#edits',files(['inside','outside']))
  await page.check('#batchAI')
  await page.click('#batchRun')
  await page.waitForSelector('#exports:visible')
  const summary=await page.innerText('#counts')
  console.log('AI batch',summary)
  assert.match(summary,/1 PASS.*1 REVIEW.*0 FAIL.*0 ERROR/)
  assert.equal(requests.filter(([,p])=>p.endsWith('.onnx')).length,1)
  assert(network.every(([method,origin])=>method==='GET'&&origin===url))
 }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.close())
