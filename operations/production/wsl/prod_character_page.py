"""The gallery of the character library: one folder that opens without a server (a part of prod_character.py)."""

import base64
import html
import json
import pathlib
import shutil

from PIL import Image

import prod_character_rules as rules
import prod_character_terms as words

SHOWN = ("species", "style", "role", "method", "structure", "genre", "age", "medium")
VIEWER = "https://cdn.jsdelivr.net/npm/@google/model-viewer@3.5.0/dist/model-viewer.min.js"  # as prod ai arview  # fmt: skip


SAID = {
    "is empty": "ยังไม่ได้กรอก", "no file": "ยังไม่มี", "of an older look": "ต้องวาดใหม่ตามหน้าตาล่าสุด: ",
    "nobody has looked at it": "รอคนตรวจ", "the look has changed since the review": "หน้าตาเปลี่ยนหลังตรวจ ต้องตรวจใหม่",
    "not checked: prod character check": "ยังไม่ได้ตรวจไฟล์", "changed since the check": "ข้อมูลเปลี่ยนหลังตรวจ ต้องตรวจใหม่",
    "not exported": "ยังไม่ได้ส่งออก", "changed since the export": "ไฟล์เปลี่ยนหลังส่งออก ต้องส่งออกใหม่", "status is draft": "ยังเป็นร่าง", "rights.commercial is ask": "ยังไม่ได้ตัดสินเรื่องใช้ขาย",
}  # fmt: skip


def small(path, to, wide):
    """A picture for the page; made once for each file."""
    if to.exists():
        return
    to.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(path) as im:
        im = im.convert("RGBA")
        im.thumbnail((wide, wide * 3))
        im.save(to, quality=84, method=4)


def thai(said, kinds):
    """What a step still waits for (prod_character_rules.progress), in Thai."""
    what, _colon, rest = said.partition(": ")
    if rest in SAID:
        f = words.fields().get(what) or kinds.get(what)
        dim = words.terms()["dimensions"].get(what.removeprefix("tags."))
        return f"{SAID[rest]}{(f or dim or {'th': what})['th']}"
    return SAID.get(said, said)


def make(store, folder):
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    dims, book, rows, used = words.terms()["dimensions"], rules.book(), [], set()
    kinds = book["kinds"]
    for c in store.search(most=100000):
        files, cover, model = [], None, None
        for a in store.assets(c["slug"]):
            short = a["sha256"][:16]
            title = kinds.get(a["kind"], {}).get("th", a["kind"])
            row = {"kind": a["kind"], "title": title, "label": a["label"], "variant": a["variant"], "project": a["project"], "name": a["name"], "status": a["status"], "v": a["version"]}  # fmt: skip
            end = a["name"].rsplit(".", 1)[-1].lower()
            if end in ("png", "jpg", "jpeg", "webp"):
                if a["kind"].startswith("anim_"):
                    row["src"] = f"f/{short}.webp"
                    if not (folder / row["src"]).exists():
                        (folder / "f").mkdir(exist_ok=True)
                        shutil.copyfile(a["path"], folder / row["src"])
                else:
                    row["src"] = f"f/{short}_1400.webp"
                    small(a["path"], folder / row["src"], 1400)
                used.add(row["src"])
                if a["kind"] == "concept" and not a["variant"] and not a["label"]:
                    cover = f"f/{short}_520.webp"
                    small(a["path"], folder / cover, 520)
                    used.add(cover)
            elif end == "glb" and a["kind"] == "model3d":
                model = f"f/{short}.js"  # a page that is opened from disk may not read a .glb, a script it may  # fmt: skip
                if not (folder / model).exists():
                    (folder / "f").mkdir(exist_ok=True)
                    data = base64.b64encode(pathlib.Path(a["path"]).read_bytes()).decode()  # fmt: skip
                    (folder / model).write_text(f"window.MODEL={json.dumps(data)}")
                used.add(model)
            files.append(row)
        # for every project it is in; the card shows the one that is furthest
        ways = [x["project"] for x in c.get("projects", [])] or [None]
        steps = [rules.progress(store, c["slug"], w) for w in ways]
        p = max(steps, key=lambda x: (x["done"] / x["of"], -len(x["missing"])))
        rows.append({
            "id": c["id"], "slug": c["slug"], "name": c["name"], "about": c.get("about", ""), "status": c["status"], "v": c["version"], "ready": p["readiness"], "done": p["done"], "of": p["of"],
            "tags": c["tags"], "projects": [x["project"] for x in c.get("projects", [])], "universe": c.get("universe", ""), "palette": list(c.get("palette", {}).values()),
            "variants": {n: v.get("about", "") for n, v in c.get("variants", {}).items()}, "keep": c.get("must_keep", []), "cover": cover, "model": model, "files": files,
            "steps": [{"for": x["project"] or "", "work": book["works"].get(x["work"], {}).get("th", ""), "done": x["done"], "of": x["of"], "rows": [[s["th"], s["state"], [thai(o, kinds) for o in s["open"][:4]]] for s in x["steps"]]} for x in steps],
            "facts": [[words.fields()[k]["th"], ", ".join(c[k]) if isinstance(c[k], list) else c[k]] for k in ("motivation", "goals", "conflict", "strengths", "weaknesses", "silhouette", "clothing", "speech") if c.get(k)],
        })  # fmt: skip
    mine = (
        folder / "made.json"
    )  # only what was made here goes when no character has it any more
    before = json.loads(mine.read_text("utf-8")) if mine.is_file() else []
    for old in {pathlib.PurePath(x).name for x in before} - {pathlib.PurePath(x).name for x in used}:  # fmt: skip
        (folder / "f" / old).unlink(missing_ok=True)
    mine.write_text(json.dumps(sorted(used)), "utf-8")
    said = {d: {"th": dims[d]["th"], "terms": {t: x["th"] for t, x in dims[d]["terms"].items()}} for d in dims}  # fmt: skip
    data = {"rows": rows, "dims": said, "shown": SHOWN, "collections": store.collections(), "viewer": VIEWER}  # fmt: skip
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    file = folder / "index.html"
    file.write_text(PAGE.replace("__TITLE__", html.escape("คลังตัวละคร")).replace("__DATA__", text), "utf-8")  # fmt: skip
    return {"characters": len(rows), "file": str(file)}


PAGE = """<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__</title><style>
:root{--ink:#23252b;--soft:#646874;--line:#dcdad3;--paper:#f7f5ef;--card:#fff;--accent:#1f5f8b}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.6 "Sarabun","Noto Sans Thai","Thonburi",system-ui,sans-serif}
header{padding:28px clamp(16px,4vw,48px) 12px;max-width:1500px;margin:auto}h1{font-size:30px;line-height:1.3;margin:0}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:14px}
input,select,button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:10px;min-height:44px;padding:6px 12px}
input{flex:1 1 240px;min-width:0}select{max-width:210px;appearance:none;-webkit-appearance:none;padding-right:30px;background:var(--card) no-repeat right 12px center/10px url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23646874' stroke-width='1.6'/%3E%3C/svg%3E")}@media(max-width:600px){#f{display:grid!important;grid-template-columns:1fr 1fr;width:100%}#f select{max-width:none;width:100%;min-width:0}}button{cursor:pointer}button:hover{border-color:var(--ink)}:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
#n{color:var(--soft)}main{max-width:1500px;margin:auto;padding:12px clamp(16px,4vw,48px) 60px;display:grid;gap:20px;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr))}
.c{display:flex;flex-direction:column;text-align:left;padding:0;overflow:hidden;border-radius:14px;line-height:1.5}
.c .p{aspect-ratio:16/10;width:100%;object-fit:cover;display:block;background:#eae7de}.c .t{padding:12px 14px 14px}.c b{font-size:19px}.c p{margin:2px 0 8px;color:var(--soft);font-size:15px}
.m{font-size:14px;color:var(--soft);display:flex;justify-content:space-between;gap:8px}
dialog{border:0;padding:0;border-radius:18px;width:min(1180px,calc(100vw - 24px));max-height:calc(100dvh - 24px);color:inherit;background:var(--card)}dialog::backdrop{background:#23252bb0}
.d{padding:22px clamp(16px,3vw,34px) 34px}.top{display:flex;justify-content:space-between;gap:12px;align-items:start}h2{font-size:28px;line-height:1.3;margin:0}h3{font-size:19px;margin:26px 0 8px}
.pal{display:flex;gap:6px;margin:10px 0}.pal i{width:34px;height:34px;border-radius:8px;border:1px solid var(--line)}
summary{cursor:pointer;min-height:44px;display:list-item;padding:8px 0}dl{display:grid;align-content:start;grid-template-columns:minmax(90px,150px) 1fr;gap:4px 14px;margin:8px 0}dt{color:var(--soft)}dd{margin:0}
.g{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))}.g.s{grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}
figure{margin:0}figure img{width:100%;border:1px solid var(--line);border-radius:12px;background:#fff;display:block}figcaption{font-size:14px;color:var(--soft);padding:4px 2px}
.two{display:grid;gap:4px 34px;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr))}ol{margin:8px 0;padding-left:26px}li.o{color:var(--soft)}li.done::marker{color:#2c7a4b}
model-viewer{width:100%;height:min(60vh,460px);background:#eceae3;border-radius:14px}.none{grid-column:1/-1;color:var(--soft);padding:40px 0}
</style></head><body><header><h1>__TITLE__</h1><div class="bar"><input id="q" type="search" placeholder="ค้นชื่อ นิสัย หรือหมวด" aria-label="ค้นหา"><span id="f" class="bar" style="margin:0"></span><button id="x">ล้างตัวกรอง</button><span id="n" role="status"></span></div></header><main id="m"></main><dialog id="d" aria-labelledby="h"></dialog>
<script>const D=__DATA__;
const $=s=>document.querySelector(s),el=(t,a={},...k)=>{const e=document.createElement(t);for(const[n,v]of Object.entries(a))n=="class"?e.className=v:n.startsWith("on")?e[n]=v:v!=null&&e.setAttribute(n,v);e.append(...k.filter(x=>x!=null));return e};
const STATE={"in design":"กำลังออกแบบ","in production":"กำลังผลิต","needs review":"รอคนตรวจ","ready":"พร้อมใช้"},ST={draft:"ร่าง",approved:"อนุมัติแล้ว"};
const th=(d,t)=>D.dims[d]?.terms[t]||t,pick={};
for(const r of D.rows)r.all=[r.id,r.slug,r.name,r.about,...r.projects,...r.facts.map(f=>f[1]),...Object.entries(r.tags).flatMap(([d,ts])=>ts.flatMap(t=>[t,th(d,t)]))].join(" ").toLowerCase();
const filter=(key,label,opts)=>{if(opts.length<2)return;const s=el("select",{"aria-label":label,onchange:e=>{pick[key]=e.target.value;draw()}},el("option",{value:""},label+": ทั้งหมด"),...opts.map(([v,t])=>el("option",{value:v},t)));$("#f").append(s)};
for(const d of D.shown){const n={};D.rows.forEach(r=>(r.tags[d]||[]).forEach(t=>n[t]=(n[t]||0)+1));filter("t:"+d,D.dims[d].th,Object.entries(n).sort((a,b)=>b[1]-a[1]).map(([t,k])=>[t,`${th(d,t)} (${k})`]))}
filter("p","งาน",[...new Set(D.rows.flatMap(r=>r.projects))].map(p=>[p,p]));filter("c","ชุดรวม",Object.keys(D.collections).map(c=>[c,c]));filter("s","ความพร้อม",[...new Set(D.rows.map(r=>r.ready))].map(s=>[s,STATE[s]||s]));
const fits=r=>$("#q").value.toLowerCase().split(/\\s+/).every(w=>r.all.includes(w))&&Object.entries(pick).every(([k,v])=>!v||(k=="p"?r.projects.includes(v):k=="c"?D.collections[v].includes(r.slug):k=="s"?r.ready==v:(r.tags[k.slice(2)]||[]).includes(v)));
function draw(){const got=D.rows.filter(fits);$("#n").textContent=`${got.length} จาก ${D.rows.length} ตัว`;$("#m").replaceChildren(...(got.length?got.map(r=>el("button",{class:"c",onclick:()=>open_(r)},r.cover?el("img",{class:"p",src:r.cover,alt:"",loading:"lazy"}):el("span",{class:"p",style:`background:${r.palette[0]||"#ddd"}`}),el("span",{class:"t"},el("b",{},r.name),el("p",{},r.about),el("span",{class:"m"},el("span",{},(r.tags.species||[]).slice(0,2).map(t=>th("species",t)).join(", ")),el("span",{},`${STATE[r.ready]||r.ready} ${r.done}/${r.of}`))))):[el("p",{class:"none"},"ไม่มีตัวละครที่ตรงกับตัวกรอง ลองล้างตัวกรองหรือค้นคำอื่น")]))}
function open_(r){location.hash=r.slug;const pics=r.files.filter(f=>f.src),sheet=pics.filter(f=>!f.kind.startsWith("anim_")&&!f.variant&&!f.label),moves=pics.filter(f=>f.kind.startsWith("anim_")),vars=pics.filter(f=>f.variant||(f.label&&f.kind=="concept")),rest=r.files.filter(f=>!f.src),fig=f=>el("figure",{},el("a",{href:f.src,target:"_blank"},el("img",{src:f.src,alt:`${r.name} ${f.title}`,loading:"lazy"})),el("figcaption",{},[f.title,f.variant,f.project,f.label].filter(Boolean).join(" · "))),part=(t,...k)=>k.flat().length?[el("h3",{},t),...k.flat()]:[];
const box=el("div",{class:"d"},el("div",{class:"top"},el("h2",{id:"h"},r.name),el("button",{onclick:()=>$("#d").close()},"ปิด")),el("p",{},r.about),el("div",{class:"pal"},...r.palette.map(c=>el("i",{style:`background:${c}`,title:c}))),
el("div",{class:"two"},el("dl",{},...Object.entries(r.tags).flatMap(([d,ts])=>[el("dt",{},D.dims[d].th),el("dd",{},ts.map(t=>th(d,t)).join(", "))])),el("dl",{},...r.facts.flatMap(([k,v])=>[el("dt",{},k),el("dd",{},v)]),...(r.projects.length?[el("dt",{},"ใช้ในงาน"),el("dd",{},r.projects.join(", "))]:[]),...(r.keep.length?[el("dt",{},"ห้ามเปลี่ยน"),el("dd",{},r.keep.join(", "))]:[]),el("dt",{},"สถานะ"),el("dd",{},`${ST[r.status]||r.status} รุ่น ${r.v}`),el("dt",{},"เรียกใช้ในบท"),el("dd",{},el("code",{},`character: {from: ${r.slug}}`)))),
...part("โมเดลสามมิติ",r.model?[el("div",{id:"v"},el("button",{onclick:()=>model(r)},"เปิดโมเดลหมุนดู"))]:[]),...part("ท่าเคลื่อนไหว",moves.length?[el("div",{class:"g s"},...moves.map(fig))]:[]),...part("แผ่นงาน",sheet.length?[el("div",{class:"g"},...sheet.map(fig))]:[]),...part("หน้าตาแบบอื่น",vars.length?[el("div",{class:"g"},...vars.map(fig))]:[]),
...part("ขั้นตอนผลิต",r.steps.map(p=>el("details",{open:p.done==r.done&&p.of==r.of?"":null},el("summary",{},[p.for,p.work,`${p.done}/${p.of}`].filter(Boolean).join(" · ")),el("ol",{},...p.rows.filter(s=>s[1]!="not needed").map(s=>el("li",{class:s[1]=="done"?"done":"o"},s[0]+(s[1]=="done"?" เสร็จแล้ว":`: ${s[2].join(", ")}`))))))),...part("ไฟล์อื่นในคลัง",rest.length?[el("ul",{},...rest.map(f=>el("li",{},f.name)))]:[]));$("#d").replaceChildren(box);$("#d").open||$("#d").showModal();$("#d").scrollTop=0}
function model(r){const go=()=>{const b=atob(window.MODEL),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);const v=el("model-viewer",{src:URL.createObjectURL(new Blob([u],{type:"model/gltf-binary"})),"camera-controls":"",loading:"eager",autoplay:"","shadow-intensity":"1",alt:r.name}),s=el("select",{"aria-label":"ท่า",onchange:e=>v.animationName=e.target.value});const fill=()=>s.options.length||s.replaceChildren(...v.availableAnimations.map(a=>el("option",{},a)));v.addEventListener("load",fill);let k=0;const t=setInterval(()=>{fill();(s.options.length||++k>60)&&clearInterval(t)},500);$("#v").replaceChildren(v,s)};
const load=(src,then,type)=>{const s=el("script",{src,type});s.onload=then;s.onerror=()=>$("#v").replaceChildren("เปิดโมเดลไม่ได้ ต้องต่ออินเทอร์เน็ตเพื่อโหลดตัวแสดงผล");document.head.append(s)};load(r.model,()=>customElements.get("model-viewer")?go():load(D.viewer,go,"module"))}
$("#q").oninput=draw;$("#x").onclick=()=>{$("#q").value="";for(const k in pick)delete pick[k];document.querySelectorAll("#f select").forEach(s=>s.value="");draw()};$("#d").onclose=()=>history.replaceState(null,"",location.pathname);draw();const at=D.rows.find(r=>"#"+r.slug==location.hash);at&&open_(at)</script></body></html>"""
