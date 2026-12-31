# Character library: data dictionary

Written by `prod character dictionary` from `prod_character_*.yaml`; a test compares the two. How it all fits together: [CHARACTERS.md](CHARACTERS.md).

## Fields of a record

| field | kind | Thai | what it holds |
|---|---|---|---|
| `name` | text | ชื่อ | ชื่อที่ใช้เรียก |
| `name_en` | text | ชื่ออังกฤษ | ใช้ในชื่อไฟล์และงานต่างประเทศ |
| `also` | list | ชื่ออื่น | ฉายา ชื่อเล่น |
| `about` | text | สรุปตัวละคร | หนึ่งถึงสามประโยคว่าเป็นใคร |
| `brief` | text | บรีฟ | โจทย์และสิ่งที่ค้นคว้ามา |
| `biography` | text | ประวัติ | ชีวิตที่ผ่านมา |
| `backstory` | text | ปมหลัง | เหตุการณ์ที่ทำให้เป็นแบบนี้ |
| `birthday` | text | วันเกิด | วันเกิดในเรื่อง |
| `age_years` | number | อายุ (ปี) | อายุเป็นตัวเลข ถ้ารู้ |
| `motivation` | text | แรงจูงใจ | ทำไมถึงทำ |
| `goals` | list | เป้าหมาย | อยากได้อะไร |
| `conflict` | text | ความขัดแย้ง | อะไรขวางอยู่ ทั้งในใจและภายนอก |
| `fears` | list | ความกลัว | กลัวอะไร |
| `strengths` | list | จุดแข็ง | เก่งอะไร |
| `weaknesses` | list | จุดอ่อน | พลาดตรงไหน |
| `values` | list | สิ่งที่ยึดถือ | ไม่ยอมเสียอะไร |
| `secret` | text | ความลับ | สิ่งที่คนอื่นไม่รู้ |
| `arc` | text | พัฒนาการ | ต้นเรื่องกับท้ายเรื่องต่างกันอย่างไร |
| `relations` | rows | ความสัมพันธ์ | to: ตัวละคร, kind: ความสัมพันธ์, note: รายละเอียด |
| `anatomy` | table | สัดส่วนร่างกาย | height_cm, heads (สูงกี่หัว), legs, arms, wings, tail และอื่นๆ |
| `silhouette` | text | เงา | จำได้จากเงาตรงไหน |
| `face` | text | ใบหน้า | จุดเด่นของหน้า |
| `hair` | text | ผม | ทรงและสี |
| `skin` | text | ผิว ขน หรือเกล็ด | สีและผิวสัมผัส |
| `eyes` | text | ดวงตา | รูปและสี |
| `clothing` | text | เสื้อผ้า | ชุดประจำ |
| `accessories` | list | เครื่องประดับ | ของที่ติดตัว |
| `props` | list | ของประจำตัว | ของที่ถือหรือใช้ |
| `palette` | table | ชุดสี | ชื่อสี: #rrggbb สูงสุด 12 สี |
| `materials` | list | วัสดุ | ผ้า โลหะ ขน |
| `textures` | list | พื้นผิว | เรียบ หยาบ เงา |
| `look` | table | สูตรวาด | สิ่งที่ prod ใช้วาดตัวละครนี้ (build: person หรือ creature) |
| `must_keep` | list | ห้ามเปลี่ยน | สิ่งที่ต้องเหมือนเดิมทุกภาพ |
| `avoid` | list | ห้ามทำ | สิ่งที่ห้ามวาดหรือห้ามพูด |
| `voice` | table | เสียง | about, pitch (-12 ถึง 12), speed, tool, sample |
| `speech` | text | วิธีพูด | คำติดปาก คำลงท้าย |
| `behavior` | text | นิสัยที่เห็นได้ | ทำอะไรบ่อย |
| `gestures` | list | ท่าประจำ | ท่ามือหรือท่าทาง |
| `manner` | text | จังหวะการเคลื่อนไหว | เร็ว ช้า หนัก เบา |
| `abilities` | list | ความสามารถ | ทำอะไรได้ |
| `skills` | list | ทักษะ | ฝึกมา |
| `powers` | list | พลัง | เหนือธรรมชาติ |
| `limits` | list | ข้อจำกัด | ทำอะไรไม่ได้ ต้องแลกกับอะไร |
| `world` | text | โลก | โลกที่อยู่ |
| `universe` | text | จักรวาล | รหัสจักรวาลในคลัง |
| `timeline` | rows | เส้นเวลา | when: เมื่อไร, what: เกิดอะไร, project: ในงานไหน |
| `projects` | rows | งานที่ใช้ | project: รหัสงาน, work: ชนิดงาน, tags: บทบาทในงานนั้น, look: ส่วนที่ต่างในงานนั้น |
| `variants` | table | ตัวแปร | ชื่อ: {kind: costume, age, style, form, season หรือ other, about, changes: ส่วนที่ต่าง} |
| `rights` | table | สิทธิ์ | owner, made_by, basis, licence, commercial (yes, no, ask), third_party, ai (used, tools, human) |
| `custom` | table | ช่องเพิ่มเอง | อะไรก็ได้ที่งานต้องใช้ |

## Kinds of files

| kind | Thai | endings | made by |
|---|---|---|---|
| `concept` | ภาพแนวคิด | png jpg webp svg | sheets |
| `model_sheet` | แผ่นแบบตัวละคร | png pdf svg | sheets |
| `turnaround` | รอบตัว หน้า ข้าง หลัง 3/4 | png webp | sheets |
| `anatomy` | สัดส่วนร่างกาย | png svg | sheets |
| `silhouette` | เงาดำ | png svg | sheets |
| `expressions` | แผ่นสีหน้า | png webp svg | sheets |
| `mouths` | แผ่นรูปปาก | png webp svg | sheets |
| `hands` | แผ่นท่ามือ | png webp svg | sheets |
| `poses` | แผ่นท่าทาง | png webp svg | sheets |
| `costumes` | แผ่นเสื้อผ้า | png webp svg | sheets |
| `props` | แผ่นของประจำตัว | png webp svg | sheets |
| `palette` | แผ่นสีและวัสดุ | png svg json | sheets |
| `heights` | แผ่นเทียบความสูง | png webp svg | sheets |
| `style_guide` | คู่มือตัวละคร | md pdf html | text |
| `model3d` | โมเดลสามมิติ | glb gltf blend fbx obj usdz | sheets |
| `rig` | โครงกระดูก | glb blend fbx json moc3 | sheets |
| `blend_shapes` | รูปหน้าที่ผสมได้ | glb blend fbx | sheets |
| `texture` | พื้นผิว วัสดุ UV | png jpg webp zip json | sheets |
| `sprites` | ภาพ Sprite | png webp json zip | sheets |
| `parts2d` | ชิ้นส่วนสองมิติ | png svg zip psd | sheets |
| `anim_idle` | ยืนรอ | mp4 webm gif webp glb png | sheets |
| `anim_walk` | เดิน | mp4 webm gif webp glb png | sheets |
| `anim_run` | วิ่ง | mp4 webm gif webp glb png | sheets |
| `anim_jump` | กระโดด | mp4 webm gif webp glb png | sheets |
| `anim_action` | ท่าเฉพาะตัว | mp4 webm gif webp glb png | sheets |
| `anim_face` | สีหน้าเคลื่อนไหว | mp4 webm gif webp glb png | sheets |
| `voice` | โปรไฟล์เสียง | md wav mp3 json | text |
| `performance` | อ้างอิงการแสดง | mp4 md wav bvh webm | text |
| `other` | อื่นๆ | * | hand |

## Kinds of work and what each needs

For a person with two legs who speaks, wears clothes and holds something; who has no hands or no face needs less.

| work | medium | method | files |
|---|---|---|---|
| `animation-2d` แอนิเมชันสองมิติ | animation | digital-2d | concept, model_sheet, turnaround, anatomy, silhouette, expressions, mouths, hands, poses, costumes, props, palette, heights, style_guide, anim_idle, anim_walk, anim_action, anim_face, voice, performance |
| `animation-3d` แอนิเมชันสามมิติ | animation | 3d | concept, model_sheet, turnaround, anatomy, silhouette, expressions, mouths, hands, poses, costumes, props, palette, heights, style_guide, model3d, rig, blend_shapes, texture, anim_idle, anim_walk, anim_action, anim_face, voice, performance |
| `stop-motion` ถ่ายทีละภาพ | animation | stop-motion | concept, model_sheet, turnaround, anatomy, silhouette, expressions, mouths, hands, poses, costumes, props, palette, heights, style_guide, texture, anim_idle, anim_walk, anim_action, anim_face, voice, performance |
| `game-2d` เกมสองมิติ | game | pixel-animation | concept, model_sheet, turnaround, silhouette, expressions, mouths, poses, costumes, props, palette, heights, style_guide, sprites, anim_idle, anim_walk, anim_run, anim_jump, anim_action, voice, performance |
| `game-3d` เกมสามมิติ | game | 3d | concept, model_sheet, turnaround, anatomy, silhouette, expressions, mouths, poses, costumes, props, palette, heights, style_guide, model3d, rig, blend_shapes, texture, anim_idle, anim_walk, anim_run, anim_jump, anim_action, voice, performance |
| `film` ภาพยนตร์ | film | 3d | concept, model_sheet, turnaround, anatomy, silhouette, expressions, mouths, hands, poses, costumes, props, palette, heights, style_guide, model3d, rig, blend_shapes, texture, anim_idle, anim_walk, anim_action, anim_face, voice, performance |
| `short` คลิปสั้น | short-video | cel-shaded-3d | concept, model_sheet, turnaround, anatomy, silhouette, expressions, mouths, hands, poses, costumes, props, palette, heights, style_guide, model3d, rig, blend_shapes, texture, anim_idle, anim_walk, anim_action, anim_face, voice, performance |
| `webtoon` เว็บตูน | webtoon-series | still | concept, model_sheet, turnaround, silhouette, expressions, hands, poses, costumes, props, palette, heights, style_guide |
| `comics` การ์ตูนเล่ม | comics | still | concept, model_sheet, turnaround, silhouette, expressions, hands, poses, costumes, props, palette, heights, style_guide |
| `illustration` ภาพประกอบ | illustration | still | concept, model_sheet, silhouette, expressions, costumes, props, palette, style_guide |
| `digital-art` ศิลปะดิจิทัล | digital-art | still | concept, model_sheet, silhouette, expressions, costumes, props, palette, style_guide |

## Steps of the production

1. Character Brief and Research (บรีฟและค้นคว้า)
2. Narrative and Personality Design (บทบาทและบุคลิก)
3. Visual Exploration (ลองหลายหน้าตา)
4. Concept Design (แบบแนวคิด)
5. Design Review (ตรวจแบบ)
6. Model Sheet and Asset Preparation (แผ่นแบบและเตรียมของ)
7. Modeling or Illustration (ปั้นหรือวาด)
8. Texturing and Materials (พื้นผิวและวัสดุ)
9. Rigging (ใส่โครงกระดูก)
10. Animation and Performance (ท่าทางและการแสดง)
11. Quality Validation (ตรวจคุณภาพ)
12. Export and Publishing (ส่งออก)
13. Asset Registration and Reuse (ขึ้นทะเบียนและใช้ซ้ำ)

## `role` บทบาทในเรื่อง

| term | Thai | group | meaning |
|---|---|---|---|
| `protagonist` | ตัวเอก | Leads | เรื่องเดินไปกับคนนี้ |
| `deuteragonist` | ตัวละครหลักอันดับสอง | Leads | สำคัญรองจากตัวเอก |
| `tritagonist` | ตัวละครหลักอันดับสาม | Leads | สำคัญเป็นอันดับสาม |
| `hero` | วีรบุรุษ | Leads | สู้เพื่อผู้อื่น |
| `anti-hero` | ตัวเอกนอกกรอบวีรบุรุษ | Leads | เป็นตัวเอกแต่ไม่ยึดค่านิยมวีรบุรุษ |
| `false-protagonist` | ตัวเอกลวง | Leads | ดูเหมือนตัวเอกแล้วเรื่องย้ายไปหาคนอื่น |
| `ensemble` | กลุ่มตัวละครร่วม | Leads | หลายคนสำคัญเท่ากัน |
| `antagonist` | ฝ่ายตรงข้าม | Opposition | ขัดขวางตัวเอก |
| `villain` | ตัวร้าย | Opposition | ตั้งใจทำร้ายผู้อื่น |
| `anti-villain` | ตัวร้ายที่น่าเห็นใจ | Opposition | มีเจตนาหรือคุณสมบัติที่น่าเห็นใจ |
| `rival` | คู่แข่ง | Opposition | แข่งเรื่องเดียวกับตัวเอก |
| `henchman` | ลูกน้องตัวร้าย | Opposition | ทำงานให้ตัวร้าย |
| `supporting-character` | ตัวละครสมทบ | Support | ช่วยให้เรื่องเดิน |
| `sidekick` | คู่หู | Support | ไปกับตัวเอกตลอด |
| `mentor` | ผู้ชี้แนะ | Support | สอนหรือเตือนตัวเอก |
| `love-interest` | คนรัก | Support | เกี่ยวข้องกับความรักของตัวเอก |
| `foil` | ตัวเปรียบต่าง | Support | ทำให้เห็นลักษณะของอีกคนชัดขึ้น |
| `confidant` | ผู้รับฟัง | Support | เก็บความลับและฟังความในใจ |
| `comic-relief` | ตัวสร้างเสียงหัวเราะ | Support | ผ่อนอารมณ์ของเรื่อง |
| `guardian` | ผู้พิทักษ์ | Support | เฝ้าด่านหรือปกป้อง |
| `trickster` | ตัวเจ้าเล่ห์ | Function | สร้างความปั่นป่วน |
| `herald` | ผู้นำข่าว | Function | นำเหตุการณ์ที่จุดชนวนเรื่อง |
| `catalyst` | ผู้กระตุ้น | Function | ทำให้คนอื่นเปลี่ยน |
| `narrator` | ผู้เล่าเรื่อง | Function | เล่าให้ผู้ชมฟัง |
| `victim` | ผู้ถูกกระทำ | Function | เรื่องเกิดกับคนนี้ |
| `background` | ตัวละครประกอบฉาก | Function | เติมฉากให้มีชีวิต |
| `cameo` | ตัวละครรับเชิญ | Function | โผล่มาสั้นๆ |

## `species` สายพันธุ์

| term | Thai | group | meaning |
|---|---|---|---|
| `human` | มนุษย์ | Human and humanoid |  |
| `superhuman` | มนุษย์เหนือธรรมชาติ | Human and humanoid |  |
| `mutant` | มนุษย์กลายพันธุ์ | Human and humanoid |  |
| `humanoid` | คล้ายมนุษย์ | Human and humanoid |  |
| `elf` | เอลฟ์ | Human and humanoid |  |
| `dwarf` | คนแคระ | Human and humanoid |  |
| `orc` | ออร์ก | Human and humanoid |  |
| `giant` | ยักษ์ | Human and humanoid |  |
| `fairy` | ภูต | Human and humanoid |  |
| `beastfolk` | เผ่ามนุษย์สัตว์ | Human and humanoid | คนที่มีหูหรือหางสัตว์ |
| `merfolk` | เงือก | Human and humanoid |  |
| `animal` | สัตว์ | Animal |  |
| `domestic-animal` | สัตว์เลี้ยง | Animal |  |
| `wild-animal` | สัตว์ป่า | Animal |  |
| `aquatic-creature` | สัตว์น้ำ | Animal |  |
| `bird` | นก | Animal |  |
| `reptile` | สัตว์เลื้อยคลาน | Animal |  |
| `insect` | แมลง | Animal |  |
| `prehistoric-creature` | สัตว์ดึกดำบรรพ์ | Animal |  |
| `anthropomorphic` | สัตว์ที่ทำตัวเหมือนคน | Animal | ยืน พูด และใส่เสื้อผ้าได้ |
| `hybrid` | สิ่งมีชีวิตลูกผสม | Animal |  |
| `mythological-creature` | สัตว์ในตำนาน | Fantasy and supernatural | เช่น พญานาค ครุฑ กิเลน |
| `monster` | สัตว์ประหลาด | Fantasy and supernatural |  |
| `dragon` | มังกร | Fantasy and supernatural |  |
| `demon` | ปีศาจ | Fantasy and supernatural |  |
| `angel` | เทวดา | Fantasy and supernatural |  |
| `deity` | เทพเจ้า | Fantasy and supernatural |  |
| `ghost` | ผี | Fantasy and supernatural |  |
| `spirit` | วิญญาณ | Fantasy and supernatural |  |
| `undead` | ผู้ไม่ตาย | Fantasy and supernatural |  |
| `zombie` | ซอมบี้ | Fantasy and supernatural |  |
| `skeleton` | โครงกระดูก | Fantasy and supernatural |  |
| `vampire` | แวมไพร์ | Fantasy and supernatural |  |
| `werewolf` | มนุษย์หมาป่า | Fantasy and supernatural |  |
| `elemental` | ธาตุ | Fantasy and supernatural | เกิดจากไฟ น้ำ ดิน ลม |
| `slime` | สไลม์ | Fantasy and supernatural |  |
| `robot` | หุ่นยนต์ | Science fiction |  |
| `android` | แอนดรอยด์ | Science fiction | หุ่นที่ดูเหมือนคน |
| `cyborg` | ไซบอร์ก | Science fiction | คนที่มีส่วนเป็นเครื่องจักร |
| `artificial-intelligence` | ปัญญาประดิษฐ์ | Science fiction |  |
| `alien` | มนุษย์ต่างดาว | Science fiction |  |
| `clone` | โคลน | Science fiction |  |
| `bioengineered-creature` | สิ่งมีชีวิตดัดแปลงพันธุกรรม | Science fiction |  |
| `nanotech-entity` | สิ่งมีชีวิตนาโน | Science fiction |  |
| `living-object` | สิ่งของมีชีวิต | Object and abstract |  |
| `living-vehicle` | ยานพาหนะมีชีวิต | Object and abstract |  |
| `living-plant` | พืชมีชีวิต | Object and abstract |  |
| `living-food` | อาหารมีชีวิต | Object and abstract |  |
| `mascot` | มาสคอต | Object and abstract |  |
| `shape-character` | ตัวละครรูปทรง | Object and abstract |  |
| `abstract-entity` | ตัวละครนามธรรม | Object and abstract |  |
| `energy-being` | สิ่งมีชีวิตพลังงาน | Object and abstract |  |
| `personification` | แนวคิดที่กลายเป็นตัวละคร | Object and abstract | เช่น เวลา ความตาย ความรัก |

## `style` สไตล์ภาพ

| term | Thai | group | meaning |
|---|---|---|---|
| `realistic` | สมจริง | Realistic |  |
| `hyperrealistic` | สมจริงสุดขีด | Realistic |  |
| `semi-realistic` | กึ่งสมจริง | Realistic |  |
| `cartoon-realism` | การ์ตูนกึ่งจริง | Realistic |  |
| `anime` | อนิเมะ | Drawn |  |
| `manga` | มังงะ | Drawn |  |
| `cartoon` | การ์ตูน | Drawn |  |
| `comic` | คอมิก | Drawn |  |
| `webtoon` | เว็บตูน | Drawn |  |
| `chibi` | จิบิ | Drawn |  |
| `super-deformed` | สัดส่วนหดสั้น | Drawn |  |
| `caricature` | ภาพล้อ | Drawn |  |
| `rubber-hose` | แขนขาท่อยาง | Drawn |  |
| `line-art` | ลายเส้น | Drawn |  |
| `flat-design` | แบนเรียบ | Drawn |  |
| `stick-figure` | ก้างปลา | Drawn |  |
| `silhouette` | เงาดำ | Drawn |  |
| `watercolor` | สีน้ำ | Drawn |  |
| `stylized-3d` | สามมิติแบบมีสไตล์ | 3D and pixels |  |
| `low-poly` | เหลี่ยมน้อย | 3D and pixels |  |
| `voxel` | ลูกบาศก์ | 3D and pixels |  |
| `cel-shaded` | สามมิติลงสีแบบการ์ตูน | 3D and pixels |  |
| `pixel-art` | พิกเซล | 3D and pixels |  |
| `clay` | ดินปั้น | Made by hand |  |
| `puppet` | หุ่นมือ | Made by hand |  |
| `paper-cutout` | กระดาษตัด | Made by hand |  |
| `felt` | ผ้าสักหลาด | Made by hand |  |
| `abstract` | นามธรรม | Beyond |  |
| `surrealist` | เหนือจริง | Beyond |  |
| `horror-stylized` | สยองแบบมีสไตล์ | Beyond |  |
| `experimental` | ทดลอง | Beyond |  |

## `shape` ภาษารูปทรง

| term | Thai | group | meaning |
|---|---|---|---|
| `circle` | วงกลม | Shapes | เป็นมิตร อ่อนโยน |
| `square` | สี่เหลี่ยม | Shapes | มั่นคง แข็งแรง |
| `triangle` | สามเหลี่ยม | Shapes | เฉียบคม อันตราย |
| `organic` | อิสระแบบธรรมชาติ | Shapes | มีชีวิต คาดเดายาก |
| `geometric` | เรขาคณิต | Shapes | เป็นระเบียบ ถูกสร้างขึ้น |
| `angular` | เหลี่ยมมุม | Shapes | แข็ง ตึง |
| `curved` | โค้งมน | Shapes | นุ่ม ไหลลื่น |
| `mixed` | ผสม | Shapes | หลายด้านในตัวเดียว |

## `body` รูปร่าง

| term | Thai | group | meaning |
|---|---|---|---|
| `slim` | ผอมบาง | Build |  |
| `average` | สมส่วน | Build |  |
| `athletic` | นักกีฬา | Build |  |
| `muscular` | กล้ามชัด | Build |  |
| `heavyset` | รูปร่างใหญ่ | Build |  |
| `stocky` | ล่ำสัน | Build |  |
| `petite` | ตัวเล็ก | Height |  |
| `tall` | สูง | Height |  |
| `short` | เตี้ย | Height |  |
| `elongated` | ยืดยาว | Beyond |  |
| `exaggerated` | สัดส่วนเกินจริง | Beyond |  |
| `amorphous` | ไม่มีรูปร่างตายตัว | Beyond |  |

## `structure` โครงร่างกาย

| term | Thai | group | meaning |
|---|---|---|---|
| `bipedal` | สองขา | Stands on |  |
| `quadrupedal` | สี่ขา | Stands on |  |
| `hexapedal` | หกขา | Stands on |  |
| `multipedal` | หลายขา | Stands on |  |
| `winged` | มีปีก | Moves by |  |
| `finned` | มีครีบ | Moves by |  |
| `serpentine` | ลำตัวยาวคล้ายงู | Moves by |  |
| `tentacled` | มีหนวด | Moves by |  |
| `floating` | ลอยตัว | Moves by |  |
| `wheeled` | มีล้อ | Moves by |  |
| `rooted` | มีราก อยู่กับที่ | Moves by |  |
| `modular` | ประกอบแยกชิ้นได้ | Made as |  |
| `shapeshifter` | เปลี่ยนรูปร่างได้ | Made as |  |
| `amorphous-body` | ตัวเหลวไม่มีโครง | Made as |  |

## `age` ช่วงวัย

| term | Thai | group | meaning |
|---|---|---|---|
| `infant` | ทารก | Life |  |
| `toddler` | เด็กวัยหัดเดิน | Life |  |
| `child` | เด็ก | Life |  |
| `preteen` | ก่อนวัยรุ่น | Life |  |
| `teenager` | วัยรุ่น | Life |  |
| `young-adult` | ผู้ใหญ่วัยต้น | Life |  |
| `adult` | ผู้ใหญ่ | Life |  |
| `middle-aged` | วัยกลางคน | Life |  |
| `elderly` | ผู้สูงอายุ | Life |  |
| `ancient` | เก่าแก่เหนือวัย | Beyond |  |
| `ageless` | ไม่มีอายุแน่นอน | Beyond |  |
| `immortal` | อมตะ | Beyond |  |

## `gender` เพศ

| term | Thai | group | meaning |
|---|---|---|---|
| `female` | หญิง | Gender |  |
| `male` | ชาย | Gender |  |
| `non-binary` | นอนไบนารี | Gender |  |
| `genderless` | ไม่มีเพศ | Gender |  |
| `unstated` | ไม่ระบุ | Gender |  |

## `archetype` ต้นแบบบุคลิก

| term | Thai | group | meaning |
|---|---|---|---|
| `innocent` | ผู้บริสุทธิ์ | Archetypes | มองโลกในแง่ดี |
| `everyman` | คนธรรมดา | Archetypes | ผู้ชมเห็นตัวเอง |
| `hero-archetype` | นักสู้ | Archetypes | กล้าหาญ มุ่งเอาชนะอุปสรรค |
| `caregiver` | ผู้ดูแล | Archetypes | ปกป้องผู้อื่น |
| `explorer` | นักสำรวจ | Archetypes | รักอิสระและการผจญภัย |
| `rebel` | กบฏ | Archetypes | ต่อต้านกรอบ |
| `lover` | คนรัก | Archetypes | ให้ความรักมาก่อน |
| `creator` | นักสร้าง | Archetypes | อยากสร้างสิ่งใหม่ |
| `jester` | ตัวตลก | Archetypes | ขี้เล่น |
| `sage` | นักปราชญ์ | Archetypes | แสวงหาความจริง |
| `magician` | ผู้เปลี่ยนแปลง | Archetypes | ทำให้สิ่งที่คิดเป็นจริง |
| `ruler` | ผู้ปกครอง | Archetypes | ต้องการระเบียบและการควบคุม |

## `personality` บุคลิก

| term | Thai | group | meaning |
|---|---|---|---|
| `introvert` | เก็บตัว | Social |  |
| `extrovert` | ชอบเข้าสังคม | Social |  |
| `ambivert` | กลางๆ | Social |  |
| `friendly` | เป็นมิตร | Social |  |
| `calm` | ใจเย็น | Emotional |  |
| `sensitive` | อ่อนไหว | Emotional |  |
| `hot-headed` | ใจร้อน | Emotional |  |
| `cheerful` | ร่าเริง | Emotional |  |
| `melancholic` | เศร้าซึม | Emotional |  |
| `genius` | อัจฉริยะ | Intellectual |  |
| `logical` | มีเหตุผล | Intellectual |  |
| `curious` | อยากรู้อยากเห็น | Intellectual |  |
| `naive` | ไร้เดียงสา | Intellectual |  |
| `compassionate` | มีเมตตา | Moral |  |
| `selfish` | เห็นแก่ตัว | Moral |  |
| `honest` | ซื่อสัตย์ | Moral |  |
| `deceptive` | หลอกลวง | Moral |  |
| `loyal` | ภักดี | Moral |  |
| `dominant` | ชอบควบคุม | Leadership |  |
| `assertive` | กล้าแสดงออก | Leadership |  |
| `passive` | ยอมตาม | Leadership |  |
| `cooperative` | ให้ความร่วมมือ | Leadership |  |
| `confident` | มั่นใจ | Mental |  |
| `timid` | ขี้อาย | Mental |  |
| `anxious` | วิตกกังวล | Mental |  |
| `fearless` | ไม่กลัวอะไร | Mental |  |
| `stubborn` | ดื้อ | Mental |  |
| `serious` | จริงจัง | Behavioral |  |
| `playful` | ขี้เล่น | Behavioral |  |
| `lazy` | ขี้เกียจ | Behavioral |  |
| `energetic` | พลังเยอะ | Behavioral |  |
| `clumsy` | ซุ่มซ่าม | Behavioral |  |
| `tidy` | เจ้าระเบียบ | Behavioral |  |
| `ruthless` | โหดเหี้ยม | Dark |  |
| `manipulative` | ชอบปั่น | Dark |  |
| `obsessive` | หมกมุ่น | Dark |  |
| `cynical` | มองโลกในแง่ร้าย | Dark |  |
| `reckless` | บ้าบิ่น | Chaotic |  |
| `impulsive` | หุนหันพลันแล่น | Chaotic |  |
| `unpredictable` | เดาไม่ได้ | Chaotic |  |
| `reserved` | สงวนท่าที | Mysterious |  |
| `secretive` | มีความลับ | Mysterious |  |
| `enigmatic` | ลึกลับ | Mysterious |  |

## `alignment` ศีลธรรม: only one

| term | Thai | group | meaning |
|---|---|---|---|
| `lawful-good` | ดีและยึดกฎ | Good |  |
| `neutral-good` | ทำสิ่งที่ดี | Good |  |
| `chaotic-good` | ทำดีตามวิถีตัวเอง | Good |  |
| `lawful-neutral` | ยึดกฎเป็นหลัก | Neutral |  |
| `true-neutral` | เป็นกลาง | Neutral |  |
| `chaotic-neutral` | ยึดอิสระเป็นหลัก | Neutral |  |
| `lawful-evil` | ชั่วอย่างเป็นระบบ | Evil |  |
| `neutral-evil` | ชั่วเพื่อประโยชน์ตน | Evil |  |
| `chaotic-evil` | ชั่วและไร้ระเบียบ | Evil |  |

## `occupation` อาชีพ

| term | Thai | group | meaning |
|---|---|---|---|
| `civilian` | คนทั่วไป | Civilian |  |
| `student` | นักเรียน | Civilian |  |
| `teacher` | ครู | Civilian |  |
| `office-worker` | พนักงานออฟฟิศ | Civilian |  |
| `farmer` | เกษตรกร | Civilian |  |
| `cook` | พ่อครัวแม่ครัว | Civilian |  |
| `rider` | ไรเดอร์ | Civilian |  |
| `military` | ทหาร | Military |  |
| `general` | แม่ทัพ | Military |  |
| `pilot` | นักบิน | Military |  |
| `law-enforcement` | ผู้รักษากฎหมาย | Law Enforcement |  |
| `police-officer` | ตำรวจ | Law Enforcement |  |
| `detective` | นักสืบ | Law Enforcement |  |
| `medical` | การแพทย์ | Medical |  |
| `doctor` | หมอ | Medical |  |
| `nurse` | พยาบาล | Medical |  |
| `science` | วิทยาศาสตร์ | Science |  |
| `scientist` | นักวิทยาศาสตร์ | Science |  |
| `inventor` | นักประดิษฐ์ | Science |  |
| `technology` | เทคโนโลยี | Technology |  |
| `engineer` | วิศวกร | Technology |  |
| `programmer` | โปรแกรมเมอร์ | Technology |  |
| `business` | ธุรกิจ | Business |  |
| `merchant` | พ่อค้าแม่ค้า | Business |  |
| `investor` | นักลงทุน | Business |  |
| `art` | ศิลปะ | Art |  |
| `artist` | ศิลปิน | Art |  |
| `musician` | นักดนตรี | Art |  |
| `actor` | นักแสดง | Art |  |
| `royalty` | ราชวงศ์ | Royalty |  |
| `king` | กษัตริย์ | Royalty |  |
| `queen` | ราชินี | Royalty |  |
| `prince` | เจ้าชาย | Royalty |  |
| `princess` | เจ้าหญิง | Royalty |  |
| `religious` | ศาสนา | Religious |  |
| `monk` | นักบวช | Religious |  |
| `fantasy` | แฟนตาซี | Fantasy |  |
| `wizard` | จอมเวท | Fantasy |  |
| `knight` | อัศวิน | Fantasy |  |
| `alchemist` | นักเล่นแร่แปรธาตุ | Fantasy |  |
| `adventure` | ผจญภัย | Adventure |  |
| `explorer-by-trade` | นักสำรวจอาชีพ | Adventure |  |
| `treasure-hunter` | นักล่าสมบัติ | Adventure |  |
| `sailor` | คนเรือ | Adventure |  |
| `criminal` | อาชญากรรม | Criminal |  |
| `thief` | โจร | Criminal |  |
| `con-artist` | นักต้มตุ๋น | Criminal |  |
| `science-fiction` | ไซไฟ | Science Fiction |  |
| `astronaut` | นักบินอวกาศ | Science Fiction |  |
| `space-researcher` | นักวิจัยอวกาศ | Science Fiction |  |
| `sports` | กีฬา | Sports |  |
| `athlete` | นักกีฬาอาชีพ | Sports |  |
| `fighter` | นักต่อสู้ | Sports |  |
| `no-occupation` | ไม่มีอาชีพ | None |  |

## `development` พัฒนาการของตัวละคร

| term | Thai | group | meaning |
|---|---|---|---|
| `dynamic` | เปลี่ยนไปตามเรื่อง | Kind |  |
| `static` | แก่นไม่เปลี่ยน | Kind |  |
| `round` | มีหลายมิติ | Kind |  |
| `flat` | มีด้านเดียวเด่นๆ | Kind |  |
| `stock` | ตามแบบแผนที่คุ้นเคย | Kind |  |
| `positive-arc` | โตไปในทางดี | Arc |  |
| `negative-arc` | เสื่อมถอยลง | Arc |  |
| `flat-arc` | ตัวเองไม่เปลี่ยน แต่เปลี่ยนคนรอบตัว | Arc |  |
| `redemption` | ไถ่บาป | Arc |  |
| `corruption` | ค่อยๆ ตกต่ำ | Arc |  |
| `fall` | สูญเสียสิ่งที่เคยยึดถือ | Arc |  |
| `transformation` | กลายเป็นอีกตัวตน | Arc |  |
| `coming-of-age` | ก้าวผ่านวัย | Arc |  |

## `method` วิธีผลิตแอนิเมชัน

| term | Thai | group | meaning |
|---|---|---|---|
| `traditional-2d` | วาดมือทีละเฟรม | 2D |  |
| `digital-2d` | วาดดิจิทัล | 2D |  |
| `cutout` | แยกชิ้นแล้วขยับ | 2D |  |
| `skeletal` | ใช้โครงกระดูกสองมิติ | 2D |  |
| `live2d` | ภาพวาดที่ขยับแบบ Live2D | 2D |  |
| `pixel-animation` | ภาพพิกเซลทีละเฟรม | 2D |  |
| `rotoscope` | วาดทับการเคลื่อนไหวจริง | 2D |  |
| `3d` | โมเดลสามมิติ | 3D |  |
| `cel-shaded-3d` | สามมิติที่ดูเป็นภาพวาด | 3D |  |
| `procedural` | ขยับด้วยการคำนวณ | 3D |  |
| `motion-capture` | จับการเคลื่อนไหวจริง | 3D |  |
| `performance-capture` | จับท่าทางและสีหน้า | 3D |  |
| `stop-motion` | ถ่ายทีละภาพ | By hand |  |
| `clay-animation` | ดินปั้น | By hand |  |
| `puppet-animation` | หุ่น | By hand |  |
| `paper-cutout-animation` | กระดาษตัด | By hand |  |
| `hybrid-method` | ผสมหลายเทคนิค | Mixed |  |
| `still` | ภาพนิ่ง | Mixed |  |

## `medium` สื่อที่ใช้

| term | Thai | group | meaning |
|---|---|---|---|
| `animation` | แอนิเมชัน | Media |  |
| `film` | ภาพยนตร์ | Media |  |
| `game` | เกม | Media |  |
| `webtoon-series` | เว็บตูนเป็นตอน | Media |  |
| `comics` | หนังสือการ์ตูน | Media |  |
| `illustration` | ภาพประกอบ | Media |  |
| `digital-art` | ศิลปะดิจิทัล | Media |  |
| `short-video` | คลิปสั้น | Media |  |
| `sticker` | สติกเกอร์ | Media |  |
| `book` | หนังสือ | Media |  |
| `merchandise` | สินค้า | Media |  |

## `genre` แนวเรื่อง

| term | Thai | group | meaning |
|---|---|---|---|
| `drama` | ดราม่า | Genres |  |
| `comedy` | ตลก | Genres |  |
| `romance` | รัก | Genres |  |
| `action` | แอ็กชัน | Genres |  |
| `adventure-story` | ผจญภัย | Genres |  |
| `fantasy-story` | แฟนตาซี | Genres |  |
| `science-fiction-story` | ไซไฟ | Genres |  |
| `horror` | สยองขวัญ | Genres |  |
| `mystery` | ลึกลับสืบสวน | Genres |  |
| `slice-of-life` | ชีวิตประจำวัน | Genres |  |
| `fable` | นิทาน | Genres |  |
| `education` | ความรู้ | Genres |  |
| `documentary` | สารคดี | Genres |  |
| `musical` | เพลง | Genres |  |
| `thriller` | ระทึกขวัญ | Genres |  |
| `historical` | ย้อนยุค | Genres |  |

## `setting` โลกของเรื่อง

| term | Thai | group | meaning |
|---|---|---|---|
| `ancient-times` | โบราณ | Time |  |
| `medieval` | ยุคกลาง | Time |  |
| `ayutthaya-and-rattanakosin` | อยุธยาและรัตนโกสินทร์ | Time |  |
| `modern` | ปัจจุบัน | Time |  |
| `near-future` | อนาคตอันใกล้ | Time |  |
| `far-future` | อนาคตไกล | Time |  |
| `timeless` | ไม่ระบุยุค | Time |  |
| `city` | เมือง | Place |  |
| `countryside` | ชนบท | Place |  |
| `sea` | ทะเล | Place |  |
| `forest` | ป่า | Place |  |
| `sky` | ท้องฟ้า | Place |  |
| `underground` | ใต้ดิน | Place |  |
| `space` | อวกาศ | Place |  |
| `dream-world` | โลกความฝัน | Place |  |
| `virtual-world` | โลกเสมือน | Place |  |

## `power` พลังและความสามารถ

| term | Thai | group | meaning |
|---|---|---|---|
| `no-powers` | ไม่มีพลังพิเศษ | Kind |  |
| `physical-power` | พลังกาย | Kind |  |
| `magic` | เวทมนตร์ | Kind |  |
| `element-control` | คุมธาตุ | Kind |  |
| `mind-power` | พลังจิต | Kind |  |
| `flight` | บินได้ | Kind |  |
| `shapeshifting` | แปลงร่าง | Kind |  |
| `healing` | รักษา | Kind |  |
| `technology-power` | พลังจากเทคโนโลยี | Kind |  |
| `knowledge` | ความรู้ | Kind |  |
| `luck` | โชค | Kind |  |

## `scale` ขนาดเมื่อเทียบกับคน: only one

| term | Thai | group | meaning |
|---|---|---|---|
| `tiny` | จิ๋ว | Size | เล็กกว่าฝ่ามือ |
| `small` | เล็ก | Size | ไม่ถึงเอว |
| `human-sized` | เท่าคน | Size |  |
| `large` | ใหญ่ | Size | สองเท่าของคน |
| `colossal` | มหึมา | Size | เท่าตึกขึ้นไป |

## `voice` เสียง

| term | Thai | group | meaning |
|---|---|---|---|
| `high-voice` | เสียงแหลม | Pitch |  |
| `middle-voice` | เสียงกลาง | Pitch |  |
| `low-voice` | เสียงทุ้ม | Pitch |  |
| `soft-spoken` | พูดเบา | Manner |  |
| `loud` | พูดดัง | Manner |  |
| `fast-talker` | พูดเร็ว | Manner |  |
| `slow-talker` | พูดช้า | Manner |  |
| `hoarse` | เสียงแหบ | Manner |  |
| `robotic` | เสียงหุ่นยนต์ | Manner |  |
| `childlike` | เสียงเด็ก | Manner |  |
| `whispering` | กระซิบ | Manner |  |
| `silent` | ไม่พูด | Manner |  |
| `animal-sounds` | ร้องแบบสัตว์ | Manner |  |

## `audience` ผู้ชม: only one

| term | Thai | group | meaning |
|---|---|---|---|
| `everyone` | ทุกวัย | Audience |  |
| `children` | เด็ก | Audience |  |
| `teens` | วัยรุ่น 13+ | Audience |  |
| `adults` | ผู้ใหญ่ 18+ | Audience |  |
