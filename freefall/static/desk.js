// The reference scene is generated here. Grounders receive the flattened PNG only.
const W=1200, H=680
const files=[
  ['Launch notes.md','Document','12 KB','#a8b8ff','M3 7h14M3 12h10M3 17h12'],
  ['Recording.wav','Audio','9.1 MB','#a0efcc','M2 9v4M6 5v12M10 2v18M14 7v9M18 4v12'],
  ['Flight plan.pdf','PDF','2.4 MB','#ff94ab','M3 17l6-14 6 12-14-4 17-3'],
  ['Mountains.png','Image','4.2 MB','#86d2ff','M1 17l6-9 4 6 3-4 5 7zM15 4h1'],
  ['Studio pack.zip','Archive','51 MB','#c5a0fb','M6 3h7v4H6v4h7v4H6v4h7']
]
const folders=['Downloads','Documents','Pictures','Music']
const icons=['M10 1v12M4 8l6 6 6-6M1 14v5h18v-5','M4 1h9l4 4v14H4zM7 9h6M7 13h5','M2 2h16v16H2zM2 16l6-8 4 5 2-2 4 5M13 6h1','M8 16V4l10-2v12M8 14H4a3 3 0 1 0 4 2M18 12h-4a3 3 0 1 0 4 2']
const folderIndex=[null,0,3,1]
const initial=()=>({folder:0,file:null})
function scene(c,s,real=null){
  const hits=[]
  function hit(label,x,y,w,h,action){ hits.push({label,x,y,w,h,action}) }
  function box(x,y,w,h,r,color,outline){
    c.beginPath(); c.roundRect(x,y,w,h,r); c.fillStyle=color; c.fill()
    if(outline){c.strokeStyle=outline;c.lineWidth=1.2;c.stroke()}
  }
  function text(t,x,y,size,color='#eaf1fb',weight=500,align='left',max=1200){
    c.font=weight+' '+size+'px Geist, "Segoe UI", sans-serif'; c.fillStyle=color
    c.textBaseline='middle';c.textAlign=align;c.fillText(t,x,y,max)
  }
  function icon(shape,x,y,color='#b5cadc',scale=1.2){
    c.save();c.translate(x,y);c.scale(scale,scale);c.strokeStyle=color;c.lineWidth=1.7
    c.lineCap='round';c.lineJoin='round';c.stroke(new Path2D(shape));c.restore()
  }
  const g=c.createLinearGradient(0,0,W,H)
  g.addColorStop(0,'#124754');g.addColorStop(.46,'#0b1b34');g.addColorStop(1,'#403b87')
  c.fillStyle=g;c.fillRect(0,0,W,H)
  for(let i=0;i<150;i++){
    c.beginPath();c.moveTo(-1,100+4*i)
    c.bezierCurveTo(460,270+8*i,570,780-7*i,1201,180+i*4)
    c.strokeStyle=i<75?'rgba(105,249,203,.34)':'rgba(153,156,255,.4)';c.lineWidth=1.2;c.stroke()
  }
  c.save();c.shadowColor='#0307169c';c.shadowBlur=50;c.shadowOffsetY=18
  box(80,56,1040,568,17,'#111622');c.restore()
  box(80,56,1040,568,17,'#121824','#414756')
  box(81,57,265,566,[16,0,0,16],'#1b2230')
  box(345,57,1,566,0,'#303844')
  icon('M1 5V3h7l3 3h9v12H1zM1 8h19',113,91,'#97eed7',1.45)
  text('Files',157,107,25,'#eeeef4',650)
  text(real?'SOURCE':'FAVORITES',115,183,15,'#8999b0',650)
  const nav=real?['Local folder']:folders
  nav.forEach((name,i)=>{
    const y=210+i*63,selected=s.folder===i, color=selected?'#99fadd':'#c3cbd9'
    if(selected)box(99,y,227,54,10,'#264542')
    text(name,162,y+28,21,color,selected?620:480);icon(icons[i],118,y+15,color)
    if(!real)hit(name,99,y,227,54,()=>{s.folder=i;s.file=null})
  })
  text('This PC',385,108,20,'#a1adbf');icon('M7 4l6 6-6 6',469,95)
  text(nav[s.folder],508,108,22,'#eff4ff',640)
  text('Name',389,183,18,'#9daabd'); text('Type',767,183,18,'#9daabd')
  text('Size',1065,183,18,'#9daabd',500,'right')
  const rows=real?real.map(f=>[f.name,f.name.split('.').pop().toUpperCase(),f.size,...files[f.icon].slice(3)]):files
  const visible = s.folder===0?rows.map((_,i)=>i):[folderIndex[s.folder]]
  visible.forEach((i,j)=>{
    const [name,kind,size,color,path]=rows[i], y=210+j*65
    if(s.file===i)box(369,y,720,63,9,'#203f40','#6cc4b6')
    else box(385,y,680,1,0,'#29313d')
    box(388,y+12,39,39,9,color+'22');icon(path,395,y+19,color)
    text(name,445,y+33,22,'#eaf1fb',500,'left',300);text(kind,767,y+33,20,'#a6b3c6')
    text(size,1064,y+33,20,'#a6b3c6',500,'right',170)
    hit(name,369,y,720,63,()=>{s.file=i})
  })
  if(s.file===null)text(visible.length+(visible.length===1?' item':' items'),390,579,18,'#95a1b5')
  else {
    text('Selected   /   '+rows[s.file][0],390,579,18,'#a5edda')
    icon('M3 10l5 5 10-11',1038,566,'#8feecf')
  }
  return hits
}
function locate(hits,x,y){
  return hits.find(h=>x>=h.x&&y>=h.y&&x<h.x+h.w&&y<h.y+h.h)
}
function resolveDemo(hits,task){
  const query=task.toLowerCase()
  const match=hits.filter(h=>query.includes(h.label.toLowerCase()))
  if(match.length!==1)throw Error('Name one visible file or folder exactly, or switch to a model for natural language.')
  const h=match[0]
  return {x:Math.round(h.x+(h.w>500?160:h.w/2)),y:Math.round(h.y+h.h/2),model:'Demo rules',elapsed_ms:0}
}
