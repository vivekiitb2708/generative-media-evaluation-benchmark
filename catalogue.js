'use strict'
// Pairing uses exact, case-sensitive stems. Fail closed on ambiguous inputs.
function pairFiles(...groups){
 const pairs=new Map()
 for(const [idx,files] of groups.entries()){
  for(const file of files){
   const key=file.name.replace(/\.(jpe?g|png)$/i,'').normalize('NFC')
   if(!key.trim())throw Error('An image has no filename before its extension.')
   if(!pairs.has(key))pairs.set(key,{key,files:[null,null,null]})
   const pair=pairs.get(key)
   if(pair.files[idx])throw Error('Duplicate filename stem in one group: '+key)
   pair.files[idx]=file
  }
 }
 if(!pairs.size||pairs.size>100)throw Error('Select 1 to 100 pairs.')
 for(const {key,files} of pairs.values()){
  if(!files[0]||!files[1])throw Error('Unmatched filename: '+key)
 }
 return [...pairs.values()]
}

// Per-image nearest-neighbour classifier on 5-bit RGB. Cache repeated colours.
function classify(data,strokes){
 const classes=[[],[]],used=new Map()
 for(const {kind,points} of strokes)for(const point of points){
  const i=4*point
  const code=(data[i]>>3)*1024+(data[i+1]>>3)*32+(data[i+2]>>3)
  used.set(code,kind)
 }
 for(const [c,k] of used)classes[k].push([c>>10,(c>>5)&31,c&31])
 if(classes.some(s=>!s.length))throw Error('Mark distinct product and background colours first.')
 const cache=new Int8Array(32768).fill(-1),output=new Uint8ClampedArray(data.length)
 function distance(samples,r,g,b){
  let d=Infinity
  for(const p of samples)d=Math.min(d,(r-p[0])**2+(g-p[1])**2+(b-p[2])**2)
  return d
 }
 let total=0
 for(let i=0;i<data.length;i+=4){
  const r=data[i]>>3,g=data[i+1]>>3,b=data[i+2]>>3,c=r*1024+g*32+b
  if(cache[c]<0)cache[c]=Number(distance(classes[1],r,g,b)<distance(classes[0],r,g,b))
  const value=data[i+3]>=128&&cache[c]?255:0
  if(value)total++
  output[i]=output[i+1]=output[i+2]=value;output[i+3]=255
 }
 if(!total||total===data.length/4)throw Error('No useful separation. Add more varied strokes.')
 return output
}

// Package each rendered A4 page as a JPEG stream. Offsets are byte counts.
function pdfBytes(images){
 const enc=new TextEncoder(),parts=[],offsets=[0]
 let length=0
 function put(data){
  const buf=typeof data==='string'?enc.encode(data):data
  parts.push(buf);length+=buf.length
 }
 function object(id,body){
  offsets[id]=length;put(id+' 0 obj\n'+body+'\nendobj\n')
 }
 put('%PDF-1.4\n')
 object(1,'<< /Type /Catalog /Pages 2 0 R >>')
 object(2,'<< /Type /Pages /Count '+images.length+' /Kids ['+images.map((_,i)=>(3+i*3)+' 0 R').join(' ')+'] >>')
 images.forEach((jpg,i)=>{
  const n=3+i*3,cmd='q 595 0 0 842 0 0 cm /Img Do Q\n'
  object(n,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Img '+(n+2)+' 0 R >> >> /Contents '+(n+1)+' 0 R >>')
  object(n+1,'<< /Length '+cmd.length+' >>\nstream\n'+cmd+'endstream')
  offsets[n+2]=length
  put((n+2)+' 0 obj\n<< /Type /XObject /Subtype /Image /Width 1190 /Height 1684 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+jpg.length+' >>\nstream\n')
  put(jpg);put('\nendstream\nendobj\n')
 })
 const start=length
 put('xref\n0 '+offsets.length+'\n0000000000 65535 f \n')
 for(const p of offsets.slice(1))put(String(p).padStart(10,'0')+' 00000 n \n')
 put('trailer\n<< /Size '+offsets.length+' /Root 1 0 R >>\nstartxref\n'+start+'\n%%EOF\n')
 return new Blob(parts,{type:'application/pdf'})
}
// CHANGED is hidden at zero because no current check can support it.
function shownResults(flags){return Object.entries(flags).filter(([name,total])=>total||name!=='CHANGED')}
// Only fixed labels and counts may enter this export. Never serialize user fields.
function reviewCounts(rows,synthetic){
 const flags={'NO CHANGE FOUND':0,REVIEW:0,CHANGED:0,INCONCLUSIVE:0,ERROR:0}
 const decisions={Approved:0,'Needs correction':0,Escalate:0,Unchecked:0}
 let flaggedApproved=0,passCorrections=0,notScored=0
 for(const {result,review} of rows){
  if(!Object.hasOwn(flags,result))throw Error('Unknown result')
  flags[result]++
  if(result==='ERROR'||result==='INCONCLUSIVE'&&review==='Not scored'){notScored++;continue}
  if(!Object.hasOwn(decisions,review))throw Error('Unknown review')
  decisions[review]++
  if(result!=='NO CHANGE FOUND'&&review==='Approved')flaggedApproved++
  if(result==='NO CHANGE FOUND'&&review==='Needs correction')passCorrections++
 }
 const reviewed=rows.length-notScored-decisions.Unchecked
 return {source:synthetic?'Synthetic demo':'Local batch',total:rows.length,reviewed,notScored,flags,decisions,
  flaggedApproved,passCorrections,complete:rows.length>0&&reviewed===rows.length}
}
function countReport(c){
 return [
  'Fidelity 0.14 | '+c.source+' | '+(c.complete?'Review complete':'Incomplete review'),
  c.reviewed+' of '+c.total+' pairs reviewed',
  'Automated flags',...shownResults(c.flags).map(([k,v])=>k+' '+v),
  'Reviewer decisions',...Object.entries(c.decisions).map(([k,v])=>k+' '+v),
  'Flagged or inconclusive approved by reviewer '+c.flaggedApproved,
  'No change found but marked for correction '+c.passCorrections,
  'Pairs without a score need a rerun. Escalations need follow-up. Review completion does not imply approval.',
  'These counts describe one batch and do not measure model accuracy.'
 ].join('\n')
}
if(typeof module!=='undefined')module.exports={pairFiles,classify,pdfBytes,reviewCounts,countReport}
else setupCatalogue()

function setupCatalogue(){
 const board=$('trainCanvas'),pen=context(board)
 let original,mask,strokes=[],kind=1,active=null,token=0
 function maskValid(v){$('saveMask').disabled=$('apply').disabled=!v}
 function paint(){
  maskValid(false);pen.drawImage(original,0,0)
  for(const s of strokes){
   pen.fillStyle=s.kind?'#24eb87':'#fc2582'
   for(const i of s.points){
    pen.beginPath();pen.arc(i%board.width,Math.floor(i/board.width),Math.max(2,board.width/150),0,7);pen.fill()
   }
  }
  $('learnStatus').textContent=strokes.length+' strokes · '+(kind?'Product':'Background')+' selected'
 }
 $('learn').onclick=async()=>{
  invalidate();const id=revision
  try{
   const img=await read(inputs[0].files[0])
   if(id!==revision)return
   if(!img)throw Error('Choose an original first.')
   original=img;board.width=img.width;board.height=img.height
   strokes=[];active=null;$('trainer').hidden=false;paint()
  }catch(e){$('err').textContent=e.message}
 }
 function mark(e){
  if(!active||active.points.length>=128)return
  const rect=board.getBoundingClientRect()
  const x=Math.floor((e.clientX-rect.left)*board.width/rect.width)
  const y=Math.floor((e.clientY-rect.top)*board.height/rect.height)
  if(x<0||y<0||x>=board.width||y>=board.height)return
  active.points.push(y*board.width+x);paint()
 }
 board.onpointerdown=e=>{
  if(strokes.length>=32){$('learnStatus').textContent='32 strokes reached. Undo a stroke to continue.';return}
  board.setPointerCapture(e.pointerId);active={kind,points:[]};strokes.push(active);mark(e)
 }
 board.onpointermove=mark
 board.onlostpointercapture=()=>{active=null}
 for(const name of ['fg','bg'])$(name).onclick=()=>{
  kind=Number(name==='fg')
  $('fg').setAttribute('aria-pressed',String(!!kind));$('bg').setAttribute('aria-pressed',String(!kind));paint()
 }
 $('undo').onclick=()=>{strokes.pop();paint()}
 $('closeTrain').onclick=()=>{$('trainer').hidden=true}
 $('preview').onclick=()=>{
  try{
   const data=classify(pixels(original),strokes)
   mask=canvas(board.width,board.height)
   context(mask).putImageData(new ImageData(data,board.width,board.height),0,0)
   pen.drawImage(mask,0,0);maskValid(true)
   $('learnStatus').textContent='White is the product. Check edges and holes. Select a brush to refine.'
  }catch(e){maskValid(false);$('learnStatus').textContent=e.message}
 }
 $('saveMask').onclick=()=>mask.toBlob(b=>download(b,'png','image/png'))
 $('apply').onclick=()=>{
  const id=revision
  mask.toBlob(b=>{
   if(id!==revision||$('apply').disabled||$('trainer').hidden)return
   const dt=new DataTransfer()
   dt.items.add(new File([b],'guided-mask.png',{type:'image/png'}))
   inputs[2].files=dt.files;invalidate()
   if(inputs[1].files.length)$('run').click()
  })
 }
 inputs[0].addEventListener('change',()=>{inputs[2].value=''})
 const originalDrop=inputs[0].parentElement.ondrop
 inputs[0].parentElement.ondrop=e=>{inputs[2].value='';originalDrop(e)}
 function thumbnail(c){
  const scale=Math.min(1,360/Math.max(c.width,c.height))
  const t=canvas(Math.max(1,Math.round(c.width*scale)),Math.max(1,Math.round(c.height*scale)))
  context(t).drawImage(c,0,0,t.width,t.height)
  return t
 }
 function summary(rows){
  return shownResults(reviewCounts(rows,false).flags).map(([k,v])=>v+' '+k).join('   ·   ')
 }
 function pdf(rows,title){
  const pages=[],date=new Date().toISOString().slice(0,10)
  const sheet=canvas(1190,1684),g=context(sheet)
  function line(txt,x,y,sz=24,color='#163f38',width=1050){
   g.font=sz+'px sans-serif';g.fillStyle=color;g.fillText(String(txt),x,y,width)
  }
  for(let i=0;i<rows.length;i+=3){
   g.fillStyle='#ffffff';g.fillRect(0,0,1190,1684)
   g.fillStyle='#103e35';g.fillRect(0,0,1190,215)
   line('GENMEDIABENCH    /    FIDELITY     0.14                                    '+date,60,55,21,'#bcead6')
   line(title,60,122,46,'white');line(summary(rows),60,178,24,'white')
   rows.slice(i,i+3).forEach((row,k)=>{
    const y=280+k*420
    line(row.key+(row.shift_xy?'    /    Check 1 px shift':row.reasons.includes('large_difference')?'    /    Large difference':''),60,y,30,'#13392e',740)
    line(row.result,850,y,28,row.result==='NO CHANGE FOUND'?'#006b55':'#95361e')
    if(row.images){
     row.images.forEach((im,j)=>{
      const x=60+270*j,s=Math.min(250/im.width,205/im.height)
      g.fillStyle='#eef2ee';g.fillRect(x,y+22,250,205)
      g.drawImage(im,x+(250-im.width*s)/2,y+22+(205-im.height*s)/2,im.width*s,im.height*s)
      line(['Original','Edit','Change map','Product mask'][j],x,y+255,20)
     })
     line(row.changed_pct.toFixed(2)+'% changed    /    Mean ΔE76 '+row.mean_delta_e.toFixed(2)+'    /    SSIM '+row.masked_ssim.toFixed(4)+'    /    '+row.method,60,y+300)
    }else line(row.error,60,y+95)
    line('Reviewer: '+row.review+(row.note?'   ·   '+row.note:''),60,y+348,23)
    g.fillStyle='#cedbd3';g.fillRect(60,y+375,1070,2)
   })
   line('Orange shows change, pink shows lost opacity. White in the mask identifies the area checked.',60,1536,21)
   line('Not checked: '+NOT_CHECKED.slice(0,2).join('; ')+';',60,1572,21)
   line(NOT_CHECKED.slice(2).join('; ')+'.',60,1600,21)
   line('Checked with the browser rules from version 0.10. A person should review every image.',60,1634,20)
   line('Confidential   /   Includes image previews',60,1662,18)
   line((i/3+1)+' / '+Math.ceil(rows.length/3),1010,1640,20)
   pages.push(Uint8Array.from(atob(sheet.toDataURL('image/jpeg',.91).split(',')[1]),c=>c.charCodeAt(0)))
  }
  download(pdfBytes(pages),'pdf','application/pdf')
 }
 $('singlePDF').onclick=()=>pdf([{...current.data,key:current.data.label,review:'Unchecked',images:current.images}],'Product fidelity audit')
 const groups=['masters','edits','masks'].map($)
 let rows=[],sampleBatch=false
 function reset(){
  token++;rows=[];$('list').replaceChildren();$('exports').hidden=true
  $('batchStatus').textContent='Ready for a new batch.'
  $('batchRun').disabled=$('tryBatch').disabled=false
 }
 groups.forEach(input=>input.onchange=reset)
 $('batchAI').onchange=reset
 $('goBatch').onclick=()=>$('batch').scrollIntoView()
 $('resetBatch').onclick=()=>{reset();groups.forEach(i=>i.value='');$('client').value=''}
 function add(parent,tag,value=''){
  const el=document.createElement(tag);el.textContent=value;parent.append(el);return el
 }
 function progress(){
  const c=reviewCounts(rows,sampleBatch)
  $('reviewMeter').max=c.total
  $('reviewMeter').value=c.reviewed
  $('reviewState').textContent=c.source+' · '+c.reviewed+' of '+c.total+' reviewed'+
   (c.notScored?' · '+c.notScored+' need a rerun':'')
  $('reviewTotals').textContent=Object.entries(c.decisions).map(([k,v])=>v+' '+k).join(' · ')
 }
 $('totals').onclick=()=>download(countReport(reviewCounts(rows,sampleBatch)),'txt','text/plain;charset=utf-8')
 function drawRow(row){
  const card=add($('list'),'article')
  add(card,'strong',row.key+' · '+row.result)
  if(row.shift_xy)add(card,'p','Possible one-pixel shift. Realign and rerun, or review by hand.')
  if(row.reasons.includes('large_difference'))add(card,'p','Large difference. The product may have changed, or only moved or been resized.')
  if(row.error){add(card,'p',row.error);return}
  add(card,'p',row.changed_pct.toFixed(2)+'% changed · '+row.method)
  for(const [i,c] of row.images.entries()){
   const image=add(card,'img');image.alt=['Original','Edit','Change map','Product mask'][i]
   image.src=c.toDataURL()
  }
  const div=add(card,'div');div.className='line'
  const review=add(div,'select');review.setAttribute('aria-label','Reviewer decision for '+row.key)
  for(const text of ['Unchecked','Approved','Needs correction','Escalate'])review.add(new Option(text,text))
  review.onchange=()=>{row.review=review.value;progress()}
  const note=add(div,'input');note.maxLength=80;note.placeholder='Correction or review note'
  note.setAttribute('aria-label','Notes for '+row.key);note.oninput=()=>{row.note=note.value}
 }
 async function runBatch(sample){
  reset();const id=token;sampleBatch=sample
  $('batchRun').disabled=$('tryBatch').disabled=true
  try{
   const pairs=sample?['stone','colour','clean','unchanged','two-stones'].map(key=>({key})):pairFiles(...groups.map(el=>el.files))
   for(const pair of pairs){
    if(id!==token)return
    $('batchStatus').textContent='Checking '+(rows.length+1)+' of '+pairs.length+' · '+pair.key
    await new Promise(resolve=>setTimeout(resolve,10))
    if(id!==token)return
    const row={key:pair.key,review:'Unchecked',note:''}
    try{
     const images=sample?[gem(),gem(pair.key==='unchanged'?null:pair.key),null]:await Promise.all(pair.files.map(read))
     if(id!==token)return
     await productAI.prepare(images,!sample&&$('batchAI').checked)
     if(id!==token)return
     const result=analyse(...images,sample,true)
     Object.assign(row,result.data,{images:result.images.map(thumbnail)})
    }catch(e){
     if(id!==token)return
     Object.assign(row,{result:e.inconclusive?'INCONCLUSIVE':'ERROR',reasons:[e.inconclusive?'different_size':'unreadable'],verdict:'ERROR',error:e.message,review:'Not scored'})
    }
    rows.push(row);drawRow(row)
   }
   $('batchStatus').textContent=(sample?'Synthetic examples':'Local batch')+' · Export before changing files or starting another run.'
   $('counts').textContent=summary(rows);progress();$('exports').hidden=false
  }catch(e){$('batchStatus').textContent=e.message}
  finally{if(id===token)$('batchRun').disabled=$('tryBatch').disabled=false}
 }
 $('batchRun').onclick=()=>runBatch(false)
 $('tryBatch').onclick=()=>runBatch(true)
 function title(){return (sampleBatch?'Synthetic demo · ':'')+($('client').value.trim()||'Catalogue audit')}
 $('batchPDF').onclick=()=>pdf(rows,title())
 $('batchJSON').onclick=()=>download(JSON.stringify({schema:'fidelity-batch/1',title:title(),synthetic:sampleBatch,not_checked:NOT_CHECKED,
  rows:rows.map(({images,...rest})=>rest)},null,2),'json','application/json')
}
