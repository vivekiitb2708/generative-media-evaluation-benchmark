'use strict'
// Same-origin assets are requested only after an explicit AI selection.
const productAI=(()=>{
 let pending,queue=Promise.resolve()
 const problem='AI mask unavailable. Serve the web-assets folder over HTTP or use a supplied or guided mask.'
 function session(){
  if(!pending)pending=(async()=>{
   if(!/^https?:$/.test(location.protocol))throw Error(problem)
   const base=new URL('web-assets/',document.baseURI).href
   if(!window.ort)await new Promise((resolve,reject)=>{
    const script=document.createElement('script')
    script.src=base+'ort.wasm.min.js'
    script.onload=resolve
    script.onerror=()=>reject(Error(problem))
    document.head.append(script)
   })
   const runtime=window.ort
   runtime.env.wasm.numThreads=1
   runtime.env.wasm.wasmPaths=base
   const response=await fetch(base+'u2netp.onnx')
   if(!response.ok)throw Error(problem)
   return runtime.InferenceSession.create(await response.arrayBuffer(),{executionProviders:['wasm']})
  })().catch(e=>{pending=null;console.warn(e);throw Error(problem)})
  return pending
 }
 function input(image){
  const small=canvas(320,320),g=context(small)
  g.imageSmoothingQuality='high'
  g.drawImage(image,0,0,320,320)
  const rgba=pixels(small),n=320*320,data=new Float32Array(3*n)
  let max=0
  for(let j=0;j<rgba.length;j+=4)max=Math.max(max,rgba[j],rgba[j+1],rgba[j+2])
  if(!max)throw Error('The original is blank. Select a different image.')
  for(let i=0;i<n;i++){
   data[i]=(rgba[4*i]/max-.485)/.229
   data[i+n]=(rgba[4*i+1]/max-.456)/.224
   data[i+2*n]=(rgba[4*i+2]/max-.406)/.225
  }
  return new window.ort.Tensor('float32',data,[1,3,320,320])
 }
 function decode(scores,w,h){
  let low=Infinity,high=-Infinity
  for(const v of scores){low=Math.min(low,v);high=Math.max(high,v)}
  if(scores.length!==320*320||!Number.isFinite(high-low)||high-low<1e-6)
   throw Error('No reliable AI mask. Use a guided or supplied mask.')
  const small=canvas(320,320),gray=new ImageData(320,320)
  for(let i=0;i<scores.length;i++){
   const k=i*4
   gray.data[k]=gray.data[k+1]=gray.data[k+2]=255*(scores[i]-low)/(high-low)
   gray.data[k+3]=255
  }
  context(small).putImageData(gray,0,0)
  const out=canvas(w,h),g=context(out)
  g.imageSmoothingQuality='high'
  g.drawImage(small,0,0,w,h)
  const img=g.getImageData(0,0,w,h)
  let count=0
  for(let j=0;j<img.data.length;j+=4){
   const on=img.data[j]>=128
   if(on)count++
   img.data[j]=img.data[j+1]=img.data[j+2]=on?255:0
  }
  if(!count||count===w*h)throw Error('Empty or full AI mask. Use a guided or supplied mask.')
  g.putImageData(img,0,0)
  out.method='U²-NetP'
  return out
 }
 async function infer(image){
  const s=await session(),x=input(image)
  let outputs
  try{
   outputs=await s.run({[s.inputNames[0]]:x},[s.outputNames[0]])
   return decode(outputs[s.outputNames[0]].data,image.width,image.height)
  }finally{
   x.dispose?.()
   if(outputs)for(const tensor of Object.values(outputs))tensor.dispose?.()
  }
 }
 async function prepare(images,enabled){
  const [a,b,mask]=images
  if(!enabled||mask)return
  if(a.width!==b.width||a.height!==b.height)throw notComparable('Inconclusive. The original and edit have different dimensions.')
  const data=pixels(a)
  for(let j=3;j<data.length;j+=4)if(data[j]<128)return
  const task=queue.then(()=>infer(a))
  queue=task.then(()=>{},()=>{})
  images[2]=await task
 }
 return {prepare}
})()

$('photoDemo').onclick=async()=>{
 invalidate()
 const id=revision
 $('uploads').hidden=true;$('sample').hidden=true
 $('source').textContent='Controlled photo test'
 $('photoDemo').disabled=true;$('aiInfo').hidden=false
 $('aiInfo').textContent='Loading the sample and local model. The first run can take a few seconds.'
 try{
  if(location.protocol==='file:')throw Error('Open the hosted site or serve the project over HTTP to try AI.')
  const response=await fetch('web-assets/coffee.png')
  if(!response.ok)throw Error('Sample unavailable. Prepare web-assets first.')
  const img=await createImageBitmap(await response.blob())
  const a=canvas(img.width,img.height),b=canvas(img.width,img.height)
  context(a).drawImage(img,0,0);context(b).drawImage(img,0,0);img.close()
  const g=context(b);g.fillStyle='rgb(12,170,160)';g.fillRect(270,95,31,26)
  const pair=[a,b,null]
  await productAI.prepare(pair,true)
  if(id!==revision)return
  analyse(...pair,false,false,true)
  $('aiInfo').textContent='One real photo with a controlled edit. The model selected the white area. Verify it before interpreting the numbers.'
 }catch(e){
  if(id===revision){$('aiInfo').hidden=true;$('err').textContent=e.message}
 }finally{if(id===revision)$('photoDemo').disabled=false}
}
