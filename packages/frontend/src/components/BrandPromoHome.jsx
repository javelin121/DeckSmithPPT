'use client';

/**
 * 品牌宣传首页（/）
 * 移植自 designs/decksmith-brand-concept/apple-promo.html：
 * 文字材料 → 普通 PPT → 20 张真实引擎页（18 种 v6 风格 + guizang 两种），
 * 切换对齐 PowerPoint「平滑(Morph)」语义：同名对象跨页插值位置/大小/颜色。
 * 引擎页数据在 public/home/engine-pages.json（由真实引擎产物固化而来）。
 */
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useTheme } from '@/components/ThemeProvider';
import { useAuth } from '@/components/AuthProvider';
import { LoginModal } from '@/components/AuthModals';
import AppVersion from '@/components/AppVersion';
import './brand-promo.css';

// 模块级缓存：同一次会话只拉一次 1.1MB 引擎页数据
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
   Morph 引擎（移植自原型，作用域限定在 root 内）
   ============================================================ */
function initPromo(root, pages) {
  const q = (id) => root.querySelector('#' + id);
  const ARI = "Arial,'Microsoft YaHei',sans-serif";
  const slide = q('slide'), badge = q('badge');
  const layerMd = q('layerMd'), layerCrude = q('layerCrude');
  const chips = q('chips'), curName = q('curName'), rsProg = [...root.querySelectorAll('#rsProg i')];
  const SPRING = 'cubic-bezier(.25,.1,.25,1)';

  // StrictMode 双挂载幂等：先清空动态容器
  layerCrude.innerHTML = '';
  chips.innerHTML = '';
  q('mdDoc').innerHTML = '';
  slide.querySelectorAll('svg.layer,img.layer,#ghosts').forEach((e) => e.remove());

  /* 普通PPT：老实贴内容、默认审美（手工"之前"态，非引擎产出） */
  const nodes = [
    { id: 'k', text: 'DeckSmithPPT · 产品能力总览' },
    { id: 'pg', text: '01 / 06' },
    { id: 't', text: '把资料变成能直接改的演示' },
    { id: 's', text: '喂一份文档，或一个主题。产出可在 PowerPoint 里逐框编辑的真 PPTX，也能一键翻页的网页演示。' },
    { id: 'b1', text: '01  真 PPTX · 逐框可编辑' }, { id: 'b2', text: '02  18 套视觉风格' }, { id: 'b3', text: '03  预览即所得 · 导出不变样' }, { id: 'b4', text: '04  横版竖版 · 一键适配' },
    { id: 'kv1', text: '18' }, { id: 'kl1', text: '视觉风格' }, { id: 'kv2', text: '8' }, { id: 'kl2', text: '画幅尺寸' }, { id: 'kv3', text: '5' }, { id: 'kl3', text: '叙事模式 · 含 auto' }, { id: 'kv4', text: '2' }, { id: 'kl4', text: '产物形态' },
    { id: 'ct', text: '风格分布（按类别）' },
    { id: 'bar1', text: '' }, { id: 'bar2', text: '' }, { id: 'bar3', text: '' },
    { id: 'bl1', text: '企业/产品 5' }, { id: 'bl2', text: '编辑/出版 4' }, { id: 'bl3', text: '表现/印刷 9' },
    { id: 'ft', text: 'DeckSmithPPT — 把内容变成演示文稿' },
  ];
  const C = {
    k: "left:5%;top:5%;font-size:1.4cqw;color:#808080;font-family:" + ARI,
    pg: "left:72%;top:5%;font-size:1.4cqw;color:#808080;font-family:" + ARI,
    t: "left:5%;top:11%;font-size:3.6cqw;font-weight:700;color:#000;font-family:" + ARI + ";letter-spacing:0",
    s: "left:5%;top:21%;font-size:1.7cqw;color:#333;font-family:" + ARI + ";max-width:62%;line-height:1.4",
    b1: "left:5%;top:32%;font-size:1.6cqw;color:#333;font-family:" + ARI,
    b2: "left:5%;top:37.5%;font-size:1.6cqw;color:#333;font-family:" + ARI,
    b3: "left:5%;top:43%;font-size:1.6cqw;color:#333;font-family:" + ARI,
    b4: "left:5%;top:48.5%;font-size:1.6cqw;color:#333;font-family:" + ARI,
    kv1: "left:5%;top:57%;font-size:2.6cqw;font-weight:700;color:#4472c4;font-family:" + ARI,
    kv2: "left:26%;top:57%;font-size:2.6cqw;font-weight:700;color:#4472c4;font-family:" + ARI,
    kv3: "left:47%;top:57%;font-size:2.6cqw;font-weight:700;color:#4472c4;font-family:" + ARI,
    kv4: "left:68%;top:57%;font-size:2.6cqw;font-weight:700;color:#4472c4;font-family:" + ARI,
    kl1: "left:5%;top:64.5%;font-size:1.3cqw;color:#666;font-family:" + ARI,
    kl2: "left:26%;top:64.5%;font-size:1.3cqw;color:#666;font-family:" + ARI,
    kl3: "left:47%;top:64.5%;font-size:1.3cqw;color:#666;font-family:" + ARI,
    kl4: "left:68%;top:64.5%;font-size:1.3cqw;color:#666;font-family:" + ARI,
    ct: "left:5%;top:71%;font-size:1.4cqw;color:#333;font-family:" + ARI,
    bar1: "left:6%;top:75%;width:4%;height:8%;background:#4472c4;border-radius:0;opacity:1",
    bar2: "left:14%;top:75%;width:4%;height:10%;background:#4472c4;border-radius:0;opacity:1",
    bar3: "left:22%;top:75%;width:4%;height:6%;background:#4472c4;border-radius:0;opacity:1",
    bl1: "left:5%;top:86.5%;width:6%;text-align:center;font-size:1cqw;color:#666;font-family:" + ARI,
    bl2: "left:13%;top:86.5%;width:6%;text-align:center;font-size:1cqw;color:#666;font-family:" + ARI,
    bl3: "left:21%;top:86.5%;width:6%;text-align:center;font-size:1cqw;color:#666;font-family:" + ARI,
    ft: "left:5%;top:94%;font-size:1.1cqw;color:#9a9a9a;font-family:" + ARI,
  };
  nodes.forEach((n) => {
    const el = document.createElement('div');
    el.className = 'node'; el.id = 'n_' + n.id;
    el.style.cssText = C[n.id]; el.textContent = n.text;
    layerCrude.appendChild(el);
  });

  /* 文字材料：正式 Markdown 源文件 */
  const mdSrc = [
    ['h1', '# DeckSmithPPT · 产品能力总览'],
    ['', ''],
    ['q', '> 喂给它一份资料或一个主题，它产出能在 <span class="code">PowerPoint</span> 里逐框编辑的真演示。'],
    ['', ''],
    ['h2', '## 一、它解决什么'],
    ['', ''],
    ['tt', '| 环节 | 传统做法 | 用 DeckSmithPPT |'],
    ['tt', '| --- | --- | --- |'],
    ['tt', '| 起稿 | 对着空白页发呆 | 丢一份文档 / 一个主题 |'],
    ['tt', '| 排版 | 手动对齐、调字号 | 引擎按风格自动成版 |'],
    ['tt', '| 出片 | 只能导出图片页 | 导出可逐框编辑的 .pptx |'],
    ['tt', '| 成稿 | 反复返工 | 预览即所得，导出不变样 |'],
    ['', ''],
    ['h2', '## 二、核心能力'],
    ['', ''],
    ['', '<span class="tk">-</span> <span class="strong">真 PPTX</span>，逐框可编辑'],
    ['', '<span class="tk">-</span> <span class="strong">18 套视觉风格</span> × 8 种画幅 × 5 种叙事'],
    ['', '<span class="tk">-</span> 两种产物：原生 <span class="code">.pptx</span> / 单文件网页 PPT'],
    ['', '<span class="tk">-</span> 预览即所得，导出不变样'],
    ['', ''],
    ['h2', '## 三、它怎么工作'],
    ['', ''],
    ['q', '资料 → 结构化大纲 → 排版成页 → 可编辑演示'],
  ];
  q('mdDoc').innerHTML = mdSrc.map((r) => '<span class="ln ' + r[0] + '">' + (r[1] || '&nbsp;') + '</span>').join('');

  let realEls = [], cur = -1, manual = false, morphToken = 0, curEl = null, ghostT = null;
  const LMD = { el: layerMd, md: true, bg: '#fcfcfa' };
  const LCR = { el: layerCrude, crude: true, bg: '#ffffff' };

  const norm = (t) => (t || '').replace(/[\s·，,、。：:;；!！?？()（）"'「」『』—\-]/g, '').toLowerCase();
  const stripMd = (t) => (t || '').replace(/[|#>*`]+/g, ' ').replace(/^\s*[-—]+\s*/, '');

  const slideRect = () => slide.getBoundingClientRect();

  /* 收集一层可形变对象（舞台坐标 px） */
  function harvest(L) {
    const sr = slideRect(), items = [];
    if (L.img) return null;
    let els;
    if (L.svg) els = [...L.el.querySelectorAll('text,rect')];
    else if (L.md) els = [...L.el.querySelectorAll('.ln')];
    else els = [...L.el.querySelectorAll('.node')];
    els.forEach((el) => {
      const tag = el.tagName.toLowerCase();
      if (L.svg && el.dataset && el.dataset.pptxRole === 'background') return;
      const r = el.getBoundingClientRect();
      if (r.width < 3 && r.height < 3) return;
      if (L.svg && tag === 'rect' && (r.width < 6 || r.height < 6)) return;
      const cs = getComputedStyle(el);
      items.push({
        el, svg: L.svg, k: L.svg ? L.el.getBoundingClientRect().width / 1280 : 1,
        kind: L.svg ? tag : 'dom',
        text: norm(L.md ? stripMd(el.textContent) : el.textContent),
        px: { x: r.left - sr.left, y: r.top - sr.top, w: r.width, h: r.height },
        fontPx: parseFloat(cs.fontSize) || 12, fill: L.svg ? cs.fill : cs.color,
      });
    });
    return items;
  }

  /* 官方匹配：同名 1:1 → 包含匹配 → 同类型按 字号/位置 秩序补配 */
  function matchPairs(A, B) {
    const pairs = [], usedA = new Set(), usedB = new Set();
    const byText = new Map();
    B.forEach((b, i) => { if (!b.text) return; let arr = byText.get(b.text); if (!arr) { arr = []; byText.set(b.text, arr); } arr.push(i); });
    A.forEach((a) => {
      if (!a.text || usedA.has(a)) return;
      const arr = byText.get(a.text); if (!arr) return;
      for (let t = 0; t < arr.length; t++) {
        const i = arr[t];
        if (!usedB.has(i)) { usedB.add(i); usedA.add(a); pairs.push({ a, b: B[i] }); break; }
      }
    });
    A.forEach((a) => {
      if (usedA.has(a) || !a.text || a.text.length < 6) return;
      for (let i = 0; i < B.length; i++) {
        if (usedB.has(i)) continue; const t = B[i].text;
        if (!t || t.length < 6) continue;
        const fr = Math.max(a.fontPx, B[i].fontPx) / Math.max(1, Math.min(a.fontPx, B[i].fontPx));
        if (fr > 3) continue;
        if (t.includes(a.text) || a.text.includes(t)) { usedB.add(i); usedA.add(a); pairs.push({ a, b: B[i] }); break; }
      }
    });
    const ra = A.filter((a) => !usedA.has(a)).sort((x, y) => (y.fontPx - x.fontPx) || (x.px.y - y.px.y));
    const rb = B.map((b, i) => ({ b, i })).filter((o) => !usedB.has(o.i)).sort((x, y) => (y.b.fontPx - x.b.fontPx) || (x.b.px.y - y.b.px.y));
    ra.forEach((a) => {
      if (usedA.has(a)) return;
      for (const o of rb) {
        if (usedB.has(o.i) || o.b.kind !== a.kind) continue;
        const la = a.text ? a.text.length : 0, lb = o.b.text ? o.b.text.length : 0;
        if (la < 3 || lb < 3) continue;
        if (Math.min(la, lb) < 0.4 * Math.max(la, lb)) continue;
        const fr = Math.max(a.fontPx, o.b.fontPx) / Math.max(1, Math.min(a.fontPx, o.b.fontPx));
        if (fr > 3) continue;
        usedB.add(o.i); usedA.add(a); pairs.push({ a, b: o.b }); break;
      }
    });
    return pairs;
  }

  /* 幽灵层：一次性克隆飞行 */
  function ghostsLayer() {
    let g = slide.querySelector('#ghosts');
    if (!g) { g = document.createElement('div'); g.id = 'ghosts'; slide.appendChild(g); }
    return g;
  }
  function clearGhosts() {
    if (ghostT) { clearTimeout(ghostT); ghostT = null; }
    const g = slide.querySelector('#ghosts');
    if (g) g.innerHTML = '';
  }
  function launchGhosts(prevL, nextL, pairs) {
    clearGhosts();
    const token = ++morphToken;
    const g = ghostsLayer();
    const gs = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    gs.setAttribute('viewBox', '0 0 1280 720'); gs.setAttribute('preserveAspectRatio', 'none');
    const gd = document.createElement('div');
    g.appendChild(gs); g.appendChild(gd);
    pairs.forEach((p) => {
      const a = p.a, b = p.b;
      const dx = (b.px.x + b.px.w / 2) - (a.px.x + a.px.w / 2);
      const dy = (b.px.y + b.px.h / 2) - (a.px.y + a.px.h / 2);
      if (a.svg) {
        const c = a.el.cloneNode(true);
        const isText = a.el.tagName.toLowerCase() === 'text';
        const sx = isText ? Math.min(8, Math.max(.05, b.fontPx / a.fontPx)) : Math.min(8, Math.max(.05, b.px.w / Math.max(a.px.w, 1)));
        const sy = isText ? sx : Math.min(8, Math.max(.05, b.px.h / Math.max(a.px.h, 1)));
        c.style.transformBox = 'fill-box'; c.style.transformOrigin = '50% 50%';
        c.style.transition = 'transform .85s ' + SPRING + ', fill .6s, opacity .32s ease .56s';
        gs.appendChild(c);
        c.getBoundingClientRect(); /* 强制起点 */
        c.style.transform = `translate(${dx / a.k}px,${dy / a.k}px) scale(${sx},${sy})`;
        c.style.opacity = '0'; /* 末段溶解：与新页元素无缝交接 */
        if (b.fill && b.fill !== a.fill) c.style.fill = b.fill;
      } else {
        const c = a.el.cloneNode(true);
        c.classList.add('ghost-dom');
        c.style.left = a.px.x + 'px'; c.style.top = a.px.y + 'px';
        c.style.width = a.px.w + 'px'; c.style.height = a.px.h + 'px';
        let s = Math.min(4, Math.max(.25, b.fontPx / a.fontPx));
        if (!(s > 0)) s = 1;
        c.style.transformOrigin = '50% 50%';
        c.style.transition = 'transform .85s ' + SPRING + ', color .6s, opacity .32s ease .56s';
        gd.appendChild(c);
        c.getBoundingClientRect();
        c.style.transform = `translate(${dx}px,${dy}px) scale(${s})`;
        c.style.opacity = '0';
        if (b.fill && b.fill !== a.fill) c.style.color = b.fill;
      }
    });
    ghostT = setTimeout(() => { if (token === morphToken) clearGhosts(); }, 950);
  }

  function morphTo(prevL, nextL) {
    clearGhosts();
    const A = harvest(prevL), B = harvest(nextL);
    let pairs = (A && B) ? matchPairs(A, B) : [];
    if (pairs.length) {
      pairs = pairs.map((p) => ({ p, score: p.a.fontPx * 3 + Math.sqrt(p.a.px.w * p.a.px.h) }))
        .sort((x, y) => y.score - x.score).slice(0, 14).map((o) => o.p);
    }
    if (nextL.bg) slide.style.background = nextL.bg;
    nextL.el.classList.add('on');
    if (prevL !== nextL) prevL.el.classList.remove('on');
    if (pairs.length >= 3) launchGhosts(prevL, nextL, pairs);
  }

  function setStage(name) {
    badge.textContent = name; curName.textContent = name;
    [...chips.children].forEach((c) => c.classList.toggle('on', c.dataset.name === name));
  }

  const STYLES18 = [['swiss-minimal', '瑞士极简'], ['soft-rounded', '柔和圆角'], ['glassmorphism', '玻璃拟态'],
    ['dark-tech', '深色科技'], ['blueprint', '蓝图'], ['editorial', '编辑出版'],
    ['photo-editorial', '摄影编辑'], ['data-journalism', '数据新闻'], ['brutalist', '粗野主义'],
    ['memphis', '孟菲斯'], ['zine', '小刊'], ['vintage-poster', '复古海报'],
    ['paper-cut', '剪纸'], ['sketch-notes', '手绘笔记'], ['ink-notes', '墨迹笔记'],
    ['chalkboard', '黑板'], ['ink-wash', '水墨'], ['pixel-art', '像素风']];
  const GZ = [['swiss', '瑞士国际主义（guizang）'], ['magazine', '电子杂志（guizang）']];

  function buildChips(m) {
    chips.innerHTML = '';
    const ok = new Set(m.map((e) => e.engine + '|' + e.style));
    const list = STYLES18.map((a) => ({ engine: 'ppt_master_v6', style: a[0], name: a[1] }))
      .concat(GZ.map((a) => ({ engine: 'guizang_ppt', style: a[0], name: a[1] })));
    list.forEach((o) => {
      const c = document.createElement('div'); c.className = 'chip'; c.dataset.name = o.name;
      if (ok.has(o.engine + '|' + o.style)) {
        c.textContent = o.name;
        const idx = realEls.findIndex((r) => r.name === o.name);
        if (idx >= 0) {
          c.onclick = () => { manual = true; jumpReal(idx); };
          const cur2 = root.querySelector('#cur');
          if (cur2) {
            c.addEventListener('mouseenter', () => cur2.classList.add('big'));
            c.addEventListener('mouseleave', () => cur2.classList.remove('big'));
          }
        }
      } else { c.textContent = o.name + ' ·生成中'; c.classList.add('pend'); }
      chips.appendChild(c);
    });
  }

  function render(m) {
    realEls = [LMD, LCR];
    const Ls = [];
    slide.querySelectorAll('svg.layer,img.layer').forEach((e) => e.remove());
    m.forEach((e) => {
      let L = null;
      if (e.svg) {
        /* 内联防污染：每页 id / url(#) / href(#) 加专属前缀，避免同名渐变跨页顶替 */
        const pfx = (e.style || e.name || 'p').replace(/[^a-zA-Z0-9_-]/g, '') + '-';
        const txt = e.svg
          .replace(/\bid="/g, 'id="' + pfx)
          .replace(/url\(#/g, 'url(#' + pfx)
          .replace(/href="#/g, 'href="#' + pfx);
        const doc = new DOMParser().parseFromString(txt, 'image/svg+xml');
        const sv = doc.documentElement;
        if (sv.nodeName.toLowerCase() !== 'svg' || sv.querySelector('parsererror')) return;
        if (!sv.getAttribute('viewBox')) return;
        sv.classList.add('layer'); sv.removeAttribute('width'); sv.removeAttribute('height');
        const bgEl = sv.querySelector('[data-pptx-role="background"]') || sv.querySelector('rect');
        L = { el: sv, svg: true, name: e.name, bg: bgEl ? bgEl.getAttribute('fill') : '#ffffff' };
      } else if (e.dataUrl) {
        const img = document.createElement('img'); img.className = 'layer'; img.src = e.dataUrl; img.alt = e.name;
        L = { el: img, img: true, name: e.name, bg: '#000000' };
      }
      if (L) Ls.push(L);
    });
    const orderOf = (n) => {
      const i = STYLES18.findIndex((a) => a[1] === n); if (i >= 0) return i;
      const j = GZ.findIndex((a) => a[1] === n); return j >= 0 ? 100 + j : 999;
    };
    Ls.sort((x, y) => orderOf(x.name) - orderOf(y.name));
    Ls.forEach((L) => { slide.appendChild(L.el); realEls.push(L); });
    buildChips(m); cur = -1; curEl = LMD; setStage('文字材料'); upd();
  }

  function jumpReal(idx) {
    const L = realEls[idx]; if (!L || L === LMD || L === LCR) return;
    cur = idx;
    if (L !== curEl) { morphTo(curEl, L); curEl = L; }
    setStage(L.name); rsProg.forEach((p) => p.classList.remove('on'));
  }

  /* 滚动驱动（滚动带：材料→普通→前3种风格；其余标签直达） */
  const restyle = root.querySelector('#style');
  function go(i) {
    if (i === cur) return;
    cur = i;
    const s = realEls.slice(0, 5); const L = s[Math.min(i, s.length - 1)];
    if (L !== curEl) { morphTo(curEl, L); curEl = L; }
    setStage(i === 0 ? '文字材料' : i === 1 ? '普通 PPT' : (L.name || ''));
    rsProg.forEach((e2, j) => e2.classList.toggle('on', j === Math.min(i, rsProg.length - 1)));
  }
  function upd() {
    const r = restyle.getBoundingClientRect(); const total = restyle.offsetHeight - innerHeight;
    const p = Math.min(Math.max(-r.top / total, 0), 1); const step = Math.min(Math.floor(p * 5), 4);
    if (!manual && step !== cur) go(step);
  }

  render(pages);

  /* 揭示动画 */
  const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) e.target.classList.add('in'); }), { threshold: .2 });
  root.querySelectorAll('.reveal').forEach((el) => io.observe(el));

  /* 首屏逐词浮现 */
  const eq = q('eq'); const parts = ['材料', '×', 'AI', '=', '演示文件']; eq.textContent = '';
  parts.forEach((p, i) => {
    const s = document.createElement('span');
    s.className = (p === '×' || p === '=') ? 'w op' : 'w';
    s.textContent = p; s.style.animationDelay = (0.12 + i * 0.10) + 's';
    eq.appendChild(s);
  });

  /* 光晕跟随 / 磁吸按钮 / 自定义光标 */
  const spot = q('spot'), hero = root.querySelector('.hero');
  const onHeroMove = (e) => { spot.style.background = `radial-gradient(600px circle at ${e.clientX}px ${e.clientY}px, var(--glow), transparent 55%)`; };
  hero.addEventListener('mousemove', onHeroMove);

  const magnetCleanups = [];
  root.querySelectorAll('.magnet').forEach((el) => {
    const mv = (e) => { const r = el.getBoundingClientRect(); el.style.transform = `translate(${(e.clientX - r.left - r.width / 2) * .3}px,${(e.clientY - r.top - r.height / 2) * .35}px)`; };
    const lv = () => { el.style.transition = 'transform .5s var(--spring)'; el.style.transform = ''; };
    const en = () => { el.style.transition = ''; };
    el.addEventListener('mousemove', mv); el.addEventListener('mouseleave', lv); el.addEventListener('mouseenter', en);
    magnetCleanups.push(() => { el.removeEventListener('mousemove', mv); el.removeEventListener('mouseleave', lv); el.removeEventListener('mouseenter', en); });
  });

  const cur2 = q('cur');
  let mx = innerWidth / 2, my = innerHeight / 2, cx = mx, cy = my, raf = 0, alive = true;
  const onWinMove = (e) => { mx = e.clientX; my = e.clientY; };
  addEventListener('mousemove', onWinMove);
  (function loop() {
    if (!alive) return;
    cx += (mx - cx) * .18; cy += (my - cy) * .18;
    cur2.style.transform = `translate(${cx}px,${cy}px) translate(-50%,-50%)`;
    raf = requestAnimationFrame(loop);
  })();
  root.querySelectorAll('a,button,.chip').forEach((el) => {
    el.addEventListener('mouseenter', () => cur2.classList.add('big'));
    el.addEventListener('mouseleave', () => cur2.classList.remove('big'));
  });

  let lastY = scrollY;
  const onScrollUpd = () => upd();
  const onScrollManual = () => { if (Math.abs(scrollY - lastY) > 4) manual = false; lastY = scrollY; };
  addEventListener('scroll', onScrollUpd, { passive: true });
  addEventListener('resize', upd);
  addEventListener('load', upd);
  addEventListener('scroll', onScrollManual, { passive: true });

  root.classList.add('ready');

  return () => {
    alive = false; cancelAnimationFrame(raf);
    removeEventListener('mousemove', onWinMove);
    removeEventListener('scroll', onScrollUpd);
    removeEventListener('resize', upd);
    removeEventListener('load', upd);
    removeEventListener('scroll', onScrollManual);
    magnetCleanups.forEach((f) => f());
    hero.removeEventListener('mousemove', onHeroMove);
    io.disconnect();
    if (ghostT) clearTimeout(ghostT);
  };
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
      <div className="cur" id="cur" />
      <nav><div className="nav-in">
        <a className="brand" href="#top">DeckSmith<b>Power</b></a>
        <div className="nav-r">
          <button className="tgl" title={theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'} aria-label="切换深浅主题" onClick={toggleTheme}>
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
          <a className="btn ghost magnet" href="#style">看它怎么从材料变成演示 →</a>
        </div>
        <div className="scrollcue">向下滚动<i /></div>
      </header>

      <section className="sec reveal">
        <div className="eyebrow">只交付结果</div>
        <p className="statement">你给的是<em>一堆文字</em>，<br />它还你<em>一套演示</em>。</p>
        <p className="sub">同一份材料，文字自动成标题，数字自动成图表，要点自动排成关系。往下滚，看它一步步长出来。</p>
      </section>

      <section className="restyle" id="style">
        <div className="rs-sticky">
          <div className="rs-head">
            <h2>用自己的话介绍自己：从一堆文字，到一版能上台讲的演示</h2>
            <p>下面这份大纲是 DeckSmithPPT 的自述。往下滚：文字材料 → 普通 PPT → 引擎成品（滚动带 3 种）；点标签直达任意风格。所有风格页均为真实引擎产出。</p>
          </div>
          <div className="stage">
            <span className="s-badge" id="badge">文字材料</span>
            <div className="slide" id="slide">
              <div className="layer on" id="layerMd"><div className="md-doc" id="mdDoc" /></div>
              <div className="layer" id="layerCrude" />
            </div>
          </div>
          <div className="rs-prog" id="rsProg"><span>滚动</span><i className="on" /><i /><i /><i /><i /></div>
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
        <div className="note">DeckSmithPower · 内部首页</div>
      </section>

      <footer>
        DeckSmithPower — 把内容变成演示文稿。<AppVersion style={{ letterSpacing: 'normal', fontSize: 12 }} />
        本页风格样张均为引擎真实产出。
      </footer>

      <LoginModal open={loginOpen} onClose={() => setLoginOpen(false)} />
    </div>
  );
}
