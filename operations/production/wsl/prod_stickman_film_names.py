"""The film library of prod ai stickman: every camera angle and technique by name (a part of
prod_stickman_film.py, which reads film: on a shot with it; FILM=1 makes a book of it with pictures).

A row: English name; other names | the name in Thai | what it feels like and when to use it | how.
how:  key=value ...    what it is in film: (see prod_stickman_film.py); _ is a space
      @ ...            something else in stickman.yaml that makes it, not a word for film:
      > ...            another tool of prod does it
      = ...            how the shots are written or follow each other: nothing to switch on
      - ...            not for a drawn character: why"""

GROUPS = {
    "angle": "มุมกล้อง",
    "size": "ขนาดภาพ",
    "side": "ทิศของกล้อง",
    "type": "ชนิดของช็อต",
    "move": "การเคลื่อนกล้อง",
    "lens": "เลนส์และออปติก",
    "focus": "โฟกัสและระยะชัด",
    "frame": "การจัดภาพ",
    "time": "เวลาและการเคลื่อนไหว",
    "special": "เทคนิคขั้นสูง",
    "light": "แสง",
    "cover": "ความต่อเนื่องและการเก็บภาพ",
    "edit": "การตัดต่อและรอยต่อ",
    "virtual": "กล้องเสมือน",
}

TEXT = {}
TEXT["angle"] = """
Eye Level | ระดับสายตา | เป็นกลาง เท่าเทียม ใช้กับฉากคุยทั่วไป | angle=eye
High Angle | มุมสูง | ตัวเล็ก อ่อนแอ โดนกดดัน | angle=high
Low Angle | มุมต่ำ | ดูใหญ่ มีอำนาจ มั่นใจ | angle=low
Bird's Eye View; birds eye; bird eye view | มุมนก มองลงตรงๆ | เห็นผังทั้งหมด โดดเดี่ยว เหมือนโชคชะตามองลงมา | angle=bird
Worm's Eye View; worms eye; worm eye view | มุมหนอน มองจากพื้นขึ้นไป | ยิ่งใหญ่ น่ากลัว เกินจริง | angle=worm
Overhead Angle; overhead; top shot | เหนือหัว | เห็นของบนโต๊ะหรือท่านอนชัด | angle=overhead
Dutch Angle; canted angle; dutch tilt; canted | เอียงกล้อง | ไม่มั่นคง สับสน มีอะไรผิดปกติ | roll=14
Shoulder Level | ระดับไหล่ | ใกล้ชิดกว่าระดับสายตานิดหนึ่ง ตัวดูสูงขึ้น | angle=shoulder
Chest Level | ระดับอก | มั่นคง ใช้กับการแนะนำตัว | angle=chest
Hip Level | ระดับสะโพก | เท่ แบบหนังคาวบอย เห็นมือกับของที่ถือ | angle=hip
Knee Level | ระดับเข่า | เด็กหรือสัตว์มองโลก ตัวดูสูงมาก | angle=knee
Ground Level | ระดับพื้น | เห็นเท้า การเดินเข้ามา ความลุ้น | angle=ground
Aerial Angle; aerial shot; aerial | มุมจากฟ้า | เปิดเรื่อง บอกว่าอยู่ที่ไหน | angle=aerial size=extreme_wide
Oblique Angle; oblique | มุมเฉียงจากบน | เห็นทั้งตัวและพื้นที่ แบบหุ่นจำลอง | angle=oblique side=40
"""
TEXT["size"] = """
Extreme Wide Shot; extreme long shot; ews; els | ไกลมาก | ตัวเล็กนิดเดียวในโลกกว้าง เหงาหรือยิ่งใหญ่ | size=extreme_wide
Wide Shot; long shot; ws; ls | ไกล | เห็นคนกับสถานที่ เปิดฉาก | size=wide
Full Shot; fs | เต็มตัว | เห็นท่าทางและชุดครบ | size=full
Cowboy Shot; american shot | กลางต้นขาขึ้นไป | เห็นมือกับของข้างตัว พร้อมลงมือ | size=cowboy
Medium Shot; ms; mid shot | ครึ่งตัว | คุยทั่วไป เห็นหน้าและมือ | size=medium
Medium Close-up; mcu | อกขึ้นไป | ใกล้ขึ้น เน้นสีหน้าแต่ยังสบาย | size=medium_close
Close-up; cu | ใกล้ เต็มหน้า | อารมณ์สำคัญของฉาก | size=close
Big Close-up; bcu | ใกล้มาก คางถึงหน้าผาก | อึดอัด เข้มข้น | size=big_close
Extreme Close-up; ecu; xcu | ใกล้สุด แค่ดวงตา | ลุ้นสุดๆ ความลับ การตัดสินใจ | size=extreme_close
Medium Long Shot; mls | เข่าขึ้นไป | คุยไปทำอะไรไป | size=medium_wide
Medium Full Shot; mfs | เกือบเต็มตัว | เดินคุย เห็นขานิดหน่อย | size=medium_full
Medium Wide Shot; mws | กึ่งไกล | คนสองสามคนกับฉาก | size=medium_wide
Three-quarter Shot; three quarter; 3/4 shot | สามในสี่ของตัว | แนะนำตัวละคร เห็นชุด | size=medium_full
Choker Shot; choker | ปากถึงคิ้ว | กดดัน ใกล้จนหายใจไม่ออก | size=choker
Detail Shot; detail | รายละเอียด | ชี้ของหรือมือที่สำคัญกับเรื่อง | on=hand size=detail
Macro Shot | ขยายใหญ่ | เห็นสิ่งเล็กที่ตาเปล่าไม่สังเกต | size=macro lens=macro focus=shallow
"""
TEXT["side"] = """
Frontal; frontal shot; front view | ด้านหน้าตรง | ตรงไปตรงมา พูดกับคนดู | side=0
Rear; rear shot; back view; from behind | ด้านหลัง | เดินจากไป ลึกลับ เห็นสิ่งที่เขาเห็น | side=180
Profile; profile shot; side view | ด้านข้าง | เดินทาง เผชิญหน้ากัน | side=90
Three-quarter Front; 3/4 front | เฉียงหน้า | หน้ามีมิติ ใช้ได้เกือบทุกฉาก | side=38
Three-quarter Rear; 3/4 rear | เฉียงหลัง | ตามตัวละครไปโดยยังเห็นแก้ม | side=140
Reverse Angle | มุมกลับ | เห็นอีกฝั่งของบทสนทนา | over=me on=friend
Off-axis; off axis | เยื้องแกนเล็กน้อย | เหมือนแอบดู ไม่จ้องตรง | side=20
"""
TEXT["type"] = """
Single Shot; single | คนเดียวในภาพ | ให้คนดูอยู่กับคนนี้ | on=me size=medium
Two Shot; two-shot | สองคนในภาพ | ความสัมพันธ์ของสองคน | on=both size=medium_wide
Three Shot | สามคนในภาพ | กลุ่มเพื่อน ความลงตัวหรือคนที่เกินมา | on=both size=medium_wide
Group Shot | ทั้งกลุ่ม | ทีม ครอบครัว | on=both size=full
Over-the-Shoulder; over the shoulder; ots | ข้ามไหล่ | อยู่ในวงสนทนา | over=friend on=me
Point of View; pov shot; pov | ผ่านตาตัวละคร | คนดูเป็นตัวละครเอง | @ camera: pov
Over-the-Hip; over the hip | ข้ามสะโพก | เผชิญหน้า คนหน้าดูมีอำนาจ | over=friend on=me past=hip
Over-the-Head; over the head | ข้ามหัว | มองข้ามคนหนึ่งไปหาอีกคน | over=friend on=me past=head
Dirty Single | เดี่ยวแบบติดไหล่อีกคน | ยังรู้สึกว่าอีกคนอยู่ตรงนั้น | over=friend on=me past=edge
Clean Single | เดี่ยวแบบไม่ติดใคร | ตัดขาดจากอีกคน | on=me size=medium_close side=25
Establishing Shot; establishing | เปิดฉาก | บอกว่าอยู่ที่ไหน เวลาไหน | size=extreme_wide angle=high focus=deep
Re-establishing Shot; re-establishing | เปิดฉากซ้ำ | เตือนคนดูว่าใครอยู่ตรงไหน | on=both size=wide focus=deep
Master Shot; master | ภาพหลักทั้งฉาก | เก็บทั้งฉากไว้ตัดกลับมาหาได้ | on=both size=full focus=deep
Reaction Shot; reaction | ปฏิกิริยา | มุกหรือข่าวร้ายทำงานที่หน้าคนฟัง | on=friend size=close
Insert Shot; insert | แทรกของสำคัญ | ให้เห็นชัดว่ามืออะไรถืออะไร | on=hand size=detail focus=shallow
Cutaway; cutaway shot | ตัดไปที่อื่น | พักสายตา ข้ามเวลา ซ่อนรอยตัด | on=place
Reveal Shot; reveal | เผยให้เห็น | เซอร์ไพรส์ ค่อยๆ เห็นความจริง | move=reveal
Reverse Shot | ช็อตกลับ | คำตอบของอีกฝั่ง | over=me on=friend
Subjective Shot; subjective | มุมส่วนตัว | รู้สึกอย่างที่ตัวละครรู้สึก | @ camera: pov
Objective Shot; objective | มุมคนนอก | แค่เฝ้าดู ไม่เข้าข้างใคร | size=medium_wide angle=eye move=static
Crowd Shot; crowd | ฝูงชน | พลังของคนหมู่มาก หรือคนเดียวในฝูงชน | @ crowd: 40, camera: crowd
Silhouette Shot | เงาดำทั้งตัว | ลึกลับ สวยแบบโปสเตอร์ | light=silhouette
Through Shot; through | มองผ่านอะไรบางอย่าง | แอบดู มีชั้นลึก | through=window
Peephole Shot; peephole; door viewer | ช่องตาแมว | แอบมองคนหน้าประตู โลกข้างนอกโค้งและแคบ | through=peephole on=place
Reflection Shot; reflection; mirror shot | ภาพสะท้อน | คุยกับตัวเอง สองด้านของคนเดียว | special=mirror
"""
TEXT["move"] = """
Static; static shot; locked; locked off | นิ่ง | ปล่อยให้การแสดงทำงาน ตลกหน้าตาย | move=static
Pan Left | แพนซ้าย | พาตาไปหาสิ่งใหม่ | move=pan_left
Pan Right; pan | แพนขวา | พาตาไปหาสิ่งใหม่ | move=pan_right
Tilt Up; tilt | เงยขึ้น | เผยความสูง แนะนำตัวจากเท้าถึงหัว | move=tilt_up
Tilt Down | ก้มลง | จากหน้าไปหาของในมือ | move=tilt_down
Roll; camera roll | หมุนรอบแกนเลนส์ | โลกพลิก มึน | move=roll
Dolly In | เลื่อนกล้องเข้า | เข้าไปในความคิด สำคัญขึ้นเรื่อยๆ | move=dolly_in
Dolly Out | เลื่อนกล้องออก | ถูกทิ้ง ปิดฉาก | move=dolly_out
Push In | ดันเข้าช้าๆ | เพิ่มแรงกดดันแบบไม่รู้ตัว | move=push_in
Pull Out; pull back | ถอยออก | เผยว่าจริงๆ แล้วอยู่ที่ไหน | move=pull_out
Truck Left | เลื่อนซ้าย | ไล่ดูไปตามฉาก | move=truck_left
Truck Right; truck; trucking shot | เลื่อนขวา | ไล่ดูไปตามฉาก | move=truck_right
Pedestal Up; pedestal | ยกกล้องขึ้นตรงๆ | ค่อยๆ เปิดให้เห็น | move=pedestal_up
Pedestal Down | ลดกล้องลงตรงๆ | ลงไปอยู่ระดับเดียวกัน | move=pedestal_down
Tracking Shot; tracking | เคลื่อนไปกับตัวละคร | ร่วมเดินทาง | move=track
Follow Shot; follow | ตามหลัง | ไปไหนไปกัน ไม่รู้ว่าข้างหน้ามีอะไร | side=180 move=track
Leading Shot; leading | นำหน้า | เห็นหน้าตอนเดิน คุยกับคนดูไปด้วย | side=0 move=track
Side Tracking; side tracking shot | เคลื่อนขนานด้านข้าง | วิ่ง เดินทาง มีจังหวะ | side=90 move=track
Arc Shot; arc | โค้งรอบตัว | ช่วงเวลาสำคัญ โรแมนติก | move=arc
Orbit; orbit shot | วนรอบครึ่งวง | ฮีโร่ การตัดสินใจ | move=orbit
360-degree Shot; 360 degree; 360 shot; 360 degree shot | วนรอบเต็มวง | โลกหมุนรอบคนนี้ | move=circle
Crane Shot; crane; crane up | เครนขึ้น | จบเรื่อง ปล่อยตัวละครไว้ในโลกกว้าง | move=crane_up
Crane Down | เครนลง | ลงจากฟ้ามาหาตัวละคร | move=crane_down
Jib Shot; jib | แขนจิ๊บ ยกโค้ง | เปลี่ยนมุมต่ำไปสูงนุ่มๆ | move=jib
Boom Shot; boom | บูมขึ้นลง | ยกผ่านสิ่งบังไปเห็นตัว | move=boom
Whip Pan; swish pan | สะบัดซ้ายขวา | เร็ว ตลก ต่อช็อต | move=whip_pan
Whip Tilt | สะบัดขึ้นลง | ตกใจ เงยดูทันที | move=whip_tilt
Handheld; handheld shot; hand held | ถือกล้องมือ | สมจริง ตื่นเต้น ไม่มั่นคง | move=handheld
Steadicam | สเตดิแคม | ลอยตามไปนุ่มๆ | move=steadicam
Gimbal; gimbal shot | กิมบอล | นิ่งสนิทขณะเดินตาม | move=gimbal
Drone Flyover; drone; flyover; drone shot | โดรนบินผ่าน | เห็นพื้นที่ทั้งหมดก่อนเข้าเรื่อง | move=flyover
Fly-through; fly through | บินทะลุเข้าไป | ดึงคนดูเข้าไปในโลก | move=fly_through through=window
Dive; dive shot | ดิ่งลง | พุ่งจากฟ้าลงมาหาตัว | move=dive
Rise; rise shot | ลอยขึ้น | โล่ง ปลดปล่อย | move=rise
Spiral; spiral shot | วนเป็นเกลียว | มึน เวียนหัว ตกหลุมรัก | move=spiral
Parallax; parallax shot | ชั้นหน้าหลังเลื่อนไม่เท่ากัน | ภาพมีมิติ | move=parallax through=leaves
Camera Shake; shake | กล้องสั่น | ระเบิด ของหล่น แรงกระแทก | move=shake
"""
TEXT["lens"] = """
Ultra-wide Lens; ultra wide; ultrawide | กว้างพิเศษ | ฉากโอบรอบตัว หน้าเบี้ยวถ้าใกล้ | lens=16
Wide Lens; wide angle lens; wide angle | กว้าง | เห็นฉากเยอะ มีพลัง | lens=24
Standard Lens; normal lens | ปกติ | ใกล้เคียงที่ตาเห็น | lens=50
Portrait Lens | ถ่ายคน | หน้าสวย ฉากหลังละลาย | lens=85 focus=shallow
Telephoto Lens; telephoto | ไกล | ฉากหลังเข้ามาชิด เหมือนแอบมอง | lens=135
Super Telephoto; super telephoto lens | ไกลพิเศษ | แบนมาก คนแน่นๆ ร้อนระอุ | lens=300
Fisheye Lens; fisheye | ตาปลา | เพี้ยน ตลก กล้องหน้าประตู | lens=fisheye
Macro Lens; macro | มาโคร | สิ่งเล็กกลายเป็นใหญ่ | lens=macro size=macro focus=shallow
Anamorphic Lens; anamorphic | อนามอร์ฟิก | จอกว้างแบบหนังโรง แฉกแสงแนวนอน | glass=anamorphic
Spherical Lens; spherical | เลนส์ธรรมดา | ไม่มีอะไรบิด สะอาด | lens=50
Tilt-shift; tilt shift; tilt-shift lens | ทิลต์ชิฟต์ | ของจริงดูเป็นของเล่น | glass=tilt_shift
Split Diopter; split diopter lens | ชัดสองระยะ | คนใกล้กับคนไกลสำคัญเท่ากัน | focus=diopter frame=thirds
Optical Zoom; zoom in; zoom | ซูมด้วยเลนส์ | ชี้ให้ดู แบบหนังเก่า | move=zoom_in
Zoom Out | ซูมออก | เผยรอบตัวโดยกล้องไม่ขยับ | move=zoom_out
Digital Zoom | ซูมดิจิทัล | ภาพแตก แบบมีมหรือกล้องมือถือ | glass=digital_zoom
Crash Zoom; snap zoom | ซูมกระแทก | มุกตลก ตกใจ | move=crash_zoom
Slow Zoom | ซูมช้ามาก | ค่อยๆ อึดอัด | move=slow_zoom
Dolly Zoom; vertigo; vertigo effect; zolly | ฉากหลังยืด ตัวเท่าเดิม | รู้ความจริงแล้วช็อก | move=dolly_zoom
Lens Compression; compression | บีบระยะ | ฉากหลังเข้ามาใกล้หลังตัวละคร | lens=200 focus=deep
Perspective Distortion | ระยะบิด | ของใกล้ใหญ่เกินจริง | lens=14 size=close angle=high
Lens Flare; flare | แสงแฟลร์ | ฝัน ความหวัง แดดแรง | glass=flare
Forced Perspective | ลวงระยะ | คนหนึ่งดูยักษ์ อีกคนดูจิ๋ว | special=forced lens=24 focus=deep angle=knee on=both size=full
Lens Whacking; freelensing | ถอดเลนส์ถ่าย | หลุดโฟกัส แสงรั่ว ความทรงจำ | glass=whacking
Prism Effect; prism | ปริซึม | ภาพแตกเป็นชั้นสี ฝันหรือเมา | glass=prism
Diffusion Filter; diffusion; pro mist | ฟิลเตอร์ฟุ้ง | นุ่ม โรแมนติก ย้อนอดีต | glass=diffusion
Lens Breathing; breathing | ภาพขยับตอนเปลี่ยนโฟกัส | เหมือนถ่ายด้วยเลนส์จริง | move=breathing focus=rack
"""
TEXT["focus"] = """
Rack Focus | ย้ายโฟกัส | ย้ายความสนใจจากคนหนึ่งไปอีกคน | focus=rack
Pull Focus; follow focus | ดึงโฟกัสตาม | ตัวละครเดินเข้ามาแล้วยังชัด | focus=track
Selective Focus | เลือกชัดจุดเดียว | ให้ดูแค่สิ่งนี้ | focus=selective
Shallow Focus; shallow depth of field; shallow | ชัดตื้น | แยกตัวออกจากโลก ใกล้ชิด | focus=shallow
Deep Focus; deep depth of field | ชัดลึก | ทุกชั้นในภาพมีเรื่อง | focus=deep
Soft Focus; soft | นุ่มทั้งภาพ | ความรัก ความทรงจำ | focus=soft
Split Focus | ชัดสองข้าง | สองเรื่องพร้อมกัน | focus=diopter frame=thirds
Defocus; bokeh; defocus bokeh | หลุดโฟกัส ดวงไฟกลม | เมา ร้องไห้ เปลี่ยนฉาก | focus=defocus
Focus Tracking; tracking focus | โฟกัสติดตัว | เคลื่อนที่เร็วแต่ยังชัด | focus=track
Hyperfocal Focus; hyperfocal; hyperfocal distance | ชัดตั้งแต่ใกล้ถึงสุดสายตา | วิวกับคนชัดพร้อมกัน | focus=hyperfocal
Focus Reveal | เบลอแล้วค่อยชัด | ตื่นนอน เผยตัว | focus=reveal
"""
TEXT["frame"] = """
Rule of Thirds; thirds | กฎสามส่วน | สมดุลแบบเป็นธรรมชาติ | frame=thirds
Golden Ratio | สัดส่วนทอง | เยื้องกลางพอดีตา | frame=golden
Golden Spiral | ก้นหอยทอง | สายตาวนเข้าหาหน้า | frame=spiral
Center Composition; center framing; centered; center | วางกลาง | มั่นคง ตลก หรือเผชิญหน้า | frame=center
Symmetrical Composition; symmetry; symmetrical | สมมาตร | เป็นระเบียบ เย็นชา | frame=symmetry side=0 angle=chest
Asymmetrical Composition; asymmetrical; asymmetry | อสมมาตร | มีแรงดึง ไม่นิ่ง | frame=thirds side=30
Leading Lines | เส้นนำสายตา | ถนนหรือผนังพาตาไปหาตัว | frame=lines
Diagonal Composition; diagonal | แนวทแยง | มีพลัง เคลื่อนไหว | roll=9 side=35 frame=thirds
Triangular Composition; triangle composition | สามเหลี่ยม | สามคนที่มั่นคงหรือขัดแย้ง | on=both size=medium_wide angle=chest
S-curve Composition; s curve | เส้นโค้งตัว S | นุ่ม พาตาเดินเล่น | frame=s_curve size=wide angle=shoulder_high lens=26
Negative Space | ที่ว่าง | เหงา รอ คิด | frame=negative size=wide
Positive Space; fill the frame | เต็มกรอบ | แน่น หนีไม่ได้ | size=big_close
Frame within a Frame; frame within frame | กรอบซ้อนกรอบ | ถูกขัง ถูกมอง | through=door
Foreground Framing | ของหน้าเลนส์เป็นกรอบ | มีชั้น เหมือนแอบดู | through=leaves
Foreground Midground Background; foreground, midground and background; foreground / midground / background | หน้า กลาง หลัง | ภาพลึกสามชั้น | through=leaves focus=deep lens=28
Depth Layering; layering | ซ้อนชั้นลึก | โลกมีมิติ | through=shelf focus=shallow
One-point Perspective | จุดรวมสายตาจุดเดียว | ถูกดูดเข้าไป เป็นทางการ | frame=one_point
Two-point Perspective | จุดรวมสายตาสองจุด | เห็นสองด้านของฉาก | frame=two_point
Three-point Perspective | จุดรวมสายตาสามจุด | สูงหรือลึกน่าเวียนหัว | frame=two_point angle=low lens=18
Vanishing Point | จุดลับสายตา | ทางไกล อนาคต | frame=one_point size=wide
Headroom | ที่ว่างเหนือหัว | เยอะไปดูตัวเล็ก น้อยไปอึดอัด | frame=headroom
Lead Room; looking room; nose room | ที่ว่างด้านที่มอง | มีที่ให้สายตาไป สบายตา | frame=lead
Walking Room | ที่ว่างด้านที่เดิน | มีที่ให้เดินต่อ | frame=lead move=track
Short-sided Framing; short sided; short siding | หันหน้าชิดขอบ | อึดอัด ถูกต้อน | frame=short
Visual Balance; balance | สมดุลภาพ | สองข้างหนักเท่ากัน | on=both frame=center size=medium_wide
Visual Weight | น้ำหนักภาพ | คนหน้าใหญ่กว่า สำคัญกว่า | over=friend on=me
Pattern and Repetition; repetition; pattern | ลายซ้ำ | คนเหมือนกันหมด ยกเว้นคนเดียว | @ crowd: {count: 40, as: grid}
Scale and Proportion; scale | เทียบขนาด | คนตัวเล็กกับโลกใหญ่ | size=extreme_wide angle=low
Contrast | ตัดกัน | ตาไปที่ตัวก่อน | light=high_contrast
Isolation | แยกเดี่ยว | อยู่คนเดียวแม้มีคนรอบตัว | special=isolate
Juxtaposition | วางเทียบกัน | รวยกับจน ก่อนกับหลัง | @ split: [..., ...]
Occlusion | บังบางส่วน | ซ่อน น่าสงสัย | through=pillar
Deep Space | พื้นที่ลึก | ไกลและใกล้มีเรื่องพร้อมกัน | lens=20 focus=deep frame=one_point
Flat Space | พื้นที่แบน | เหมือนภาพวาด เหมือนเวที | lens=200 focus=deep side=0 angle=chest
Dynamic Composition | จัดภาพที่เปลี่ยนไป | องค์ประกอบขยับตามเรื่อง | move=arc frame=thirds
"""
TEXT["time"] = """
Slow Motion; slow mo | ช้า | สำคัญ สวย หรือเจ็บ | time=slow
Fast Motion; sped up | เร็ว | ตลก วุ่นวาย | time=fast
Time-lapse; timelapse; time lapse | ย่นเวลา | รอนาน เมืองไม่เคยหยุด | time=lapse move=static
Hyperlapse; hyper lapse | ย่นเวลาพร้อมเดินกล้อง | เดินทางข้ามเมืองในไม่กี่วินาที | time=lapse move=hyper
Speed Ramp; speed ramping | เร็วแล้วช้าแล้วเร็ว | เน้นจังหวะเดียวของท่า | time=ramp
Freeze Frame; freeze | หยุดภาพ | "นั่นแหละผมเอง" แล้วเล่าต่อ | time=freeze
Reverse Motion; reverse; rewind | ย้อนกลับ | ย้อนเรื่อง แก้ไขสิ่งที่ทำ | time=reverse
Bullet Time | เวลาหยุดกล้องหมุน | จังหวะเหนือจริง | time=bullet move=orbit
Stop Motion | สต็อปโมชัน | งานมือ น่ารัก | time=stop
Motion Blur | เบลอตามแรง | เร็วจริง ลื่นตา | time=blur
Staccato Motion; staccato; short shutter | กระตุกคม | สนามรบ ประสาทเสีย | time=staccato
Long Exposure | เปิดหน้ากล้องนาน | คนนิ่ง โลกไหลเป็นเส้น | time=exposure
Time Slice | เฉือนเวลา | เวลาหยุดแล้วโลกหมุน | time=bullet move=arc
Step Printing | พิมพ์เฟรมซ้ำ | เหงากลางเมือง ภาพเหลื่อม | time=step
Motion Trail; trails; motion trails | เงาตาม | เร็ว พลังพิเศษ | time=trail
Temporal Loop; loop; time loop | วนซ้ำ | วันเดิมๆ ติดอยู่ที่เดิม | time=loop
"""
TEXT["special"] = """
Long Take; oner; one take | เทคยาว | ไม่ให้คนดูพัก อยู่กับเหตุการณ์ | = เขียนช็อตเดียวยาวๆ แล้วใส่ film: เป็นรายการที่มี at: กับ blend: กล้องจะไหลต่อกันไม่ตัด
One-shot Sequence; one shot | ทั้งฉากช็อตเดียว | ลุ้นต่อเนื่อง | = เหมือน Long Take: ช็อตเดียว หลายมุม มี blend:
Plan-séquence; plan sequence | ฉากยาวที่กล้องเล่าเอง | กล้องเดินไปหาแต่ละคน | = เหมือน Long Take โดยให้ on: เปลี่ยนคน
Hidden Cut | ซ่อนรอยตัด | เหมือนไม่เคยตัด | @ transition: object
Snorricam; body-mounted camera; body mounted camera; bodycam | กล้องติดตัว | หน้านิ่ง โลกโคลง เมาหรือช็อก | move=snorricam
Subject-mounted Camera; subject mounted | กล้องติดกับสิ่งที่ถ่าย | ไปด้วยกันทุกจังหวะ | move=snorricam side=25
Vehicle-mounted Camera; vehicle mounted; car mount | กล้องติดรถ | อยู่บนรถด้วยกัน | move=mounted
First-person Camera; first person | มุมบุคคลที่หนึ่ง | เป็นตัวละครเอง | @ camera: pov
Surveillance Camera; surveillance; cctv; security camera | กล้องวงจรปิด | มีคนเฝ้าดู หลักฐาน | special=cctv angle=high size=wide
Found-footage Style; found footage | คลิปที่เก็บได้ | เรื่องจริงที่น่ากลัว | special=found move=handheld
Documentary Style; documentary | สารคดี | สมจริง ตามเหตุการณ์ | move=documentary
Split Screen | แบ่งจอ | สองเรื่องพร้อมกัน | @ split: [..., ...]
Double Exposure | ซ้อนภาพในตัว | ในหัวคิดอะไรอยู่ | special=double
Multiple Exposure | ซ้อนหลายภาพ | หลายด้านของคนเดียว | special=multiple
Superimposition; superimpose | ทับภาพโปร่ง | ความทรงจำลอยขึ้นมา | special=superimpose
Reflection Technique | ใช้เงาสะท้อนบนพื้น | สวย เปียก กลับหัว | special=puddle size=wide
Mirror Technique; mirror | กระจก | คุยกับตัวเอง | special=mirror
Shadow Technique; shadow; shadow shot | เงาใหญ่บนผนัง | ภัยหรือด้านมืด | special=shadow
Silhouette Technique | เงาดำ | รูปร่างบอกทุกอย่าง | light=silhouette
Through-glass; through glass; through the glass | ผ่านกระจก | ห่างกันแค่กระจกกั้น | through=glass
Underwater Photography; underwater; underwater shot | ใต้น้ำ | จม หายใจไม่ออก หรือฝัน | special=underwater
Aerial Photography | ถ่ายจากฟ้า | ใหญ่ ไกล | angle=aerial size=extreme_wide move=flyover
Motion Control | กล้องซ้ำทางเดิมเป๊ะ | ถ่ายหลายรอบแล้วซ้อนกันได้ | = กล้องของเราเดินซ้ำทางเดิมทุกครั้งอยู่แล้ว ใช้ film: เดียวกันในหลายช็อต
Virtual Camera | กล้องในโลกสามมิติ | ทำได้ทุกมุม | = กล้องทุกตัวใน prod เป็นแบบนี้
Impossible Camera Movement; impossible camera; impossible movement | กล้องที่คนถือไม่ได้ | ทะลุรูกุญแจ ทะลุกำแพง | move=fly_through through=keyhole
360-degree Camera; 360 camera; 360 video | วิดีโอรอบทิศ | หมุนดูเองได้ | - ดูได้เฉพาะแอปหรือแว่น VR ไม่ใช่คลิปแนวตั้ง ใช้ move: circle แทน
Photogrammetric Camera; photogrammetry | ถ่ายหลายมุมเพื่อสร้างโมเดล | สแกนของจริง | > prod ai model3d (ของจริงจากรูป)
Volumetric Capture | ถ่ายคนเป็นสามมิติ | คนจริงในโลกเสมือน | - ต้องมีสตูดิโอกล้องรอบตัว ตัวละครเราเป็นสามมิติอยู่แล้ว
Multi-camera; multi-camera setup; multicam | หลายกล้องพร้อมกัน | เห็นหลายมุมในจังหวะเดียว | special=grid
Miniature Photography; miniature | ถ่ายของจำลอง | โลกเป็นของเล่น | glass=tilt_shift angle=oblique size=wide
In-camera VFX; in camera vfx; virtual production | จอฉากหลัง LED | ฉากกับแสงมาพร้อมกัน | - ฉากของเราอยู่ในโลกสามมิติเดียวกับตัวละครแล้ว
Optical Illusion | ลวงตา | หลอกให้เข้าใจผิดแล้วเฉลย | special=forced lens=24 focus=deep angle=knee on=both size=full
Trompe-l'œil; trompe l'oeil; trompe loeil | วาดหลอกว่าเป็นของจริง | มุกหักมุม | - ต้องวาดภาพลวงเฉพาะเรื่อง ใช้ drawn: วางภาพที่วาดเองได้
"""
TEXT["light"] = """
Three-point Lighting; three point lighting | แสงสามจุด | มาตรฐาน หน้าชัด แยกจากฉาก | light=three_point
Key Light | แสงหลัก | บอกว่าแสงมาจากไหน | light=key
Fill Light | แสงลบเงา | ลดความเข้ม ใจดีขึ้น | light=fill
Backlight; back light | แสงหลัง | ขอบสว่าง ฝันหรือลึกลับ | light=back
Rim Light | แสงขอบ | ตัดตัวออกจากฉากมืด | light=rim
Top Light | แสงบน | โดนสอบสวน โดดเดี่ยว | light=top
Underlighting; under lighting; uplighting | แสงจากใต้คาง | เรื่องผี ร้าย | light=under
Side Lighting; side light | แสงข้าง | สองด้านในใจ | light=side
Front Lighting; front light | แสงหน้า | เรียบ สดใส ไม่มีความลับ | light=front
High Key Lighting; high key; high-key lighting | สว่างทั้งภาพ | สดใส ตลก โฆษณา | light=high_key
Low Key Lighting; low key; low-key lighting | มืดเป็นหลัก | ลุ้น ดราม่า | light=low_key
Hard Light | แสงแข็ง | เงาคม เข้ม แดดเที่ยง | light=hard
Soft Light | แสงนุ่ม | อบอุ่น อ่อนโยน | light=soft
Under-chin Light; torch under the chin; horror light | ไฟฉายใต้คาง | หน้าหลอน เล่าเรื่องผี รอบตัวมืด | light=chin
Moonlight; moon light | แสงจันทร์จากด้านหลัง | กลางคืน เหงา เย็น ขอบตัวเรือง | light=moon
Eyes in the Dark; only the eyes | มืดจนเห็นแต่ตา | ตัวร้ายซ่อนในเงา ก่อนเปิดตัว | light=eyes
Rembrandt Lighting; rembrandt | เรมบรันต์ | สามเหลี่ยมแสงบนแก้ม ขรึม | light=rembrandt
Butterfly Lighting; butterfly; paramount lighting | ผีเสื้อ | ดารา สวยงาม | light=butterfly
Loop Lighting | ลูป | พอร์ตเทรตทั่วไป เป็นมิตร | light=loop
Split Lighting | ครึ่งสว่างครึ่งมืด | คนสองด้าน | light=split
Broad Lighting | สว่างด้านแก้มกว้าง | หน้าดูเต็ม เปิดเผย | light=broad side=30
Short Lighting | สว่างด้านแก้มแคบ | หน้าเรียว ขรึมขึ้น | light=short side=30
Practical Lighting; practical light; practicals | ไฟที่เห็นในฉาก | สมจริง อบอุ่น | light=practical
Motivated Lighting | แสงมีที่มา | เชื่อว่ามาจากหน้าต่างหรือโคม | light=motivated
Bounce Lighting; bounce light | แสงสะท้อน | นุ่มแบบธรรมชาติ | light=bounce
Negative Fill | ดูดแสงให้เงาเข้ม | หน้ามีมิติ ขรึม | light=negative_fill
Chiaroscuro | มืดสว่างตัดกันแรง | ภาพเขียนโบราณ ศีลธรรมสองด้าน | light=chiaroscuro
Volumetric Lighting; god rays; light shafts | ลำแสง | ศักดิ์สิทธิ์ เช้าใหม่ | light=volumetric
Silhouette Lighting; silhouette | แสงหลังล้วน ตัวดำ | ลึกลับ เท่ | light=silhouette
Natural Lighting; natural light | แสงธรรมชาติ | จริงใจ | light=natural
Available Light | แสงเท่าที่มี | ดิบ สมจริง | light=available
Color Contrast Lighting; color contrast; colour contrast; teal and orange | แสงสองสี | ไฟเมือง ความขัดแย้ง | light=color_contrast
Day for Night | ถ่ายกลางวันให้เป็นกลางคืน | คืนที่ยังเห็นทุกอย่าง | light=day_for_night
Night for Day | ถ่ายกลางคืนให้เป็นกลางวัน | แดดที่ไม่จริงนิดๆ | light=night_for_day
"""
TEXT["cover"] = """
180-degree Rule; 180 degree rule | กฎ 180 องศา | คนดูไม่งงว่าใครอยู่ข้างไหน | = ตัวตรวจความต่อเนื่องเตือนให้เมื่อกล้องข้ามเส้น
30-degree Rule; 30 degree rule | กฎ 30 องศา | ตัดแล้วไม่ดูกระโดด | = ตัวตรวจเตือนเมื่อตัดไปมุมที่เกือบเหมือนเดิม
Axis of Action | แกนการแสดง | เส้นระหว่างสองคนที่กล้องไม่ควรข้าม | = คิดจากที่ยืนของสองคน ตัวตรวจใช้เส้นนี้
Screen Direction | ทิศบนจอ | เดินไปทางเดียวกันทุกช็อต | = ตัวตรวจเตือนเมื่อช็อตเดินที่ติดกันสลับซ้ายขวา
Eyeline Match | สายตาตรงกัน | มองไปทางที่อีกคนอยู่จริง | = ตาตัวละครมองหากันเองอยู่แล้ว ตั้งเองได้ด้วย gaze:
Match on Action | ตัดกลางท่า | รอยตัดหายไปในการเคลื่อนไหว | = ใส่ film: เป็นรายการในช็อตเดียว ท่าจะเดินต่อข้ามรอยตัด
Shot/Reverse Shot; shot reverse shot; shot/reverse-shot | ถ่ายสลับสองฝั่ง | บทสนทนา | cover=reverse
Continuity Coverage; coverage | เก็บครบทุกมุม | มีให้เลือกตัด | cover=full
Master Scene Technique; master scene | ภาพหลักก่อนแล้วตัดเข้า | ฉากคุยที่เข้าใจง่าย | cover=master
Overlapping Action | ท่าคาบเกี่ยวกัน | ตัดได้เนียน | = ในช็อตเดียวที่มีหลายมุม ท่าเดินต่อเองเป๊ะ ไม่ต้องเล่นซ้ำ
Cross Shooting | ถ่ายสองฝั่งพร้อมกัน | ปฏิกิริยาสดทั้งคู่ | cover=cross
Multi-camera Coverage; multi camera coverage | หลายกล้องในฉากเดียว | รายการสด ซิทคอม | cover=sitcom
Camera Blocking | วางทางกล้อง | กล้องรู้ว่าจะไปไหนเมื่อไร | = film: เป็นรายการ แต่ละมุมมี at: กับ blend:
Actor Blocking; blocking | วางทางนักแสดง | ใครยืนตรงไหน เดินเมื่อไร | = do: เป็นรายการที่มี at: และ at: ของช็อตบอกจุดยืน
Motivated Camera Movement; motivated movement | กล้องขยับเพราะมีเหตุ | คนดูไม่รู้ตัวว่ากล้องขยับ | = ให้ at: ของ move ตรงกับจังหวะของท่าหรือคำพูด
Unmotivated Camera Movement; unmotivated movement | กล้องขยับเอง | เหมือนมีใครเฝ้าดู | = ใส่ move ตอนที่ตัวละครยืนนิ่ง
"""
TEXT["edit"] = """
Hard Cut; straight cut; cut | ตัดตรง | ปกติ ชัด เร็ว | @ transition: none
Jump Cut | ตัดกระโดด | เวลาหาย พูดเร็วแบบวล็อก | time=jump move=static
Match Cut | ตัดรูปเหมือน | เชื่อมสองเวลาหรือสองคน | = ให้สองช็อตใช้ film: เดียวกัน แล้วเปลี่ยน place: หรือ who:
Graphic Match | ตัดที่รูปทรงตรงกัน | ของกลมไปหาของกลม | = ให้สองช็อตใช้ film: เดียวกัน ท่าเดียวกัน
Action Match | ตัดที่ท่าตรงกัน | ท่าเดียวต่างที่ | = ให้สองช็อตมี do: เดียวกันต่อเวลา แล้วเปลี่ยน place:
Smash Cut | ตัดกระแทก | "ไม่มีทาง!" แล้วตัดไปว่าทำ | @ transition: smash
L Cut; l-cut | เสียงเก่าค้างในภาพใหม่ | ยังคิดถึงคำพูดเมื่อกี้ | @ cut: l
J Cut; j-cut | เสียงใหม่มาก่อนภาพ | ดึงเข้าฉากต่อไปนุ่มๆ | @ cut: j
Cross-cutting; cross cutting; intercutting | ตัดสลับสองที่ | จะมาทันไหม | = เขียนช็อตสองสถานที่สลับกัน สั้นลงเรื่อยๆ
Parallel Editing | สองเรื่องคู่ขนาน | เทียบชีวิตสองคน | = เขียนช็อตสลับสองคน หรือ split: ให้เห็นพร้อมกัน
Montage | รวมภาพสั้น | ฝึกฝน เวลาผ่านไป | = หลายช็อตสั้น 0.6-1.2 วินาที กับเพลงเดียว
Cut on Action | ตัดตอนกำลังขยับ | เนียน | = film: เป็นรายการ ให้ at: ของมุมใหม่ตรงกลางท่า
Cutaway Edit; cutaway edit | ตัดไปภาพแทรก | ย่นเวลา | on=place
Invisible Cut | รอยตัดที่มองไม่เห็น | เหมือนเทคเดียว | @ transition: object
Whip Pan Transition; whip transition | สะบัดต่อช็อต | เร็ว สนุก | @ transition: whip
Wipe | กวาดภาพ | เปลี่ยนที่แบบหนังผจญภัย | @ transition: wipe
Fade In | สว่างขึ้นจากดำ | เริ่มเรื่อง | @ transition: black
Fade Out | มืดลง | จบบท | @ transition: black
Dissolve | ละลาย | เวลาผ่านไป | @ transition: grain
Cross Dissolve; crossfade; cross fade | ภาพซ้อนละลาย | นุ่ม คิดถึง | @ transition: fade
Iris; iris in; iris out | วงกลมเปิดปิด | การ์ตูนเก่า ชี้จุดสุดท้าย | @ transition: iris
Match Move Transition; match move | กล้องเคลื่อนต่อกัน | ผ่านจากที่หนึ่งไปอีกที่ | = ช็อตแรกจบด้วย move ใด ช็อตต่อไปเริ่มด้วย move เดียวกัน แล้วใช้ transition: whip
Morph; morph cut | เปลี่ยนรูป | กลายร่าง โตขึ้น | @ morph: {into: {body: elder, outfit: pajamas}, by: sweep}
Masking Transition; masking; mask transition | เปิดผ่านรูปทรง | น่ารัก มีธีม | @ transition: heart
Object Wipe | ของผ่านหน้ากล้อง | ซ่อนรอยตัด | @ transition: object
Flash Frame | เฟรมขาววาบ | ถ่ายรูป ความจำแวบ | @ transition: flash
Glitch Transition; glitch | ภาพรวน | เทคโนโลยี ผิดปกติ | @ transition: glitch
"""
TEXT["virtual"] = """
Keyframed Camera | กล้องตั้งคีย์ | กำหนดเองทีละจุด | = film: เป็นรายการ แต่ละจุดมี at: กับ blend:
Spline Camera | กล้องวิ่งตามเส้นโค้ง | ลื่นผ่านหลายจุด | = film: เป็นรายการที่ blend: ยาวเท่าระยะห่าง กล้องไหลไม่หยุด
Target Camera; look-at camera | กล้องมองเป้า | ไม่หลุดตัวละคร | = ทุกมุมเล็งที่ on: เสมอ
Free Camera | กล้องอิสระ | ลอยไปไหนก็ได้ | move=free
Camera Rig | ชุดแขนกล้อง | รวมหลายการเคลื่อน | = move: ใส่ได้ถึงสามอย่างพร้อมกัน
Procedural Camera | กล้องคิดเอง | ไม่ต้องตั้งทีละเฟรม | = ทั้งระบบเป็นแบบนี้
Camera Shake System | ระบบสั่น | แรงกระแทกมีน้ำหนัก | move=shake
Camera Blend | ผสมสองมุม | เปลี่ยนมุมนุ่มๆ | = blend: วินาที ในรายการ film:
Collision Camera | กล้องไม่ทะลุกำแพง | ภาพไม่พัง | = กล้องขยับเข้าและกว้างขึ้นเองเมื่อชนผนัง
Occlusion Camera | กล้องหลบสิ่งบัง | เห็นตัวละครเสมอ | = เมื่อกล้องอยู่ด้านหลัง ของในฉากที่บังตัวละครถูกเอาออกให้เอง
Damped Camera | กล้องหน่วง | นุ่ม ไม่กระชาก | move=steadicam
Camera Lag; lag camera | กล้องตามช้า | รู้สึกถึงความเร็ว | move=lag
Rail Camera | กล้องบนราง | เกมยิงบนราง เลื่อนข้าง | move=truck_right angle=chest
Crane Camera Rig; crane rig | แขนเครนเสมือน | ขึ้นลงกว้าง | move=crane_up
Multiplane Camera; multiplane | หลายแผ่นซ้อน | แอนิเมชันคลาสสิก | move=parallax through=leaves lens=70
2.5D Parallax Camera; 2.5d parallax | ภาพแบนเป็นชั้น | ภาพนิ่งมีชีวิต | move=parallax through=leaves
Orthographic Camera; orthographic; ortho | ไม่มีระยะ | แผนผัง เกมสองมิติ | lens=ortho
Perspective Camera; perspective | มีระยะตามจริง | ปกติ | lens=50
Isometric Camera; isometric | ไอโซเมตริก | เกมสร้างเมือง | lens=ortho angle=iso side=45 size=wide
First-person Game Camera; fps camera | มุมบุคคลที่หนึ่งในเกม | เป็นตัวละคร | @ camera: pov
Third-person Camera; third person | มุมบุคคลที่สาม | เกมผจญภัย | side=165 size=medium_wide angle=shoulder_high move=steadicam frame=thirds
Top-down Camera; top down | มองจากบน | เกมวางแผน | lens=ortho angle=bird size=wide
Side-scrolling Camera; side scrolling; side-scroller | เลื่อนข้าง | เกมกระโดด | lens=ortho side=90 size=full move=track
Fixed Camera | กล้องตายตัว | เกมผีเก่า | move=static angle=high size=wide
Chase Camera; chase cam | กล้องไล่หลัง | เกมแข่งรถ | side=180 angle=shoulder_high size=full move=lag
Cinematic Camera; cinematic | กล้องแบบหนัง | คัตซีน | glass=anamorphic lens=40 focus=shallow move=push_in
Replay Camera | กล้องรีเพลย์ | ดูซ้ำช้าๆ จากอีกมุม | time=slow angle=low side=40 move=arc
Contextual Camera; context camera | กล้องเปลี่ยนตามเหตุการณ์ | เข้าใกล้ตอนคุย ถอยตอนเดิน | cover=full
"""


def rows():
    """[{group, name, also, thai, use, how}] of all of it, in the order of the list."""
    out = []
    for group, text in TEXT.items():
        for line in text.strip().splitlines():
            names, thai, use, how = (x.strip() for x in line.split(" | "))
            name, *also = (x.strip() for x in names.split("; "))
            out.append({"group": group, "name": name, "also": also, "thai": thai, "use": use, "how": how})  # fmt: skip
    return out
