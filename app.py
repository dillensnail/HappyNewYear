<!DOCTYPE html>
<html lang="ru"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Новогодний сюрприз</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<link href="https://fonts.googleapis.com/css2?family=Neucha&display=swap" rel="stylesheet">
<style>
:root{--night:#14213f;--cream:#fff5e3;--candle:#f6bd60;--ink:#3a241c;--berry:#a92f35;--pine:#2f5d46}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;padding:14px 14px 150px;overflow-x:hidden;color:var(--cream);font:15px/1.5 Nunito,system-ui,sans-serif;background:linear-gradient(#0d1630,var(--night) 50%,#34508a) fixed}
h1,h2,.letter-text{font-family:Neucha,cursive;font-weight:400}
h1{text-align:center;font-size:32px;margin:4px 70px 10px;line-height:1.1}h2{color:var(--candle);margin:16px 0 8px}
.wrap{max-width:420px;margin:auto;position:relative;z-index:2}
img{-webkit-user-drag:none}
.deco{position:fixed;pointer-events:none;z-index:1}
.holly{top:-10px;left:-10px;width:50px;transform-origin:top left;animation:swing 5s ease-in-out infinite}
.wreath{top:-4px;right:4px;width:60px;transform-origin:top;animation:swing 4s ease-in-out infinite}
.hill{left:-20%;right:-20%;bottom:-70px;height:150px;border-radius:50% 50% 0 0;background:#e9f0fb;z-index:0}
.tree{left:-8px;bottom:36px;width:64px;z-index:0}.snowman{right:6px;bottom:30px;width:50px;transform-origin:bottom;animation:swing 4s ease-in-out infinite;z-index:0}
.sled{bottom:6px;width:130px;left:0;animation:ride 22s linear infinite}
.flyer{top:12%;left:0;width:90px;animation:fly 19s linear infinite;z-index:0}
@keyframes ride{from{transform:translateX(-190px)}to{transform:translateX(110vw)}}
@keyframes fly{0%{transform:translate(110vw,0)}25%{transform:translate(65vw,35px)}50%,100%{transform:translate(-120px,-20px)}}
@keyframes swing{50%{transform:rotate(5deg)}}
@keyframes float{50%{transform:translateY(-10px)}}
@keyframes breathe{50%{transform:scale(1.04,1.02)}}
@keyframes pop{from{opacity:0;transform:translateY(60px) scale(.5)}}
@keyframes fall{to{transform:translate(30px,110vh) rotate(360deg)}}
.flake{position:fixed;top:-12px;border-radius:50%;background:#fff;opacity:.7;pointer-events:none;animation:fall linear infinite}
.tabs{display:flex;gap:8px;margin-bottom:10px}
button{font:700 14px Nunito,sans-serif;border:0;border-radius:99px;padding:10px 16px;cursor:pointer;background:var(--candle);color:var(--ink)}
button:disabled{opacity:.5}
.tabs button{flex:1;background:#ffffff18;color:var(--cream)}.tabs button.active{background:var(--candle);color:var(--ink)}
.panel{display:none}.panel.active{display:block}
.center{text-align:center}
.hero{display:block;margin:0 auto;max-width:78%;max-height:170px;animation:float 3.5s ease-in-out infinite}
.sleep{animation:breathe 3s ease-in-out infinite;transform-origin:bottom}
.envelope{position:relative;display:block;width:min(270px,80%);aspect-ratio:1;margin:-10px auto -20px;padding:0;background:none;border-radius:0}
.envelope img{position:absolute;left:0;top:0;width:100%;transition:transform .35s ease-in}
.envelope .note{left:23.4%;top:35%;width:52.4%;transition:transform 1s cubic-bezier(.3,1.3,.5,1) .75s}
.envelope .flap{transform-origin:50% 34%}.envelope .lid{transform-origin:50% 34%;transform:scaleY(0);transition:transform .35s ease-out .35s}
.envelope .seal{transform-origin:51% 56%;animation:beat 1.6s ease-in-out infinite}
.open .flap{transform:scaleY(0)}.envelope.open .lid{transform:scaleY(1)}.envelope.open .note{transform:translateY(-40%)}.open .seal{animation:none}
@keyframes beat{50%{transform:scale(1.09)}}
.letter,.card{background:var(--cream);color:var(--ink);border-radius:10px;padding:18px;box-shadow:0 12px 30px #0006;margin-bottom:12px}
.letter{position:relative;margin-top:66px;animation:pop .8s cubic-bezier(.2,1.3,.4,1);border:2px dashed #a92f3555;outline:8px solid var(--cream)}
.peek{position:absolute;width:96px;top:-72px;right:4px;animation:float 3s ease-in-out infinite}
.letter-text{font-size:23px;line-height:32px;min-height:128px;white-space:pre-wrap;overflow-wrap:anywhere;margin:12px 0;background:repeating-linear-gradient(transparent 0 31px,#a92f3530 31px 32px)}
.art{width:100%;max-height:340px;object-fit:contain;border-radius:8px;cursor:zoom-in}
textarea,input{width:100%;border:1px solid #3a241c44;border-radius:12px;padding:10px;font:inherit;background:#fffdf8;color:var(--ink);margin-bottom:8px}
.row{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.ghost{background:#3a241c14;font-weight:400}.red{background:var(--berry);color:#fff}.green{background:var(--pine);color:#fff}
#lightbox{display:none;position:fixed;inset:0;z-index:20;background:#0d1630f2;align-items:center;justify-content:center;padding:14px}
#lightbox>*{max-width:100%;max-height:92vh}
.burst{position:fixed;left:calc(50% - 25px);top:55%;width:50px;z-index:15;pointer-events:none;animation:burst 1.8s ease-out forwards}
@keyframes burst{to{transform:translate(var(--x),var(--y)) rotate(var(--r));opacity:0}}
.away{position:fixed;left:30%;top:50%;width:170px;z-index:16;pointer-events:none;animation:away 2.4s ease-in forwards}
@keyframes away{to{transform:translate(80vw,-75vh) scale(.4)}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.flyer,.sled,.flake{display:none}}
[hidden]{display:none!important}
.gift{position:relative;display:block;width:190px;aspect-ratio:736/1080;margin:6px auto;padding:0;background:none;border-radius:0;animation:shake 1.5s ease-in-out infinite}
.gift img{position:absolute;inset:0;width:100%}
@keyframes shake{0%,50%,100%{transform:none}58%,74%{transform:rotate(-7deg)}66%,82%{transform:rotate(7deg) translateY(-6px)}90%{transform:rotate(-3deg)}}
.gift.open{animation:none}.gift.open img:last-child{animation:lidoff 1s ease-in forwards}.gift.open img:first-child{animation:squash .5s}
@keyframes lidoff{25%{transform:translateY(-12%) rotate(-8deg)}to{transform:translate(70%,-90%) rotate(55deg);opacity:0}}
@keyframes squash{40%{transform:scale(1.1,.92)}}
.run{width:250px;animation:arrive 2.2s cubic-bezier(.2,.7,.3,1) both}
@keyframes arrive{from{transform:translateX(-110vw)}70%{transform:translateX(14px) rotate(2deg)}}
#mediaBox{text-align:center}
.frame{position:relative;display:inline-block;max-width:100%;margin-top:22px;border-style:solid;border-width:32px 27px 40px;border-image:var(--frame) 90 75 108 75 round;background:#fff;line-height:0;animation:pop .9s cubic-bezier(.2,1.3,.4,1)}
.frame .art{width:auto;max-width:100%;max-height:52vh;min-width:120px;border-radius:0}
.frame .pin{position:absolute;top:-52px;left:calc(50% - 17px);width:34px}
.deco.sled{bottom:34px}
body,button,input,textarea,small{font-family:Neucha,cursive;letter-spacing:.3px}
body{font-size:18px}button{font-size:18px;font-weight:400;transition:transform .2s}button:not(.gift,.envelope):active{transform:scale(.95)}
h1{font-size:36px}h2{font-size:24px}.letter-text{font-size:23px}
#snow{position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:14}
.holly,.wreath,.snowman{animation:swing 7s ease-in-out infinite}
@keyframes swing{0%,100%{transform:rotate(-2deg)}50%{transform:rotate(2deg)}}
.hero,.peek{animation:float 5s ease-in-out infinite}
.gift{animation:shake 2.4s ease-in-out infinite;transform-origin:50% 95%}
@keyframes shake{0%,45%,90%,100%{transform:none}52%{transform:rotate(-4deg) scale(1.02)}59%{transform:rotate(4deg) translateY(-7px)}66%{transform:rotate(-3deg) translateY(-3px)}73%{transform:rotate(2deg)}81%{transform:rotate(-1deg)}}
.gift.open{filter:drop-shadow(0 0 26px #ffd98a);transition:filter .5s}
.gift.open img:last-child{animation:lidoff 1.1s cubic-bezier(.3,.6,.3,1) forwards}
@keyframes lidoff{20%{transform:translateY(4%)}to{transform:translate(12%,-65%) rotate(18deg);opacity:0}}
.hero.run{animation:arrive 3s cubic-bezier(.16,.8,.3,1) both}
@keyframes arrive{from{transform:translateX(-110vw)}}
.letter,.frame{animation:rise 1.1s cubic-bezier(.16,.9,.3,1) both}.frame{animation-delay:.35s}
@keyframes rise{from{opacity:0;transform:translateY(40px) scale(.92)}}
.spark{position:fixed;left:50%;top:52%;width:9px;height:9px;background:#ffe3a3;clip-path:polygon(50% 0,62% 38%,100% 50%,62% 62%,50% 100%,38% 62%,0 50%,38% 38%);z-index:15;pointer-events:none;opacity:0;animation:spark 1.5s ease-out forwards}
@keyframes spark{15%{opacity:1}to{transform:translate(var(--x),var(--y)) scale(.3) rotate(120deg);opacity:0}}
.away{animation:away 2.8s cubic-bezier(.5,0,.7,.6) forwards}
@keyframes away{30%{transform:translate(-20px,20px) rotate(-8deg)}to{transform:translate(85vw,-80vh) rotate(18deg) scale(.35);opacity:.3}}
.deco.sled{width:160px;bottom:22px;left:0;z-index:1;animation:ride 14s linear -5s infinite}
@keyframes ride{from{transform:translateX(-180px)}to{transform:translateX(105vw)}}
@media(prefers-reduced-motion:reduce){.deco.sled{display:block;left:30%}}
</style></head><body>
<img class="deco holly" data-a="holly" alt=""><img class="deco wreath" data-a="wreath" alt="">
<div class="deco hill"></div>
<img class="deco tree" data-a="tree" alt=""><img class="deco snowman" data-a="snowman" alt=""><img class="deco sled" data-a="sled" alt="">
<div id="lightbox" onclick="this.style.display='none';this.innerHTML=''"></div>
<div class="wrap">
<h1>Новогодняя почта</h1>
<div class="tabs"><button class="active" data-tab="userTab">Сюрприз</button><button id="adminTabBtn" data-tab="adminTab" style="display:none">Создатель</button></div>
<div id="userTab" class="panel active">
 <div id="stateCard" class="center"><img id="stateArt" class="hero" alt=""><p id="stateText"></p><button id="retryBtn">Обновить</button></div>
 <div id="unpackCard" class="center" hidden>
  <img id="courier" class="hero" alt="">
  <button class="envelope" id="envelope" aria-label="Открыть конверт"><img class="" data-a="envBack" alt=""><img class="lid" data-a="envLid" alt=""><img class="note" data-a="envNote" alt=""><img class="" data-a="envFront" alt=""><img class="flap" data-a="envFlap" alt=""><img class="seal" data-a="envSeal" alt=""></button>
  <button class="gift" id="gift" aria-label="Открыть подарок" hidden><img data-a="giftBox" alt=""><img data-a="giftLid" alt=""></button>
  <p><span id="hint"></span></p>
 </div>
 <div class="letter" id="surpriseCard" hidden>
  <img id="peek" class="peek" alt="">
  <div id="mediaBox"></div>
  <p class="letter-text" id="surpriseText" title="Нажми, чтобы показать весь текст"></p>
  <div id="thankBlock">
   <div class="row"><button class="ghost chip" data-note="Спасибо, это согрело!">Согрело душу</button><button class="ghost chip" data-note="Очень красивый арт, спасибо!">За арт</button><button class="ghost chip" data-note="С наступающим, волшебного года!">С праздником</button></div>
   <textarea id="thankInput" rows="2" maxlength="240" placeholder="Напиши анонимное спасибо..."></textarea>
   <button id="sendThankBtn">Отправить спасибо</button>
  </div>
  <div id="thankedNote" class="center" hidden><img class="hero sleep" data-a="catSleep" alt=""><p>Благодарность отправлена анонимно.</p></div>
 </div>
</div>
<div id="adminTab" class="panel">
 <img class="hero" data-a="catsTree" alt="">
 <button id="refreshBtn">Обновить</button> <span id="adminStatus"></span>
 <h2>Желания без подарка</h2><div id="unfulfilledList"></div>
 <h2>Послания</h2><div id="messagesList"></div>
 <h2>Подарки</h2><div id="giftsList"></div>
</div>
</div>
<script>
const A={"giftLid":"data:image/...","giftBox":"data:image/...","frame":"data:image/...","clip":"data:image/...","owlMusic": "data:image/...", "owlLetter": "data:image/...", "owlLantern": "data:image/...", "owlFire": "data:image/...", "owlSnowman": "data:image/...", "cat": "data:image/...", "bear": "data:image/...", "holly": "data:image/...", "catsTree": "data:image/...", "elf": "data:image/...", "catClimb": "data:image/...", "cones": "data:image/...", "catSleep": "data:image/...", "deer": "data:image/...", "carousel": "data:image/...", "sled": "data:image/...", "wreath": "data:image/...", "snowman": "data:image/...", "tree": "data:image/...", "envBack": "data:image/...", "envFront": "data:image/...", "envFlap": "data:image/...", "envLid": "data:image/...", "envSeal": "data:image/...", "envNote": "data:image/...", "mail": "data:image/..."};
const $=id=>document.getElementById(id);
document.documentElement.style.setProperty("--frame",`url(${A.frame})`);
document.querySelectorAll("[data-a]").forEach(i=>i.src=A[i.dataset.a]);
const tg=window.Telegram?.WebApp;
if(tg){tg.ready();tg.expand();tg.setHeaderColor("#0d1630");tg.setBackgroundColor("#14213f")}
const initData=tg?.initData||"", params=new URLSearchParams(location.search);
const deliveryId=Number(params.get("delivery_id"))||null;
const calm=matchMedia("(prefers-reduced-motion: reduce)").matches;
const pick=a=>a[Math.floor(Math.random()*a.length)];
let currentItem=null,typing,opening=false;
function el(tag,props={},...kids){const e=Object.assign(document.createElement(tag),props);e.append(...kids);return e}
function view(id){["stateCard","unpackCard","surpriseCard"].forEach(x=>$(x).hidden=x!==id)}
function showState(msg,art,retry=false){view("stateCard");$("stateText").textContent=msg;$("stateArt").src=A[art];$("retryBtn").hidden=!retry}
function burst(){if(calm)return;for(let i=0;i<28;i++){const p=el("i",{className:"spark"}),g=Math.random()*6.283,r=70+Math.random()*140;p.style.cssText=`--x:${Math.cos(g)*r}px;--y:${Math.sin(g)*r}px;animation-delay:${Math.random()*.25}s`;document.body.append(p);setTimeout(()=>p.remove(),2000)}}
function openLightbox(node){const c=node.cloneNode();c.className="";if(c.tagName==="VIDEO"){c.controls=c.autoplay=c.loop=c.playsInline=true}$("lightbox").replaceChildren(c);$("lightbox").style.display="flex"}
async function loadMedia(item){
 const box=$("mediaBox");box.replaceChildren();
 if(item.demo){const m=el("img",{className:"art",src:A.catsTree});box.append(el("div",{className:"frame"},m,el("img",{className:"pin",src:A.clip})));return}
 if(!item.mediaKind&&!item.hasChatMedia)return;
 try{
  if(!item.mediaKind)throw 0;
  const res=await fetch(`/api/media/${item.id}`,{headers:{"X-Init-Data":initData}});
  if(!res.ok)throw 0;
  const video=item.mediaKind==="video",m=el(video?"video":"img",{className:"art",src:URL.createObjectURL(await res.blob())});
  if(video)m.autoplay=m.loop=m.muted=m.playsInline=true;else m.alt="Сюрприз";
  m.onclick=()=>openLightbox(m);box.append(el("div",{className:"frame"},m,el("img",{className:"pin",src:A.clip,alt:""})));
 }catch{box.replaceChildren(el("p",{textContent:"Подарок ждёт тебя в чате 🎁"}))}
}
function type(text){
 const p=$("surpriseText"),chars=Array.from(text||"");let n=0;clearInterval(typing);
 if(calm){p.textContent=text||"";return}
 p.textContent="";p.onclick=()=>{clearInterval(typing);p.textContent=text||""};
 typing=setInterval(()=>{p.textContent=chars.slice(0,++n).join("");if(n>=chars.length)clearInterval(typing)},35);
}
function prepare(item){
 currentItem=item;opening=false;$("envelope").classList.remove("open");
 const gift=item.kind==="gift",c=$("courier");
 $("envelope").hidden=gift;$("gift").hidden=!gift;$("gift").classList.remove("open");
 c.src=A.owlMusic;c.className="hero";c.hidden=gift;
 $("hint").textContent=gift?"Нажми на подарок, чтобы открыть":"Нажми на конверт, чтобы открыть";
 loadMedia(item);view("unpackCard");
}
$("envelope").onclick=$("gift").onclick=e=>{
 if(opening)return;opening=true;e.currentTarget.classList.add("open");tg?.HapticFeedback?.impactOccurred("medium");
 setTimeout(()=>{
  view("surpriseCard");burst();
  $("peek").hidden=currentItem.kind==="gift";$("peek").src=A[currentItem.kind==="gift"?pick(["carousel","catClimb"]):pick(["cat","owlSnowman","bear"])];
  $("thankBlock").hidden=!!currentItem.thanked;$("thankedNote").hidden=!currentItem.thanked;$("thankInput").value="";
  type(currentItem.text);
 },calm?0:currentItem.kind==="gift"?1100:2400);
};
async function fetchSurprise(){
 showState("Сова ищет твоё письмо...","owlFire");
 if(!initData){
  if(params.get("demo")==="gift")return prepare({id:2,kind:"gift",demo:true,text:"С наступающим!"});
  if(params.has("demo"))return prepare({id:1,kind:"message",text:"Пусть в новом году будет много тепла, вдохновения и маленьких чудес!"});
  return showState("Открой приложение из бота в Telegram.","owlMusic");
 }
 try{
  const res=await fetch("/api/surprise",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({initData,type:params.get("type")||"auto",deliveryId})});
  if(!res.ok)throw 0;
  const data=await res.json();
  if(data.isAdmin)$("adminTabBtn").style.display="";
  data.item?prepare(data.item):showState("Пока новых сюрпризов нет","catSleep");
 }catch{showState("Не получилось загрузить. Проверь связь и нажми «Обновить».","owlMusic",true)}
}
$("retryBtn").onclick=fetchSurprise;
document.querySelectorAll(".chip").forEach(c=>c.onclick=()=>$("thankInput").value=c.dataset.note);
const post=(url,body)=>fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({initData,...body})});
$("sendThankBtn").onclick=async()=>{
 const note=$("thankInput").value.trim(),btn=$("sendThankBtn");if(!currentItem||!note)return;
 btn.disabled=true;
 try{
  const res=await post("/api/thank-santa",{itemId:currentItem.id,kind:currentItem.kind,note});
  if(!res.ok)throw 0;
  currentItem.thanked=true;$("thankBlock").hidden=true;$("thankedNote").hidden=false;
  if(!calm){const o=el("img",{className:"away",src:A.mail,alt:""});document.body.append(o);setTimeout(()=>o.remove(),2500)}
 }catch{tg?.showAlert("Не получилось отправить, попробуй ещё раз.")}
 finally{btn.disabled=false}
};
document.querySelectorAll(".tabs button").forEach(b=>b.onclick=()=>{
 document.querySelectorAll(".tabs button,.panel").forEach(x=>x.classList.remove("active"));
 b.classList.add("active");$(b.dataset.tab).classList.add("active");
 if(b.dataset.tab==="adminTab")loadAdmin();
});
async function loadAdmin(){
 const s=$("adminStatus");s.textContent="Обновляю...";
 try{const res=await post("/api/admin/state",{});if(!res.ok){s.textContent="Нет доступа";return}renderAdmin(await res.json());s.textContent="Готово"}catch{s.textContent="Ошибка"}
}
const button=(textContent,className,onclick)=>el("button",{textContent,className,onclick});
function renderAdmin(data){
 const unf=$("unfulfilledList");unf.replaceChildren();
 if(!data.unfulfilled_wishes.length)unf.append(el("div",{className:"card",textContent:"Свободных желаний нет."}));
 data.unfulfilled_wishes.forEach(w=>{
  const inp=el("input",{placeholder:"Подарок или слова от себя..."});
  const send=button("Подарить","",async()=>{if(!inp.value.trim())return;await post("/api/admin/send-gift",{wishId:w.id,giftText:inp.value.trim()});loadAdmin()});
  unf.append(el("div",{className:"card"},el("small",{textContent:`#${w.id} · автор ${w.author_id}`}),el("p",{textContent:w.wish_text}),inp,el("div",{className:"row"},send,button("Скрыть","red",()=>moderate("wish",w.id,"reject")))));
 });
 list("messagesList",data.messages,"message");list("giftsList",data.gifts,"gift");
}
function list(boxId,items,entity){
 $(boxId).replaceChildren(...items.map(item=>{
  const row=el("div",{className:"row"});
  if(item.has_preview)row.append(button("Превью","ghost",async()=>{
   const res=await fetch(`/api/admin/media/${entity}/${item.id}`,{headers:{"X-Init-Data":initData}});
   if(res.ok)openLightbox(el(item.content_type==="animation"?"video":"img",{src:URL.createObjectURL(await res.blob())}));
  }));
  row.append(button("Скрыть","red",()=>moderate(entity,item.id,"reject")),button("Вернуть","green",()=>moderate(entity,item.id,"approve")));
  return el("div",{className:"card"},el("small",{textContent:`#${item.id} · ${item.content_type} · ${item.approved===-1?"скрыто":"активно"}`}),el("p",{textContent:item.text||(item.has_media?"Медиа в чате":"Без текста")}),row);
 }));
}
async function moderate(entity,entityId,action){await post("/api/admin/moderate",{entity,entityId,action});loadAdmin()}
$("refreshBtn").onclick=loadAdmin;
fetchSurprise();
</script><canvas id="snow" aria-hidden="true"></canvas>
<script>
(()=>{const c=document.getElementById("snow"),x=c.getContext("2d"),k=matchMedia("(prefers-reduced-motion: reduce)").matches?.35:1;let w,h,last=0;
const size=()=>{const d=devicePixelRatio||1;w=innerWidth;h=innerHeight;c.width=w*d;c.height=h*d;x.setTransform(d,0,0,d,0,0)};size();addEventListener("resize",size);
const f=Array.from({length:90},()=>({x:Math.random()*w,y:Math.random()*h,r:1+Math.random()*2.6,p:Math.random()*6}));
(function draw(t=0){const dt=Math.min((t-last)/1000,.05)*k;last=t;x.clearRect(0,0,w,h);
for(const o of f){o.y+=(18+o.r*14)*dt;o.p+=dt;o.x+=Math.sin(o.p)*12*dt;if(o.y>h+4){o.y=-4;o.x=Math.random()*w}x.globalAlpha=.35+o.r/6;x.fillStyle="#fff";x.beginPath();x.arc(o.x,o.y,o.r,0,7);x.fill()}
requestAnimationFrame(draw)})()})();
</script></body></html>
