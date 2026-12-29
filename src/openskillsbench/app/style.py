"""What only the app needs on top of the shared look, and the small script that keeps an open page
up to date. Without it, everything but the counting on the page of a running comparison works."""

CSS = """
html{scroll-padding:16px 0 150px}
body{display:flex;flex-direction:column}main{flex:1}
.menu{background:var(--deep);color:#fff}
.menu .in{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0 24px}
.menu b{font:700 21px/1 var(--head);letter-spacing:-.015em}
nav{display:flex;margin-right:-16px}
nav a{display:grid;place-items:center;min-height:52px;padding:0 16px;color:#fff;
text-decoration:none}
nav a:hover{background:var(--lane)}
nav a[aria-current]{background:var(--band);box-shadow:inset 0 4px #fff}
.menu a:focus-visible{outline-color:var(--open);outline-offset:-4px}
.after{padding-block:40px 72px}
.wrong{color:var(--wrong);font-weight:700;white-space:pre-line}
.band .wrong{color:var(--open)}
.help{color:var(--muted);max-width:60ch;font-size:16px;text-wrap:pretty}
.band .help{color:var(--on-band)}

.field label{display:block;margin-bottom:6px;font-weight:700}
.field :is(.help,.wrong){margin-top:6px}
input:not([type=radio],[type=checkbox]),select{width:100%;height:48px;padding:0 14px;
border:2px solid var(--ink);border-radius:0;background:var(--panel);color:var(--ink);font:inherit;
caret-color:var(--band)}
.band :is(input,select){border-color:#fff}
input::placeholder{color:#566E64;opacity:1}
[aria-invalid]{border-color:var(--wrong)!important}
.band [aria-invalid]{border-color:var(--open)!important;box-shadow:0 0 0 2px var(--open)}
.drop{position:relative;color:var(--ink)}
.drop :is(input,select){padding-right:50px;text-overflow:ellipsis}.drop select{appearance:none}
.drop>svg{position:absolute;right:14px;top:14px;pointer-events:none}
.drop>button{position:absolute;inset:2px 2px 2px auto;width:44px;min-height:0;padding:0;border:0;
color:var(--ink)}
.drop>button[hidden],.picks[hidden],.picks [hidden]{display:none}
.band .drop>button{color:var(--ink)}.drop>button:hover,.band .drop>button:hover{
background:var(--tint)}.drop>button:active{transform:none}
.drop svg{width:20px;fill:none;stroke:currentColor;stroke-width:2.5}
.drop:has([aria-expanded=true]) svg{transform:rotate(180deg)}
.picks{position:absolute;z-index:3;inset:calc(100% + 6px) auto auto 0;
width:max(100%,min(580px,60vw));background:var(--panel);
border:2px solid var(--ink);box-shadow:0 14px 28px -6px rgb(12 43 34/.28);scroll-margin:12px}
.picks [role=listbox]{max-height:min(336px,42vh);overflow-y:auto;overscroll-behavior:contain;
scrollbar-color:var(--muted) transparent}
.picks [role=option]{position:relative;display:grid;align-items:baseline;gap:3px 20px;
grid-template-columns:minmax(0,1fr) fit-content(50%);padding:11px 46px 10px 14px;cursor:pointer}
.picks b{justify-self:start;color:#000;font:700 20px/1.2 var(--head);letter-spacing:-.01em}
.picks :is(span,small,[role=status]){color:#5C5C5C}
.picks small{grid-column:1/-1;overflow:hidden;font-size:15px;line-height:1.4;white-space:nowrap;
text-overflow:ellipsis}
.picks span{font-size:13px;line-height:1.3;text-align:right}
.picks [data-on]{background:var(--tint)}
.picks [aria-selected=true]::before{content:"";position:absolute;right:20px;top:13px;width:7px;
height:13px;border:solid var(--ink);border-width:0 2.5px 2.5px 0;transform:rotate(45deg)}
.picks [role=status]{padding:8px 14px;border-top:1px solid var(--line);font-size:15px}
.picks [role=listbox]:empty+[role=status]{border:0;padding-block:14px;font-size:17px}

.ask{margin-bottom:44px}.ask>legend{margin-bottom:16px;padding:0}
.ask>.wrong{margin:-6px 0 14px}
.models{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 24px;margin-top:-8px}
.kinds{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 24px}
.kind>p{color:var(--muted)}
.pick{display:flex;gap:12px;margin-top:8px;padding:13px 16px;border:2px solid transparent;
background:var(--panel);cursor:pointer;transition:border-color 120ms ease-out}
.pick:hover{border-color:var(--band)}
.pick:has(:checked){border-color:var(--band);background:var(--band);color:#fff}
.pick strong{display:block;font:700 20px/1.25 var(--head)}
[type=radio]{flex:none;appearance:none;width:20px;height:20px;margin:3px 0 0;color:inherit;
border:2px solid currentColor;border-radius:50%;cursor:pointer}
[type=radio]:checked{border-width:6px}
.pick:focus-within:has(:focus-visible){outline:3px solid var(--ink);outline-offset:2px}
.pick [type=radio]:focus-visible{outline:0}
[type=checkbox]{flex:none;width:20px;height:20px;margin:3px 0 0;accent-color:var(--band)}
.more{display:none}
.choice:has(>.pick :checked)>.more{display:block}
.more,.for-key{margin-top:8px;padding:20px 22px;background:var(--tint)}
.for-key .field{max-width:560px}
.models:has([value="stand-in"]:checked) .for-key{display:none}
.models .for-key{margin-top:0;padding-top:0}.more>*+*{margin-top:16px}
.more .fold{border:0}.more .fold>summary{padding-block:0}
.ticks{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr));
gap:0 24px;padding-top:12px}
.quick{display:flex;gap:20px;padding-top:10px}
.quick button{min-height:32px;padding:0;border:0;font:700 16px/1.2 var(--text);
text-decoration:underline;text-underline-offset:3px}
.quick button:hover{background:none;color:var(--ink);text-decoration-thickness:2px}
.more [hidden],.round-two p:empty{display:none}.more>p,.round-two>p{max-width:66ch}
.missing{white-space:pre-line;overflow-wrap:anywhere}
.round-two{display:flex;flex-wrap:wrap;align-items:center;gap:10px 20px}
.round-two>p:first-child{flex-basis:100%}
.tick{display:flex;gap:12px;padding:6px 0;cursor:pointer}
.tick:hover{text-decoration:underline;text-underline-offset:3px}
.tick small{display:block;color:var(--muted);font-size:15px;line-height:1.2}
.fields{display:grid;gap:18px 24px;
grid-template-columns:repeat(auto-fit,minmax(min(200px,100%),1fr))}
.extra .fields{padding:6px 0 26px}.extra{border-bottom:1px solid var(--line)}
.fields fieldset{grid-column:1/-1}.fields+.help{margin-top:8px}
.fields legend{margin-bottom:10px;padding:0;font-size:19px}
@media (min-width:821px){
.models .choice{display:contents}
.models :is(.more,.for-key){grid-column:1/-1;order:9}
}
@media (min-width:1100px){
.kinds{grid-template-columns:repeat(4,minmax(0,1fr));row-gap:0}
.kind,.kinds .choice{display:contents}
.kind:nth-child(1)>:is(h3,p),.kind:nth-child(1)>.choice>.pick{grid-column:1}
.kind:nth-child(2)>:is(h3,p),.kind:nth-child(2)>.choice>.pick{grid-column:2}
.kind:nth-child(3)>:is(h3,p),.kind:nth-child(3)>.choice>.pick{grid-column:3}
.kind:nth-child(4)>:is(h3,p),.kind:nth-child(4)>.choice>.pick{grid-column:4}
.kind>h3{grid-row:1}.kind>p{grid-row:2}
.kinds .choice:nth-child(3)>.pick{grid-row:3}.kinds .choice:nth-child(4)>.pick{grid-row:4}
.kinds .choice:nth-child(5)>.pick{grid-row:5}.kinds .choice:nth-child(6)>.pick{grid-row:6}
.kinds .more{grid-area:9/1/auto/-1}
}

.stop{position:sticky;bottom:0;z-index:2}
.stop>.in{display:flex;align-items:center;gap:12px 20px;padding-block:14px}
.stop .field{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px}
.stop .field label{margin:0;color:#fff}.stop input{width:110px!important}
.stop .wrong{margin:0;flex-basis:100%}
.stop p.quiet{margin-left:auto;color:var(--on-band)}

.actions{display:flex;flex-wrap:wrap;align-items:end;gap:12px;margin-top:28px}
.actions:empty{display:none}.actions .field{width:240px}
.actions form{display:flex;flex-wrap:wrap;align-items:end;gap:12px}
.two{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:40px 64px}
.two h2{margin-bottom:16px}
.next{list-style:none;counter-reset:next}
.next li{display:grid;grid-template-columns:44px minmax(0,1fr);padding:14px 0;
border-top:1px solid var(--line);counter-increment:next}
.next li::before{content:counter(next);font:700 24px/1.2 var(--head)}
.next p{max-width:62ch}
.facts dt{font-weight:700}.facts dd{color:var(--muted)}.facts dd+dt{margin-top:12px}

.meter{margin-top:28px}
progress{display:block;appearance:none;width:100%;height:16px;border:0;background:var(--deep)}
progress::-webkit-progress-bar{background:var(--deep)}
progress::-webkit-progress-value{background:#fff}
progress::-moz-progress-bar{background:#fff}
.meter+.actions{gap:12px 32px;margin-top:20px}.meter+.actions>span{padding-block:11px}
.meter+.actions #trying{margin-right:auto}
.meter+.actions span{font-variant-numeric:tabular-nums}
.steps{list-style:none;border-top:1px solid var(--line)}
.steps li{display:grid;grid-template-columns:32px minmax(0,1fr) auto 84px 72px;gap:0 20px;
padding:12px 0;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
.steps span:nth-last-child(-n+2){text-align:right}
.steps:empty{border:0}.steps:empty::before{content:attr(data-empty);color:var(--muted)}
.notes>*+*{margin-top:12px}

.runs{list-style:none}
.runs li{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,5fr) 200px 190px;
align-items:center;gap:8px 32px;padding:20px 0;border-top:1px solid var(--line)}
.runs>li:first-child{border-top:0;padding-top:0}
.runs h2{font-size:23px}.runs h2 small{font:700 15px/1 var(--text);padding:2px 7px;
border:2px solid;vertical-align:3px}
.runs li>p{text-wrap:pretty}.runs .cost{font-variant-numeric:tabular-nums}
.runs li>:last-child{display:grid;gap:8px;justify-items:center}
.runs li>:last-child :is(.button,form){width:100%}
.runs form>button{width:100%}
.runs .link{min-height:32px;padding:0;border:0;font:700 17px/1.2 var(--text);
text-decoration:underline;text-underline-offset:3px}
.runs .link:hover{background:none;color:var(--ink);text-decoration-thickness:2px}
.old{margin-top:8px}.old li{grid-template-columns:minmax(0,1fr) 190px;padding:12px 0}
.old .runs>li:first-child{border-top:1px solid var(--line);padding-top:12px}
.saved{margin-top:32px}

@media (max-width:1100px){.runs li{grid-template-columns:minmax(0,1fr) 190px}
.runs li>:nth-child(n+2):not(:last-child){grid-column:1}
.runs li>:last-child{grid-column:2;grid-row:1/span 3}}
@media (max-width:820px){.menu .in{padding-top:12px}nav{margin-inline:-12px}
nav a{min-height:44px;padding:0 12px}.after{padding-block:28px 48px}
.models,.kinds{grid-template-columns:minmax(0,1fr)}
.models .for-key{order:1}.models .choice:has(:checked)~.choice{order:2}
.more{padding:18px 20px}.for-key{padding:0 20px 18px}.ask{margin-bottom:36px}
.stop .quiet{display:none}.stop button{margin-left:auto}.stop>.in{padding-block:10px}
.stop input{width:84px!important}
.two{grid-template-columns:minmax(0,1fr)}
.steps li{grid-template-columns:24px minmax(0,1fr) auto auto;gap:0 12px}
.steps span:nth-child(3){grid-column:2/-1;grid-row:2}
.meter+.actions>span{padding-block:0}.meter+.actions>span:empty{display:none}}
@media (max-width:560px){.picks b{font-size:18px}
.picks [role=option]{column-gap:12px;padding-right:38px}
.picks [aria-selected=true]::before{right:16px}
.runs li,.old li{grid-template-columns:minmax(0,1fr)}
.runs li>:last-child{grid-area:auto;justify-items:stretch;margin-top:4px}
.actions>*,.actions :is(form,button,.button,.field){width:100%}
.stop label{font-size:15px}.stop .field{display:block}.stop button{align-self:end}}
"""

SCRIPT = """
const busy = document.querySelector("[data-busy]");
const last = {};
async function look() {
  const lost = document.getElementById("lost");
  try {
    const reply = await fetch(busy.dataset.from, { cache: "no-store" });
    const { phase, ...parts } = await reply.json();
    if (phase !== busy.dataset.phase) return location.reload();
    for (const [name, html] of Object.entries(parts)) {
      if (last[name] !== html) document.getElementById(name).innerHTML = last[name] = html;
    }
    document.title = `${parts.done}, openskillsbench`;
    lost.hidden = true;
  } catch {
    lost.hidden = false;
  }
  setTimeout(look, 1500);
}
if (busy) setTimeout(look, 1000);
const again = document.querySelector("[data-again]");
if (again) setTimeout(() => location.reload(), Number(again.dataset.again));
"""
