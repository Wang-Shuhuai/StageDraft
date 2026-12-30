'use strict';
(() => {
  // Preserve the printed decimals and mean columns from the paper.
  const tables = {
    p: {number: 1, columns: ["m", "o", "t", "s", "avg"], rows: [
      {"method": "Pika", "values": ["0.35", "0.56", "0.43", "0.39", "0.44"]},
      {"method": "Gen-3", "values": ["0.45", "0.57", "0.49", "0.51", "0.51"]},
      {"method": "Kling", "values": ["0.45", "0.58", "0.50", "0.40", "0.49"]},
      {"method": "CogVideoX", "values": ["0.39", "0.55", "0.40", "0.42", "0.45"]},
      {"method": "Open-Sora V1.2", "values": ["0.43", "0.50", "0.44", "0.37", "0.44"]},
      {"method": "LaVie", "values": ["0.30", "0.44", "0.38", "0.32", "0.36"]},
      {"method": "Vchitect-2.0", "values": ["0.41", "0.56", "0.44", "0.37", "0.45"]},
      {"method": "MiniMax-H3", "values": ["0.61", "0.73", "0.52", "0.55", "0.61"]},
      {"method": "HunyuanVideo", "values": ["0.33", "0.39", "0.26", "0.30", "0.33"]},
      {"method": "OmniWeaving", "values": ["0.48", "0.56", "0.43", "0.39", "0.48"]},
      {"method": "Wan2.2-TI2V-5B", "values": ["0.55", "0.58", "0.53", "0.50", "0.54"]},
      {"method": "Cosmos-Predict2.5", "values": ["0.30", "0.33", "0.41", "0.39", "0.35"]},
      {"method": "LTX-Video-2B", "values": ["0.51", "0.58", "0.48", "0.45", "0.51"]},
      {"method": "Video-CoCo", "values": ["0.56", "0.61", "0.51", "0.53", "0.56"]},
      {"method": "Video-Coder-9B + OmniWeaving", "values": ["0.52", "0.58", "0.52", "0.44", "0.51"]},
      {"method": "Video-Coder-9B + MiniMax-H3", "values": ["0.68", "0.79", "0.60", "0.61", "0.67"]},
      {"method": "StageDraft + MiniMax-H3", "values": ["0.7750", "0.8133", "0.8333", "0.7750", "0.7992"]}
    ]},
    v: {number: 2, columns: ["m", "t", "s", "avg"], rows: [
      {"method": "Sora", "values": ["62.22", "43.36", "64.94", "56.84"]},
      {"method": "Kling 1.6", "values": ["65.55", "59.46", "68.00", "64.34"]},
      {"method": "HunyuanVideo", "values": ["76.09", "56.52", "64.37", "65.66"]},
      {"method": "MiniMax-H3", "values": ["67.59", "47.22", "48.94", "54.58"]},
      {"method": "CogVideoX-1.5", "values": ["80.80", "67.13", "83.19", "77.04"]},
      {"method": "Video-Coder-9B + MiniMax-H3", "values": ["88.67", "70.88", "75.02", "78.19"]},
      {"method": "StageDraft + MiniMax-H3", "values": ["91.67", "91.84", "91.43", "91.64"]}
    ]}
  };
  const field = k => k==='avg' ? t('平均','Average') : label(k);
  const chart = $('#paper-chart');
  const selection = {v:'avg', p:'avg'};
  let bench='v', view='bars';

  function draw() {
    const {columns,rows,number}=tables[bench];
    const pass=bench==='v', name=pass?'VBench-2.0':'PhyGenBench';
    const category=selection[bench], col=columns.indexOf(category);
    const format=x=>x+(pass?'%':'');
    const title=name+' · '+field(category);
    const main=rows[rows.length-1], baselines=rows.slice(0,-1);
    const isBars=view==='bars';
    const axis=pass?['0%', '25%', '50%', '75%', '100%']:['0', '0.25', '0.50', '0.75', '1'];
    $$('[data-bench]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.bench===bench)));
    $$('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===view)));
    $$('[data-category]').forEach(b=>{
      b.hidden=!columns.includes(b.dataset.category);
      b.setAttribute('aria-pressed',String(b.dataset.category===category));
    });
    $('.chart-filters').hidden=!isBars;
    $('.unit-label').textContent=isBars
      ? (pass?t('有效题通过率 ↑','Pass rate on valid cases ↑'):t('归一化得分 ↑','Normalized score ↑'))
      : t('共 '+rows.length+' 种方法，数值越高越好',rows.length+' methods · Higher is better');
    const groupTitle=t('基线方法','Baselines');
    const oursTitle=t('本文方法','Proposed method');
    if(isBars){
      const sorted=baselines.sort((a,b)=>Number(b.values[col])-Number(a.values[col]));
      function row(item,lead) {
        const pct=Number(item.values[col])*(pass?1:100);
        return `<div class="bar-row${lead?' lead':''}" data-method="${safe(item.method)}">
          <span class="method-name">${safe(item.method)}</span>
          <div class="rail" aria-hidden="true"><div class="measure" style="width:${pct}%"></div></div>
          <strong class="amount">${format(item.values[col])}</strong></div>`;
      }
      chart.innerHTML=`<div class="bar-plot" role="group" aria-label="${safe(title)}">
        <div class="bar-axis" aria-hidden="true"><span>${t('方法','Method')}</span><div>${axis.map(x=>`<span>${x}</span>`).join('')}</div></div>
        ${!pass?`<p class="group-note">${oursTitle}</p>`:''}
        ${row(main,true)}
        ${!pass?`<p class="group-note">${groupTitle}</p>`:''}
        ${sorted.map(item=>row(item,false)).join('')}
      </div>`;
    } else {
      const group=text=>`<tr class="table-group"><th colspan="${columns.length+1}" scope="rowgroup">${text}</th></tr>`;
      const compact=k=>en?({avg:'Avg.',m:'Mech.',o:'Optics',t:'Heat',s:'Mat.'})[k]:field(k);
      const line=(item,lead)=>`<tr${lead?' class="lead"':''}><th scope="row">${safe(item.method)}</th>${item.values.map((val,i)=>`<td data-key="${columns[i]}" data-label="${compact(columns[i])}">${format(val)}</td>`).join('')}</tr>`;
      chart.innerHTML=`<div class="table-window" role="region" tabindex="0" aria-label="${name}">
        <table style="--columns:${columns.length}"><caption class="visually-hidden">${name} · ${pass?t('有效题通过率','Pass rate'):t('归一化得分','Normalized scores')}</caption>
        <thead><tr><th scope="col">${t('方法','Method')}</th>${columns.map(key=>`<th scope="col">${field(key)} ↑</th>`).join('')}</tr></thead>
        <tbody>${pass?'':group(groupTitle)}${baselines.map(item=>line(item,false)).join('')}</tbody>
        <tbody>${pass?'':group(oursTitle)}${line(main,true)}</tbody></table></div>`;
    }
    $('#chart-status').textContent=(isBars?title:name)+' · '+(isBars?format(main.values[col]):t('数据表','Table'));
    $('#measure-note').textContent=pass
      ? t('157 道题中有 132 道有效，StageDraft 通过 121 道。平均通过率按力学、热学和材料三类等权计算。',
          'Of 157 prompts, 132 were valid and StageDraft passed 121. The average weights mechanics, thermal and materials equally.')
      : t('StageDraft 共评测 160 道题。单帧、多帧和整段视频的得分取平均，四舍五入后除以 3，再对四个类别的均分取平均。',
          'StageDraft was evaluated on 160 prompts. Single-frame, multi-frame and video ratings are averaged, rounded and divided by 3. The final score is the mean of four category averages.');
    $('#source-note').textContent=t('数据来自 StageDraft 论文表 '+number+'。基线引自 Wang et al. (2026a) 表 '+number+'。',
      'StageDraft, Table '+number+'. Baselines from Wang et al. (2026a), Table '+number+'.');
    if(isBars&&!reduced&&chart.animate)chart.animate([{opacity:.4,transform:'translateY(3px)'},{opacity:1,transform:'none'}],{duration:180,easing:'ease-out'});
  }
  $$('[data-bench]').forEach(b=>b.onclick=()=>{bench=b.dataset.bench;draw()});
  $$('[data-view]').forEach(b=>b.onclick=()=>{view=b.dataset.view;draw()});
  $$('[data-category]').forEach(b=>b.onclick=()=>{selection[bench]=b.dataset.category;draw()});
  $('#play-example').onclick=e=>{
    e.preventDefault();
    if(show.mode!=='pair')show.setMode('pair');
    strip.select(reel.indexOf('V4'));
    if(location.hash!=='#demo')history.replaceState(null,'','#demo');
  };

  const plates=$$('.plate-image img'), viewer=$('#figure-view');
  const stage=$('.viewer-stage'), zoomed=stage.querySelector('img');
  const minus=$('[data-zoom="-1"]'), plus=$('[data-zoom="1"]');
  let current=0,level=0,drag=null;
  function fit(step=0,anchor=null){
    const ratio=Number(plates[current].getAttribute('height'))/Number(plates[current].getAttribute('width'));
    const fitted=Math.min(stage.clientWidth-20,(stage.clientHeight-20)/ratio);
    const max=Math.max(1,Math.ceil(Math.log(3600/Math.max(1,fitted))/Math.log(1.55)));
    const pos=stage.getBoundingClientRect(),img=zoomed.getBoundingClientRect();
    const px=anchor?.x??stage.clientWidth/2,py=anchor?.y??stage.clientHeight/2;
    const fx=step&&img.width?(pos.left+px-img.left)/img.width:.5;
    const fy=step&&img.height?(pos.top+py-img.top)/img.height:.5;
    level=Math.min(max,Math.max(0,step));
    const width=Math.min(3600,Math.max(1,fitted)*Math.pow(1.55,level));
    zoomed.style.width=width+'px';
    zoomed.style.height=(width*ratio)+'px';
    stage.classList.toggle('zoomed',level>0);
    stage.scrollLeft=Math.max(0,fx*width-px);
    stage.scrollTop=Math.max(0,fy*width*ratio-py);
    minus.disabled=level===0;plus.disabled=level>=max;
  }
  function switchFigure(index){
    current=(index+plates.length)%plates.length;
    const plate=plates[current];
    zoomed.src=plate.src;zoomed.alt=plate.alt;
    $('#viewer-title').textContent=t('图 ','Figure ')+(current+1)+' · '+plate.closest('figure').querySelector('h3').textContent;
    $('#figure-count').textContent=(current+1)+' / '+plates.length;
    fit();
    if(stage.clientWidth < 780 && stage.clientHeight > stage.clientWidth) {
      fit(stage.clientWidth < 540 ? 2 : 1);
      stage.scrollLeft=0;
    }
  }
  $$('[data-figure]').forEach(b=>b.onclick=()=>{
    viewer.showModal();switchFigure(Number(b.dataset.figure));$('#close-figure').focus({preventScroll:true});
  });
  $('#figure-prev').onclick=()=>switchFigure(current-1);
  $('#figure-next').onclick=()=>switchFigure(current+1);
  minus.onclick=()=>fit(level-1);
  plus.onclick=()=>fit(level+1);
  $('#fit-figure').onclick=()=>fit();
  $('#close-figure').onclick=()=>viewer.close();
  viewer.addEventListener('click',e=>{if(e.target===viewer)viewer.close()});
  viewer.addEventListener('keydown',e=>{
    if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
      e.preventDefault();switchFigure(current+(e.key==='ArrowLeft'?-1:1));
    }else if(e.key==='+'||e.key==='='){e.preventDefault();fit(level+1)}
    else if(e.key==='-'){e.preventDefault();fit(level-1)}
  });
  window.addEventListener('resize',()=>{if(viewer.open)fit()});
  stage.addEventListener('pointerdown',e=>{
    if(!e.isPrimary||e.button!==0)return;
    drag={x:e.clientX,y:e.clientY,left:stage.scrollLeft,top:stage.scrollTop};
    if(e.pointerType==='mouse'&&level>0)stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove',e=>{
    if(!drag||!e.isPrimary||e.pointerType!=='mouse'||level===0||!e.buttons)return;
    stage.scrollLeft=drag.left+drag.x-e.clientX;stage.scrollTop=drag.top+drag.y-e.clientY;
  });
  stage.addEventListener('pointerup',e=>{
    if(!drag||!e.isPrimary)return;
    if(Math.hypot(drag.x-e.clientX,drag.y-e.clientY)<5&&level===0){
      const pos=stage.getBoundingClientRect();fit(2,{x:e.clientX-pos.left,y:e.clientY-pos.top});
    }
    drag=null;
  });
  stage.addEventListener('pointercancel',()=>{drag=null});
  function localizePaper(){
    plates.forEach((img,i)=>{
      img.dataset.zhAlt??=img.alt;
      img.alt=en?[
        'Top, side and oblique views of one instant compared with three stages of a jar opening in microgravity.',
        'StageDraft plans the scene and sequence, adjusts contours and adds filming cues before MiniMax-H3 video generation.'
      ][i]:img.dataset.zhAlt;
      img.parentElement.setAttribute('aria-label',t('放大图 ','Enlarge Figure ')+(i+1));
    });
    for(const [b,cn,eng] of [[minus,'缩小','Zoom out'],[plus,'放大','Zoom in'],[$('#close-figure'),'关闭','Close'],
          [$('#figure-prev'),'上一张','Previous figure'],[$('#figure-next'),'下一张','Next figure']])tip(b,t(cn,eng));
    $('#view-switch').setAttribute('aria-label',t('展示方式','Display mode'));
    $('.bench-select').setAttribute('aria-label',t('选择基准','Select benchmark'));
    $('.chart-filters').setAttribute('aria-label',t('选择类别','Select category'));
    draw();
  }
  document.addEventListener('stagedraft:language',localizePaper);
  localizePaper();
})();
