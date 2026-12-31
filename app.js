'use strict';
const $=q=>document.querySelector(q), $$=q=>Array.from(document.querySelectorAll(q));
const en=document.documentElement.lang==='en';
const languageLink=$('#language a');
const params=new URLSearchParams(location.search);
languageLink.search=location.search;
// Keep a shared demo or benchmark selection when switching languages.
function setOptions(options,section){
  for(const [key,value] of Object.entries(options)){
    if(value)params.set(key,value);
    else params.delete(key);
  }
  const url=new URL(location.href);
  url.search=params.toString();
  url.hash=section;
  history.replaceState(history.state,'',url);
  languageLink.search=url.search;
  languageLink.hash=section;
}
const t=(cn,eng)=>en?eng:cn;
const safe=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const icoPaths={
  close:'<path d="M6 6l12 12M6 18 18 6"/>',
  menu:'<path d="M4 7h16M4 12h16M4 17h16"/>',
  pause:'<path d="M6.3 4.7h3.4v14.6H6.3zm8 0h3.4v14.6h-3.4z" fill="currentColor" stroke-width="1.2"/>',
  play:'<path d="M6.3 4.2v15.6L19.2 12z" fill="currentColor" stroke-width="1.5"/>',
  prev:'<path d="m15 5-7 7 7 7"/>',next:'<path d="m9 5 7 7-7 7"/>',
  full:'<path d="M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5"/>',
  shrink:'<path d="M8 4v5H3m18 0h-5V4M3 15h5v5m8 0v-5h5"/>',
  draft:'<path d="m4 16 12-12a2.1 2.1 0 0 1 3 0l1 1a2.1 2.1 0 0 1 0 3L8 20l-5 1zM14 6l4 4M4 16l4 4M13 21h8"/>',
  video:'<rect x="2.5" y="5" width="14.5" height="14" rx="2.6"/><path d="m17 10 4.5-3v10L17 14z"/>',
  pair:'<rect x="2" y="4.8" width="8.4" height="14.4" rx="1.3"/><rect x="13.6" y="4.8" width="8.4" height="14.4" rx="1.3"/>',
  mix:'<path d="M8 5H3v14h5m8-14h5v14h-5M12 2v20"/><path d="M6 9v6m12-6v6" stroke-width="2.5"/>',
  handle:'<path d="m8 8-4 4 4 4m8-8 4 4-4 4"/>',
  solo:'<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="m10.5 9 4.5 3-4.5 3z" fill="currentColor"/>'
};
const icon=name=>`<svg class="ico" viewBox="0 0 24 24" focusable="false" aria-hidden="true">${icoPaths[name]}</svg>`;
$$('i[data-icon]').forEach(n=>n.outerHTML=icon(n.dataset.icon));
const dict={all:['全部','All'],m:['力学','Mechanics'],t:['热学','Thermal'],s:['材料','Materials'],o:['光学','Optics'],pass:['通过','Pass'],fail:['未过','Fail'],excluded:['排除','Excluded']};
const label=k=>dict[k]?dict[k][Number(en)]:k+' / 3';
const clips=[
 [
  "V34",
  "池塘里的小黄鸭",
  "Floating duck"
 ],
 [
  "P73",
  "水中的铅笔",
  "Pencil in water"
 ],
 [
  "V334",
  "蓝色与品红混合",
  "Mixing paint"
 ],
 [
  "P82",
  "阳光下的肥皂泡",
  "Sunlit soap bubble"
 ],
 [
  "P38",
  "苹果上的露珠",
  "Dew on an apple"
 ],
 [
  "V94",
  "铅笔按压橡胶膜",
  "Stretching rubber"
 ],
 [
  "V4",
  "失重下的花生酱",
  "Peanut butter in space"
 ],
 [
  "V25",
  "金属勺入水",
  "Spoon in water"
 ],
 [
  "V49",
  "挤压湿棉球",
  "Squeezing wet cotton"
 ],
 [
  "V121",
  "沙滩球落地",
  "Beach ball bounce"
 ],
 [
  "V133",
  "白粉笔在水泥墙绘画",
  "Chalk on concrete"
 ],
 [
  "V196",
  "黄油升至 25°C",
  "Butter at 25°C"
 ]
];
const reel=clips.map(c=>c[0]);
let featured=reel.includes(params.get('clip'))?params.get('clip'):reel[0];
const tip=(el,txt)=>{el.title=txt;el.setAttribute('aria-label',txt)};
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
class Player{
  constructor(host){
    this.el=$(host);
    this.el.className='player';
    this.el.innerHTML=`<div class="screens">
        <div class="screen draft"><video muted playsinline preload="metadata" disablepictureinpicture></video><span class="label">${icon('draft')}<span></span></span></div>
        <div class="screen render"><video muted playsinline preload="metadata" disablepictureinpicture></video><span class="label">${icon('video')}<span></span></span></div>
        <div class="wipe-control"><input type="range" min="1" max="99" value="50"><span class="wipe-line"><b>${icon('handle')}</b></span></div>
        <button class="videoerror" hidden></button>
      </div>
      <div class="controls">
        <button class="iconbtn prev">${icon('prev')}</button>
        <button class="play iconbtn"></button>
        <button class="iconbtn next">${icon('next')}</button><div class="time"></div>
        <input class="timeline" type="range" min="0" max="5000" value="0" step="1">
        <button class="speed">1×</button><div class="divider"></div>
        <button class="bare compare"></button>
        <button class="iconbtn solo">${icon('solo')}</button>
        <button class="iconbtn expand">${icon('full')}</button>
      </div>`;
    this.q=q=>this.el.querySelector(q);
    const q=this.q;
    this.d=q('.draft video');this.v=q('.render video');
    this.seek=q('.timeline'); this.msg=q('.videoerror');
    this.mode='pair';this.rate=1;this.playing=false;this.visible=true;
    this.wants=false;this.serial=0;this.frame=0;this.time=0;this.drag=false;
    this.seek.addEventListener('input',()=>{this.jump(Number(this.seek.value)/1000)});
    this.seek.onpointerdown=()=>{this.drag=true;this.halt()};
    const release=()=>{if(this.drag){this.drag=false;this.resume()}};
    window.addEventListener('pointerup',release);window.addEventListener('pointercancel',release);
    this.seek.addEventListener('keydown',e=>{
      if(['ArrowLeft','ArrowRight'].includes(e.key)){
        e.stopPropagation(); e.preventDefault();this.jump(this.time+(e.key==='ArrowLeft'?-1:1)/24);
      }
    });
    q('.wipe-control input').oninput=e=>this.el.style.setProperty('--mix',e.target.value+'%');
    q('.screens').onclick=e=>{if(!e.target.closest('button,.wipe-control'))this.toggle()};
    q('.prev').onclick=()=>step(-1);
    q('.next').onclick=()=>step(1);
    q('.play').onclick=()=>this.toggle();
    q('.speed').onclick=()=>{
      this.rate=this.rate===1?.5:this.rate===.5?.25:this.rate===.25?1.5:1;
      this.d.playbackRate=this.v.playbackRate=this.rate;q('.speed').textContent=this.rate+'×';strip?.playback();
    };
    q('.compare').onclick=()=>this.setMode(this.mode==='wipe'?'pair':'wipe');
    q('.solo').onclick=()=>this.setMode(this.mode==='single'?'pair':'single');
    q('.expand').onclick=()=>this.expand();
    this.msg.onclick=()=>this.load(this.id,true);
    this.v.onloadedmetadata=()=>this.paint();
    for(const video of [this.d,this.v]){
      video.muted=true;
      video.onerror=()=>{if(video.getAttribute('src')&&this.id&&!(video===this.d&&this.mode==='single'))this.error()};
      video.onended=()=>{if(this.playing&&this.v.currentTime>=this.length()-.06)this.restart()};
    }
    document.addEventListener('fullscreenchange',()=>this.localize());
    document.addEventListener('visibilitychange',()=>this.resume());
    this.localize();
  }
  length(){return this.mode==='single'&&Number.isFinite(this.v.duration)&&this.v.duration>0?this.v.duration:5}
  localize(){
    const q=this.q;
    q('.draft .label span').textContent=t('二维草稿','2D sketch');q('.render .label span').textContent=t('生成视频','Generated video');
    const clip=clips.find(c=>c[0]===this.id);
    if(clip){
      const title=clip[en?2:1];
      this.d.setAttribute('aria-label',title+' · '+q('.draft .label span').textContent);
      this.v.setAttribute('aria-label',title+' · '+q('.render .label span').textContent);
    }
    const wipe=this.mode==='wipe',solo=this.mode==='single';
    const name=wipe?t('并排对比','Side by side'):t('滑动对比','Compare');
    q('.compare').innerHTML=icon(wipe?'pair':'mix')+'<span>'+name+'</span>';
    tip(q('.compare'),name);
    tip(q('.solo'),solo?t('返回双屏','Back to pair'):t('只看完整成片','Full video only'));
    q('.solo').innerHTML=icon(solo?'pair':'solo');
    tip(q('.prev'),t('上一条','Previous video'));tip(q('.next'),t('下一条','Next video'));
    tip(q('.speed'),t('播放速度','Playback speed'));
    tip(this.seek,t('同步进度','Timeline'));
    tip(q('.wipe-control input'),t('拖动分界线','Comparison divider'));
    const big=document.fullscreenElement===this.el||this.el.classList.contains('enlarged');
    tip(q('.expand'),big?t('退出全屏','Exit fullscreen'):t('全屏播放','Fullscreen'));
    q('.expand').innerHTML=icon(big?'shrink':'full');
    this.msg.textContent=t('视频未能载入，点击重试','Unable to load video. Retry');
    this.button();
  }
  async expand(){
    if(document.fullscreenElement)await document.exitFullscreen().catch(()=>{});
    else if(this.el.classList.contains('enlarged'))this.el.classList.remove('enlarged');
    else try{await this.el.requestFullscreen()}catch{this.el.classList.add('enlarged')}
    this.localize();
  }
  setMode(mode){
    this.mode=mode;
    this.el.classList.toggle('single',mode==='single');
    this.el.classList.toggle('wipe',mode==='wipe');
    this.halt();this.jump(Math.min(this.time,this.length()-.045));this.localize();this.resume();
  }
  load(id,auto){
    this.halt();this.id=id;this.msg.hidden=true;this.time=0;this.wants=auto;this.drag=false;
    for(const [el,suffix,path] of [[this.d,'d','drafts'],[this.v,'v','videos']]){
      el.poster='frames/'+id+suffix+'.webp';el.src=path+'/'+id+'.mp4';el.muted=true;el.playbackRate=this.rate;
    }
    this.localize();this.paint();this.resume();
  }
  error(){this.wants=false;this.halt();this.msg.hidden=false}
  button(){
    strip?.playback();
    const b=this.q('.play');
    b.innerHTML=icon(this.playing?'pause':'play');
    tip(b,this.playing?t('暂停','Pause'):t('播放','Play'));
  }
  halt(){
    this.serial++;this.d.pause();this.v.pause();this.playing=false;
    cancelAnimationFrame(this.frame);this.button();
  }
  async resume(){
    if(!this.wants||!this.id||!this.visible||document.hidden||this.drag){this.halt();return}
    if(this.playing)return;
    const n=++this.serial;this.playing=true;this.button();
    const videos=this.mode==='single'?[this.v]:[this.v,this.d];
    try{
      await Promise.all(videos.map(v=>v.readyState>=2?Promise.resolve():new Promise((resolve,reject)=>{
        const finish=()=>{clean();resolve()},fail=()=>{clean();reject(new Error('load'))};
        const clean=()=>{v.removeEventListener('canplay',finish);v.removeEventListener('error',fail);v.removeEventListener('abort',finish)};
        v.addEventListener('canplay',finish);v.addEventListener('error',fail);v.addEventListener('abort',finish);
        v.preload='auto';
      })));
      if(n!==this.serial)return;
      if(this.v.currentTime>=this.length()-.02)this.jump(0);
      await Promise.all(videos.map(v=>v.play()));
      if(n!==this.serial)return;
      this.track();
    }catch(err){
      if(n!==this.serial)return;
      this.wants=false;this.halt();if(!['AbortError','NotAllowedError'].includes(err.name))this.error();
    }
  }
  toggle(){
    if(!this.msg.hidden){this.load(this.id,true);return}
    this.wants=!this.playing;this.resume();
  }
  jump(sec){
    this.time=Math.max(0,Math.min(this.length()-.001,sec));
    if(this.v.readyState)this.v.currentTime=this.time;
    if(this.d.readyState&&this.mode!=='single')this.d.currentTime=Math.min(4.999,this.time);
    this.paint();
  }
  paint(){
    const dur=this.length();
    strip?.sync(this.time,dur);
    this.seek.max=Math.round(dur*1000);this.seek.value=Math.round(1000*this.time);
    this.seek.style.setProperty('--at',(100*this.time/dur).toFixed(2)+'%');
    const label=`0:0${this.time.toFixed(1)}<span> / 0:0${dur.toFixed(1)}</span>`;
    if(this.lastLabel!==label){this.q('.time').innerHTML=label;this.lastLabel=label}
  }
  restart(){
    // A direct link repeats its example until the viewer chooses another clip.
    if(params.get('clip')!==this.id)return step(1);
    this.halt();this.jump(0);this.resume();
  }
  track(){
    if(!this.playing)return;
    this.time=this.v.currentTime;
    if(this.time>=this.length()-.012||this.v.ended){this.restart();return}
    if(this.mode!=='single'&&!this.d.seeking&&!this.v.seeking&&Math.abs(this.d.currentTime-this.time)>.065)this.d.currentTime=this.time;
    this.paint();this.frame=requestAnimationFrame(()=>this.track());
  }
}

let strip=null;
const show=new Player('#show-player');
function step(offset){
  const i=(reel.indexOf(featured)+offset+reel.length)%reel.length;
  showCase(reel[i],true);
}
new IntersectionObserver(([e])=>{
  show.visible=e.isIntersecting;
  show.resume();
},{threshold:.01}).observe($('#demo'));
// Each clip gets one physical slot. Only wrap a slot when it is well outside the viewport.
const mod=(n,m)=>(n%m+m)%m;
const circular=n=>mod(n+reel.length/2,reel.length)-reel.length/2;
class FilmStrip{
  constructor(el){
    this.el=el;this.phase=0;this.pitch=1;
    this.inView=true;this.drag=null;this.skipClick=false;this.shift=0;
    this.slots=clips.map(([id],index)=>{
      const b=document.createElement('button');
      b.type='button';b.className='shot';b.dataset.id=id;
      b.innerHTML=`<span class="cover"><video muted loop playsinline preload="none" aria-hidden="true" disablepictureinpicture poster="frames/${id}.webp"></video><span class="shot-name"></span></span>`;
      const v=b.querySelector('video');
      v.muted=true;v.defaultMuted=true;
      b.addEventListener('click',e=>{
        if(this.skipClick&&e.detail){e.preventDefault();return}
        this.select(index);
      });
      this.el.append(b);
      return {b,v,id,index,onScreen:false};
    });
    this.layout();
    new ResizeObserver(()=>this.layout()).observe(el);
    new IntersectionObserver(([entry])=>{
      this.inView=entry.isIntersecting;
      this.playback();
    }).observe(el);
    this.bindDrag();
    document.addEventListener('visibilitychange',()=>this.playback());
    document.addEventListener('fullscreenchange',()=>this.playback());
    el.addEventListener('focusin',e=>{
      const b=e.target.closest('.shot');
      if(!b||!b.matches(':focus-visible'))return;
      const at=reel.indexOf(b.dataset.id);
      if(Math.abs(circular(at+.5-this.phase))*this.pitch>(this.width-this.pitch)/2)this.position(at+.5);
      this.el.scrollLeft=0;
    });
  }
  localize(){
    this.slots.forEach(({b,index})=>{
      const text=clips[index][en?2:1];b.querySelector('.shot-name').textContent=text;
      b.setAttribute('aria-label',text);
    });
    this.el.setAttribute('aria-label',t('循环播放的演示胶片','Looping video reel'));
  }
  layout(){
    const w=this.el.clientWidth;if(!w)return;
    this.width=w;
    // Integer hole spacing keeps both rows of perforations in register at every join.
    const desired=Math.max(162,w/8,Math.min(288,80+w*.124));
    const period=w<621?16:w<1060?18:20;
    const holes=Math.round(desired/period);
    this.pitch=holes*period;
    this.el.style.setProperty('--pitch',this.pitch+'px');
    this.el.style.setProperty('--holes',holes);
    this.position(this.phase);
  }
  position(phase){
    this.phase=phase;
    for(const slot of this.slots){
      // The leading edge of the current clip passes the middle at t=0.
      const x=(circular(slot.index+.5-phase)-.5)*this.pitch;
      slot.b.style.transform='translate3d('+x.toFixed(3)+'px,0,0)';
      const visible=x+this.pitch> -this.width/2-12&&x<this.width/2+12;
      if(visible!==slot.onScreen){slot.onScreen=visible;this.playSlot(slot)}
    }
  }
  playSlot(slot){
    const v=slot.v;
    const run=slot.onScreen&&this.inView&&!document.hidden&&!document.fullscreenElement&&show.wants&&show.visible&&!show.drag&&!this.drag?.moving;
    if(!run){if(!v.paused)v.pause();return}
    if(!v.getAttribute('src'))v.src='videos/'+slot.id+'.mp4';
    v.playbackRate=show.rate;
    if(v.paused)v.play().catch(()=>{});
  }
  playback(){this.slots.forEach(s=>this.playSlot(s))}
  sync(time,dur){
    if(this.drag?.moving)return;
    const delta=(performance.now()-this.start)/360;
    const extra=this.shift&&delta<1?this.shift*(1-delta)**3:0;
    const fraction=Math.min(1,time/dur);
    this.position(reel.indexOf(featured)+fraction+extra);
  }
  change(id){
    const index=reel.indexOf(id);
    this.shift=reduced?0:circular(this.phase-index);
    if(Math.abs(this.shift)<.025)this.shift=0;
    this.start=performance.now();
    for(const {b,index:i} of this.slots){
      b.classList.toggle('on',i===index);b.setAttribute('aria-pressed',String(i===index));
      b.tabIndex=i===index?0:-1;
    }
    const v=this.slots[index].v;
    if(v.readyState>=2)v.currentTime=0;
  }
  select(index){
    showCase(reel[mod(index,reel.length)],true);
    const view=show.el.getBoundingClientRect();
    if(view.top<$('#topbar').getBoundingClientRect().bottom-1||view.bottom>innerHeight)
      show.el.scrollIntoView({block:'start',behavior:reduced?'instant':'smooth'});
  }
  bindDrag(){
    this.el.onpointerdown=e=>{
      if(!e.isPrimary||e.button!==0)return;
      this.skipClick=false;
      this.drag={id:e.pointerId,x:e.clientX,y:e.clientY,phase:this.phase,moving:false};
    };
    this.el.onpointermove=e=>{
      const a=this.drag;if(!a||a.id!==e.pointerId)return;
      const dx=e.clientX-a.x,dy=e.clientY-a.y;
      if(!a.moving){
        if(Math.abs(dy)>Math.abs(dx)&&Math.abs(dy)>6){this.drag=null;return}
        if(Math.abs(dx)<7)return;
        a.moving=true;this.skipClick=true;
        this.el.setPointerCapture(e.pointerId);this.el.classList.add('dragging');
        show.halt();
      }
      this.position(a.phase-dx/this.pitch);
    };
    const done=e=>{
      const a=this.drag;if(!a||a.id!==e.pointerId)return;
      this.drag=null;this.el.classList.remove('dragging');
      if(a.moving){
        if(e.type==='pointercancel'){this.position(a.phase);show.resume()}
        else this.select(Math.round(this.phase));
      }
    };
    window.addEventListener('pointerup',done);window.addEventListener('pointercancel',done);
  }
}
strip=new FilmStrip($('#film'));
function showCase(id,autoplay){
  if(params.has('clip')&&params.get('clip')!==id)setOptions({clip:null},'#demo');
  strip.change(id);featured=id;show.load(id,autoplay);
}

document.addEventListener('keydown',e=>{
  if(document.querySelector('dialog[open]')||e.target.closest('#results,#figures'))return;
  if(e.altKey||e.ctrlKey||e.metaKey||e.target.matches('input,select,textarea'))return;
  if(e.key==='Escape'&&show.el.classList.contains('enlarged')){e.preventDefault();show.expand();return}
  if(!show.visible)return;
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
    e.preventDefault();step(e.key==='ArrowRight'?1:-1);
    if(e.target.closest('.shot'))$('.shot.on').focus({preventScroll:true});
  }
  if(e.code==='Space'&&!e.target.closest('button,a,summary')){e.preventDefault();show.toggle()}
});
const menu=$('#menu'),nav=$('#nav');
function togglemenu(visible){
  nav.classList.toggle('revealed',visible);menu.setAttribute('aria-expanded',visible);menu.innerHTML=icon(visible?'close':'menu');
}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&nav.classList.contains('revealed')){togglemenu(false);menu.focus()}});
menu.onclick=()=>togglemenu(!nav.classList.contains('revealed'));
document.addEventListener('click',e=>{if(!e.composedPath().includes(menu)&&nav.classList.contains('revealed'))togglemenu(false)});
const navlinks=$$('#nav a'),sections=navlinks.map(l=>$(l.hash));
function highlight(){
  // Use the center of the visible content even when a shorter chart changes the scroll position.
  const midpoint=($('#topbar').getBoundingClientRect().bottom+innerHeight)/2;
  let i=sections.reduce((k,s,j)=>s.getBoundingClientRect().top<=midpoint?j:k,0);
  if(innerHeight+scrollY>=document.documentElement.scrollHeight-3)i=sections.length-1;
  navlinks.forEach((a,j)=>a.classList.toggle('current',j===i));
  // A named destination must survive layout shifts and scrolling during navigation.
  const target=location.hash||navlinks[i].hash;
  if(languageLink.hash!==target)languageLink.hash=target;
}
window.addEventListener('hashchange',highlight);
window.addEventListener('scroll',highlight,{passive:true});
window.addEventListener('resize',highlight);
window.addEventListener('load',highlight);
strip.localize();showCase(featured,!reduced);highlight();
