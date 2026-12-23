// Plays the film. It is stored as short MP4 parts in a few picture sizes (listed in film/film.json);
// this picks a size the device can decode, and feeds the parts to the video as they are needed.
{
const $=s=>document.querySelector(s),screen_=$('#screen'),loop=$('#loop'),cover=$('#cover'),movie=$('#movie'),size=$('#size'),say=$('#film-say');
const MS=self.ManagedMediaSource||self.MediaSource,wait=ms=>new Promise(r=>setTimeout(r,ms));
const glows=matchMedia('(video-dynamic-range: high)').matches||matchMedia('(dynamic-range: high)').matches;                  // a screen that can go brighter than white
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches,thrifty=!!navigator.connection?.saveData;
let film=null,sizes=[],job=0,stalls=0,now=null;
const warm=new Map();                                         // the opening part, fetched before anyone presses play

const listed=fetch('film/film.json').then(r=>r.json()).then(async f=>{
  film=f;
  for(const s of f.sizes){
    if(!MS||!MS.isTypeSupported(s.type)||(s.hdr&&!glows))continue;
    let easy=true;const v={contentType:s.video,width:s.w,height:s.h,bitrate:s.rate,framerate:60};if(s.hdr)Object.assign(v,{hdrMetadataType:'smpteSt2086',colorGamut:'rec2020',transferFunction:'pq'});
    try{const r=await navigator.mediaCapabilities.decodingInfo({type:'media-source',video:v});if(!r.supported)continue;easy=r.smooth&&(r.powerEfficient||s.h<1080)}catch{if(s.hdr)continue}
    const same=sizes.findIndex(x=>x.name===s.name);           // two kinds of 4K are on offer; keep the one this device plays more easily
    if(same<0)sizes.push({...s,easy});else if(easy&&!sizes[same].easy)sizes[same]={...s,easy};
  }
  for(const s of sizes){const o=document.createElement('option');o.value=s.name;o.textContent=s.name;size.append(o)}
  if(!sizes.length)size.closest('label').remove();
  const s=best();if(s&&!thrifty)setTimeout(()=>warm.has(url(s,0))||warm.set(url(s,0),fetch(url(s,0)).then(r=>r.arrayBuffer()).catch(()=>null)),1500);
}).catch(()=>{});

const url=(s,i)=>`film/${s.id}-${String(i).padStart(2,'0')}.mp4`;
function best(){                                              // the largest picture that is easy to decode, fits the screen and suits the line
  const want=size.value&&sizes.find(s=>s.name===size.value);if(want)return want;
  const px=Math.max(screen.width,screen.height)*Math.min(3,devicePixelRatio||1),line=navigator.connection?.downlink||99;
  const fit=sizes.filter(s=>s.easy&&s.w*3<=px*4&&(line>=9.5||s.rate<line*7e5));
  return fit[0]||sizes.filter(s=>s.easy).pop()||sizes[sizes.length-1];
}
const covered=(a,b)=>{const r=movie.buffered;for(let i=0;i<r.length;i++)if(r.start(i)<=a+.12&&r.end(i)>=b-.12)return true;return false};
const idle=t=>t.updating?new Promise((ok,no)=>{t.addEventListener('updateend',ok,{once:true});t.addEventListener('error',no,{once:true})}):Promise.resolve();

async function stream(s,at){
  const my=++job,ms=new MS(),src=URL.createObjectURL(ms),opened=new Promise(r=>ms.addEventListener('sourceopen',r,{once:true}));
  now=s;movie.disableRemotePlayback=true;movie.src=src;await opened;URL.revokeObjectURL(src);if(my!==job)return;
  const sb=ms.addSourceBuffer(s.type);ms.duration=film.length;if(at)movie.currentTime=at;
  const n=s.parts.length,from=i=>i<n?s.parts[i]:film.length;let wake=()=>{},load=null;
  const stir=()=>{if(my!==job)return;wake();if(load&&movie.seeking&&!(movie.currentTime>=from(load.i-1)-1&&movie.currentTime<from(load.i+1)))load.stop.abort()};
  for(const e of['seeking','timeupdate','play'])movie.addEventListener(e,stir);
  const put=async data=>{for(;;){await idle(sb);try{sb.appendBuffer(data);await idle(sb);return}catch(e){
    if(e.name!=='QuotaExceededError')throw e;                 // full: let go of what has been seen, then try again
    const t=movie.currentTime;await idle(sb);if(movie.buffered.length&&movie.buffered.start(0)<t-12){sb.remove(0,t-10);await idle(sb)}else await wait(1500);if(my!==job)return}}};
  while(my===job){
    const t=movie.currentTime;let i=0;while(i<n-1&&from(i+1)<=t+.05)i++;
    while(i<n&&covered(from(i),from(i+1)))i++;
    if(i>=n){await idle(sb);if(ms.readyState==='open')ms.endOfStream()}
    if(i>=n||from(i)>t+45){await Promise.race([new Promise(r=>wake=r),wait(1000)]);continue}
    load={i,stop:new AbortController()};
    try{
      const kept=await warm.get(url(s,i));
      if(kept){await put(kept)}
      else{
        const r=await fetch(url(s,i),{signal:load.stop.signal});if(!r.ok)throw Error('part '+i+': '+r.status);
        if(r.body){const rd=r.body.getReader();let held=[],k=0;
          for(;;){const {done,value}=await rd.read();if(value){held.push(value);k+=value.length}
            if(k>(done?0:400000)){const all=new Uint8Array(k);let o=0;for(const h of held){all.set(h,o);o+=h.length}held=[];k=0;await put(all)}
            if(done||my!==job)break}
        }else await put(await r.arrayBuffer());
      }
    }catch(e){
      if(my!==job)return;
      if(e.name==='AbortError'){await idle(sb);if(ms.readyState==='open')sb.abort()}
      else{if((load.tries=(stream.tries=(stream.tries||0)+1))>4)throw e;await wait(600*stream.tries);await idle(sb);if(ms.readyState==='open')sb.abort()}
    }
    load=null;
  }
}
function whole(at){job++;now=null;movie.src=film?.small||'film/small.mp4';if(at)movie.addEventListener('loadedmetadata',()=>movie.currentTime=at,{once:true})}   // no streaming here: one small file instead
let from_=0,going=false;                                       // where the last open() started, and whether the viewer wants it to run (a failing video says it is paused)
movie.addEventListener('play',()=>going=true);movie.addEventListener('pause',()=>{if(!movie.error)going=false});
function drop(s){                                             // this size will not play here after all: carry on with the next one
  const k=sizes.indexOf(s);if(now!==s||k<0)return;const t=movie.currentTime||from_,p=going;sizes.splice(k,1);[...size.options].find(o=>o.value===s.name)?.remove();
  sizes.length?open(t):whole(t);if(p)movie.play().catch(()=>{});
}
function open(at){const s=best();from_=at;if(s)stream(s,at).catch(()=>drop(s));else whole(at)}
movie.addEventListener('error',()=>{if(now)drop(now)});
function play(at=0){                                          // always called from a click, so the sound is allowed
  loop.pause();loop.hidden=cover.hidden=true;movie.hidden=false;screen_.classList.add('on');self.toy?.pause?.();say.textContent='';
  if(!movie.src){open(at);if(!film)listed.then(()=>{open(at);movie.play().catch(()=>{})})}else movie.currentTime=at;
  movie.play().catch(()=>{});
}
cover.onclick=$('#play').onclick=()=>play(0);
for(const b of document.querySelectorAll('[data-at]'))b.onclick=()=>{play(+b.dataset.at);screen_.scrollIntoView({behavior:calm?'auto':'smooth',block:'start'})};
size.onchange=()=>{if(!movie.src)return;const t=movie.currentTime,p=going;open(t);if(p)movie.play().catch(()=>{})};
let slow=0;
movie.addEventListener('waiting',()=>{clearTimeout(slow);slow=setTimeout(()=>{say.textContent='Loading';if(now&&!size.value&&++stalls>2){const k=sizes.indexOf(now);if(k<sizes.length-1){sizes.splice(0,k+1);stalls=0;open(movie.currentTime);movie.play().catch(()=>{})}}},700)});
for(const e of['playing','pause','seeked'])movie.addEventListener(e,()=>{clearTimeout(slow);say.textContent=''});
movie.addEventListener('ended',()=>{movie.currentTime=0;movie.play().catch(()=>{})});   // the last picture is the first one, so it can go round
if(!calm&&!thrifty){loop.src='film/loop.mp4';loop.play().catch(()=>{});new IntersectionObserver(([e])=>{if(loop.hidden)return;e.isIntersecting?loop.play().catch(()=>{}):loop.pause()}).observe(loop)}
self.player={play,get size(){return now?.name},movie};
}
