const assert=require('node:assert/strict')
const {pairFiles,classify,pdfBytes}=require('./catalogue.js')
const names=(...values)=>values.map(name=>({name}))
const pairs=pairFiles(names('B.png','A.jpg'),names('A.png','B.jpg'),names('A.jpg'))
assert.equal(pairs[0].files[1].name,'B.jpg')
assert.equal(pairs[1].files[2].name,'A.jpg')
assert.throws(()=>pairFiles(names('A.jpg','A.png')),/Duplicate/)
assert.throws(()=>pairFiles(names('a.png'),names('A.jpg')),/Unmatched/)
assert.throws(()=>pairFiles(Array.from({length:101},(_,i)=>({name:i+'.png'}))),/100/)
const p=[255,0,0,255,0,0,255,255,250,0,0,255,255,0,0,0]
const strokes=[{kind:1,points:[0]},{kind:0,points:[1]}]
assert.deepEqual([...classify(p,strokes)].filter((_,i)=>i%4===0),[255,0,255,0])
assert.throws(()=>classify(p,strokes.slice(1)),/distinct/)
async function validate(){
 const bytes=Buffer.from(await pdfBytes([Buffer.from([255,216,255,217])]).arrayBuffer())
 const str=bytes.toString('latin1')
 const offset=Number(str.split('startxref\n')[1].split('\n')[0])
 assert.equal(str.slice(offset,offset+4),'xref')
 str.slice(offset).split('\n').slice(3,8).forEach((row,i)=>{
  assert.ok(str.slice(Number(row.slice(0,10))).startsWith((i+1)+' 0 obj'))
 })
}
validate().catch(e=>{console.error(e);process.exitCode=1})
