// Plays the film. It is stored as short MP4 parts in a few picture sizes (listed in film/film.json);
// this picks a size the device can decode, and feeds the parts to the video as they are needed.
{
const $=s=>document.querySelector(s),screen_=$('#screen'),loop=$('#loop'),cover=$('#cover'),movie=$('#movie'),size=$('#size'),say=$('#film-say');
const MS=self.ManagedMediaSource||self.MediaSource,wait=ms=>new Promise(r=>setTimeout(r,ms));
const glows=matchMedia('(video-dynamic-range: high)').matches||matchMedia('(dynamic-range: high)').matches;                  // a screen that can go brighter than white
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches,thrifty=!!navigator.connection?.saveData;
let film=null,sizes=[],skip=0,job=0,now=null;                 // skip: how many of the heavier sizes the automatic choice has given up on
let line=/2g|3g/.test(navigator.connection?.effectiveType)?2:99;                                                         // megabits a second: a guess until the opening part has been fetched
const warm=new Map();                                         // the opening part, fetched before anyone presses play
const url=(s,i)=>s.files?s.files[i]:`film/${s.id}-${String(i).padStart(2,'0')}.mp4`;                                      // most sizes are uploads (files), one lies beside this page
const reach=async u=>{const c=new AbortController();try{return(await fetch(u,{signal:c.signal})).ok}catch{return false}finally{c.abort()}};

const listed=fetch('film/film.json').then(r=>r.json()).then(async f=>{
  const upload=f.sizes.find(s=>s.files),stored=!!upload&&await reach(upload.files[0]),ok=[];                               // not every viewer may read the uploads
  for(const s of f.sizes){
    if(!MS||!MS.isTypeSupported(s.type)||(s.hdr&&!glows)||(s.files&&!stored))continue;
    let easy=true;const v={contentType:s.video,width:s.w,height:s.h,bitrate:s.rate,framerate:60};if(s.hdr)Object.assign(v,{hdrMetadataType:'smpteSt2086',colorGamut:'rec2020',transferFunction:'pq'});
    try{const r=await navigator.mediaCapabilities.decodingInfo({type:'media-source',video:v});if(!r.supported)continue;easy=r.smooth&&(r.powerEfficient||s.h<1080)}catch{if(s.hdr)continue}
    const same=ok.findIndex(x=>x.name===s.name);              // two kinds of 4K are on offer; keep the one this device plays more easily
    if(same<0)ok.push({...s,easy});else if(easy&&!ok[same].easy)ok[same]={...s,easy};
  }
  if(ok.length)ok.push({name:'540p',w:960,h:540,rate:1.5e6,easy:true,whole:true});else size.closest('label').remove();     // the one small file, for a slow line
  for(const s of ok){const o=document.createElement('option');o.value=s.name;o.textContent=s.name;size.append(o)}
  sizes=ok;film=f;
});
listed.then(async()=>{                                        // once the picture behind the title is in, fetch the opening too; if it comes too slowly for that size, the next one's
  for(let n=0;n<30&&!loop.hidden&&loop.src&&!(loop.buffered.length&&loop.buffered.end(0)>loop.duration-.3);n++)await wait(250);
  for(let s;!movie.src&&!thrifty&&(s=best())&&!s.whole&&!warm.has(url(s,0));){const w=early(url(s,0));warm.set(url(s,0),w);await w.end}
}).catch(()=>{});

async function* read(u,signal){                               // a file, piece by piece
  const r=await fetch(u,{signal});if(!r.ok)throw Error(u+': '+r.status);
  if(!r.body){yield new Uint8Array(await r.arrayBuffer());return}
  const rd=r.body.getReader();try{for(;;){const {done,value}=await rd.read();if(done)return;yield value}}finally{rd.cancel().catch(()=>{})}
}
function early(u){                                            // the same, begun before it is wanted; it also shows how fast the line is
  const w={got:[],over:false,bad:false,tell:()=>{}},at=[];let n=0;
  w.end=(async()=>{for await(const v of read(u)){w.got.push(v);at.push([performance.now(),n+=v.length]);w.tell()}
    const a=at.find(x=>x[1]>n/3),z=at[at.length-1];if(z[0]>a[0])line=(z[1]-a[1])*8/(z[0]-a[0])/1e3;                        // leaving out the first third, when a connection is still gathering speed
  })().catch(()=>w.bad=true).then(()=>{w.over=true;w.tell()});
  return w;
}
async function* kept(w,signal){                               // what early() has so far, then the rest as it comes
  for(let k=0;;){while(k<w.got.length)yield w.got[k++];signal.throwIfAborted();if(w.bad)throw Error('the opening');if(w.over)return;
    await new Promise(r=>{w.tell=r;signal.addEventListener('abort',r,{once:true})})}
}

function best(){                                              // the largest picture that is easy to decode, fits the screen and suits the line
  const want=size.value&&sizes.find(s=>s.name===size.value);if(want)return want;
  const px=Math.max(screen.width,screen.height)*Math.min(3,devicePixelRatio||1),most=Math.min(line/1.15,thrifty?4:99)*1e6;
  const left=sizes.slice(skip),fit=left.filter(s=>s.easy&&s.w*3<=px*4&&s.rate<most);
  return fit[0]||left.filter(s=>s.easy).pop()||left[left.length-1];
}
const covered=(a,b)=>{const r=movie.buffered;for(let i=0;i<r.length;i++)if(r.start(i)<=a+.12&&r.end(i)>=b-.12)return true;return false};
const idle=t=>t.updating?new Promise((ok,no)=>{t.addEventListener('updateend',ok,{once:true});t.addEventListener('error',no,{once:true})}):Promise.resolve();
const name=s=>size.options[0].textContent=size.value?'Automatic':'Auto: '+s;                                              // say which size was picked

async function stream(s,at){
  const my=++job,ms=new MS(),src=URL.createObjectURL(ms),opened=new Promise(r=>ms.addEventListener('sourceopen',r,{once:true}));
  now=s;name(s.name);movie.disableRemotePlayback=true;movie.src=src;await opened;URL.revokeObjectURL(src);if(my!==job)return;
  const sb=ms.addSourceBuffer(s.type);ms.duration=film.length;if(at)movie.currentTime=at;
  const n=s.parts.length,from=i=>i<n?s.parts[i]:film.length;let wake=()=>{},load=null,tries=0;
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
      const u=url(s,i),w=warm.get(u),stop=load.stop.signal;let held=[],k=0;
      const pass=async()=>{const all=new Uint8Array(k);let o=0;for(const h of held){all.set(h,o);o+=h.length}held=[];k=0;await put(all)};
      for await(const v of w&&!w.bad?kept(w,stop):read(u,stop)){held.push(v);k+=v.length;if(k>400000)await pass();if(my!==job)return}
      if(k)await pass();tries=0;
    }catch(e){
      if(my!==job)return;
      if(e.name!=='AbortError'){if(++tries>4)throw e;await wait(600*tries)}
      await idle(sb);if(ms.readyState==='open')sb.abort();
    }
    load=null;
  }
}
function whole(at){job++;now=null;name('540p');movie.src=film?.small||'film/small.mp4';if(at)movie.addEventListener('loadedmetadata',()=>movie.currentTime=at,{once:true})}   // no streaming here: one small file instead
let from_=0,moved=0,going=false;                                     // where the last open() started, and whether the viewer wants it to run (a failing video says it is paused)
movie.addEventListener('play',()=>going=true);movie.addEventListener('pause',()=>{if(!movie.error)going=false});
function drop(s){                                             // this size will not play here after all: carry on with the next one
  const k=sizes.indexOf(s);if(now!==s||k<0)return;const t=movie.currentTime||from_,p=going;sizes.splice(k,1);if(k<skip)skip--;[...size.options].find(o=>o.value===s.name)?.remove();
  sizes.length?open(t):whole(t);if(p)movie.play().catch(()=>{});
}
function open(at){const s=best();from_=at;moved=performance.now();if(s&&!s.whole)stream(s,at).catch(()=>drop(s));else whole(at)}
movie.addEventListener('error',()=>{if(now)drop(now)});
function play(at=0){                                          // always called from a click, so the sound is allowed
  loop.pause();loop.hidden=cover.hidden=true;movie.hidden=false;screen_.classList.add('on');self.toy?.pause?.();say.textContent='';
  if(!movie.src){open(at);if(!film)listed.then(()=>{const s=best();if(s&&!s.whole){open(movie.currentTime||at);movie.play().catch(()=>{})}}).catch(()=>{})}else movie.currentTime=at;
  movie.play().catch(()=>{});
}
cover.onclick=$('#play').onclick=()=>play(0);
for(const b of document.querySelectorAll('[data-at]'))b.onclick=()=>{play(+b.dataset.at);screen_.scrollIntoView({behavior:calm?'auto':'smooth',block:'start'})};
// captions, for watching without sound: from, to, words
const captions=movie.addTextTrack('captions','English','en');
for(const [a,b,t] of [
  [1,4.9,'My favorite game has no players.'],[5.2,6.9,'You make the first move.'],[7.5,10.2,'After that, it plays itself.'],
  [10.45,14.4,'Every square looks at its eight neighbors.'],[14.7,17.1,'With two or three, it lives.'],[17.3,20.5,'With exactly three, it’s born.'],[20.95,24.7,'With anything else, it dies.'],[24.95,26.8,'That’s the whole game.'],
  [31.1,36,'Now, lift every turn up as it ends,'],[37.7,40,'and play the next one underneath.'],
  [51.7,57.6,'Five squares. 1,103 turns.'],[59.65,61.8,'Nobody designed this.'],
  [64.3,69.3,'Begin with symmetry, and it never breaks.'],[70.5,71.7,'Look up.'],[72,74.7,'The spire is the first move.'],[75.2,78,'The floor is now.'],
  [87.85,91.9,'Change the first move, and you get a different cathedral.'],[94.3,96.2,'Some die young.'],[99.5,101.7,'One becomes a pyramid.'],[109.8,111.9,'And some of them can count.'],
  [115.3,117.4,'This one knows the primes.'],[118.4,120.9,'Every number launches a ship.'],[121.05,123.6,'Its factors shoot it down.'],[123.85,127,'The ones still flying are prime.'],
  [127.65,131.4,'Anything a computer can do, this board can do,'],[133.5,136.3,'including me, in principle,'],[137.7,141.2,'including the game itself.'],
  [145.3,147.5,'Every light down there is a machine'],[147.6,151,'following the same rules as the squares it’s made of.'],[158.4,160.4,'And it just made a move.'],[161.1,164.4,'So, whose move was that?']
])captions.addCue(new VTTCue(a,b,t));
size.onchange=()=>{if(!movie.src)return;const t=movie.currentTime,p=going;open(t);if(p)movie.play().catch(()=>{})};
let slow=0,stalls=0;
function lighter(){                                           // the line cannot keep up: go on with a size that asks clearly less of it, unless the viewer chose this one
  if(!now||size.value)return;const c=sizes.indexOf(now),k=sizes.findIndex((s,i)=>i>c&&s.easy&&s.rate<now.rate*.8);if(k<0)return;
  skip=k;stalls=0;open(movie.currentTime);movie.play().catch(()=>{});
}
movie.addEventListener('seeking',()=>moved=performance.now());
movie.addEventListener('waiting',()=>{clearTimeout(slow);slow=setTimeout(()=>{say.textContent='Loading';      // a jump may take a moment; three stops in mid-film, or a long one, are too many
  if(performance.now()-moved>5000&&++stalls>2)lighter();else slow=setTimeout(lighter,6000)},700)});
for(const e of['playing','pause','seeked'])movie.addEventListener(e,()=>{clearTimeout(slow);say.textContent=''});
movie.addEventListener('ended',()=>{movie.currentTime=0;movie.play().catch(()=>{})});   // the last picture is the first one, so it can go round
if(!calm&&!thrifty){loop.src='film/loop.mp4';loop.play().catch(()=>{});new IntersectionObserver(([e])=>{if(loop.hidden)return;e.isIntersecting?loop.play().catch(()=>{}):loop.pause()}).observe(loop)}
self.player={play,get size(){return now?.name},movie};
}
