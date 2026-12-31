# Character library

One place for every character of ours: who it is, how it is classed, what it looks like, every file of it with its
versions and rights, and what is still missing before it can go into a film, a game, a webtoon or a clip. `prod character
make` draws the files; a story takes a character by name.

- Words, fields, files and works, term by term: [CHARACTERS-DATA.md](CHARACTERS-DATA.md) (generated)
- All commands: `prod character help`

## คู่มือสั้น

```bash
prod character                                    # ใครอยู่ในคลังบ้าง
prod character list ใจร้อน --tag species=robot     # ค้นด้วยคำและหมวด
prod character page                               # เปิดหน้าดูคลัง มีตัวกรอง ภาพ ท่าทาง และโมเดล
prod character draft mali "หุ่นยนต์รดน้ำต้นไม้ ใจเย็น"   # ให้ AI ในเครื่องร่างประวัติแล้ววาดให้ดู
prod character new mali.yaml --template mascot     # เขียนเองจากแม่แบบ
prod character make somjeed WORK=game-3d           # วาดเฉพาะที่งานนี้ต้องใช้และยังขาด
prod character make somjeed IDEAS=4                # ลองหน้าตาแบบอื่น 4 แบบ
prod character make somjeed STYLE=clay KINDS=concept   # ลองสไตล์อื่น
prod character show somjeed --work game-3d         # 13 ขั้นตอน อะไรเสร็จ อะไรขาด
prod character check somjeed                       # ไฟล์เปิดได้ไหม สีและสัดส่วนตรงไหม
prod character review somjeed concept approved     # คนตรวจแบบ (AI อนุมัติแทนไม่ได้)
prod character tasks somjeed --work game-3d --yes  # ทำ Task ของขั้นที่ค้าง และปิดอันที่เสร็จ
prod character export somjeed                      # โฟลเดอร์ส่งงานพร้อมรายการสิทธิ์
```

ใช้ในเรื่อง (`stickman.yaml`):

```yaml
character: {from: phan}
friend: {from: somjeed, variant: rain}
shots:
  a: {seconds: 3, morph: {into: {from: phan, variant: wolf}, at: 1}}   # แปลงร่าง
```

แก้ข้อมูล: `prod character get somjeed > s.yaml` แก้เฉพาะบรรทัดที่ต้องการในไฟล์ใหม่ แล้ว `prod character edit somjeed
change.yaml --if-version 3` ทุกครั้งเป็นรุ่นใหม่ ย้อนกลับด้วย `restore` ได้เสมอ ถ้าหน้าตาเปลี่ยน ไฟล์เก่าจะขึ้นว่า
"of an older look" และ `make` จะวาดใหม่ให้

## Why it was built: what there was and what was missing

| Before | Gap | Now |
|---|---|---|
| `prod series` keeps the people of one series | nobody could be used in another work, no tags, no files | a record for each character, joined to any number of projects |
| `character2d`, `charsheet`, `sticker`, `model3d`, `rig`, `facerig`, `mocap`, `anime`, `manga`, `gen` make single things from files that are pushed | nothing knew which files belong to whom, or which are missing | every file is an asset of a character with kind, version, licence and model; `add` takes what those tools made |
| the stickman renderer draws people | no animals, creatures, robots, ghosts or things | 80 kinds of beings and 15 body plans that move, talk and hold things in the same stories |
| `prod rights`, the works register of the business catalog | a job knows its models, a character did not know its rights | rights in the record, the source of every file, open points listed at export |
| the task service, the knowledge store, `prod-mcp` | not tied to characters | tasks for open steps, MCP tools for AI and OpenBot |

Nothing was replaced: the library sits beside these tools and calls them.

## Architecture

```mermaid
flowchart LR
  M["Mac: prod character"] --> C["prod-character (CLI)"]
  A["AI, OpenBot: prod-mcp"] --> C
  C --> S[("library.db + files/")]
  J["prod ai character (job, GPU queue)"] --> B["Blender: the renderer of the stories"]
  J --> S
  T["stickman.yaml: from: somjeed"] --> S
  C --> K["task service"]
  C --> G["page/: gallery"]
```

| Part | File |
|---|---|
| words and fields | `prod_character_terms.yaml`, `prod_character_fields.yaml`, read by `prod_character_terms.py` |
| what is needed, the 13 steps, readiness, rights | `prod_character_rules.yaml`, `prod_character_rules.py` |
| records, versions, files, reviews, packs | `prod_character_store.py` |
| record to drawing recipe, list of pictures | `prod_character_look.py` |
| Blender: pictures, cut-out parts, cubes and clay | `prod_character_blend.py` |
| Blender: `.glb` with bones, moves and blend shapes | `prod_character_model.py` |
| 2D finishes (ink, pixel, paper, manga ..) | `prod_character_style.py` |
| sheets, sprites, guides, keeping them | `prod_character_build.py` |
| drafts, tags, other looks, checks, tasks | `prod_character_ai.py` |
| characters in stories | `prod_character_cast.py`, `prod_stickman_being.py`, `prod_stickman_being_blend.py` |
| gallery | `prod_character_page.py` |
| commands and the job | `prod_character.py`, `prod-character`, `prod character` in `mac/prod` |
| templates and original samples; six villains are the collection `villains` | `prod_character_samples.yaml` |
| Blender: eyes, mouths, hair and masks that frighten | `prod_stickman_scary.py` |

The library lives on WSL in `~/art/characters` (`CHARACTER_ROOT` moves it), inside the nightly backup of `~/art`:

```
library.db     SQLite, the truth        records/<slug>.yaml   every record, readable without the program
files/ab/<sha256>  each file once       backup/<day>.db       a copy before the first change of a day, 30 days
terms/*.yaml   words and fields of your own     page/  export/   made again at any time
```

## Schema

`character` (id, slug, status, version, archived, record as JSON) with one row in `revision` for every version;
`tag` (character, dimension, term, project), `relation`, `link` (character to project), `place` (projects and universes, a
project may have a kind of work, a universe and a task), `collection`; `asset` (kind, variant, project, label, status, shared)
with `asset_version` (sha256, name, size, source, the record version it was made from, fingerprint) and `asset_use` for shared
files; `review`; `event` (who did what, when). A change needs the version that was read, so two at once lose nothing.

File names: `<slug>[_<variant>][_@<project>]_<kind>[_<label>]_v001.<ending>`.

## API

- **CLI**: every command takes `--json`; exit 0 done, 2 with a reason on stderr.
- **MCP** (`prod-mcp`): `prod_characters` (search, one character with files and progress, check), `prod_character_terms`,
  `prod_character_save` (new, or a change with `if_version`), and `prod_run` with `tool: character`. There is no tool to
  approve, archive or sell, and an AI cannot change the rights of a character: those are a person's.
- **Python**: `Store().search("ใจร้อน", {"species": ["robot"]})`, `.get(who, variant=, project=)`, `.add(who, kind, file, source=)`;
  `prod_character_rules.progress(store, who, project)`; `prod_character_build.build(store, who, kinds)`.
- **Games**: `sprites` is a PNG with a JSON atlas (frames, tags with fps and loop, pivot at the feet); `model3d` is a `.glb` with
  skeleton, clips `idle walk run jump action` and 24 blend shapes; `parts2d` is a zip with pivots for cut-out rigs.

## Production by kind of work

The files a character needs follow from its own body and the work: who has no hands has no hand sheet, a webtoon needs no rig,
a tree does not run. `prod character show <who> --work <work>` says so for each. Steps: brief, narrative, exploration, concept,
**design review (a person)**, model sheet, build, texture, rig, animation, quality check, export, registration (needs rights and
**final approval by a person**).

## AI, cost and approval

All pictures come from Blender on our own GPU, no picture model is used, so there is no cost and no doubt about whose
they are. Drafts of records use the language model that is here already (Qwen3-4B-Instruct, Apache-2.0, offline). A draft says so in its
rights and stays `ask` for commercial use until a person decides. Pictures of other tools come in with `add`, which asks for tool,
model and licence; `export` lists what is still open.

A file counts for a step only when it shows the character as it is now: a new colour, species or style, or a look of its
own in the project, makes the older pictures `of an older look`; a costume or `STYLE=` never stands for the character
itself. A file that is replaced has to be checked and exported again. `pack` carries every version of the record and the
files, the reviews, shared parts and collections; `unpack` takes all of it in or nothing. The log of events stays behind,
so a character that came in is checked and exported anew.

## Making it larger without code

A file in `~/art/characters/terms/` adds a dimension, terms, other names and checked fields:

```yaml
dimensions:
  zodiac: {name: "Zodiac | ราศี", one: true, groups: {Fire: ["Aries | เมษ", "Leo | สิงห์"]}}
  species: {groups: {Thai: ["Krasue | กระสือ | หัวลอย"]}}
fields: {blood: {name: Blood, th: กรุ๊ปเลือด, kind: text, choices: [A, B, O, AB]}}
```

Anything else a work needs goes under `custom:` in the record. A new kind of being is a row in `KINDS` of `prod_stickman_being.py`; a new
file kind or work is a row in `prod_character_rules.yaml`.

## Tests

| Level | Run |
|---|---|
| unit, data validation | `prod_character_test.py`: words, records, versions, two at once, packs, rules |
| integration | `prod_character_make_test.py`: every sample, species and style can be drawn; all files of seven kinds of work; stories; drafts; checks; tasks; page; commands |
| MCP | `prod_mcp_test.py` |
| end to end, real Blender | `prod_character_e2e.py` on WSL |
| a library in use | `prod character health`: database, histories, every file against its sha256 |

## Limits

- Our own cartoon look. Realistic, semi-realistic and anime styles are made with `prod ai gen` and brought in with `add`.
- Live2D files need a program that the owner has to install; the parts and pivots for it are made here.
- Traditional 2D frames, rotoscoping and motion capture go through `drawn`, `lineart` and `mocap`.
- Cubes (voxel) are pictures only, not a model.
- The colour and proportion check measures; it does not see whether a face is right. That is what the review is for.
