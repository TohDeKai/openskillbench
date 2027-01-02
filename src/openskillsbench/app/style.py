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
.list{padding-block:72px 96px}.split{padding-bottom:96px}
.wrong{color:var(--bad);font-weight:500;white-space:pre-line}
.help{color:var(--muted);max-width:60ch;font-size:14px;text-wrap:pretty}

.field label{display:block;margin-bottom:8px;font-weight:500}
.lane .field label{font:600 20px/1.2 var(--head);letter-spacing:-.015em}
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
.picks .head{padding:10px 12px 4px;color:var(--muted);font-size:13px;font-weight:600}
.picks [role=group]+[role=group]{margin-top:6px;padding-top:2px;border-top:1px solid var(--line)}
/* A skill that does not seem to fit the task, and a task that a model finds too easy. */
:is(.misfit,.choice>.note){display:flex;gap:8px;max-width:62ch;font-size:14px;line-height:1.45}
.misfit:not(:empty){margin-top:8px}
:is(.misfit,.note) .icon{margin-top:2px;color:var(--open)}
.choice>.note{margin:-6px 14px 0 44px;padding-bottom:12px;color:var(--muted)}
.note b{color:var(--ink);font-weight:600}.note p+p{margin-top:4px}
.picks [role=listbox]:empty+[role=status]{border:0;padding-block:16px;font-size:16px}

.lead+.lanes{margin-top:44px}
.lane .field{display:grid;grid-template-columns:var(--label) minmax(0,1fr);align-items:center}
.lane .field label{margin:0}.lane .field>:not(label){grid-column:2}
.lane .drop input{height:52px;font-size:18px}
form .lane.none{grid-template-columns:var(--label) minmax(0,1fr);align-items:baseline;
background:var(--ground)}
form .lane.none p{color:var(--muted)}
form{--label:176px}
.ask{margin-top:72px}.ask>legend{margin-bottom:16px;padding:0}
.ask>.wrong{margin:0 0 16px}
.kind,.models{border-top:1px solid var(--line)}
.kind{display:grid;grid-template-columns:var(--label) minmax(0,1fr);padding-block:18px}
.kind>:first-child{padding:11px 24px 0 0}
.kind p{margin-top:4px;color:var(--muted);font-size:14px;line-height:1.4}
.models{padding-block:18px}
.choice{border:1px solid transparent;border-radius:10px;
transition:border-color 150ms,background-color 150ms}
.choice:not(:has(>.pick :checked)):hover{background:var(--well)}
.choice:has(>.pick :checked){border-color:var(--signal);background:var(--panel)}
.pick{display:flex;gap:12px;padding:11px 14px;border-radius:9px;cursor:pointer}
.kind .pick{font:500 18px/1.4 var(--text)}
.models .pick>span{flex:1;display:grid;
grid-template-columns:calc(var(--label) - 45px) minmax(0,1fr);
color:var(--muted)}
.pick strong{color:var(--ink);font:600 18px/1.4 var(--head);letter-spacing:-.01em}
.pick:focus-within:has(:focus-visible){outline:2px solid var(--ink);outline-offset:2px}
.pick [type=radio]:focus-visible{outline:0}
[type=radio]{flex:none;appearance:none;width:18px;height:18px;margin:3px 0 0;
border:1.5px solid var(--edge);border-radius:50%;cursor:pointer;transition:border-color 150ms}
[type=radio]:checked{border:5px solid var(--signal)}
.pick:focus-within:has(:focus-visible){outline:2px solid var(--ink);outline-offset:2px}
.pick [type=radio]:focus-visible{outline:0}
[type=checkbox]{flex:none;width:18px;height:18px;margin:3px 0 0;accent-color:var(--ink)}
.more{display:none}
.choice:has(>.pick :checked)>.more{display:block}
.more{margin:0 14px;padding:14px 0 16px;border-top:1px solid var(--line)}
.for-key{max-width:560px;margin-top:20px;padding-left:14px}
.models:has([data-no-key]:checked) .for-key{display:none}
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
.fields fieldset{grid-column:1/-1}.fields+.help{margin-top:10px}
.fields legend{margin-bottom:12px;padding:0;font-size:18px}

/* The next step has the same place on every page. */
.step{align-self:start;display:flex;flex-direction:column;gap:20px;padding:24px;
border:1px solid var(--edge);border-radius:12px;background:var(--panel)}
.step h2{font-size:20px}
.step :is(button,.button){width:100%}.step .go{min-height:52px;font-size:18px}
.step .go+.help{margin-top:-8px}
.facts{display:grid;gap:14px}.facts[hidden]{display:none}
.facts dt{color:var(--muted);font-size:14px}.facts dd{line-height:1.4;text-wrap:pretty}
.facts [data-open]{color:var(--muted)}
.step .extra{border-width:1px 0;border-radius:0;background:none}
.step .extra>summary{padding:14px 32px 14px 0;border-radius:4px}
.step .extra>summary::after{right:4px}.step .extra>summary:hover{background:none}
.step .extra>summary span{font-size:14px;line-height:1.45}
.step .extra .fields{padding:4px 0 20px}
#total{height:52px;font:600 24px/1 var(--head);font-variant-numeric:tabular-nums}
@media (min-width:1000px){.step{position:sticky;top:92px;max-height:calc(100vh - 116px);
overflow-y:auto;scrollbar-color:var(--edge) transparent}
/* With its settings open it can be taller than the window. The button stays in reach. */
.so-far{min-height:180px;margin:-24px -24px 0;padding:24px 24px 0;overflow-y:auto}}
.so-far,.last{display:grid;gap:20px}

.actions{display:grid;gap:12px}.actions:empty{display:none}
.step form{display:grid;gap:16px}
.list .actions{display:flex;margin-top:32px}
.more-about{margin-top:64px}.more-about>h2{margin-bottom:20px}
.next{list-style:none;counter-reset:next}
.next li{display:grid;grid-template-columns:44px minmax(0,1fr);padding:16px 0;
border-top:1px solid var(--line);counter-increment:next}
.next li:last-child{border-bottom:1px solid var(--line)}
.next li::before{content:counter(next);color:var(--muted);font:600 18px/1.4 var(--head)}
.next p{max-width:62ch}

/* What is planned, one cell for each try. The cells fill up while it runs. */
.plan .lane{grid-template-columns:minmax(0,190px) minmax(0,1fr) 104px;gap:24px;padding-block:22px}
.plan .none{background:var(--ground)}.plan .none .name{color:var(--muted)}
.plan .name{line-height:1.25}
.count{color:var(--muted);text-align:right;font-variant-numeric:tabular-nums}
.cells{display:flex;gap:4px}
.cells i{flex:1;max-width:72px;height:32px;border:1px solid var(--edge);border-radius:4px}
.cells .done{border-color:var(--ink);background:var(--ink)}
.none .cells .done{border-color:var(--edge);background:var(--edge)}
.cells .busy{border:2px solid var(--signal)}
progress{display:block;appearance:none;width:100%;height:14px;overflow:hidden;border:0;
border-radius:7px;background:var(--raise)}
progress::-webkit-progress-bar{background:var(--raise)}
progress::-webkit-progress-value{border-radius:7px;background:var(--ink)}
progress::-moz-progress-bar{border-radius:7px;background:var(--ink)}
#trying{min-height:25px;margin-top:14px;font-variant-numeric:tabular-nums}
.spent{font:600 20px/1.3 var(--head)!important;font-variant-numeric:tabular-nums}
.steps{list-style:none;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
.steps li{display:grid;grid-template-columns:32px minmax(0,1fr) auto 84px 72px;gap:0 20px;
padding:12px 20px;font-variant-numeric:tabular-nums}
.steps li+li{border-top:1px solid var(--line)}
.steps b{color:var(--muted);font-weight:400}
.steps span:nth-last-child(-n+2){text-align:right}
.steps:empty::before{content:attr(data-empty);display:block;padding:14px 20px;color:var(--muted)}

/* What still needs you stands in a panel. What is finished is a plain list to read. */
.list section{margin-top:56px}.list section h2{margin-bottom:16px}
.runs{list-style:none}
.runs li{display:grid;grid-template-columns:152px minmax(0,1fr) 72px 176px;align-items:start;
gap:8px 32px;padding:26px 0;border-top:1px solid var(--line)}
.runs h3{max-width:34em;font-size:22px;line-height:1.25;text-wrap:pretty}
.runs h3+.quiet{margin-top:6px}.runs h3+.quiet:empty{display:none}
.runs h3.live::before{display:inline-block;margin-right:10px;vertical-align:3px}
.runs small{display:inline-block;margin-left:4px;padding:3px 9px;border:1px solid var(--line);
border-radius:999px;color:var(--muted);font:500 13px/1.2 var(--text)}
.when{padding-top:4px;color:var(--muted);font-size:14px}
.runs .cost{padding-top:2px;font-weight:500;font-variant-numeric:tabular-nums;text-align:right}
.runs li>:last-child{display:grid;gap:6px;justify-items:center}
.runs li>:last-child :is(.button,form),.runs form>button{width:100%}
.open .runs{border:1px solid var(--edge);border-radius:12px;background:var(--panel)}
.open .runs li{padding:24px}.open .runs li:first-child{border-top:0}
.old{margin-top:56px}.old li{grid-template-columns:minmax(0,1fr) 176px;padding:16px 20px}
.old h3{font-size:18px}
.saved{margin-top:32px;font-size:14px}

@media (max-width:999px){.runs li{grid-template-columns:minmax(0,1fr) auto}
.runs li>*{grid-column:1/-1}.runs li>.when{grid-column:1;padding:0}
.runs li>.cost{grid-area:1/2;padding:0}
.runs li>:last-child{justify-items:start;margin-top:10px}
.runs li>:last-child :is(.button,form),.runs form>button{width:auto}}
@media (max-width:820px){.list{padding-block:44px 64px}.split{padding-bottom:64px}
.ask,.more-about{margin-top:52px}
.steps li{grid-template-columns:24px minmax(0,1fr) auto auto;gap:0 12px;padding-inline:16px}
.steps span:nth-child(3){grid-column:2/-1;grid-row:2}}
@media (max-width:620px){html{scroll-padding-top:16px}
nav{order:9;flex-basis:100%;margin:0 0 0 -8px}nav a{padding:0 12px}
.picks [role=option]{column-gap:12px}
.old li{grid-template-columns:minmax(0,1fr);padding:16px 20px}.open .runs li{padding:20px}
.runs li>:last-child{grid-column:1/-1;justify-items:stretch}
.runs li>:last-child :is(.button,form),.runs form>button,.list .actions .button{width:100%}
.plan .lane{grid-template-columns:minmax(0,1fr) auto;gap:12px}
.plan :is(.cells,progress){grid-area:2/1/auto/-1}
:is(.lane .field,form .lane.none,.kind,.models .pick>span){grid-template-columns:minmax(0,1fr)}
.lane .field>:not(label){grid-column:1}.lane .field label{margin-bottom:10px}
form .lane.none{gap:4px}.kind>:first-child{padding:0 0 8px}}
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
