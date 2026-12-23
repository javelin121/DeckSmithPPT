'use client';

/**
 * 品牌宣传首页（/）——移植自 decksmithpower-fixed-v2.html（2026-12-16 整改版）
 * 文字材料 → 普通 PPT → 20 张真实引擎页（18 种增强版风格 + guizang 两种）。
 * 滚动带 4 段为「滚动位置逐帧驱动」的形变（scrub）；点标签直达为自动动画。
 * 配对对齐 PowerPoint 平滑(Morph)语义：锚点/同文优先，秩序补配严格收紧。
 * 引擎页数据在 public/home/engine-pages.json（真实引擎产物，DeckSmithPower 口径）。
 */
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useTheme } from '@/components/ThemeProvider';
import { useAuth } from '@/components/AuthProvider';
import { LoginModal } from '@/components/AuthModals';
import AppVersion from '@/components/AppVersion';
import './brand-promo.css';

// 模块级缓存：同一次会话只拉一次引擎页数据
let pagesPromise = null;
function loadPages() {
  if (!pagesPromise) {
    pagesPromise = fetch('/home/engine-pages.json')
      .then((r) => { if (!r.ok) throw new Error('engine pages http ' + r.status); return r.json(); })
      .catch(() => { pagesPromise = null; return []; });
  }
  return pagesPromise;
}

/* ============================================================
   舞台引擎（作用域限定在 root 内；StrictMode 双挂载幂等）
   ============================================================ */
function initPromo(root, pages) {
  let alive = true;
  const AC = new AbortController();
  root.querySelectorAll('#layerCrude,#chips,#mdDoc').forEach((e) => { e.innerHTML = ''; });
  root.querySelectorAll('.slide svg.layer,.slide img.layer,#ghosts').forEach((e) => e.remove());

  const MONO="ui-monospace,'SFMono-Regular',Menlo,monospace";const ARI="Arial,'Microsoft YaHei',sans-serif";const slide=root.querySelector('#slide'),badge=root.querySelector('#badge');const layerMd=root.querySelector('#layerMd'),layerCrude=root.querySelector('#layerCrude');const chips=root.querySelector('#chips'),curName=root.querySelector('#curName'),rsProg=[...root.querySelectorAll('#rsProg i')];const SPRING='cubic-bezier(.25,.1,.25,1)';const nodes=[
   {id:'k',text:'DeckSmithPower · 产品能力总览'},
   {id:'pg',text:'01 / 01'},
   {id:'t',text:'把资料变成能直接改的演示'},
   {id:'s',text:'喂给它一份资料或一个主题，它产出能在 PowerPoint 里逐框编辑的真演示。'},
   {id:'b1',text:'01 它解决什么'},
   {id:'p1',text:'大多数人做 PPT，时间没花在“讲什么”，而花在“排版、对齐、配色、找图标”。DeckSmithPower 把这段机械劳动交给引擎：你只管给料，它负责把内容长成能上台演示的样子。'},
   {id:'th1',text:'环节'},{id:'th2',text:'传统做法'},{id:'th3',text:'用 DeckSmithPower'},
   {id:'r1a',text:'起稿'},{id:'r1b',text:'对着空白页发呆'},{id:'r1c',text:'丢一份文档 / 一个主题'},
   {id:'r2a',text:'排版'},{id:'r2b',text:'手动对齐、调字号'},{id:'r2c',text:'引擎按风格自动成版'},
   {id:'r3a',text:'出片'},{id:'r3b',text:'只能导出图片页'},{id:'r3c',text:'导出可逐框编辑的 .pptx'},
   {id:'r4a',text:'改稿'},{id:'r4b',text:'推翻重来'},{id:'r4c',text:'逐页改、对话改稿'},
   {id:'b2',text:'02 核心能力'},
   {id:'h21',text:'2.1 真 PPTX，逐框可编辑'},
   {id:'q21',text:'产出不是“截图拼成的伪 PPT”，而是文本框、形状、图表都在的原生 .pptx，打开 PowerPoint 就能改字、挪框、换色。'},
   {id:'h22',text:'2.2 18 套视觉风格 × 8 种画幅 × 5 种叙事'},
   {id:'q22',text:'同一份大纲，可一键切换成不同长相：'},
   {id:'c1',text:'企业 / 产品：瑞士极简、柔和圆角、玻璃拟态、深色科技、蓝图'},
   {id:'c2',text:'编辑 / 出版：编辑出版、摄影编辑、数据新闻、粗野主义'},
   {id:'c3',text:'表现 / 印刷：孟菲斯、小刊、复古海报、剪纸、手绘笔记、墨迹笔记、黑板、水墨、像素风'},
   {id:'h23',text:'2.3 两种产物形态'},
   {id:'q23',text:'1.原生 .pptx ——交给 PowerPoint / Keynote 继续编辑、放映。'},
   {id:'q23b',text:'2.单文件网页 PPT ——一个 HTML，双击即离线放映，自带翻页与演讲者模式。'},
   {id:'h24',text:'2.4 改得动、退得回'},
   {id:'q24',text:'逐页重排，不影响其它页；用一句话对话改稿（“这页数据换成季度对比”）。'},
   {id:'b3',text:'03 它怎么工作'},
   {id:'st1',text:'① 解析为结构化大纲（Markdown 草稿）'},
   {id:'st2',text:'② 选定风格 / 画幅 / 叙事模式'},
   {id:'st3',text:'③ 逐页生成矢量版面，导出 .pptx / 网页 PPT'},
   {id:'fl1',text:'资料 / 主题'},{id:'fl2',text:'草稿大纲'},{id:'fl3',text:'排版成页'},{id:'fl4',text:'可编辑演示'},
   {id:'b4',text:'04 为什么可信'},
   {id:'p41',text:'产出即所见：网页预览与导出的 .pptx 是同一份版面，不存在“预览好看、导出走样”。'},
   {id:'p42',text:'过程透明：每一步有日志，哪页怎么来的，查得到。'},
   {id:'p43',text:'数据可控：本地部署，资料与产物都留在你自己的机器上。'},
   {id:'ft',text:'本页为 DeckSmithPower 官方首页的演示样本，由产品自述生成。'}

  ];
  const C={
   k:"left:5%;top:4%;font-size:1.3cqw;color:#808080;font-family:"+ARI,
   pg:"left:86%;top:4%;font-size:1.3cqw;color:#808080;font-family:"+ARI,
   t:"left:5%;top:9%;font-size:3.2cqw;font-weight:700;color:#000;font-family:"+ARI+";letter-spacing:0",
   s:"left:5%;top:17.5%;font-size:1.6cqw;color:#333;font-family:"+ARI+";max-width:78%;line-height:1.4",
   b1:"left:5%;top:26%;font-size:1.6cqw;font-weight:700;color:#000;font-family:"+ARI,
   p1:"left:5%;top:30%;font-size:1.2cqw;color:#555;font-family:;white-space:normal"+ARI+";width:40%;line-height:1.45",
   th1:"left:5%;top:44%;font-size:1.3cqw;color:#777;font-weight:700;font-family:"+ARI,
   th2:"left:18%;top:44%;font-size:1.3cqw;color:#777;font-weight:700;font-family:"+ARI,
   th3:"left:33%;top:44%;font-size:1.3cqw;color:#777;font-weight:700;font-family:"+ARI,
   r1a:"left:5%;top:47.5%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   r1b:"left:18%;top:47.5%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r1c:"left:33%;top:47.5%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r2a:"left:5%;top:51%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   r2b:"left:18%;top:51%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r2c:"left:33%;top:51%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r3a:"left:5%;top:54.5%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   r3b:"left:18%;top:54.5%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r3c:"left:33%;top:54.5%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r4a:"left:5%;top:58%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   r4b:"left:18%;top:58%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   r4c:"left:33%;top:58%;font-size:1.3cqw;color:#444;font-family:"+ARI,
   b2:"left:50%;top:26%;font-size:1.6cqw;font-weight:700;color:#000;font-family:"+ARI,
   h21:"left:50%;top:30%;font-size:1.4cqw;font-weight:700;color:#333;font-family:"+ARI,
   q21:"left:50%;top:33.5%;font-size:1.15cqw;color:#555;font-family:;white-space:normal"+ARI+";width:44%;line-height:1.45",
   h22:"left:50%;top:44%;font-size:1.4cqw;font-weight:700;color:#333;font-family:"+ARI,
   q22:"left:50%;top:47.5%;font-size:1.2cqw;color:#555;font-family:"+ARI,
   c1:"left:50%;top:50.5%;font-size:1.15cqw;color:#444;font-family:"+ARI,
   c2:"left:50%;top:53.5%;font-size:1.15cqw;color:#444;font-family:"+ARI,
   c3:"left:50%;top:56.5%;font-size:1.15cqw;color:#444;font-family:"+ARI,
   h23:"left:50%;top:60.5%;font-size:1.4cqw;font-weight:700;color:#333;font-family:"+ARI,
   q23:"left:50%;top:64%;font-size:1.15cqw;color:#444;font-family:"+ARI,
   q23b:"left:50%;top:67%;font-size:1.15cqw;color:#444;font-family:"+ARI,
   h24:"left:50%;top:71%;font-size:1.4cqw;font-weight:700;color:#333;font-family:"+ARI,
   q24:"left:50%;top:74.5%;font-size:1.15cqw;color:#555;font-family:;white-space:normal"+ARI+";width:44%;line-height:1.45",
   b3:"left:5%;top:63%;font-size:1.6cqw;font-weight:700;color:#000;font-family:"+ARI,
   st1:"left:5%;top:67%;font-size:1.2cqw;color:#444;font-family:"+ARI,
   st2:"left:5%;top:70%;font-size:1.2cqw;color:#444;font-family:"+ARI,
   st3:"left:5%;top:73%;font-size:1.2cqw;color:#444;font-family:"+ARI,
   fl1:"left:5%;top:77%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   fl2:"left:16%;top:77%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   fl3:"left:27%;top:77%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   fl4:"left:38%;top:77%;font-size:1.3cqw;color:#4472c4;font-family:"+ARI,
   b4:"left:5%;top:82%;font-size:1.6cqw;font-weight:700;color:#000;font-family:"+ARI,
   p41:"left:5%;top:86%;font-size:1.2cqw;color:#555;font-family:;white-space:normal"+ARI+";width:44%;line-height:1.45",
   p42:"left:5%;top:91.5%;font-size:1.2cqw;color:#555;font-family:"+ARI,
   p43:"left:50%;top:91.5%;font-size:1.2cqw;color:#555;font-family:"+ARI,
   ft:"left:5%;top:95.5%;font-size:1cqw;color:#9a9a9a;font-family:"+ARI

  };
  const E={};nodes.forEach(n=>{const el=document.createElement('div');el.className='node';el.id='n_'+n.id;el.style.cssText=C[n.id];el.textContent=n.text;el.dataset.m=n.text.replace(/[\s\u00b7\uff0c,\u3001\u3002\uff1a:;\uff1b!\uff01?\uff1f()\uff08\uff09\"'\u300c\u300d\u300e\u300f\u2014\-]/g,'').toLowerCase();layerCrude.appendChild(el);E[n.id]=el;});const mdSrc=[
   ['h1','# DeckSmithPower · 产品能力总览','decksmithpower产品能力总览'],
   ['',''],
   ['q','> 喂给它一份资料或一个主题，它产出能在 <span class="code">PowerPoint</span> 里逐框编辑的真演示。','喂给它一份资料或一个主题它产出能在powerpoint里逐框编辑的真演示'],
   ['',''],
   ['h2','## 01 它解决什么','01它解决什么'],
   ['',''],
   ['tt','| 环节 | 传统做法 | 用 DeckSmithPower |',''],
   ['tt','| --- | --- | --- |',''],
   ['tt','| 起稿 | 对着空白页发呆 | 丢一份文档 / 一个主题 |','起稿'],
   ['tt','| 排版 | 手动对齐、调字号 | 引擎按风格自动成版 |','排版'],
   ['tt','| 出片 | 只能导出图片页 | 导出可逐框编辑的 .pptx |','出片'],
   ['tt','| 改稿 | 推翻重来 | 逐页改、对话改稿 |','改稿'],
   ['',''],
   ['h2','## 02 核心能力','02核心能力'],
   ['',''],
   ['','<span class="tk">-</span> <span class="strong">2.1 真 PPTX</span>，逐框可编辑','21真pptx逐框可编辑'],
   ['','<span class="tk">-</span> <span class="strong">2.2 18 套视觉风格 × 8 种画幅 × 5 种叙事</span>','2218套视觉风格×8种画幅×5种叙事'],
   ['','<span class="tk">-</span> 2.3 两种产物形态：原生 <span class="code">.pptx</span> / 单文件网页 PPT','23两种产物形态'],
   ['','<span class="tk">-</span> 2.4 改得动、退得回','24改得动退得回'],
   ['',''],
   ['h2','## 03 它怎么工作','03它怎么工作'],
   ['',''],
   ['q','资料 / 主题 → 草稿大纲 → 排版成页 → 可编辑演示','资料/主题'],
   ['',''],
   ['h2','## 04 为什么可信','04为什么可信'],
   ['',''],
   ['','<span class="tk">-</span> 预览即所得，导出不变样','产出即所见网页预览与导出的pptx是同一份版面不存在预览好看导出走样'],
  ];root.querySelector('#mdDoc').innerHTML=mdSrc.map(r=>'<span class="ln '+r[0]+'"'+(r[2]?' data-m="'+r[2]+'"':'')+'>'+(r[1]||'&nbsp;')+'</span>').join('');const norm=t=>(t||'').replace(/[\s·，,、。：:;；!！?？()（）"'「」『』—\-]/g,'').toLowerCase();const stripMd=t=>(t||'').replace(/[|#>*`]+/g,' ').replace(/^\s*[-—]+\s*/,'');let realEls=[],cur=-1,manual=false,morphToken=0,curEl=null,ghostT=null;const LMD={el:layerMd,md:true,bg:'#fcfcfa'};const LCR={el:layerCrude,crude:true,bg:'#ffffff'};function slideRect(){return slide.getBoundingClientRect();}
  function harvest(L){const sr=slideRect(),items=[];if(L.img)return null;let els;if(L.svg)els=[...L.el.querySelectorAll('text,rect')];else if(L.md)els=[...L.el.querySelectorAll('.ln')];else els=[...L.el.querySelectorAll('.node')];els.forEach(el=>{const tag=el.tagName.toLowerCase();if(L.svg&&el.dataset&&el.dataset.pptxRole==='background')return;const r=el.getBoundingClientRect();if(r.width<3&&r.height<3)return;if(L.svg&&tag==='rect'&&(r.width<6||r.height<6))return;const cs=getComputedStyle(el);items.push({key:el.dataset?el.dataset.m||null:null,el,svg:L.svg,k:L.svg?L.el.getBoundingClientRect().width/1280:1,kind:L.svg?tag:'dom',text:norm(L.md?stripMd(el.textContent):el.textContent),px:{x:r.left-sr.left,y:r.top-sr.top,w:r.width,h:r.height},fontPx:parseFloat(cs.fontSize)||12,fill:L.svg?cs.fill:cs.color});});return items;}
  function matchPairs(A,B){const pairs=[],usedA=new Set(),usedB=new Set();const byKey=new Map();
  B.forEach(b=>{if(!b.key)return;let arr=byKey.get(b.key);if(!arr){arr=[];byKey.set(b.key,arr);}arr.push(b);});
  A.forEach(a=>{if(!a.key)return;const arr=byKey.get(a.key);if(!arr)return;for(const b of arr){if(!usedB.has(b)){usedB.add(b);usedA.add(a);pairs.push({a,b,src:'锚点'});break;}}});
  const byText=new Map();B.forEach((b,i)=>{if(!b.text)return;let arr=byText.get(b.text);if(!arr){arr=[];byText.set(b.text,arr);}arr.push(i);});A.forEach(a=>{if(!a.text||usedA.has(a))return;const arr=byText.get(a.text);if(!arr)return;for(let t=0;t<arr.length;t++){const i=arr[t];if(!usedB.has(i)){usedB.add(i);usedA.add(a);pairs.push({a,b:B[i],src:'同文'});break;}}
  });A.forEach(a=>{if(usedA.has(a)||!a.text||a.text.length<6)return;for(let i=0;i<B.length;i++){if(usedB.has(i))continue;const t=B[i].text;if(!t||t.length<6)continue;const fr=Math.max(a.fontPx,B[i].fontPx)/Math.max(1,Math.min(a.fontPx,B[i].fontPx));if(fr>3)continue;if(t.includes(a.text)||a.text.includes(t)){usedB.add(i);usedA.add(a);pairs.push({a,b:B[i],src:'包含'});break;}
  }
  });const ra=A.filter(a=>!usedA.has(a)).sort((x,y)=>(y.fontPx-x.fontPx)||(x.px.y-y.px.y));const rb=B.map((b,i)=>({b,i})).filter(o=>!usedB.has(o.i)).sort((x,y)=>(y.b.fontPx-x.b.fontPx)||(x.b.px.y-y.b.px.y));ra.forEach(a=>{if(usedA.has(a))return;for(const o of rb){if(usedB.has(o.i)||o.b.kind!==a.kind)continue;const la=a.text?a.text.length:0,lb=o.b.text?o.b.text.length:0;if(la<6||lb<6)continue;if(Math.min(la,lb)<0.4*Math.max(la,lb))continue;const fr=Math.max(a.fontPx,o.b.fontPx)/Math.max(1,Math.min(a.fontPx,o.b.fontPx));if(fr>1.5)continue;const vc=Math.abs((a.px.y+a.px.h/2)-(o.b.px.y+o.b.px.h/2));if(vc>slideRect().height*0.15)continue;usedB.add(o.i);usedA.add(a);pairs.push({a,b:o.b,src:'秩序'});break;}
  });return pairs;}
  function ghostsLayer(){let g=root.querySelector('#ghosts');if(!g){g=document.createElement('div');g.id='ghosts';slide.appendChild(g);}
  return g;}
  function clearGhosts(){if(ghostT){clearTimeout(ghostT);ghostT=null;}
  const g=root.querySelector('#ghosts');if(g)g.innerHTML='';}
  function launchGhosts(prevL,nextL,pairs){clearGhosts();const token=++morphToken;const g=ghostsLayer();const gs=document.createElementNS('http://www.w3.org/2000/svg','svg');gs.setAttribute('viewBox','0 0 1280 720');gs.setAttribute('preserveAspectRatio','none');const gd=document.createElement('div');g.appendChild(gs);g.appendChild(gd);pairs.forEach(p=>{const a=p.a,b=p.b;const dx=(b.px.x+b.px.w/2)-(a.px.x+a.px.w/2);const dy=(b.px.y+b.px.h/2)-(a.px.y+a.px.h/2);if(a.svg){const c=a.el.cloneNode(true);const isText=a.el.tagName.toLowerCase()==='text';const sx=isText?Math.min(8,Math.max(.05,b.fontPx/a.fontPx)):Math.min(8,Math.max(.05,b.px.w/Math.max(a.px.w,1)));const sy=isText?sx:Math.min(8,Math.max(.05,b.px.h/Math.max(a.px.h,1)));c.style.transformBox='fill-box';c.style.transformOrigin='50% 50%';c.style.transition='transform .6s '+SPRING+', fill .4s, opacity .18s ease .34s';gs.appendChild(c);c.getBoundingClientRect();c.style.transform=`translate(${dx/a.k}px,${dy/a.k}px) scale(${sx},${sy})`;c.style.opacity='0';if(b.fill&&b.fill!==a.fill)c.style.fill=b.fill;}else{const c=a.el.cloneNode(true);c.classList.add('ghost-dom');c.style.left=a.px.x+'px';c.style.top=a.px.y+'px';c.style.width=a.px.w+'px';c.style.height=a.px.h+'px';let s=Math.min(4,Math.max(.25,b.fontPx/a.fontPx));if(!(s>0))s=1;c.style.transformOrigin='50% 50%';c.style.transition='transform .6s '+SPRING+', color .4s, opacity .18s ease .34s';gd.appendChild(c);c.getBoundingClientRect();c.style.transform=`translate(${dx}px,${dy}px) scale(${s})`;c.style.opacity='0';if(b.fill&&b.fill!==a.fill)c.style.color=b.fill;}
  });ghostT=setTimeout(()=>{if(token===morphToken)clearGhosts();},700);}
  function morphTo(prevL,nextL){clearGhosts();const A=harvest(prevL),B=harvest(nextL);let pairs=(A&&B)?matchPairs(A,B):[];if(pairs.length){pairs=pairs.map(p=>({p,score:p.a.fontPx*3+Math.sqrt(p.a.px.w*p.a.px.h)}))
  .sort((x,y)=>y.score-x.score).slice(0,14).map(o=>o.p);}
  if(nextL.bg){slide.style.background=nextL.bg;}
  nextL.el.classList.add('on');if(prevL!==nextL)prevL.el.classList.remove('on');if(pairs.length>=3)launchGhosts(prevL,nextL,pairs);}
  function setStage(name,idx){const i=(idx===undefined)?cur:idx;const k=i<=1?'proc':(i<=19?'eng':'gz');badge.className='s-badge '+(k==='eng'?'':k);badge.innerHTML=(k==='proc'?'<span class="bpre">过程</span>':k==='eng'?'<span class="bpre">引擎</span>':'<span class="bpre">对照</span>')+name;curName.textContent=name;root.classList.toggle('at-end',i===4);[...chips.children].forEach(c=>{const on=c.dataset.name===name;c.classList.toggle('on',on);c.setAttribute('aria-pressed',on?'true':'false');if(on&&c.parentElement.scrollWidth>c.parentElement.clientWidth){c.parentElement.scrollTo({left:c.offsetLeft-c.parentElement.clientWidth/2+c.offsetWidth/2,behavior:'smooth'});}});}
  const STYLES18=[['swiss-minimal','瑞士极简'],['soft-rounded','柔和圆角'],['glassmorphism','玻璃拟态'],['dark-tech','深色科技'],['blueprint','蓝图'],['editorial','编辑出版'],['photo-editorial','摄影编辑'],['data-journalism','数据新闻'],['brutalist','粗野主义'],['memphis','孟菲斯'],['zine','小刊'],['vintage-poster','复古海报'],['paper-cut','剪纸'],['sketch-notes','手绘笔记'],['ink-notes','墨迹笔记'],['chalkboard','黑板'],['ink-wash','水墨'],['pixel-art','像素风']];const GZ=[['swiss','瑞士国际主义（guizang）'],['magazine','电子杂志（guizang）']];function buildChips(m){chips.innerHTML='';const ok=new Set(m.map(e=>e.engine+'|'+e.style));const list=STYLES18.map(a=>({engine:'ppt_master_v6',style:a[0],name:a[1]}))
  .concat(GZ.map(a=>({engine:'guizang_ppt',style:a[0],name:a[1]})));list.forEach(o=>{const c=document.createElement('button');c.type='button';c.className='chip';c.dataset.name=o.name;if(ok.has(o.engine+'|'+o.style)){c.textContent=o.name;const idx=realEls.findIndex(r=>r.name===o.name);if(idx>=0){c.onclick=()=>{manual=true;jumpReal(idx);};try{c.addEventListener('mouseenter',()=>cur2.classList.add('big'));c.addEventListener('mouseleave',()=>cur2.classList.remove('big'));}catch(e){}}
  }else{c.textContent=o.name+' ·生成中';c.classList.add('pend');}
  chips.appendChild(c);});}
  function render(m){killScrub();realEls=[LMD,LCR];const Ls=[];slide.querySelectorAll('svg.layer,img.layer').forEach(e=>e.remove());m.forEach(e=>{let L=null;if(e.svg){const pfx=(e.style||e.name||'p').replace(/[^a-zA-Z0-9_-]/g,'')+'-';const txt=e.svg
  .replace(/\bid="/g,'id="'+pfx)
  .replace(/url\(#/g,'url(#'+pfx)
  .replace(/href="#/g,'href="#'+pfx);const doc=new DOMParser().parseFromString(txt,'image/svg+xml');const sv=doc.documentElement;if(sv.nodeName.toLowerCase()!=='svg'||sv.querySelector('parsererror'))return;if(!sv.getAttribute('viewBox'))return;sv.setAttribute('role','img');sv.setAttribute('aria-label',(e.name||'演示')+' 风格的产品能力总览示例页');sv.classList.add('layer');sv.removeAttribute('width');sv.removeAttribute('height');const bgEl=sv.querySelector('[data-pptx-role="background"]')||sv.querySelector('rect');L={el:sv,svg:true,name:e.name,bg:bgEl?bgEl.getAttribute('fill'):'#ffffff'};}else if(e.dataUrl){const img=document.createElement('img');img.className='layer';img.src=e.dataUrl;img.alt=e.name;L={el:img,img:true,name:e.name,bg:'#000000'};}
  if(L){Ls.push(L);}
  });const orderOf=n=>{const i=STYLES18.findIndex(a=>a[1]===n);if(i>=0)return i;const j=GZ.findIndex(a=>a[1]===n);return j>=0?100+j:999;};Ls.sort((x,y)=>orderOf(x.name)-orderOf(y.name));Ls.forEach(L=>{slide.appendChild(L.el);realEls.push(L);});buildChips(m);cur=-1;curEl=LMD;setStage('文字材料');upd();}
  function jumpReal(idx){const L=realEls[idx];if(!L||L===LMD||L===LCR)return;killScrub();cur=idx;if(L!==curEl){morphTo(curEl,L);curEl=L;}
  setStage(L.name,idx);rsProg.forEach((p,j)=>p.classList.toggle('on',j===Math.min(idx,rsProg.length-1)));}
  const restyle=root.querySelector('#style');/* ===== 滚动带：滚动位置逐帧驱动形变（scrub）。点标签直达仍是自动动画 ===== */
  const RM=matchMedia('(prefers-reduced-motion: reduce)').matches;
  let scrub=null;
  function parseColor(c){if(!c)return null;c=(''+c).trim();if(c[0]==='#'){let h=c.slice(1);if(h.length===3)h=h[0]+h[0]+h[1]+h[1]+h[2]+h[2];const n=parseInt(h,16);return isNaN(n)?null:[n>>16&255,n>>8&255,n&255];}const m=c.match(/rgba?\(([^)]+)\)/);if(m){const p=m[1].split(/[,\s/]+/).filter(x=>x!=='').map(parseFloat);return[p[0]|0,p[1]|0,p[2]|0];}return null;}
  function lerpColor(a,b,t){const A=parseColor(a),B=parseColor(b);if(!A||!B)return t<.5?a:b;return 'rgb('+Math.round(A[0]+(B[0]-A[0])*t)+','+Math.round(A[1]+(B[1]-A[1])*t)+','+Math.round(A[2]+(B[2]-A[2])*t)+')';}
  function buildScrub(k){if(cur!==k)commitScrub(k);const prevL=realEls[k],nextL=realEls[k+1];if(!prevL||!nextL)return null;const A=harvest(prevL),B=harvest(nextL);let pairs=(A&&B)?matchPairs(A,B):[];if(pairs.length){pairs=pairs.map(p=>({p,score:p.a.fontPx*3+Math.sqrt(p.a.px.w*p.a.px.h)})).sort((x,y)=>y.score-x.score).slice(0,24).map(o=>o.p);}
  const g=ghostsLayer();const gs=document.createElementNS('http://www.w3.org/2000/svg','svg');gs.setAttribute('viewBox','0 0 1280 720');gs.setAttribute('preserveAspectRatio','none');const gd=document.createElement('div');g.appendChild(gs);g.appendChild(gd);const items=[];
  pairs.forEach(p=>{const a=p.a,b=p.b;const dx=(b.px.x+b.px.w/2)-(a.px.x+a.px.w/2);const dy=(b.px.y+b.px.h/2)-(a.px.y+a.px.h/2);const c=a.el.cloneNode(true);
  if(a.svg){const isText=a.el.tagName.toLowerCase()==='text';const sx=isText?Math.min(8,Math.max(.05,b.fontPx/a.fontPx)):Math.min(8,Math.max(.05,b.px.w/Math.max(a.px.w,1)));const sy=isText?sx:Math.min(8,Math.max(.05,b.px.h/Math.max(a.px.h,1)));c.style.transformBox='fill-box';c.style.transformOrigin='50% 50%';c.style.transition='none';gs.appendChild(c);items.push({c,svg:true,a,b,k:a.k,dx,dy,sx,sy});}else{c.classList.add('ghost-dom');c.style.left=a.px.x+'px';c.style.top=a.px.y+'px';c.style.width=a.px.w+'px';c.style.height=a.px.h+'px';let s=Math.min(4,Math.max(.25,b.fontPx/a.fontPx));if(!(s>0))s=1;c.style.transformOrigin='50% 50%';c.style.transition='none';gd.appendChild(c);items.push({c,svg:false,a,b,k:1,dx,dy,sx:s,sy:s});}});
  prevL.el.style.transition='none';nextL.el.style.transition='none';
  scrub={k,prevL,nextL,items,lastF:-1};return scrub;}
  function paintScrub(f){if(!scrub)return;const e=f<=.12?0:f>=.88?1:(f-.12)/.76;if(e>=1){commitScrub(scrub.k+1);return;}if(e<=0&&f<=.12){if(scrub.lastF!==0){commitScrub(scrub.k);return;}}if(e===scrub.lastF)return;const half=e>0.5;if(scrub.passed!==half){scrub.passed=half;const idx=half?scrub.k+1:scrub.k;const L=realEls[idx];setStage(idx===0?'文字材料':idx===1?'普通 PPT':(L&&L.name||''),idx);rsProg.forEach((e2,j)=>e2.classList.toggle('on',j===Math.min(idx,rsProg.length-1)));}scrub.lastF=e;const dis=e<.72?1:Math.max(0,1-(e-.72)/.28);
  scrub.prevL.el.style.opacity=String(1-e);scrub.nextL.el.style.opacity=String(e);
  slide.style.background=lerpColor(scrub.prevL.bg||'#fff',scrub.nextL.bg||'#fff',e);
  scrub.items.forEach(it=>{const c=it.c;const sc=1+(it.sx-1)*e,scy=1+(it.sy-1)*e;const kk=it.svg?it.k:1;
  c.style.transform='translate('+(it.dx*e/kk)+'px,'+(it.dy*e/kk)+'px) scale('+sc+','+scy+')';c.style.opacity=String(dis);
  const fa=it.a.fill,fb=it.b.fill;if(fa&&fb&&fa!==fb){if(it.svg)c.style.fill=lerpColor(fa,fb,e);else c.style.color=lerpColor(fa,fb,e);}});}
  function killScrub(){if(!scrub)return;const s=scrub;scrub=null;[s.prevL,s.nextL].forEach(L=>{if(L&&L.el){L.el.style.transition='';L.el.style.opacity='';}});clearGhosts();}
  function commitScrub(i){killScrub();if(i<0||i>=realEls.length)return;cur=i;const L=realEls[i];L.el.classList.add('on');realEls.forEach(r=>{if(r!==L)r.el.classList.remove('on');});slide.style.background=L.bg||'#fff';curEl=L;setStage(i===0?'文字材料':i===1?'普通 PPT':(L.name||''),i);rsProg.forEach((e2,j)=>e2.classList.toggle('on',j===Math.min(i,rsProg.length-1)));}
  function go(i){if(i===cur)return;commitScrub(i);}
  function upd(){const r=restyle.getBoundingClientRect();const total=restyle.offsetHeight-innerHeight;if(total<=0)return;const p=Math.min(Math.max(-r.top/total,0),1);
  if(RM){const step=Math.min(Math.floor(p*5),4);if(!manual&&step!==cur)go(step);return;}
  if(manual){if(scrub){killScrub();commitScrub(cur);}return;}
  if(p<=0){if(scrub)killScrub();if(cur!==0)commitScrub(0);return;}
  if(p>=1){if(scrub)killScrub();if(cur!==4)commitScrub(4);return;}
  const t=p*4;const k=Math.min(Math.floor(t),3);const f=Math.max(0,Math.min(1,t-k));
  if(!scrub||scrub.k!==k){if(scrub)killScrub();buildScrub(k);}
  if(!scrub)return;
  if(f<=.001)commitScrub(k);else if(f>=.999)commitScrub(k+1);else paintScrub(f);}

  window.addEventListener('scroll',upd,{passive:true,signal:AC.signal});window.addEventListener('resize',upd,{signal:AC.signal});window.addEventListener('load',upd,{signal:AC.signal});let lastY=scrollY;window.addEventListener('scroll',()=>{const r=restyle.getBoundingClientRect();if(r.top>0||r.bottom<innerHeight*0.6)manual=false;lastY=scrollY;},{passive:true,signal:AC.signal});render(pages);const io=new IntersectionObserver((es)=>es.forEach(e=>{if(e.isIntersecting)e.target.classList.add('in')}),{threshold:.2});root.querySelectorAll('.reveal').forEach(el=>io.observe(el));const eq=root.querySelector('#eq');const parts=["材料","×","AI","=","演示文件"];eq.textContent='';parts.forEach((p,i)=>{const s=document.createElement('span');s.className=(p==="×"||p==="=")?"w op":"w";s.textContent=p;s.style.animationDelay=(0.12+i*0.10)+'s';eq.appendChild(s);});const spot=root.querySelector('#spot'),hero=document.querySelector('.hero');hero.addEventListener('mousemove',e=>{spot.style.background=`radial-gradient(600px circle at ${e.clientX}px ${e.clientY}px, var(--glow), transparent 55%)`;});root.querySelectorAll('.magnet').forEach(el=>{el.addEventListener('mousemove',e=>{const r=el.getBoundingClientRect();const mx=Math.max(-6,Math.min(6,(e.clientX-r.left-r.width/2)*.05)),my=Math.max(-6,Math.min(6,(e.clientY-r.top-r.height/2)*.05));el.style.transform=`translate(${mx}px,${my}px)`;});el.addEventListener('mouseleave',()=>{el.style.transition='transform .5s var(--spring)';el.style.transform='';});el.addEventListener('mouseenter',()=>{el.style.transition='';});});window.addEventListener('mousemove',()=>root.classList.add('curon'),{passive:true,once:true,signal:AC.signal});const cur2=root.querySelector('#cur');let mx=innerWidth/2,my=innerHeight/2,cx=mx,cy=my;window.addEventListener('mousemove',e=>{mx=e.clientX;my=e.clientY},{signal:AC.signal});(function loop(){if(!alive)return;cx+=(mx-cx)*.18;cy+=(my-cy)*.18;cur2.style.transform=`translate(${cx}px,${cy}px) translate(-50%,-50%)`;requestAnimationFrame(loop);})();root.querySelectorAll('a,button,.chip').forEach(el=>{el.addEventListener('mouseenter',()=>cur2.classList.add('big'));el.addEventListener('mouseleave',()=>cur2.classList.remove('big'));});root.querySelectorAll('#toStyle').forEach(a=>a.addEventListener('click',e=>{e.preventDefault();const sec=root.querySelector('#style');scrollTo({top:sec.offsetTop+Math.max(sec.offsetHeight-innerHeight,0)*0.18,behavior:'smooth'});}));
  root.classList.add('ready');

  return () => { alive = false; AC.abort(); io.disconnect(); };
}

export default function BrandPromoHome() {
  const rootRef = useRef(null);
  const { theme, toggleTheme } = useTheme();
  const { authenticated, user } = useAuth();
  const [loginOpen, setLoginOpen] = useState(false);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    let alive = true;
    let dispose = null;
    loadPages().then((pages) => {
      if (!alive || !pages.length) return;
      dispose = initPromo(root, pages);
    });
    return () => { alive = false; if (dispose) dispose(); };
  }, []);

  return (
    <div className="promo" ref={rootRef}>
      <div className="cur" id="cur" aria-hidden="true" />
      <nav><div className="nav-in">
        <a className="brand" href="#top">DeckSmith<b>Power</b></a>
        <div className="nav-r">
          <a className="tgl" href="https://github.com/javelin121/DeckSmithPPT" target="_blank" rel="noopener noreferrer" title="在 GitHub 查看源码" aria-label="GitHub 仓库">
            <svg width="18" height="18" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 2-.27c.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
            </svg>
          </a>
          <button className="tgl" title={theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'} aria-label="切换深浅主题" aria-pressed={theme === 'light'} onClick={toggleTheme}>
            {theme === 'dark' ? (
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="5" />
                <line x1="12" y1="1" x2="12" y2="3" /><line x1="12" y1="21" x2="12" y2="23" />
                <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" /><line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
                <line x1="1" y1="12" x2="3" y2="12" /><line x1="21" y1="12" x2="23" y2="12" />
                <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" /><line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
              </svg>
            ) : (
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              </svg>
            )}
          </button>
          {authenticated && user ? (
            <Link className="cta-sm" href="/studio" title="进入工作台">已登录：{user.nickname || user.username}</Link>
          ) : (
            <button className="cta-sm" onClick={() => setLoginOpen(true)}>登录</button>
          )}
        </div>
      </div></nav>

      <header className="hero" id="top">
        <div className="spot" id="spot" />
        <h1 className="eq" id="eq">材料<span className="op">×</span>AI<span className="op">=</span>演示文件</h1>
        <p className="hero-s">给它一份资料，或一个主题。产出可在 PowerPoint 里直接编辑的演示，也能一键翻页的网页演示。</p>
        <div className="hero-actions">
          <Link className="btn magnet" href="/studio">进入工作台</Link>
          <a className="btn ghost magnet" href="#style" id="toStyle">看它怎么从材料变成演示 →</a>
        </div>
        <div className="scrollcue">向下滚动<i /></div>
      </header>

      <section className="sec reveal">
        <div className="eyebrow">只交付结果</div>
        <p className="statement">你手里是一份文档，<br />它还你<em>一套演示</em>。</p>
        <p className="sub">同一份材料，文字自动成标题，数字自动成图表，要点自动排成关系。往下滚，看它一步步长出来。</p>
      </section>

      <section className="restyle" id="style">
        <div className="rs-sticky">
          <div className="rs-head">
            <h2>从一堆文字，到一版能上台讲的演示</h2>
            <p>往下滚看前五版：文字材料 → 普通 PPT → 引擎成品。下面是全部 18 套风格加 2 张引擎对照，点任意一个直达。</p>
          </div>
          <div className="stage">
            <span className="s-badge" id="badge">文字材料</span>
            <div className="slide" id="slide">
              <div className="layer on" id="layerMd"><div className="md-doc" id="mdDoc" /></div>
              <div className="layer" id="layerCrude" />
            </div>
          </div>
          <div className="rs-prog" id="rsProg"><span>滚动</span><i className="on" /><i /><i /><i /><i /></div>
          <div className="rs-hint">✦ 点击查看其他风格</div>
          <div className="chips" id="chips" />
          <div className="rs-cur">当前：<b id="curName">文字材料</b></div>
        </div>
      </section>

      <section className="spec"><div className="spec-in reveal">
        <div className="spec-i"><b className="ac">18</b><span>视觉风格</span></div>
        <div className="spec-i"><b>8</b><span>画幅尺寸</span></div>
        <div className="spec-i"><b>5</b><span>叙事模式 · 含 auto</span></div>
        <div className="spec-i"><b>2</b><span>产物形态</span></div>
      </div></section>

      <section className="closer">
        <h2>把下一份材料，<em>变成一场演示</em>。</h2>
        <Link className="btn magnet" href="/studio">进入工作台</Link>
        <div className="note">DeckSmithPower · 把内容变成演示文稿</div>
      </section>

      <footer>
        DeckSmithPower — 把内容变成演示文稿。<AppVersion style={{ letterSpacing: 'normal', fontSize: 12 }} />
        本页风格样张均为引擎真实产出。
        <a
          className="footer-link"
          href="https://github.com/javelin121/DeckSmithPPT"
          target="_blank"
          rel="noopener noreferrer"
          style={{ display: 'inline-flex', alignItems: 'center', gap: 6, marginLeft: 12, color: 'inherit', opacity: 0.82, textDecoration: 'none', verticalAlign: 'middle' }}
        >
          <svg width="15" height="15" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 2-.27c.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
          </svg>
          GitHub
        </a>
      </footer>

      <LoginModal open={loginOpen} onClose={() => setLoginOpen(false)} />
    </div>
  );
}
