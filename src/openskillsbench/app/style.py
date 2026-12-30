"""What only the app needs on top of the shared look, and the small script that keeps an open page
up to date and remembers light or dark. Everything else works without it."""

from openskillsbench.look import LOOK_COOKIE

CSS = """
html{scroll-padding:88px 0 130px}
body{display:flex;flex-direction:column}main{flex:1}
nav{display:flex;gap:4px}
nav a{display:flex;align-items:center;gap:8px;min-height:38px;padding:0 14px;border-radius:999px;
color:var(--muted);text-decoration:none;white-space:nowrap;
transition:color 150ms,background-color 150ms}
nav a:hover{color:var(--ink)}
nav a[aria-current]{background:var(--well);color:var(--ink)}
.live::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--signal)}
.after{padding-block:64px 88px}
.list{padding-block:72px 0}
.wrong{color:var(--bad);font-weight:500;white-space:pre-line}
.help{color:var(--muted);max-width:60ch;font-size:14px;text-wrap:pretty}

.field label{display:block;margin-bottom:8px;font-weight:500}
.lane .field label{margin-bottom:12px;font:600 20px/1.2 var(--head);letter-spacing:-.015em}
.lane .name{margin-bottom:10px}.lane .name+p{color:var(--muted)}
.field :is(.help,.wrong){margin-top:8px}
input:not([type=radio],[type=checkbox]),select{width:100%;height:44px;padding:0 14px;
border:1px solid var(--edge);border-radius:8px;background:var(--ground);color:var(--ink);
font:inherit;transition:border-color 150ms}
:is(input,select):hover{border-color:var(--ink)}
input::placeholder{color:var(--muted);opacity:1}
[aria-invalid]{border-color:var(--bad)!important;box-shadow:0 0 0 1px var(--bad)}
.drop{position:relative}
.drop :is(input,select){padding-right:46px;text-overflow:ellipsis}.drop select{appearance:none}
.drop>svg{position:absolute;right:14px;top:13px;pointer-events:none}
.drop>button{position:absolute;inset:1px 1px 1px auto;width:42px;min-height:0;padding:0;border:0;
border-radius:0 7px 7px 0;background:none}
.drop>button[hidden],.picks[hidden],.picks [hidden]{display:none}
.drop>button:hover{background:var(--well)}.drop>button:active{transform:none}
.drop svg{width:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;
stroke-linejoin:round}
.drop:has([aria-expanded=true]) svg{transform:rotate(180deg)}
.picks{position:absolute;z-index:3;inset:calc(100% + 8px) auto auto 0;
width:max(100%,min(580px,60vw));border:1px solid var(--edge);border-radius:12px;
background:var(--panel);box-shadow:0 18px 40px -12px rgb(0 0 0/.45);scroll-margin:12px}
.picks [role=listbox]{max-height:min(336px,42vh);padding:6px;overflow-y:auto;
overscroll-behavior:contain;scrollbar-color:var(--edge) transparent}
.picks [role=option]{position:relative;display:grid;align-items:baseline;gap:2px 20px;
grid-template-columns:minmax(0,1fr) fit-content(50%);padding:9px 40px 9px 12px;border-radius:8px;
cursor:pointer}
.picks b{justify-self:start;font:600 17px/1.3 var(--head);letter-spacing:-.01em}
.picks :is(span,small,[role=status]){color:var(--muted)}
.picks small{grid-column:1/-1;overflow:hidden;font-size:14px;line-height:1.4;white-space:nowrap;
text-overflow:ellipsis}
.picks span{font-size:13px;line-height:1.3;text-align:right}
.picks [data-on]{background:var(--well)}
.picks [aria-selected=true]::before{content:"";position:absolute;right:17px;top:13px;width:6px;
height:11px;border:solid var(--signal);border-width:0 2px 2px 0;transform:rotate(45deg)}
.picks [role=status]{padding:9px 18px;border-top:1px solid var(--line);font-size:14px}
.picks [role=listbox]:empty{display:none}
.picks [role=listbox]:empty+[role=status]{border:0;padding-block:16px;font-size:16px}

.ask{margin-bottom:64px}.ask>legend{margin-bottom:20px;padding:0}
.ask>.wrong{margin:-8px 0 16px}
.models,.kinds{display:grid;gap:8px;padding:12px;border:1px solid var(--line);border-radius:12px;
background:var(--panel)}
.models{grid-template-columns:repeat(3,minmax(0,1fr))}
.kinds{grid-template-columns:repeat(2,minmax(0,1fr));gap:24px 8px;padding-top:20px}
.kind>:is(h3,p){padding-inline:14px}.kind>p{color:var(--muted);font-size:14px}
.kind>p{margin-bottom:8px}
.pick{display:flex;gap:12px;padding:12px 13px;border:1px solid transparent;border-radius:8px;
cursor:pointer;transition:border-color 150ms,background-color 150ms}
.pick:hover{background:var(--well)}
.pick:has(:checked){border-color:var(--signal);
background:color-mix(in srgb,var(--signal) 9%,var(--panel))}
.pick strong{display:block;font:600 17px/1.4 var(--head);letter-spacing:-.01em}
.pick strong~*{color:var(--muted)}
.models .pick>span{color:var(--muted);font-size:14px}.models .pick strong{color:var(--ink)}
[type=radio]{flex:none;appearance:none;width:18px;height:18px;margin:3px 0 0;
border:1.5px solid var(--edge);border-radius:50%;cursor:pointer;transition:border-color 150ms}
[type=radio]:checked{border:5px solid var(--signal)}
.pick:focus-within:has(:focus-visible){outline:2px solid var(--ink);outline-offset:2px}
.pick [type=radio]:focus-visible{outline:0}
[type=checkbox]{flex:none;width:18px;height:18px;margin:3px 0 0;accent-color:var(--ink)}
.more{display:none}
.choice:has(>.pick :checked)>.more{display:block}
.more,.for-key{margin-top:4px;padding:20px 14px 10px;border-top:1px solid var(--line)}
.for-key .field{max-width:560px}
.models:has([value="stand-in"]:checked) .for-key{display:none}
.choice:has([value="other"]:checked)~.for-key{margin-top:0;border:0;padding-top:4px}
.more>*+*{margin-top:16px}
.more .fold{border:0;background:none}
.more .fold>summary{padding:4px 40px 4px 0;border-radius:6px}
.more .fold>summary::after{right:10px}
.more .fold>summary:hover{background:none}.more .fold>summary:hover b{text-decoration:underline;
text-underline-offset:4px}
.ticks{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));
gap:0 24px;padding-top:8px}
.quick{display:flex;gap:20px;padding-top:12px}
.quick button,.runs .link{min-height:32px;padding:0;border:0;border-radius:4px;background:none;
text-decoration:underline;text-decoration-color:var(--edge);text-underline-offset:4px}
:is(.quick button,.runs .link):hover{text-decoration-color:currentColor}
.more [hidden],.round-two p:empty{display:none}.more>p,.round-two>p{max-width:66ch}
.missing{white-space:pre-line;overflow-wrap:anywhere}
.round-two{display:flex;flex-wrap:wrap;align-items:center;gap:10px 20px}
.round-two>p:first-child{flex-basis:100%}
.tick{display:flex;gap:12px;padding:6px 0;cursor:pointer}
.tick:hover{text-decoration:underline;text-decoration-color:var(--edge);text-underline-offset:4px}
.tick small{display:block;color:var(--muted);font-size:14px;line-height:1.3}
.fields{display:grid;gap:20px 24px;
grid-template-columns:repeat(auto-fit,minmax(min(200px,100%),1fr))}
.extra .fields{padding:8px 20px 24px}
.fields fieldset{grid-column:1/-1}.fields+.help{margin-top:10px}
.fields legend{margin-bottom:12px;padding:0;font-size:18px}
@media (min-width:821px){
.models .choice{display:contents}
.models :is(.more,.for-key){grid-column:1/-1;order:9}
}
@media (min-width:1000px){
.kinds{grid-template-columns:repeat(4,minmax(0,1fr));row-gap:0}
.kind,.kinds .choice{display:contents}
.kind:nth-child(1)>:is(h3,p),.kind:nth-child(1)>.choice>.pick{grid-column:1}
.kind:nth-child(2)>:is(h3,p),.kind:nth-child(2)>.choice>.pick{grid-column:2}
.kind:nth-child(3)>:is(h3,p),.kind:nth-child(3)>.choice>.pick{grid-column:3}
.kind:nth-child(4)>:is(h3,p),.kind:nth-child(4)>.choice>.pick{grid-column:4}
.kind>h3{grid-row:1}.kind>p{grid-row:2;margin-bottom:12px}.kinds .pick{margin-bottom:4px}
.kinds .choice:nth-child(3)>.pick{grid-row:3}.kinds .choice:nth-child(4)>.pick{grid-row:4}
.kinds .choice:nth-child(5)>.pick{grid-row:5}.kinds .choice:nth-child(6)>.pick{grid-row:6}
.kinds .more{grid-area:9/1/auto/-1;margin-top:8px}
}

.stop .field{display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px}
.stop .field label{margin:0}.stop input{width:96px!important}
.stop .wrong{margin:0}
.stop p.quiet{margin-left:auto}

.actions{display:flex;flex-wrap:wrap;align-items:end;justify-content:center;gap:12px;
margin-top:32px}
.actions:empty{display:none}.actions .field{width:220px;text-align:left}
.actions form{display:flex;flex-wrap:wrap;align-items:end;gap:12px}
.two{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:48px 64px}
.two h2{margin-bottom:20px}
.next{list-style:none;counter-reset:next}
.next li{display:grid;grid-template-columns:44px minmax(0,1fr);padding:16px 0;
border-top:1px solid var(--line);counter-increment:next}
.next li:last-child{border-bottom:1px solid var(--line)}
.next li::before{content:counter(next);color:var(--muted);font:600 18px/1.4 var(--head)}
.next p{max-width:62ch}
.facts dt{color:var(--muted);font-size:14px}.facts dd+dt{margin-top:16px}

.meter{width:100%;margin-top:40px}
progress{display:block;appearance:none;width:100%;height:10px;overflow:hidden;border:0;
border-radius:999px;background:var(--raise)}
progress::-webkit-progress-bar{background:var(--raise)}
progress::-webkit-progress-value{border-radius:999px;background:var(--signal)}
progress::-moz-progress-bar{border-radius:999px;background:var(--signal)}
.meter+.actions{width:100%;justify-content:start;gap:12px 28px;margin-top:20px}
.meter+.actions>span{padding-block:9px;color:var(--muted);font-variant-numeric:tabular-nums}
.meter+.actions #trying{margin-right:auto}
.steps{list-style:none;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
.steps li{display:grid;grid-template-columns:32px minmax(0,1fr) auto 84px 72px;gap:0 20px;
padding:12px 20px;font-variant-numeric:tabular-nums}
.steps li+li{border-top:1px solid var(--line)}
.steps b{color:var(--muted);font-weight:400}
.steps span:nth-last-child(-n+2){text-align:right}
.steps:empty::before{content:attr(data-empty);display:block;padding:14px 20px;color:var(--muted)}
.notes>p{color:var(--muted)}.notes>*+*{margin-top:12px}.notes h2{margin:0}

.runs{list-style:none;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
.runs li{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,4fr) 178px 172px;
align-items:center;gap:8px 28px;padding:20px 24px;transition:background-color 150ms}
.runs li:hover{background:var(--well)}
.runs li:first-child{border-radius:11px 11px 0 0}.runs li:last-child{border-radius:0 0 11px 11px}
.runs li:only-child{border-radius:11px}
.runs li+li{border-top:1px solid var(--line)}
.runs h2{font-size:18px}.runs h2 small{display:inline-block;padding:3px 9px;
border:1px solid var(--line);border-radius:999px;background:var(--ground);color:var(--muted);
font:500 13px/1.2 var(--text);letter-spacing:0;vertical-align:2px}
.runs .quiet{font-size:14px}
.runs li>p{text-wrap:pretty}.runs .cost{font-variant-numeric:tabular-nums}
.runs li>:last-child{display:grid;gap:4px;justify-items:center}
.runs li>:last-child :is(.button,form){width:100%}
.runs form>button{width:100%}
.runs li:hover :is(button,.button):not(.go,.link){border-color:var(--edge);background:var(--ground)}
.old{margin-top:16px}.old .runs{border-width:1px 0 0;border-radius:0}
.old li{grid-template-columns:minmax(0,1fr) 172px;padding:14px 20px}
.saved{margin-top:24px;font-size:14px}

@media (max-width:1000px){.runs li{grid-template-columns:minmax(0,1fr) 172px}
.runs li>:nth-child(n+2):not(:last-child){grid-column:1}
.runs li>:last-child{grid-column:2;grid-row:1/span 3}}
@media (max-width:820px){.after{padding-block:44px 64px}.list{padding-top:44px}
.models,.kinds{grid-template-columns:minmax(0,1fr)}
.models .for-key{order:1}.models .choice:has(:checked)~.choice{order:2}
.more .fields{padding-bottom:8px}.ask{margin-bottom:48px}
.stop{padding-left:18px}.stop .quiet{display:none}.stop button{margin-left:auto}
.two{grid-template-columns:minmax(0,1fr)}
.steps li{grid-template-columns:24px minmax(0,1fr) auto auto;gap:0 12px;padding-inline:16px}
.steps span:nth-child(3){grid-column:2/-1;grid-row:2}
.meter+.actions>span{padding-block:0}.meter+.actions>span:empty{display:none}}
@media (max-width:620px){html{scroll-padding-top:16px}
nav{order:9;flex-basis:100%;margin:0 0 0 -8px}nav a{padding:0 12px}
.picks [role=option]{column-gap:12px}
.runs li,.old li{grid-template-columns:minmax(0,1fr);padding:18px 20px}
.runs li>:last-child{grid-area:auto;justify-items:stretch;margin-top:8px}
.actions>*,.actions :is(form,button,.button,.field){width:100%}
.stop{border-radius:22px;bottom:10px}.stop label{font-size:14px}.stop .field{display:block}
.stop button{align-self:end;padding:0 18px}}
@media (max-width:360px){nav{gap:0}nav a{gap:6px;padding:0 9px}}
"""

SCRIPT = """
for (const choice of document.querySelectorAll("[name=look]")) {
  choice.addEventListener("change", () => {
    const kept = `path=/; max-age=${choice.value ? 31536000 : 0}; samesite=lax`;
    document.cookie = `LOOK_COOKIE=${choice.value}; ${kept}`;
  });
}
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
""".replace("LOOK_COOKIE", LOOK_COOKIE)
