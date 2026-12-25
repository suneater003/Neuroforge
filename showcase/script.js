const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches;
document.documentElement.classList.add('js');
// Reveal sections as they come into view
const seen=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('on');seen.unobserve(e.target)}}),{threshold:.08});
$$('.rv').forEach(e=>seen.observe(e));
// Feature cards
$$('.card button').forEach(b=>b.onclick=()=>b.setAttribute('aria-expanded',b.closest('.card').classList.toggle('open')));
// Architecture steps
$$('.arch button').forEach(b=>b.onclick=()=>{$$('.arch button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('#archinfo').textContent=b.dataset.d});
$('.arch button')?.click();
// Gallery
$$('.gal button').forEach(b=>b.onclick=()=>{const i=$('img',b),d=$('dialog');$('img',d).src=i.src;$('img',d).alt=i.alt;d.showModal()});
// Light and dark
const tb=$('#theme');if(tb){let k=document.body.dataset.mode;tb.onclick=()=>{k=k==='dark'?'light':'dark';document.body.dataset.mode=k;tb.textContent=k==='dark'?'Light view':'Dark view'}}
// Choose one button from a group, then call fn(value)
function choose(sel,fn){const g=$(sel),bs=$$('button',g);bs.forEach(b=>b.onclick=()=>{bs.forEach(x=>x.setAttribute('aria-pressed',x===b));g.dataset.v=b.value;fn(b.value)});g.dataset.v=bs[0].value;bs[0].setAttribute('aria-pressed','true')}

const cv=$('#cv'),g=cv.getContext('2d');let mode='rest',x=0,t=0,lock=false,sig=Array(280).fill(0);
const words={rest:'Rest: the object stays still.',flex:'Flexor pulse: move in the negative direction.',ext:'Extensor pulse: move in the positive direction.',clench:'Hand clench: position locked. Choose Rest to start again.'};
choose('#gest',v=>{if(v==='rest')lock=false;if(v==='clench')lock=true;mode=v;$('#say').textContent=lock&&v!=='clench'?'Still locked. Choose Rest first.':words[v];if(calm){if(!lock)x+=v==='flex'?-30:v==='ext'?30:0;clampDraw()}});
['al','be'].forEach(i=>$('#'+i).oninput=()=>calm&&draw());
function clampDraw(){x=Math.max(-150,Math.min(150,x));draw()}
function ring(y,r,a){const p=[];for(let i=0;i<14;i++){const q=i/14*Math.PI*2+t*.35,w=1+a*.32*Math.sin(3*q+t*1.4);p.push([280+x+Math.cos(q)*r*w,y+Math.sin(q)*r*w*.26])}return p}
function cone(y0,y1,r,a,c){const p=ring(y1,r,a);g.strokeStyle=c;g.fillStyle=c;for(let i=0;i<14;i++){const n=p[(i+1)%14];g.globalAlpha=.1;g.beginPath();g.moveTo(280+x,y0);g.lineTo(...p[i]);g.lineTo(...n);g.fill();g.globalAlpha=.9;g.stroke()}g.globalAlpha=1}
function draw(){const a=$('#al').value/100,b=$('#be').value/100;g.clearRect(0,0,560,430);g.lineWidth=1.4;
g.strokeStyle='#1d3355';for(let i=-6;i<7;i++){g.beginPath();g.moveTo(280+i*28,250);g.lineTo(280+i*76,345);g.stroke()}
g.shadowColor='#2ee6ff';g.shadowBlur=b*46;const trunk=ring(270,15,0);g.strokeStyle='#4f8dff';trunk.forEach(([u,v])=>{g.beginPath();g.moveTo(u,v-50);g.lineTo(u,v+30);g.stroke()});cone(95,220,86,a,b>.5?'#e9ddff':'#a78bfa');cone(50,150,62,a,b>.5?'#d5fbff':'#2ee6ff');g.shadowBlur=0;
g.strokeStyle='#4f8dff';g.beginPath();sig.forEach((v,i)=>g.lineTo(i*2,390-v*26));g.stroke();g.fillStyle='#93abc9';g.font='14px system-ui';g.fillText('Illustrated muscle signal',14,362)}
function tick(){t+=.016;if(!lock&&mode==='flex')x-=1;if(!lock&&mode==='ext')x+=1;sig.push((Math.random()*2-1)*(mode==='rest'?.08:mode==='clench'?1:.7));sig.shift();clampDraw();requestAnimationFrame(tick)}
calm?draw():tick();
