"""How-to guide for doing a prod job by hand in an app (Thai, for the owner).

prod-run calls it after every job that finishes: it writes HOWTO.md into the job's
output folder, so the guide travels with the files (prod pull, R2, the gallery).
HOWTO.md says what the system did, the settings this job used, the steps to get the
same result yourself in Final Cut Pro, Pixelmator Pro, Blender or a free app, the
command the system ran (to take apart), and what cannot be done by hand.

  prod_howto.py <job folder>            write <job folder>/HOWTO.md
  prod_howto.py <job folder> --print    write it if missing (older jobs), then print it
  prod_howto.py --tool <name>           print the guide for a tool, with no job values
  prod_howto.py --list                  the tools that have a guide

Standard library only. It reads <job folder>/_job.env (written by prod-run) and the
file names in the job and its inbox; it never changes the job's own files.
"""

import datetime
import json
import pathlib
import re
import sys

ROOT = pathlib.Path.home() / "art"
NAME = "HOWTO.md"

# Apps the owner has on the Mac (Final Cut Pro, Pixelmator Pro, QuickTime) come first;
# free ones after. Draw Things (App Store, free) runs Stable Diffusion XL, LoRA,
# inpainting and ControlNet/T2I-Adapter on the Mac itself.
DRAW_THINGS = "Draw Things (ฟรีใน App Store รันโมเดลวาดรูปบน Mac เอง)"

GUIDES = {
    # ---------------------------------------------------------------- video and sound
    "subs": {
        "title": "ซับไตเติลจากเสียงพูด",
        "what": "ฟังเสียงพูดในวิดีโอหรือไฟล์เสียง แล้วเขียนเป็นซับพร้อมเวลา (.srt และ .vtt) "
        "ถ้าตั้ง BURN=1 จะฝังซับลงในภาพด้วย",
        "keys": {
            "SUB_LANG": "ภาษาที่ฟัง (th, en ...)",
            "BURN": "1 = ฝังซับลงในภาพ ลบออกไม่ได้",
            "MAXCHARS": "จำนวนตัวอักษรสูงสุดต่อบรรทัด",
            "MODEL": "โมเดล Whisper ที่ใช้ฟัง",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "ลากวิดีโอลง timeline",
                    (
                        "เลือกคลิป แล้วไปที่เมนู Edit > Captions > Transcribe to Captions (Final Cut Pro 11 ขึ้นไป) "
                        "ให้แอปฟังแล้วเขียนซับให้"
                    ),
                    "หรือใช้ไฟล์ .srt จากงานนี้: File > Import > Captions แล้วเลือกไฟล์ .srt",
                    "แก้คำผิดในช่อง Captions ของ Inspector",
                    "ถ้าอยากฝังซับลงภาพ (เท่ากับ BURN=1): ตอน Share ไปที่แท็บ Roles แล้วเลือก Burn in captions",
                ],
            ),
            (
                "MacWhisper (มีรุ่นฟรี)",
                [
                    "ลากไฟล์เข้าแอป เลือกภาษา Thai แล้วกด Transcribe",
                    "Export เป็น .srt แล้วนำเข้า Final Cut Pro ตามข้อด้านบน",
                ],
            ),
        ],
        "cli": "# ฝังซับลงภาพเหมือน BURN=1\n"
        'ffmpeg -i input.mp4 -vf "subtitles=input.srt:charenc=UTF-8" -c:a copy output_subs.mp4',
        "hard": "การฟังเสียงเป็นตัวหนังสือใช้ AI (Whisper large-v3) ถ้าทำมือต้องนั่งพิมพ์เองทีละประโยค",
        "check": "เปิดซับของงานนี้กับของคุณเทียบกันใน Final Cut Pro ดูว่าเวลาขึ้น-ลงตรงกันไหม",
    },
    "burn": {
        "title": "ฝังซับที่แก้แล้วลงในวิดีโอ",
        "what": "เอาไฟล์ซับ (.srt หรือ .vtt) ที่คุณแก้แล้ว ฝังลงในภาพวิดีโอที่ชื่อเดียวกัน",
        "keys": {"MAXCHARS": "จำนวนตัวอักษรสูงสุดต่อบรรทัด"},
        "apps": [
            (
                "Final Cut Pro",
                [
                    "ลากวิดีโอลง timeline",
                    "File > Import > Captions แล้วเลือกไฟล์ .srt",
                    "ปรับตัวอักษรหรือตำแหน่งใน Inspector ของ caption ถ้าต้องการ",
                    "File > Share แล้วเลือกแท็บ Roles จากนั้นเลือก Burn in captions แล้ว export",
                ],
            ),
        ],
        "cli": 'ffmpeg -i talk.mp4 -vf "subtitles=talk.srt:charenc=UTF-8,format=yuv420p" -c:a copy talk_subs.mp4',
        "hard": "ไม่มี ส่วนนี้ทำมือได้ทั้งหมด",
        "check": "เปิดผลของงานนี้กับของคุณใน QuickTime แล้วดูว่าบรรทัดซับขึ้นตรงเวลาเดียวกันไหม",
    },
    "captions": {
        "title": "ซับแบบเคลื่อนไหว (คำที่พูดอยู่เปลี่ยนสี)",
        "what": "ฟังเสียงพูดทีละคำ แล้วฝังซับลงภาพ โดยคำที่กำลังพูดจะเปลี่ยนสีหรือเด้งขึ้นมา",
        "keys": {
            "STYLE": "karaoke = ทั้งบรรทัดขึ้น คำที่พูดเปลี่ยนสี / pop = คำเด้ง / word = ขึ้นทีละคำ",
            "POS": "ตำแหน่งซับ (bottom, middle, top)",
            "COLOR": "สีของคำที่กำลังพูด",
            "SIZE": "ขนาดตัวอักษร (1 = ปกติ)",
            "MAXCHARS": "ตัวอักษรสูงสุดต่อบรรทัด",
            "WORDS": "คำที่ให้เน้นเป็นพิเศษ",
            "LUFS": "ความดังเสียง (ค่าเริ่ม -14, off = เสียงเดิม)",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "นำเข้าวิดีโอ แล้วกด Captions > Auto captions เลือกภาษา Thai",
                    "เลือกเทมเพลตแบบที่คำที่พูดเปลี่ยนสี (เช่นแบบ karaoke) แล้วตั้งสีเป็น {COLOR}",
                    "ย้ายซับไปตำแหน่ง {POS} แล้ว export",
                ],
            ),
            (
                "Final Cut Pro (ทำมือ)",
                [
                    "สร้างซับก่อนด้วย Transcribe to Captions หรือนำเข้า .srt",
                    (
                        "ซับในตัว Final Cut Pro เปลี่ยนสีทีละคำไม่ได้ ต้องใช้ Title (Basic Title) วางทีละคำ "
                        "หรือซื้อปลั๊กอินซับแบบเคลื่อนไหว"
                    ),
                    "ตั้งสีคำที่พูดเป็น {COLOR} และวางให้ตรงเวลาที่พูดคำนั้น",
                ],
            ),
        ],
        "cli": "# ระบบเขียนไฟล์ซับแบบ .ass ที่มีเวลาของทุกคำ แล้วฝังด้วย ffmpeg\n"
        'ffmpeg -i input.mp4 -vf "ass=captions.ass" -c:a copy output_captions.mp4',
        "hard": "การรู้เวลาของแต่ละคำใช้ AI (Whisper) ถ้าทำมือต้องจับเวลาเองทีละคำ ซึ่งช้ามาก",
        "check": "เล่นสองไฟล์คู่กันแล้วดูว่าคำเปลี่ยนสีตรงกับเสียงพอ ๆ กันไหม",
    },
    "denoise": {
        "title": "ลดเสียงรบกวนในเสียงพูด และปรับความดังให้เท่ากัน",
        "what": "ตัดเสียงทุ้มต่ำกว่า 80 Hz ลดเสียงซ่าพื้นหลัง ทำให้ช่วงเงียบเบาลง "
        "แล้วปรับความดังทั้งไฟล์ไปที่ {LUFS} LUFS ภาพไม่ถูกแตะ",
        "defaults": {"NR": "12", "LUFS": "-14"},
        "keys": {
            "NR": "ลดเสียงซ่าแรงแค่ไหน (6-30 dB) ยิ่งมากยิ่งเงียบ แต่เสียงพูดอาจแปลก",
            "LUFS": "ความดังเป้าหมาย -14 = มาตรฐาน YouTube, Instagram",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "เลือกคลิป ไปที่ Inspector > Audio > Audio Enhancements",
                    (
                        "เปิด Noise Removal แล้วปรับให้ใกล้ NR={NR} "
                        "(Final Cut Pro 11 มี Voice Isolation ที่แรงกว่าให้ลองด้วย)"
                    ),
                    "ใส่ effect EQ ตัดความถี่ต่ำกว่า 80 Hz",
                    "ปรับเสียงทั้งคลิปให้ดังเท่ากัน โดยดูมิเตอร์ Loudness ให้อยู่แถว {LUFS} LUFS",
                ],
            ),
            (
                "Audacity (ฟรี)",
                [
                    "เลือกช่วงที่มีแต่เสียงรบกวน แล้วไปที่ Effect > Noise Removal and Repair > Noise Reduction > Get Noise Profile",
                    "เลือกทั้งไฟล์ (Cmd-A) เปิด Noise Reduction อีกครั้ง ตั้ง Noise reduction (dB) = {NR} แล้วกด OK",
                    "Effect > EQ and Filters > High-Pass Filter ตั้งที่ 80 Hz",
                    "Effect > Volume and Compression > Loudness Normalization ตั้งเป้า {LUFS} LUFS",
                ],
            ),
        ],
        "cli": 'ffmpeg -i in.wav -af "highpass=f=80,afftdn=nr={NR}:nf=-40:tn=1,loudnorm=I={LUFS}:TP=-1" out_clean.wav',
        "hard": "ไม่มี ทุกขั้นเป็นการปรับเสียงธรรมดา ทำมือได้หมด",
        "check": "เปิดสองไฟล์ใน Audacity แล้วเทียบรูปคลื่นในช่วงเงียบ และฟังว่าเสียงพูดชัดพอ ๆ กันไหม",
    },
    "studio": {
        "title": "ทำเสียงพูดให้เหมือนอัดในห้องอัด",
        "what": "ให้ AI (Sidon v0.1) ฟังเสียงพูดแล้ววาดเสียงใหม่ให้สะอาดที่ 48 kHz: เสียงรบกวน เสียงก้องห้อง "
        "เสียงฮัม เสียงไมค์มือถือหรือโน้ตบุ๊ก และเสียงแตกหายไป เสียงที่ทึบได้ความใสกลับมา "
        "แล้วปรับความดังไปที่ {LUFS} LUFS ถ้าเป็นวิดีโอ ภาพไม่ถูกแตะ",
        "defaults": {"MUSIC": "off", "MIX": "0", "LUFS": "-14"},
        "keys": {
            "MUSIC": "off = เก็บแค่เสียงพูด (ดนตรีและเสียงอื่นหายไปด้วย) / keep = แยกเสียงพูดออกจากดนตรีก่อน "
            "ซ่อมแค่เสียงพูด แล้ววางดนตรีกลับไว้ใต้เสียง",
            "MIX": "ผสมเสียงเดิมกลับเข้าไปเท่าไร (0-0.5) 0.1-0.2 ให้บรรยากาศห้องกลับมานิดหน่อยเมื่อฟังแห้งไป",
            "LUFS": "ความดังเป้าหมาย (-14 = YouTube, Instagram / -16 = podcast / off = ไม่ปรับ)",
        },
        "when": {
            "MIX": "งานนี้ผสมเสียงเดิมกลับเข้าไป {MIX} ส่วน: ในแอปให้วางคลิปเดิมไว้ใต้คลิปที่ซ่อมแล้ว "
            "แล้วลดเสียงคลิปเดิมลงจนได้บรรยากาศห้องกลับมาแค่นิดเดียว",
        },
        "apps": [
            (
                "Final Cut Pro 11",
                [
                    (
                        "เลือกคลิป ไปที่ Inspector > Audio แล้วเปิด Voice Isolation (ลองแรง 70-100%) "
                        "ลดเสียงรอบข้างและเสียงก้อง"
                    ),
                    "ใน Audio Enhancements เปิด Hum Removal (50 Hz ในไทย) ถ้ามีเสียงฮัม",
                    "ใส่ effect Channel EQ ตัดต่ำกว่า 80 Hz และเพิ่มย่าน 3-6 kHz เล็กน้อยถ้าเสียงทึบ",
                    (
                        "ถ้ามีดนตรีที่อยากเก็บไว้ (MUSIC=keep) ใช้ Voice Isolation แค่แรงต่ำ "
                        "หรือแยกเสียงพูดออกก่อน (ดูคู่มือ stems) แล้วใช้กับเสียงพูดอย่างเดียว"
                    ),
                    "ปรับความดังให้อยู่แถว {LUFS} LUFS โดยดูมิเตอร์ Loudness",
                ],
            ),
            (
                "Adobe Podcast Enhance Speech (เว็บ ใช้ฟรีได้แบบจำกัด)",
                [
                    "อัปโหลดไฟล์เสียงที่ podcast.adobe.com ส่วน Enhance Speech (เป็น AI วาดเสียงใหม่ แบบเดียวกับระบบ)",
                    "ถ้ามีแถบปรับความแรง ลดลงเล็กน้อยจะได้ผลคล้ายการตั้ง MIX",
                    "ดาวน์โหลดผลแล้วปรับความดังให้อยู่แถว {LUFS} LUFS ในแอปตัดต่อ",
                ],
            ),
            (
                "Audacity (ฟรี ส่วนที่ไม่ใช้ AI)",
                [
                    (
                        "เลือกช่วงที่มีแต่เสียงรบกวน แล้วไปที่ Effect > Noise Removal and Repair > Noise Reduction > "
                        "Get Noise Profile จากนั้นเลือกทั้งไฟล์แล้วลดเสียงรบกวน"
                    ),
                    "Effect > EQ and Filters > High-Pass Filter ตั้งที่ 80 Hz",
                    "Effect > EQ and Filters > Filter Curve EQ เพิ่มย่าน 3-6 kHz เล็กน้อยถ้าเสียงทึบ",
                    "Effect > Volume and Compression > Loudness Normalization ตั้งเป้า {LUFS} LUFS",
                    "วิธีนี้ลดได้แค่เสียงซ่า แก้เสียงก้องห้องหรือไมค์ไม่ดีไม่ได้",
                ],
            ),
        ],
        "cli": (
            "# ใกล้ที่สุดโดยไม่ใช้ AI (แก้เสียงก้องและไมค์ไม่ดีไม่ได้)\n"
            'ffmpeg -i in.wav -af "highpass=f=80,afftdn=nr=12:nf=-40:tn=1,'
            'equalizer=f=4500:t=q:w=1:g=3,loudnorm=I={LUFS}:TP=-1" -ar 48000 out_clean.wav\n'
            "# ที่ระบบทำหลังวาดเสียงใหม่แล้ว: ปรับความดังตามที่วัดได้ และกันเสียงแตก\n"
            'ffmpeg -i restored.wav -af "volume=<dB ที่ต่างจาก {LUFS} LUFS>dB,aresample=192000,alimiter=limit=0.871:level=false,aresample=48000" '
            "-ar 48000 -c:a pcm_s24le out_studio.wav"
        ),
        "hard": "การวาดเสียงใหม่ (แก้เสียงก้องห้อง ไมค์มือถือ เสียงแตก และคืนความใส) เป็นงานของ AI "
        "ทำมือได้แค่ลดเสียงซ่าและปรับ EQ ที่ใกล้ที่สุดคือ Voice Isolation ใน Final Cut Pro "
        "หรือ Enhance Speech ของ Adobe Podcast",
        "check": "ฟัง <ชื่อไฟล์>_ab.mp3 ของงานนี้ (10 วินาทีแรกก่อนซ่อม เสียงบี๊บ แล้ว 10 วินาทีเดียวกันหลังซ่อม) "
        "แล้วฟังของคุณเทียบ: เสียงก้อง เสียงรบกวน และความใสของเสียงพูด "
        "ถ้ามีคนพูดซ้อนกัน มีเพลงร้อง หรือเสียงรบกวนดังมาก ผลอาจเบลอทั้งของระบบและของแอป",
    },
    "loudness": {
        "title": "ปรับความดังให้เท่ากัน",
        "what": "วัดความดังทั้งไฟล์ แล้วปรับไปที่ {LUFS} LUFS โดยไม่ให้ยอดเสียงแตก",
        "defaults": {"LUFS": "-14"},
        "keys": {"LUFS": "ความดังเป้าหมาย -14 = มาตรฐาน YouTube, Instagram"},
        "apps": [
            (
                "Audacity (ฟรี)",
                [
                    "เปิดไฟล์ แล้ว Cmd-A",
                    "Effect > Volume and Compression > Loudness Normalization ตั้ง {LUFS} LUFS แล้วกด Apply",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "ใส่ effect Loudness Meter หรือเปิดมิเตอร์เสียง แล้วปรับ Volume ของคลิปจนอยู่แถว {LUFS} LUFS",
                ],
            ),
        ],
        "cli": 'ffmpeg -i in.mp4 -af "loudnorm=I={LUFS}:TP=-1:LRA=11" -c:v copy out_loud.mp4',
        "hard": "ไม่มี",
        "check": "วัดด้วย: ffmpeg -i ไฟล์ -af ebur128 -f null - แล้วดูค่า I: ของทั้งสองไฟล์",
    },
    "smooth": {
        "title": "ภาพลื่นขึ้น หรือสโลว์โมชัน (เติมเฟรมระหว่างภาพ)",
        "what": "สร้างเฟรมใหม่แทรกระหว่างเฟรมเดิมด้วย AI (RIFE) ภาพจึงลื่นขึ้นที่ {FPS} fps "
        "หรือช้าลง {SLOW} เท่าโดยไม่กระตุก",
        "defaults": {"FPS": "60", "SLOW": "1"},
        "keys": {
            "FPS": "จำนวนเฟรมต่อวินาทีของไฟล์ที่ได้",
            "SLOW": "ช้าลงกี่เท่า (2, 4, 8) 1 = ไม่ช้า",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    (
                        "ภาพลื่น: สร้าง project ที่ {FPS} fps แล้ววางคลิปลงไป เลือกคลิป แล้วที่ Inspector > Video "
                        "ตั้ง Rate Conform > Frame Sampling เป็น Optical Flow"
                    ),
                    (
                        "สโลว์โมชัน: เลือกคลิป กด Cmd-R แล้วตั้งความเร็วเป็น 100/{SLOW} % "
                        "จากนั้นไปที่เมนู Retime > Video Quality > Optical Flow"
                    ),
                    "รอให้ Render เสร็จแล้ว Share",
                ],
            ),
        ],
        "cli": "# ใกล้เคียงแบบไม่ใช้ AI (ช้าและเพี้ยนกว่า RIFE)\n"
        'ffmpeg -i in.mp4 -vf "minterpolate=fps={FPS}:mi_mode=mci" out_{FPS}fps.mp4',
        "hard": "RIFE เดาภาพตรงกลางได้ดีกว่า Optical Flow ของ Final Cut Pro ตรงขอบที่วัตถุเคลื่อนไหว "
        "ผลทำมือจึงอาจมีขอบเบลอหรือบิด",
        "check": "เปิดสองไฟล์ใน QuickTime แล้วกดลูกศรซ้าย-ขวาทีละเฟรมตรงช่วงที่เคลื่อนไหวเร็ว",
    },
    "vupscale": {
        "title": "ขยายวิดีโอให้ใหญ่และคมขึ้น",
        "what": "ขยายวิดีโอ {SCALE} เท่า (ไม่เกิน 4K) ด้วย AI (Real-ESRGAN) ที่เติมรายละเอียดให้คม เสียงเดิม",
        "defaults": {"SCALE": "2"},
        "keys": {"SCALE": "ขยายกี่เท่า (2 หรือ 4)", "MODEL": "anime = แบบที่เหมาะกับการ์ตูน"},
        "apps": [
            (
                "Final Cut Pro (ขยายธรรมดา)",
                [
                    "สร้าง project ที่ขนาดใหญ่กว่า เช่น 4K แล้ววางคลิปลงไป",
                    "Inspector > Video > Spatial Conform ตั้งเป็น Fit ภาพจะถูกขยายแต่ไม่ได้คมขึ้น",
                ],
            ),
            ("แอปเสียเงิน", ["Topaz Video ทำแบบเดียวกับระบบ คือใช้ AI เติมรายละเอียด"]),
        ],
        "cli": "# ขยายธรรมดา (ไม่เติมรายละเอียด) ไว้เทียบกับผลของ AI\n"
        'ffmpeg -i in.mp4 -vf "scale=iw*{SCALE}:ih*{SCALE}:flags=lanczos" -c:a copy out_x{SCALE}.mp4',
        "hard": "การเติมรายละเอียดให้คมเป็นงานของ AI ทำมือได้แค่ขยายและเพิ่มความคม (sharpen) ซึ่งไม่เท่ากัน",
        "check": "หยุดภาพเดียวกันในสองไฟล์ แล้วซูมดูขอบตัวหนังสือหรือเส้นผม",
    },
    "stable": {
        "title": "กันภาพสั่น",
        "what": "หาว่าภาพสั่นไปทางไหนทุกเฟรม (vid.stab) แล้วขยับภาพกลับเพื่อให้นิ่ง "
        "ความนุ่มเท่ากับ {SMOOTH} เฟรม ขอบที่ว่างจะถูกซูมตัดออก",
        "defaults": {"SMOOTH": "30", "SHAKY": "5"},
        "keys": {
            "SMOOTH": "นับกี่เฟรมมาเฉลี่ย ยิ่งมากภาพยิ่งนิ่ง แต่การแพนตั้งใจจะช้าลงด้วย",
            "SHAKY": "ภาพสั่นมากแค่ไหน (1-10)",
            "ZOOM": "ซูมเข้ากี่ % เพื่อซ่อนขอบ (auto = ให้ระบบเลือก)",
            "TRIPOD": "1 = ทำให้นิ่งเหมือนตั้งขาตั้งกล้อง",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "เลือกคลิป แล้วที่ Inspector > Video ติ๊ก Stabilization",
                    "Method: เลือก SmoothCam (ใกล้กับระบบที่สุด) หรือ Automatic",
                    (
                        "ปรับ Translation, Rotation และ Scale Smooth ให้สูงขึ้นถ้าอยากนิ่งเท่า SMOOTH={SMOOTH} "
                        "ถ้าอยากนิ่งแบบตั้งกล้อง (TRIPOD=1) เลือก InertiaCam แล้วติ๊ก Tripod Mode"
                    ),
                ],
            ),
            (
                "DaVinci Resolve (ฟรี)",
                ["หน้า Color > Tracker > Stabilizer แล้วกด Stabilize"],
            ),
        ],
        "cli": "ffmpeg -i in.mp4 -vf vidstabdetect=shakiness={SHAKY}:accuracy=15:result=t.trf -f null -\n"
        'ffmpeg -i in.mp4 -vf "vidstabtransform=input=t.trf:smoothing={SMOOTH}:optzoom=1,unsharp=5:5:0.8" '
        "-c:a copy out_stable.mp4",
        "hard": "ไม่มี",
        "check": "ดูไฟล์ _compare.mp4 ของงานนี้ (ซ้ายเดิม ขวานิ่ง) เทียบกับผลของคุณ",
    },
    "autoedit": {
        "title": "คลิปคนพูดพร้อมโพสต์ในงานเดียว",
        "what": "ทำเสียงให้เหมือนห้องอัด ตัดช่วงเงียบและคำติดปาก ทำเป็นแนวตั้ง {ASPECT} ตามหน้าคน "
        "ใส่ซับเคลื่อนไหว เขียนข้อความโพสต์ ใส่เพลง (ถ้ามี) และตรวจตามข้อกำหนดของแต่ละแพลตฟอร์ม",
        "defaults": {"ASPECT": "9:16"},
        "keys": {
            "ASPECT": "สัดส่วนที่ได้ (9:16, 4:5, 1:1); REFRAME_ASPECT= มีผลก่อน ถ้าตั้งไว้",
            "STEPS": "เลือกเฉพาะขั้นที่ต้องการ เช่น studio,jumpcut,captions",
            "SKIP": "ขั้นที่ไม่เอา เช่น music,studio",
            "MOOD": "อารมณ์เพลงจากคลัง เช่น calm piano",
            "TRACK": "ชื่อเพลงในคลัง",
            "BRIEF": "ข้อเท็จจริงที่ต้องอยู่ในข้อความโพสต์ (ชื่อร้าน โปร ลิงก์)",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "นำเข้าวิดีโอ กด Audio > Enhance voice ให้เสียงพูดสะอาด",
                    "Captions > Auto captions แล้วลบคำติดปากและช่วงเงียบจากข้อความ (Remove filler words)",
                    "Ratio เป็น {ASPECT} แล้วจัดตำแหน่งหน้าคนเอง (Auto reframe ต้องใช้ CapCut Pro)",
                    "Captions > Auto captions ภาษาไทย เลือกแบบคำที่พูดเปลี่ยนสี",
                    "ใส่เพลงจาก Audio แล้วลดเพลงตอนมีคนพูด (Auto ducking) แล้ว export",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "Inspector > Audio > Voice Isolation เพื่อให้เสียงพูดสะอาด",
                    "ตัดช่วงเงียบเองด้วยการดู waveform หรือใช้ Transcript ตัดคำที่ไม่ต้องการ",
                    "สร้างโปรเจกต์แนวตั้ง ({ASPECT}) ก่อน แล้วใช้ Modify > Smart Conform ให้ภาพตามหน้าคน",
                    (
                        "Transcribe to Captions รองรับเฉพาะภาษาอังกฤษ: ซับไทยให้ทำด้วย prod ai subs "
                        "แล้วนำเข้า .srt (File > Import > Captions)"
                    ),
                ],
            ),
        ],
        "cli": "# ระบบรันทีละขั้น ขั้นละ process: studio, jumpcut, reframe, captions, posttext, music, qc\n"
        "prod ai autoedit <project> ASPECT={ASPECT}",
        "hard": "ทำมือได้ทุกขั้นแต่ใช้เวลานาน ส่วนที่ยากคือตัดคำติดปากให้ลื่น และเขียนข้อความโพสต์หลายแพลตฟอร์ม",
        "check": "ดู qc.txt ว่าผ่านแพลตฟอร์มที่จะโพสต์ (คลิป 4:5 และ 1:1 ตรวจเฉพาะ Instagram และ Facebook) "
        "แล้วเปิดคลิปดูว่าซับตรงเสียงและหน้าคนอยู่ในภาพตลอด",
    },
    "beatcut": {
        "title": "ตัดคลิปและรูปตามจังหวะเพลง",
        "what": "หาจังหวะของเพลงที่ใส่มา แล้วตัดช่วงที่มีชีวิตชีวาที่สุดของแต่ละคลิปและรูปให้เปลี่ยนภาพตรงจังหวะ "
        "(จำนวนจังหวะต่อภาพ: EVERY={EVERY}) ยาวสุด {LENGTH} วินาที สัดส่วน {ASPECT}",
        "defaults": {"EVERY": "auto", "LENGTH": "60", "ASPECT": "9:16"},
        "keys": {
            "TRACK": "เพลงที่ใช้ (ชื่อในคลังหรือไฟล์ในโปรเจกต์)",
            "EVERY": "กี่จังหวะต่อหนึ่งภาพ (1, 2, 4, 8; auto = ประมาณภาพละวินาที)",
            "LENGTH": "ความยาวสูงสุด (วินาที) พยายามจบตรงห้องเพลง",
            "BPM": "ความเร็วเพลงถ้ารู้ ช่วยตอนระบบจับได้ครึ่งหรือสองเท่า",
            "ASPECT": "สัดส่วน (16:9, 9:16, 1:1, 4:5)",
            "FIT": "คลิปคนละสัดส่วน: crop, blur หรือ pad",
            "FADE": "วินาทีที่เพลงค่อย ๆ เบาลงตอนจบ",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "ใส่เพลงก่อน กดที่เพลงแล้ว Beats > Auto generate เพื่อให้มีจุดจังหวะ",
                    "วางคลิปและรูปเรียงกัน แล้วลากหัวท้ายของแต่ละคลิปให้ชนจุดจังหวะ",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "เปิดเพลง กด M ตามจังหวะเพื่อวาง marker (หรือใช้ปลั๊กอินหาจังหวะ)",
                    "ลากคลิปให้ตัดตรง marker ทุก 1, 2 หรือ 4 จังหวะ (ระบบใช้ EVERY={EVERY})",
                ],
            ),
        ],
        "cli": "# ระบบหาจังหวะเพลงแบบออฟไลน์ เลือกช่วงที่ภาพเคลื่อนไหวมากที่สุดของแต่ละคลิป แล้วต่อด้วย ffmpeg\n"
        "prod ai beatcut <project> EVERY={EVERY} LENGTH={LENGTH} ASPECT={ASPECT}",
        "hard": "การหาจังหวะและเลือกช่วงที่ดีของทุกคลิปใช้เวลานานถ้าทำมือ",
        "check": "เปิดเสียงดูว่าภาพเปลี่ยนตรงจังหวะ ถ้าอยากเปลี่ยนช็อตให้แก้ cuts.txt แล้ว push กลับมารันใหม่",
    },
    "blur": {
        "title": "เบลอหน้าคนและป้ายทะเบียน",
        "what": "หา {WHAT} ในรูปและวิดีโอ ตามไปทุกเฟรม แล้วปิดด้วยแบบ {STYLE} ทำบนเครื่องทั้งหมด",
        "defaults": {"WHAT": "faces,plates", "STYLE": "blur", "KEEP": "0"},
        "keys": {
            "WHAT": "สิ่งที่ปิด: faces, plates หรือทั้งสอง",
            "STYLE": "blur, pixel (สี่เหลี่ยมใหญ่) หรือ black (ปิดทึบ: หน้าเป็นวงรี ป้ายทะเบียนเป็นกล่อง)",
            "PAD": "ขยายพื้นที่ปิดให้กว้างขึ้น ให้คลุมผมและหู",
            "HOLD": "วินาทีที่ยังเบลอค้างไว้ก่อนและหลังเห็นหน้า",
            "KEEP": "จำนวนหน้าที่ไม่เบลอ: ในรูปคือหน้าที่กรอบกว้างที่สุด ในวิดีโอคือหน้าที่อยู่ในจอนานและใหญ่ที่สุด (จำนวนเฟรมคูณขนาดหน้า เช่นคนพูด KEEP=1)",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "Effects > Body effects หรือ Mosaic แล้วกด Track ให้ตามหน้า",
                    "ทำทีละหน้าและทีละป้ายทะเบียน แล้วไล่ดูว่ามีหลุดไหม",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "ใน Effects Browser พิมพ์ค้นหา Censor แล้วลากไปวางบนคลิป",
                    "ใน Inspector กด Track เพื่อให้กรอบเบลอตามหน้า แล้วปรับขนาดให้คลุม",
                ],
            ),
        ],
        "cli": "# ระบบหาหน้าและป้ายด้วยโมเดลบนเครื่อง ตามทุกเฟรม แล้วเบลอด้วย ffmpeg/OpenCV\n"
        "prod ai blur <project> WHAT={WHAT} STYLE={STYLE} KEEP={KEEP}",
        "hard": "การตามหน้าทุกเฟรมทำมือช้ามาก และหน้าที่หันข้างหรืออยู่ไกลอาจหลุด",
        "check": "เปิด <ชื่อ>_check.jpg ดูว่าเจอครบ แล้วดูวิดีโอช่วงที่คนหันข้างหรืออยู่ไกล",
    },
    "eyes": {
        "title": "ปรับสายตาให้มองกล้อง",
        "what": "ในวิดีโอคนพูดที่อ่านบทข้างเลนส์ ระบบเลื่อนตาดำกลับมาตรงกลางตาบนพิกเซลเดิม "
        "แรง {STRENGTH} แก้เต็มที่เมื่อเหลือบไม่เกิน {MAX} ความกว้างตา",
        "defaults": {"STRENGTH": "1", "MAX": "0.25"},
        "keys": {
            "STRENGTH": "แก้มากแค่ไหน (0-1; 0.7 ให้เหลือนิดหน่อยดูเป็นธรรมชาติ)",
            "MAX": "เหลือบเกินค่านี้ระบบจะแก้น้อยลง จนไม่แก้เลยที่ 1.4 เท่า (ถือว่าตั้งใจมองที่อื่น)",
            "AIM": "ตำแหน่งกล้องถ้าไม่ได้อยู่ตรงกลาง",
            "HEAD": "1 = คิดการหันหัวด้วย, 0 = ไม่คิดการหันหัว เล็งตาดำไปที่ AIM (ค่าเริ่มต้นคือกลางตา)",
        },
        "apps": [
            (
                "NVIDIA Broadcast (ฟรี บน Windows ต้องใช้การ์ดจอ NVIDIA RTX)",
                ["เปิด Eye Contact ตอนอัด ใช้ได้กับการอัดใหม่เท่านั้น ไม่ใช่วิดีโอที่อัดไปแล้ว"],
            ),
            (
                "ทำตอนถ่าย",
                ["วางบทหรือ teleprompter ให้ใกล้เลนส์ที่สุด หรือใช้กระจก teleprompter ครอบเลนส์"],
            ),
        ],
        "cli": "# ระบบหาจุดบนหน้าทุกเฟรม แล้วเลื่อนเฉพาะตาดำด้วยพิกเซลเดิม (ไม่วาดหน้าใหม่)\n"
        "prod ai eyes <project> STRENGTH={STRENGTH} MAX={MAX}",
        "hard": "แก้ในวิดีโอที่อัดแล้วด้วยมือแทบทำไม่ได้ ต้องใช้ AI หรือแก้ตอนถ่าย",
        "check": "เปิด <ชื่อ>_eyes_check.jpg (ก่อน | หลัง) แล้วดูวิดีโอช่วงที่คนกะพริบตาหรือหันหน้า",
    },
    "screen": {
        "title": "ขัดคลิปบันทึกหน้าจอ (ซูมตามคลิก เมาส์นิ่ง พื้นหลังสวย)",
        "what": "หาจุดที่คลิกและพิมพ์จากภาพ แล้วซูมเข้า {ZOOM} เท่าตรงนั้น วาดลูกศรเมาส์ใหม่ให้ใหญ่และนิ่ง "
        "และวางหน้าจอบนพื้นหลัง",
        "defaults": {"ZOOM": "2", "CURSOR": "smooth", "FRAME": "1"},
        "keys": {
            "ZOOM": "ซูมกี่เท่า (1.2-4; 1 = ไม่ซูม)",
            "CURSOR": "smooth = วาดลูกศรใหม่ให้นิ่ง / keep = ใช้ของเดิม",
            "SIZE": "ขนาดลูกศรเทียบของเดิม",
            "FRAME": "1 = วางหน้าจอบนพื้นหลัง / 0 = ภาพอย่างเดียว",
            "BG": "สีพื้นหลังสองสี, blur หรือรูปในโปรเจกต์",
            "ASPECT": "สัดส่วน (source, 16:9, 9:16, 1:1, 4:5)",
        },
        "apps": [
            (
                "Screen Studio (Mac, เสียเงิน) หรือ CapCut",
                [
                    "อัดด้วย Screen Studio จะซูมตามคลิกให้เอง ถ้าอัดไปแล้วใช้ CapCut ใส่ Keyframe ซูมทีละจุด"
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "เลือกคลิป Transform ตั้ง keyframe ที่จุดก่อนคลิก แล้วซูม {ZOOM} เท่าตรงจุดที่คลิก",
                    "วางคลิปบนพื้นหลังสีหรือรูป แล้วย่อขนาดและใส่มุมมนกับเงา",
                ],
            ),
        ],
        "cli": "# ระบบหาการคลิกและพิมพ์จากภาพ แล้วซูมและวาดลูกศรด้วย ffmpeg\n"
        "prod ai screen <project> ZOOM={ZOOM} CURSOR={CURSOR}",
        "hard": "การวาง keyframe ซูมทุกครั้งที่คลิกทำมือได้แต่เสียเวลามาก",
        "check": "ดู <ชื่อ>_check.jpg (ทางเดินเมาส์และจุดซูม) ถ้าซูมผิดที่ให้แก้ <ชื่อ>_zooms.txt แล้ว push กลับมา",
    },
    "article": {
        "title": "บทความบล็อกและจดหมายข่าวจากวิดีโอ",
        "what": "ฟังสิ่งที่พูดในวิดีโอหรือเสียง แล้วเขียนบทความภาษา {TEXT_LANG} ยาวแบบ {LENGTH} พร้อมรูปจากวิดีโอ "
        "ข้อมูล SEO และจดหมายข่าวทางอีเมล ทำบนเครื่องทั้งหมด",
        "defaults": {"TEXT_LANG": "th", "LENGTH": "medium", "TONE": "friendly"},
        "keys": {
            "TEXT_LANG": "ภาษาที่เขียน",
            "LENGTH": "short (300 คำ), medium (600), long (1000)",
            "TONE": "friendly, fun, pro, calm หรือ bold",
            "KIND": "article, newsletter หรือ both",
            "BRIEF": "ข้อเท็จจริงที่ต้องใช้ตามนี้: ชื่อร้าน โปร ลิงก์",
            "WITH_PICTURES": "1 = ใส่รูปจากวิดีโอในบทความ",
        },
        "apps": [
            (
                "ChatGPT หรือ Claude",
                [
                    "ถอดเสียงก่อน (prod ai subs หรือแอปถอดเสียง) แล้ววางข้อความให้ AI เขียนเป็นบทความ",
                    "บอกความยาว น้ำเสียง และข้อเท็จจริงที่ต้องใช้ แล้วตรวจตัวเลขทุกตัวกับวิดีโอ",
                ],
            ),
        ],
        "cli": "# ระบบถอดเสียงด้วย Whisper แล้วให้โมเดลภาษาบนเครื่องเขียน ตรวจตัวเลขที่ไม่ได้พูดไว้ใน article.txt\n"
        "prod ai article <project> TEXT_LANG={TEXT_LANG} LENGTH={LENGTH}",
        "hard": "เขียนเองได้ ส่วนที่ต้องระวังคือ AI ใส่ตัวเลขหรือข้อเท็จจริงที่ไม่ได้พูด",
        "check": "เปิด article.txt ดูรายการตัวเลขที่ไม่ได้พูดไว้ แล้วอ่านบทความทั้งเรื่องก่อนเผยแพร่",
    },
    "posttext": {
        "title": "ข้อความโพสต์สำหรับแต่ละแพลตฟอร์ม",
        "what": "ดูและฟังวิดีโอหรือรูป แล้วเขียนข้อความโพสต์ภาษา {TEXT_LANG} น้ำเสียง {TONE} แยก TikTok, "
        "Instagram, Facebook และชื่อกับคำอธิบาย YouTube พร้อมประโยคเปิดอีก {HOOKS} แบบ",
        "defaults": {"TEXT_LANG": "th", "TONE": "friendly", "HOOKS": "3"},
        "keys": {
            "TEXT_LANG": "ภาษาที่เขียน",
            "TONE": "friendly, fun, pro, calm หรือ bold",
            "BRIEF": "สิ่งที่โพสต์ต้องบอก: ชื่อร้าน โปร วันที่ ลิงก์ (ใช้ตามนี้ ไม่แต่งเพิ่ม)",
            "HOOKS": "จำนวนประโยคเปิดแบบอื่นที่เสนอ (0-6)",
        },
        "apps": [
            (
                "ChatGPT หรือ Claude",
                [
                    "บอกว่าวิดีโอพูดเรื่องอะไร ใส่ข้อเท็จจริงที่ต้องมี แล้วขอข้อความแยกแต่ละแพลตฟอร์ม",
                    (
                        "TikTok สั้นพร้อม 3-5 แฮชแท็ก, Instagram มีเว้นบรรทัดและแฮชแท็กไม่เกิน 5 "
                        "(Instagram จำกัดตั้งแต่ ธ.ค. 2025), "
                        "YouTube ต้องมีชื่อคลิปไม่เกิน 100 ตัวอักษร"
                    ),
                ],
            ),
        ],
        "cli": "# ระบบถอดเสียงและดูภาพบนเครื่อง แล้วให้โมเดลภาษาเขียนตามข้อกำหนดของแต่ละแพลตฟอร์ม\n"
        "prod ai posttext <project> TEXT_LANG={TEXT_LANG} TONE={TONE}",
        "hard": "เขียนเองได้ แต่ต้องจำข้อกำหนดของแต่ละแพลตฟอร์ม",
        "check": "อ่านข้อความทุกไฟล์ ตรวจชื่อร้าน ราคา และลิงก์ให้ตรงกับ BRIEF ก่อนโพสต์",
    },
    "factory": {
        "title": "สูตรผลิตงานสำเร็จ (ต่อหลายเครื่องมือในงานเดียว)",
        "what": "รันเครื่องมือหลายตัวต่อกันตามสูตร {FACTORY} ในงานเดียว แต่ละขั้นรับไฟล์ที่ขั้นก่อนทำ "
        "ขั้นข้าง (บทความ ข้อความโพสต์ ปก ซับ) เก็บผลไว้โดยไม่เปลี่ยนไฟล์ที่ไหลต่อ แล้วตรวจไฟล์สุดท้ายด้วย qc",
        "defaults": {"FACTORY": "short"},
        "keys": {
            "FACTORY": "สูตร: short (คลิปสั้นพร้อมโพสต์), repurpose (คลิป บทความ จดหมายข่าว ปก), "
            "podcast (เสียงสะอาด ซับ บันทึกรายการ), ad (รูปสินค้าเป็นโพสต์ สตอรี่ และคลิปขยับ "
            "พร้อมราคาและปุ่ม ใส่ PROMPT, TITLE, PRICE, CTA), demo (วิดีโออัดหน้าจอโปรแกรมเป็นเดโมพร้อมซูม "
            "การ์ดแจ้งเตือน ซับ ข้อความโพสต์ และปก), graphic (ชุดรูปปรับสีให้โทนเดียวกัน เป็นโพสต์และสตอรี่ "
            "พร้อมข้อความ), videoad (รูปสินค้าเป็นวิดีโอโฆษณา 9:16 ภาพขยับ การ์ดแจ้งเตือน และเพลง), promo (รูปสินค้าหลายรูปรวมเป็นวิดีโอโฆษณาคลิปเดียว มีอินโทร เอาท์โทร "
            "การ์ด และเพลง), poster (โปสเตอร์ A3 พร้อมไฟล์ส่งโรงพิมพ์ ภาพใส่กรอบให้ลูกค้าดู และโพสต์), shop (ภาพหลักพื้นขาว "
            "ภาพฉาก และแบนเนอร์สำหรับร้านออนไลน์), brand (โลโก้เป็นไฟล์เวกเตอร์และม็อกอัปบนสินค้า), printable (ภาพศิลปะเป็นชุดไฟล์ดิจิทัลพร้อมขาย "
            "ไฟล์ใหญ่ ไฟล์พิมพ์ ม็อกอัป และภาพหน้าร้าน), motionad (รูปสินค้าเป็นวิดีโอโฆษณา 9:16 "
            "ภาพขยับ มีโมชันกราฟิกหัวข้อ ราคาขีดฆ่า ปุ่ม และโลโก้ พร้อมเพลง), gameasset (รูปตัวละครเป็นโมเดล 3 มิติ "
            "มีกระดูกและท่าเดิน ท่ายืน พร้อมใช้ใน Unity, Unreal, Godot); "
            "ดูทุกสูตรด้วย prod factory list",
            "SKIP": "ขั้นที่ไม่เอา เช่น studio,jumpcut",
            "<STEP>_<KEY>": "ค่าของขั้นเดียว เช่น CLIPS_CLIPS=5 หรือ CAPTIONS_STYLE=pop",
        },
        "apps": [
            (
                "ทำทีละขั้นเอง",
                [
                    "รันเครื่องมือตามลำดับในสูตร (prod factory list บอกลำดับ) แล้วส่งไฟล์ที่ได้ไปขั้นต่อไปเอง",
                    "ดูวิธีทำมือของแต่ละขั้นด้วย prod howto <ชื่อเครื่องมือ> เช่น prod howto clips",
                ],
            ),
        ],
        "cli": "# ระบบรันแต่ละขั้นเป็น process แยก (คืนหน่วยความจำ GPU ทุกขั้น) แล้วตั้งชื่อไฟล์สุดท้ายให้ prod post ใช้ได้\n"
        "prod factory {FACTORY} <project>",
        "hard": "ไม่ยาก แต่ต้องคอยส่งไฟล์ต่อทีละขั้นและตั้งชื่อให้ตรงกันเอง",
        "check": "ดู qc.txt ว่าทุกไฟล์ผ่าน และ factory.txt ว่าแต่ละผลงานมาจากไฟล์ไหน แล้วเปิดดูทุกคลิปก่อนโพสต์",
    },
    "uipop": {
        "title": "การ์ดหน้าจอมือถือเด้งบนวิดีโอ (แนว digital / iOS core)",
        "what": "วาดการ์ดแบบหน้าจอมือถือ (แจ้งเตือน ป๊อปอัพแบบ AirDrop แถบคัดลอกพร้อมข้อความที่ไฮไลต์ "
        "และโฟลเดอร์) ให้เข้ามาบนวิดีโอตามเวลาใน <ชื่อ>_ui.txt หรือ ui.txt แต่ละแบบมีท่าของตัวเอง "
        "(แจ้งเตือนตกลงมาจากขอบบน ป๊อปอัพเด้งขึ้นแล้วลูกศรมากดปุ่ม แถบไฮไลต์วิ่งผ่านข้อความ "
        "โฟลเดอร์ตกลงมาแล้วเด้ง) ท่าแบบ {MOTION} "
        "วาดขึ้นใหม่ทั้งหมด ไม่ใช้ไอคอนจริงของแอป ธีม {THEME}",
        "defaults": {
            "THEME": "light",
            "ACCENT": "#0A84FF",
            "SCALE": "1",
            "MOTION": "lively",
        },
        "keys": {
            "THEME": "light = การ์ดขาว / dark = การ์ดเทาเข้ม",
            "MOTION": "lively = ท่าตามแบบการ์ด / soft = จางเข้าและเลื่อนนิดเดียว",
            "ACCENT": "สีของปุ่ม แถบไฮไลต์ และไอคอนแอป",
            "SCALE": "ขนาดการ์ด (0.6-1.6)",
            "TEXT": "ไม่มีไฟล์ ui.txt: ข้อความแจ้งเตือนเดียวตั้งแต่ 0.5 วินาทีถึงเกือบจบ",
            "TITLE": "หัวข้อของแจ้งเตือนนั้น",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "ค้นสติกเกอร์หรือเทมเพลตคำว่า iPhone notification หรือ iOS pop up",
                    "วางทีละอันตรงเวลาที่ต้องการ ใส่ Animation In แบบ Slide หรือ Fade",
                    "พิมพ์ข้อความไทยทับด้วย Text แล้วจัดให้อยู่ในกรอบการ์ด",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "ทำการ์ดเป็นรูป PNG (เช่นใน Pixelmator Pro: สี่เหลี่ยมมุมมน สีขาว เงาจาง ๆ ใส่ข้อความ)",
                    (
                        "ลากรูปไปวางเหนือคลิปตรงเวลาที่ต้องการ ตั้ง Transform ให้เลื่อนเข้าสั้น ๆ "
                        "และใส่ Cross Dissolve ที่หัวท้าย"
                    ),
                ],
            ),
        ],
        "cli": "# ระบบวาดการ์ดเป็น PNG แล้วซ้อนด้วย ffmpeg (เลื่อนเข้า จางเข้า จางออก)\n"
        "ffmpeg -i in.mp4 -loop 1 -i card.png -filter_complex "
        '"[1]format=rgba,fade=in:st=0.5:d=0.18:alpha=1[c];[0][c]overlay=x=54:y=130:'
        "enable='between(t,0.5,3)':shortest=1\" -c:a copy out_ui.mp4",
        "hard": "ไม่มี แต่การวาดการ์ดให้เนียนทีละอันใช้เวลา",
        "check": "ดู <ชื่อ>_check.jpg (ภาพกลางของการ์ดแต่ละใบ) ว่าการ์ดไม่บังหน้าคนหรือของสำคัญ",
    },
    "hdr": {
        "title": "รวมภาพหลายระดับแสง (HDR)",
        "what": "รวมภาพที่ถ่ายมืด ปกติ และสว่าง เป็นภาพเดียวที่เห็นรายละเอียดทั้งในเงาและบนฟ้า (exposure fusion) จัดภาพที่ถือกล้องถ่ายให้ตรงกันก่อนรวม ทีละ {GROUP} ภาพ",
        "defaults": {"GROUP": "auto"},
        "keys": {"GROUP": "auto = รวมทุกภาพเป็นภาพเดียว / 3 = รวมทีละ 3 ภาพตามลำดับชื่อ"},
        "apps": [
            [
                "Lightroom หรือ Photomatix",
                [
                    "เลือกภาพชุดเดียวกันทั้งหมด",
                    "Photo > Photo Merge > HDR",
                    "ปรับ Deghost ถ้ามีของเคลื่อนไหวในภาพ",
                ],
            ]
        ],
        "cli": "# ระบบใช้ OpenCV: AlignMTB จัดภาพให้ตรงกัน แล้ว MergeMertens รวมแสง",
        "hard": "ไม่มี",
        "check": "ดูว่าขอบวัตถุไม่มีเงาซ้อน (ghost) จากของที่ขยับระหว่างถ่าย",
    },
    "panorama": {
        "title": "ต่อภาพพาโนรามา",
        "what": "ต่อภาพที่ถ่ายเหลื่อมกันเป็นภาพกว้างภาพเดียว แบบ {MODE} แล้วตัดขอบดำออก",
        "defaults": {"MODE": "panorama"},
        "keys": {
            "MODE": "panorama = วิวที่หมุนกล้องถ่าย / scans = ของแบน ถ่ายจากด้านบน เช่น เอกสาร ผนัง"
        },
        "apps": [
            [
                "Lightroom",
                [
                    "เลือกภาพทั้งหมด",
                    "Photo > Photo Merge > Panorama",
                    "เลือก Boundary Warp เพื่อให้ขอบเต็ม",
                ],
            ]
        ],
        "cli": "# ระบบใช้ OpenCV Stitcher (หาจุดร่วม จัดภาพ แล้วเกลี่ยรอยต่อ)",
        "hard": "ภาพต้องเหลื่อมกันราว 1 ใน 3",
        "check": "ดูรอยต่อว่าไม่มีเส้นซ้อนหรือของขาด",
    },
    "focusstack": {
        "title": "รวมภาพโฟกัสหลายระยะ (focus stacking)",
        "what": "รวมภาพที่โฟกัสคนละระยะ เป็นภาพเดียวที่คมตั้งแต่หน้าถึงหลัง เลือกส่วนที่คมที่สุดของแต่ละภาพ จัดภาพให้ตรงกันก่อน (ALIGN {ALIGN})",
        "defaults": {"ALIGN": "1"},
        "keys": {"ALIGN": "1 = จัดภาพให้ตรงกันก่อน / 0 = ถ่ายบนขาตั้งกล้อง"},
        "apps": [
            [
                "Photoshop",
                [
                    "File > Scripts > Load Files into Stack (ติ๊ก Auto-Align)",
                    "เลือกทุกเลเยอร์ แล้ว Edit > Auto-Blend Layers > Stack Images",
                ],
            ]
        ],
        "cli": "# ระบบใช้ OpenCV: findTransformECC จัดภาพ แล้วเลือกพิกเซลที่ Laplacian สูงสุด",
        "hard": "ไม่มี",
        "check": "ดูขอบวัตถุว่าไม่มีรัศมีเบลอ (halo)",
    },
    "cull": {
        "title": "คัดภาพจากการถ่าย (ภาพเบลอ ภาพซ้ำ ภาพมืด/สว่างเกิน)",
        "what": "วัดความคม ความสว่าง และลายนิ้วมือของภาพทุกภาพ แล้วแยกภาพเบลอ (ความคมต่ำกว่า {BLUR}) ภาพที่เกือบซ้ำกัน (ต่างกันไม่เกิน {SAME} บิต เก็บภาพที่คมที่สุดไว้) ภาพมืดหรือสว่างเกิน ออกจากภาพที่ควรเก็บ ไม่ลบไฟล์ใด",
        "defaults": {"BLUR": "100", "SAME": "6", "DARK": "25", "BRIGHT": "235"},
        "keys": {
            "BLUR": "ความคมต่ำกว่านี้ถือว่าเบลอ",
            "SAME": "ภาพที่ลายนิ้วมือต่างกันไม่เกินนี้ถือว่าซ้ำ",
            "DARK": "ความสว่างเฉลี่ยต่ำกว่านี้ถือว่ามืด",
            "BRIGHT": "ความสว่างเฉลี่ยสูงกว่านี้ถือว่าสว่างเกิน",
        },
        "apps": [
            [
                "Lightroom",
                [
                    "Library > Grid ดูทีละชุด",
                    "กด X ภาพเบลอหรือซ้ำ กด P ภาพที่เก็บ",
                    "กรองดูเฉพาะ Picked",
                ],
            ]
        ],
        "cli": "# ระบบใช้ความแปรปรวนของ Laplacian วัดความคม และ difference hash หาภาพซ้ำ",
        "hard": "ไม่มี",
        "check": "เปิดโฟลเดอร์ blurred และ duplicates ดูว่าไม่มีภาพที่อยากเก็บ",
    },
    "retouch": {
        "title": "แต่งภาพอัตโนมัติ (แสง สมดุลสีขาว คอนทราสต์)",
        "what": "ปรับแสงและคอนทราสต์ของแต่ละภาพเอง แก้สีเพี้ยน (สมดุลสีขาว) ลดนอยส์เล็กน้อย และเพิ่มความคม แรง {STRENGTH} พร้อมภาพก่อน | หลัง",
        "defaults": {"STRENGTH": "0.8", "DENOISE": "1", "WB": "1"},
        "keys": {
            "STRENGTH": "ความแรง 0-1",
            "DENOISE": "1 = ลดนอยส์ / 0 = ไม่ลด",
            "WB": "1 = แก้สีเพี้ยน / 0 = เก็บสีตามที่ถ่าย",
        },
        "apps": [
            [
                "Lightroom หรือ Snapseed (ฟรี)",
                [
                    "กด Auto ที่แผง Basic",
                    "ปรับ White Balance ด้วยหลอดดูดสีที่ส่วนสีขาวหรือเทา",
                    "เพิ่ม Texture หรือ Sharpening เล็กน้อย",
                ],
            ]
        ],
        "cli": "# ระบบใช้ gray world แก้สี, ยืดช่วงแสง + CLAHE, fastNlMeansDenoising และ unsharp mask",
        "hard": "ไม่มี",
        "check": "ดู <ชื่อ>_compare.jpg ว่าสีผิวไม่เพี้ยนและไม่คมจนเป็นเม็ด",
    },
    "raw": {
        "title": "ล้างไฟล์ RAW",
        "what": "เปิดไฟล์ RAW จากกล้อง (CR2, CR3, NEF, ARW, DNG, RAF ฯลฯ) ด้วย LibRaw ใช้สมดุลสีขาวแบบ {WB} ความสว่าง {BRIGHT} ได้ TIFF 16 บิตสำหรับแต่งต่อ และ JPEG",
        "defaults": {"WB": "camera", "BRIGHT": "1.0"},
        "keys": {
            "WB": "camera = ตามที่กล้องตั้ง / auto = ให้ระบบหาเอง",
            "BRIGHT": "ความสว่าง 0.3-3",
            "JPEG": "0 = ทำเฉพาะ TIFF",
        },
        "apps": [
            [
                "Lightroom หรือ darktable (ฟรี)",
                [
                    "Import ไฟล์ RAW",
                    "ปรับแสงและสีที่แผง Basic",
                    "Export เป็น TIFF 16 บิตหรือ JPEG",
                ],
            ]
        ],
        "cli": "# ระบบใช้ rawpy (LibRaw): postprocess แบบ 16 บิต",
        "hard": "ไม่มี",
        "check": "ดูว่าไฮไลต์ (ฟ้า ผิวที่โดนแสง) ไม่ขาวจนหายรายละเอียด",
    },
    "proxy": {
        "title": "ไฟล์พร็อกซี (ไฟล์เล็กไว้ตัดต่อ)",
        "what": "ทำสำเนาวิดีโอขนาดเล็ก ด้านสั้น {SHORT} พิกเซล ความยาว เฟรมเรต และเสียงเท่าต้นฉบับ มีคีย์เฟรมทุกวินาทีให้เลื่อนดูลื่น ใช้ตัดต่อบนเครื่องช้า หรือส่งให้คนตัดต่ออีกคน",
        "defaults": {"SHORT": "540", "FORMAT": "mp4"},
        "keys": {
            "SHORT": "ความยาวด้านสั้น 240-1080 พิกเซล",
            "FORMAT": "mp4 = เล็กสุด / prores = ProRes 422 Proxy สำหรับโปรแกรมตัดต่อ",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "เลือกคลิปใน Browser",
                    "คลิกขวา > Transcode Media > Create proxy media",
                    "เปิด View > Proxy Preferred ตอนตัด แล้วกลับเป็น Optimized/Original ก่อน Export",
                ],
            ]
        ],
        "cli": "ffmpeg -i in.mp4 -vf scale=-2:540 -c:v libx264 -crf 26 -g 30 -c:a aac in_proxy.mp4",
        "hard": "ไม่มี",
        "check": "ดู proxy.txt ว่าไฟล์เล็กลงเท่าไร และความยาวตรงกับต้นฉบับ",
    },
    "scenes": {
        "title": "หาจุดตัดฉากในวิดีโอ",
        "what": "หาทุกจุดที่เปลี่ยนช็อตในวิดีโอ เขียนรายการเวลาเริ่ม-จบของแต่ละฉาก ทำแผ่นรวมภาพแรกของทุกฉาก ฉากสั้นกว่า {MIN} วินาทีรวมกับฉากก่อนหน้า SPLIT=1 ตัดทุกฉากเป็นคลิปแยก",
        "defaults": {"THRESHOLD": "0.3", "MIN": "1"},
        "keys": {
            "THRESHOLD": "0.05-0.9 ยิ่งต่ำยิ่งเจอจุดตัดมาก",
            "MIN": "ความยาวฉากสั้นสุด (วินาที)",
            "SPLIT": "1 = ตัดทุกฉากเป็นไฟล์แยก",
        },
        "apps": [
            [
                "DaVinci Resolve (ฟรี)",
                [
                    "คลิกขวาที่คลิปใน Media Pool",
                    "เลือก Scene Cut Detection",
                    "กด Auto Scene Detect แล้วกด Add Cuts to Media Pool",
                ],
            ]
        ],
        "cli": "ffmpeg -i in.mp4 -vf \"select='gt(scene,0.3)',showinfo\" -f null -",
        "hard": "ไม่มี",
        "check": "ดู <name>_scenes.jpg ว่าไม่มีฉากที่ควรแยกแต่ติดกัน ถ้าพลาดให้ลด THRESHOLD",
    },
    "chromakey": {
        "title": "ลบฉากเขียวหรือฉากน้ำเงิน (chroma key)",
        "what": "ลบฉากเขียวหรือน้ำเงินออกจากวิดีโอ อ่านสีฉากจากขอบภาพเอง (หรือกำหนด COLOR) ลบแสงเขียวที่ติดผมและขอบ ได้คลิปพื้นใสสำหรับ Final Cut Pro และวางบนพื้นใหม่ได้ด้วย BG",
        "defaults": {"COLOR": "auto", "SIMILARITY": "0.12", "BLEND": "0.08"},
        "keys": {
            "COLOR": "auto หรือ #RRGGBB สีของฉาก",
            "SIMILARITY": "0.01-0.5 ยิ่งสูงยิ่งลบกว้าง",
            "BLEND": "0-0.5 ความนุ่มของขอบ",
            "SPILL": "0 = ไม่ลบแสงเขียวที่ติดขอบ",
            "BG": "#RRGGBB หรือชื่อไฟล์ภาพหรือวิดีโอในโปรเจกต์",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "ลากคลิปฉากเขียวไว้เหนือคลิปพื้นหลังใน Timeline",
                    "Effects > Keying > Keyer ลากใส่คลิปบน",
                    "ปรับ Strength และ Spill Level ดูขอบผมด้วย View > Matte",
                ],
            ]
        ],
        "cli": 'ffmpeg -i in.mp4 -vf "format=yuva444p,chromakey=0x00ff00:0.12:0.08,format=rgba,despill=green" -c:v prores_ks -profile:v 4444 key.mov',
        "hard": "ฉากที่แสงไม่เรียบหรือมีเงาบนฉาก ต้องเพิ่ม SIMILARITY หรือจัดไฟใหม่",
        "check": "ดู <name>_key_check.jpg ว่าขอบผมไม่แหว่ง และไม่มีเขียวหลงเหลือบนตารางหมากรุก",
    },
    "track": {
        "title": "ติดตามวัตถุในวิดีโอแล้วแปะภาพตาม (motion tracking)",
        "what": "ติดตามสิ่งที่อยู่ในกรอบ BOX ตลอดวิดีโอ ทั้งตำแหน่ง ขนาด และการหมุน (FOLLOW={FOLLOW}) แล้วแปะภาพ ATTACH ให้เคลื่อนตาม เช่นโลโก้บนเสื้อหรือป้ายบนกล่อง ได้เส้นทางเป็น CSV ด้วย",
        "defaults": {"FOLLOW": "all", "AT": "0", "SMOOTH": "2"},
        "keys": {
            "BOX": "กรอบรอบวัตถุ x1,y1,x2,y2 เป็นเปอร์เซ็นต์ของภาพ (จำเป็น)",
            "AT": "วินาทีที่กรอบนี้ตรงกับวัตถุ",
            "ATTACH": "ชื่อไฟล์ภาพ PNG ในโปรเจกต์ที่จะแปะ",
            "FOLLOW": "all = ตำแหน่ง ขนาด หมุน / scale = ตำแหน่งและขนาด / move = ตำแหน่งอย่างเดียว",
            "SMOOTH": "0-10 ลดการสั่นของเส้นทาง",
        },
        "apps": [
            [
                "DaVinci Resolve (ฟรี)",
                [
                    "Fusion > เพิ่ม Planar Tracker ต่อจากคลิป",
                    "วาดกรอบรอบวัตถุ กด Track ไปข้างหน้าและย้อนหลัง",
                    "ตั้ง Operation Mode เป็น Corner Pin แล้วต่อภาพที่จะแปะ",
                ],
            ]
        ],
        "cli": "# ระบบใช้ OpenCV: จุดเด่นในกรอบ (goodFeaturesToTrack) + optical flow ไปข้างหน้าและย้อนหลัง",
        "hard": "พื้นเรียบไม่มีลาย ภาพเบลอเร็ว หรือวัตถุออกนอกเฟรม จะหาไม่เจอ (กรอบแดงในวิดีโอตรวจ)",
        "check": "ดู <name>_track.mp4 ว่ากรอบเขียวติดวัตถุตลอด ช่วงที่เป็นสีแดงคือหาไม่เจอ",
    },
    "composite": {
        "title": "ซ้อนภาพและวิดีโอเป็นเลเยอร์",
        "what": "วางภาพหรือวิดีโอซ้อนบนวิดีโอหลัก กำหนดตำแหน่ง ({POS}) ขนาด ช่วงเวลา ความโปร่ง เฟดเข้าออก และโหมดผสมสี (screen, multiply, overlay ...) ชั้นเดียวใช้ไฟล์ <name>_over.* หลายชั้นเขียน <name>_layers.txt บรรทัดละชั้น",
        "defaults": {"POS": "center", "SCALE": "0.3", "BLEND": "normal"},
        "keys": {
            "POS": "center, top-left ... bottom-right, fill หรือ x,y เป็นเปอร์เซ็นต์",
            "SCALE": "ความกว้างเทียบวิดีโอ 0.01-1",
            "WHEN": "ช่วงวินาที เช่น 1-5",
            "OPACITY": "0-1",
            "BLEND": "normal, screen, add, lighten, multiply, darken, overlay, softlight",
            "FADE": "วินาทีเฟดเข้าและออก",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "ลากภาพหรือคลิปไว้เหนือคลิปหลักใน Timeline",
                    "ใช้ Transform ใน Inspector วางตำแหน่งและขนาด",
                    "Compositing > Blend Mode เลือกโหมด และปรับ Opacity",
                ],
            ]
        ],
        "cli": 'ffmpeg -i main.mp4 -i logo.png -filter_complex "[1]scale=300:-2[l];[0][l]overlay=W-w-40:40" out.mp4',
        "hard": "ไม่มี",
        "check": "ดู <name>_comp_check.jpg ว่าชั้นอยู่ตรงตำแหน่งและไม่บังหน้าคน",
    },
    "restorevideo": {
        "title": "ซ่อมวิดีโอเก่าหรือคุณภาพต่ำ",
        "what": "ทำความสะอาดวิดีโอเก่า: ลบเส้นหวีของวิดีโอเทป (วัดเองว่ามีไหม) ลดเม็ดและน้อยส์ระดับ {DENOISE} ลดแสงกระพริบ ลดขั้นสีบนท้องฟ้า ดึงสีที่ซีดกลับ และเพิ่มความคม ได้ไฟล์เปรียบเทียบก่อน | หลัง",
        "defaults": {
            "DENOISE": "4",
            "COLOR": "0.7",
            "SHARPEN": "0.6",
            "DEINTERLACE": "auto",
        },
        "keys": {
            "DEINTERLACE": "auto = วัดเอง / 1 = ทำเสมอ / 0 = ไม่ทำ",
            "DENOISE": "0-10",
            "DEFLICKER": "0 = ปิด",
            "DEBAND": "0 = ปิด",
            "COLOR": "0-1 ดึงสีกลับ (0 = ปิด)",
            "SHARPEN": "0-2",
        },
        "apps": [
            [
                "DaVinci Resolve (ฟรี)",
                [
                    "Color page > Motion Effects > Temporal NR (เวอร์ชันฟรีจำกัด)",
                    "ใช้ Auto Balance แล้วปรับ Lift/Gamma/Gain",
                    "Effects > Deflicker และ Sharpen",
                ],
            ]
        ],
        "cli": 'ffmpeg -i old.mp4 -vf "bwdif,hqdn3d=4:3:6:4.5,deflicker,deband,normalize=strength=0.7,unsharp=5:5:0.6" restored.mp4',
        "hard": "ภาพที่เสียมากหรือเล็กมาก ใช้ prod ai vupscale ขยายต่อ",
        "check": "ดู <name>_compare.mp4 ว่าหน้าคนไม่เป็นขี้ผึ้งจาก DENOISE สูงเกิน",
    },
    "credits": {
        "title": "เครดิตท้ายเรื่องแบบเลื่อนขึ้น",
        "what": "ทำเครดิตเลื่อนจากล่างขึ้นบนจาก credits.txt: ชื่อเรื่อง หัวข้อสีแบรนด์ ตำแหน่ง | ชื่อ สองคอลัมน์ โลโก้ และบรรทัดปิดท้ายที่หยุดกลางจอ {HOLD} วินาทีแล้วเฟด เลื่อนทีละพิกเซลเต็มจึงไม่สั่น มีเพลงในโปรเจกต์ก็ใส่ให้",
        "defaults": {"ASPECT": "16:9", "SECONDS": "auto", "THEME": "dark", "HOLD": "3"},
        "keys": {
            "ASPECT": "16:9, 9:16, 1:1, 4:5",
            "SECONDS": "ความยาวการเลื่อน (auto = ความเร็วอ่านสบาย)",
            "BG": "#RRGGBB หรือภาพ/วิดีโอในโปรเจกต์",
            "THEME": "dark = ตัวอักษรขาว / light = ตัวอักษรเข้ม",
            "HOLD": "วินาทีที่บรรทัดสุดท้ายค้างไว้",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "Titles > Credits > Scrolling",
                    "วางข้อความเครดิตในช่อง Text",
                    "ปรับความยาวคลิปเพื่อกำหนดความเร็วเลื่อน",
                ],
            ]
        ],
        "cli": "# ระบบวาดเครดิตเป็นภาพยาวด้วย Pillow (ตัวอักษรไทย) แล้ว ffmpeg overlay เลื่อนทีละพิกเซล",
        "hard": "ไม่มี แต่ต้องตรวจตัวสะกดชื่อทุกคน",
        "check": "ดู credits_check.jpg ว่าชื่อทุกคนสะกดถูก และไม่มีบรรทัดหาย",
    },
    "mix": {
        "title": "ผสมเสียงหลายแทร็กเป็นแทร็กเดียว",
        "what": "รวมไฟล์เสียงในโปรเจกต์เป็นแทร็กเดียว ตั้งความดัง ซ้าย-ขวา เวลาเริ่ม เฟด และวนซ้ำได้ใน mix.txt เพลงลดลง {DUCK} dB ตอนมีคนพูด แล้วปรับความดังรวมเป็น {LUFS} LUFS",
        "defaults": {"DUCK": "10", "LUFS": "-14"},
        "keys": {
            "DUCK": "เพลงลดลงกี่ dB ตอนมีคนพูด (0 = ไม่ลด)",
            "LUFS": "ความดังของแทร็กรวม -30 ถึง -9",
        },
        "apps": [
            [
                "GarageBand",
                [
                    "ลากไฟล์เสียงแต่ละไฟล์ลงคนละแทร็ก",
                    "ปรับ Volume และ Pan ของแต่ละแทร็ก วางจุดเริ่มตามเวลา",
                    "Share > Export Song to Disk",
                ],
            ]
        ],
        "cli": 'ffmpeg -i voice.wav -i music.mp3 -filter_complex "[1][0]sidechaincompress[m];[0][m]amix=normalize=0" mix.wav',
        "hard": "ไม่มี",
        "check": "ฟัง mix.mp3 ว่าเสียงพูดชัดกว่าเพลงตลอด และดู mix.txt ว่าความดังรวมตรงเป้า",
    },
    "master": {
        "title": "มาสเตอร์เสียงก่อนเผยแพร่",
        "what": "แต่งโทนเสียง บีบให้เสียงเกาะกัน ปรับความกว้างสเตอริโอ แล้วตั้งความดังเป็น {LUFS} LUFS โดยยอดเสียงไม่เกิน -1 dBTP สไตล์ {STYLE} พร้อมไฟล์ฟังเทียบก่อน | หลัง",
        "defaults": {"STYLE": "music", "LUFS": "-14", "WIDTH": "1"},
        "keys": {
            "STYLE": "music = เพลง / podcast = พอดแคสต์ / voice = เสียงพูดชัด",
            "LUFS": "-14 YouTube, Spotify, โซเชียล / -16 พอดแคสต์",
            "WIDTH": "ความกว้างสเตอริโอ 0-2",
        },
        "apps": [
            [
                "GarageBand หรือ Logic Pro",
                [
                    "เปิด Master Track",
                    "ใส่ Mastering Assistant (Logic) หรือ Compressor + EQ + Limiter",
                    "ตั้ง Limiter ที่ -1 dB แล้ว Bounce",
                ],
            ]
        ],
        "cli": 'ffmpeg -i in.wav -af "acompressor,loudnorm=I=-14:TP=-1" master.wav',
        "hard": "ไม่มี",
        "check": "ฟัง <name>_ab.mp3 ว่าหลังทำชัดขึ้นและไม่แตก",
    },
    "eq": {
        "title": "ปรับ EQ (โทนเสียง)",
        "what": "ปรับโทนเสียงด้วยชุดสำเร็จ {EQ} หรือกำหนดย่านความถี่เอง ตัดเสียงหึ่งต่ำและเสียงซ่าสูง มีภาพกราฟความถี่ก่อน | หลัง",
        "defaults": {"EQ": "voice"},
        "keys": {
            "EQ": "voice, warm, bright, bass, demud, telephone, flat",
            "BANDS": "ย่านเอง Hz:dB:Q คั่นด้วยจุลภาค เช่น 100:-3:1,3000:+2:1.5",
            "HIGHPASS": "ตัดเสียงต่ำกว่ากี่ Hz",
            "LOWPASS": "ตัดเสียงสูงกว่ากี่ Hz",
        },
        "apps": [
            [
                "GarageBand",
                [
                    "เลือกแทร็ก > Smart Controls > EQ",
                    "ลดย่าน 200-300 Hz ถ้าเสียงอู้ เพิ่ม 3-5 kHz ให้ชัด",
                    "Export",
                ],
            ]
        ],
        "cli": 'ffmpeg -i in.wav -af "highpass=f=80,equalizer=f=3000:t=q:w=1.4:g=3" eq.wav',
        "hard": "ไม่มี",
        "check": "ดู <name>_eq_spectrum.png ว่าเส้นเหลืองต่างจากเส้นเทาตรงย่านที่ตั้งใจ",
    },
    "compressor": {
        "title": "คอมเพรสเซอร์ (คุมเสียงดัง-เบา)",
        "what": "ทำให้ช่วงเสียงดังกับเสียงเบาใกล้กันขึ้น แบบ {PRESET} โดยความดังรวมเท่าเดิม แจ้งช่วงความดัง (LRA) ก่อนและหลัง",
        "defaults": {"PRESET": "voice"},
        "keys": {
            "PRESET": "voice, music, gentle, heavy",
            "THRESHOLD": "dB ที่เริ่มบีบ",
            "RATIO": "อัตราบีบ 1-20",
            "ATTACK": "มิลลิวินาที",
            "RELEASE": "มิลลิวินาที",
        },
        "apps": [
            [
                "GarageBand",
                [
                    "เลือกแทร็ก > Plug-ins > Compressor",
                    "ตั้ง Threshold ให้บีบตอนเสียงดัง Ratio 3:1",
                    "เพิ่ม Make-up Gain ให้ดังเท่าเดิม",
                ],
            ]
        ],
        "cli": "ffmpeg -i in.wav -af acompressor=threshold=-24dB:ratio=3.5 comp.wav",
        "hard": "ไม่มี",
        "check": "ฟังว่าเสียงไม่ถูกบีบจนแบนหรือหายใจเป็นจังหวะ",
    },
    "deesser": {
        "title": "ลดเสียงซ/ส แหลม (de-esser)",
        "what": "ลดเสียง ซ ส ช ที่แหลมบาดหูในเสียงพูดหรือร้อง ระดับ {AMOUNT} แจ้งว่าเสียงแหลมที่สุดลดลงกี่ dB",
        "defaults": {"AMOUNT": "0.6", "FREQ": "0.5"},
        "keys": {
            "AMOUNT": "0-1 ยิ่งมากยิ่งลด",
            "FREQ": "0-1 ตำแหน่งความถี่ของเสียง ส (ต่ำลง = จับเสียงทุ้มกว่า)",
        },
        "apps": [
            [
                "Logic Pro",
                [
                    "เลือกแทร็ก > Plug-ins > Dynamics > DeEsser 2",
                    "ตั้ง Frequency ราว 6-8 kHz",
                    "ปรับ Reduction ให้ ส ไม่บาดหูแต่ยังชัด",
                ],
            ]
        ],
        "cli": "ffmpeg -i in.wav -af deesser=i=0.6 deess.wav",
        "hard": "ไม่มี",
        "check": "ฟังว่าเสียง ส ยังชัด ไม่กลายเป็นเสียงลิ้นไก่",
    },
    "audioalign": {
        "title": "จัดเสียงหลายไฟล์ให้ตรงกัน (sync ภาพกับเสียง)",
        "what": "หาว่าไฟล์เสียงแต่ละไฟล์ช้าหรือเร็วกว่าไฟล์อ้างอิงกี่วินาที แล้วเลื่อนให้ตรงกัน แก้นาฬิกาเครื่องอัดที่เดินเร็วหรือช้าได้ ถ้าไฟล์อ้างอิงเป็นวิดีโอ จะได้วิดีโอที่ใช้เสียงจากเครื่องอัดแทนเสียงกล้อง",
        "defaults": {},
        "keys": {
            "REF": "ไฟล์อ้างอิง (ไม่ใส่ = วิดีโอแรก)",
            "SOUND": "เสียงที่จะใส่ในวิดีโอ",
            "MAX": "เทียบกี่วินาทีแรก 60-3600",
            "DRIFT": "0 = ไม่แก้นาฬิกาเพี้ยน",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "เลือกคลิปวิดีโอและไฟล์เสียงใน Browser",
                    "คลิกขวา > Synchronize Clips",
                    "ใน Inspector ปิดเสียงกล้อง เหลือเสียงเครื่องอัด",
                ],
            ]
        ],
        "cli": "# ระบบใช้ cross-correlation (scipy) หาเวลาที่เสียงสองไฟล์ตรงกันที่สุด",
        "hard": "ไฟล์ที่เสียงต่างกันมาก (ไมค์คนละห้อง) อาจหาไม่เจอ ดูคำว่า sure ใน align.txt",
        "check": "ดู align.txt ว่าทุกไฟล์ sure เป็น yes แล้วเปิด <video>_synced.mp4 ดูปากตรงเสียง",
    },
    "foley": {
        "title": "ใส่เสียงประกอบตามเวลา (foley)",
        "what": "วางเสียงประกอบลงบนวิดีโอตามเวลาใน <name>_foley.txt ใต้เสียงเดิมของวิดีโอ หรือใส่เสียงวูบทุกจุดตัดฉากเอง (AUTO=cuts)",
        "defaults": {},
        "keys": {
            "AUTO": "cuts = ใส่เสียงวูบทุกจุดตัดฉาก",
            "WHOOSH": "ไฟล์เสียงวูบในโปรเจกต์ (ค่าเริ่ม whoosh.wav)",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "ลากไฟล์เสียงประกอบไปวางใต้คลิปตรงเวลาที่ต้องการ",
                    "ปรับความดังแต่ละเสียงใน Inspector",
                    "Share > Export File",
                ],
            ]
        ],
        "cli": 'ffmpeg -i video.mp4 -i door.wav -filter_complex "[1]adelay=2500|2500[d];[0:a][d]amix=normalize=0" out.mp4',
        "hard": "ไม่มี",
        "check": "ดู <name>_foley.mp4 ว่าเสียงตรงจังหวะภาพ ทำเสียงด้วย prod sfx ได้ฟรี",
    },
    "soundscape": {
        "title": "เสียงบรรยากาศ (ambience)",
        "what": "สร้างเสียงบรรยากาศยาว {SECONDS} วินาทีที่วนซ้ำได้ไม่มีรอยต่อ จากเสียงในตัว (ฝน ลม ทะเล ลำธาร ไฟ กลางคืน เมือง ห้อง) และไฟล์เสียงของเรา วางเป็นพื้นหรือสุ่มเวลาเล่นเป็นครั้งคราว",
        "defaults": {"SECONDS": "60", "LUFS": "-24"},
        "keys": {
            "SCENE": "rain, wind, ocean, stream, fire, night, city, room คั่นด้วยจุลภาค",
            "SECONDS": "ความยาว 5-3600",
            "LUFS": "ความดัง (บรรยากาศควรเบากว่าเสียงพูด)",
            "SEED": "ตัวเลขอื่นได้จังหวะสุ่มใหม่",
            "LOOP": "0 = ไม่ทำให้วนต่อได้",
        },
        "apps": [
            [
                "GarageBand",
                [
                    "ลากเสียงบรรยากาศที่อัดไว้ลงแทร็ก วนซ้ำด้วย Loop",
                    "เพิ่มเสียงนก รถ เป็นครั้งคราวในแทร็กอื่น",
                    "เฟดรอยต่อตอนท้ายเข้าตอนต้น",
                ],
            ]
        ],
        "cli": "# ระบบสร้างเสียงด้วยตัวเลข (noise ผ่านฟิลเตอร์) ใน numpy แล้วผสมไฟล์ของเราตาม soundscape.txt",
        "hard": "เสียงในตัวเป็นเสียงสังเคราะห์แบบง่าย งานจริงควรใช้เสียงที่อัดจากสถานที่จริง",
        "check": "ฟัง soundscape.mp3 ต่อกันสองรอบว่าไม่มีเสียงคลิกตรงรอยต่อ",
    },
    "midi": {
        "title": "ทำนองเป็น MIDI และ MIDI เป็นเสียง",
        "what": "ฮัมหรือเล่นทำนอง (ทีละโน้ต) แล้วแปลงเป็นไฟล์ MIDI สำหรับ GarageBand หรือ Logic, เล่นไฟล์ .mid ให้ฟัง หรือพิมพ์ทำนองใน melody.txt (เช่น C4/4 E4/8) แล้วได้ MIDI ที่ {BPM} BPM",
        "defaults": {"BPM": "120"},
        "keys": {
            "BPM": "จังหวะในไฟล์ MIDI",
            "QUANT": "16 = จัดโน้ตให้ตรงจังหวะ 1/16 / 0 = ตามที่เล่น",
            "PROGRAM": "เครื่องดนตรี General MIDI (0 เปียโน, 24 กีตาร์, 40 ไวโอลิน, 73 ฟลุต)",
            "LOW": "เสียงต่ำสุดที่ฟัง (Hz)",
            "HIGH": "เสียงสูงสุดที่ฟัง (Hz)",
        },
        "apps": [
            [
                "GarageBand บน iPhone/Mac",
                [
                    "อัดเสียงฮัม แล้วใช้ Logic Pro: Track > Convert to MIDI (Flex Pitch)",
                    "หรือกดโน้ตบนคีย์บอร์ดเสมือน",
                    "File > Export > MIDI",
                ],
            ]
        ],
        "cli": "# ระบบฟังระดับเสียงด้วย YIN (numpy) แล้วเขียนไฟล์ MIDI เอง ไม่ต้องลงโปรแกรมเพิ่ม",
        "hard": "ฟังได้ทีละโน้ต (ไม่ใช่คอร์ด) และเสียงต้องชัด ไม่มีดนตรีอื่นปน",
        "check": "ฟัง <name>_preview.wav เทียบกับเสียงเดิม แล้วเปิด .mid ในโปรแกรมดนตรีแก้โน้ตที่ผิด",
    },
    "brandguide": {
        "title": "คู่มือแบรนด์ (Brand Guidelines)",
        "what": "ทำคู่มือแบรนด์จากชุดแบรนด์หรือ logo.png: วิธีวางโลโก้และพื้นที่ว่างรอบโลโก้ สิ่งที่ห้ามทำ ชุดสีพร้อม HEX RGB CMYK และสีตัวอักษรที่อ่านได้ ฟอนต์และขนาด ตัวอย่างโพสต์และนามบัตร",
        "defaults": {},
        "keys": {
            "BRAND_NAME": "ชื่อแบรนด์บนปก",
            "TAGLINE": "สโลแกนใต้ชื่อ",
            "ACCENT": "สีหลัก #RRGGBB (ไม่ใส่ = สีของแบรนด์หรือของโลโก้)",
        },
        "apps": [
            [
                "Canva",
                [
                    "เลือกเทมเพลต Brand Guidelines",
                    "ใส่โลโก้ สีหลัก สีรอง ฟอนต์",
                    "ทำหน้า Do / Don't ของโลโก้ แล้ว Download PDF",
                ],
            ]
        ],
        "cli": "# ระบบวาดทุกหน้าด้วย Pillow จากชุดแบรนด์ (prod brand) และคำนวณสีรอง สีเน้น ค่า contrast เอง",
        "hard": "ไม่มี แต่สีรองที่ระบบเลือกเป็นคำแนะนำ ควรตรวจกับลูกค้า",
        "check": "เปิด brandguide.pdf ดูว่าโลโก้บนทุกพื้นอ่านออก และค่าสีตรงกับที่ลูกค้าใช้",
    },
    "moodboard": {
        "title": "มู้ดบอร์ด (Moodboard)",
        "what": "จัดภาพในโปรเจกต์เป็นมู้ดบอร์ดแบบคอลัมน์ ดึงชุดสีหลัก {COLORS} สีจากทุกภาพพร้อมรหัส HEX ใส่หัวเรื่องและคำสำคัญได้",
        "defaults": {"COLORS": "6", "SIZE": "wide"},
        "keys": {
            "TITLE": "หัวเรื่อง",
            "WORDS": "คำสำคัญ คั่นด้วยจุลภาค",
            "SIZE": "wide, A3, square",
            "COLORS": "จำนวนสี 3-10",
        },
        "apps": [
            [
                "Milanote หรือ Canva",
                [
                    "ลากภาพอ้างอิงลงกระดาน จัดเป็นคอลัมน์",
                    "ใช้ Color picker เก็บสีหลัก 5-6 สี",
                    "ใส่คำบรรยายอารมณ์ของงาน",
                ],
            ]
        ],
        "cli": "# ระบบใช้ k-means (OpenCV) หาสีหลักจากทุกภาพ แล้วจัดภาพแบบ masonry",
        "hard": "ไม่มี",
        "check": "ดูว่าสีในแถบล่างตรงกับอารมณ์ภาพ ถ้ามีสีพื้นหลังภาพปนมาก ลองลด COLORS",
    },
    "catalog": {
        "title": "แคตตาล็อกสินค้า",
        "what": "ทำแคตตาล็อก A4 จาก catalog.txt: หน้าปกจากรูปสินค้าแรก แต่ละหมวดขึ้นหน้าใหม่ สินค้าเรียง {COLS} คอลัมน์ มีรูป ชื่อ ราคา คำอธิบาย รหัส พร้อมไฟล์ CMYK สำหรับโรงพิมพ์",
        "defaults": {"COLS": "2"},
        "keys": {
            "COLS": "2 หรือ 3 คอลัมน์",
            "ACCENT": "สีราคาและหัวข้อ",
            "PAPER": "coated หรือ uncoated",
        },
        "apps": [
            [
                "Canva",
                [
                    "เลือกเทมเพลต Product Catalog ขนาด A4",
                    "ใส่รูปและข้อมูลสินค้าทีละช่อง",
                    "Download PDF Print พร้อม bleed",
                ],
            ]
        ],
        "cli": "# ระบบวาดแต่ละหน้าด้วย Pillow แล้วส่งให้ prod print ทำไฟล์ CMYK",
        "hard": "ไม่มี แต่ต้องตรวจราคาและชื่อสินค้าทุกบรรทัด",
        "check": "ตรวจราคาทุกตัวใน catalog.pdf และดูรูปไม่ถูกตัด",
    },
    "brochure": {
        "title": "โบรชัวร์พับสามตอน",
        "what": "ทำโบรชัวร์ A4 พับสามจาก brochure.md หกช่องตามลำดับการอ่าน: ปกหน้า ข้างในสามช่อง ช่องที่เห็นตอนเปิด และปกหลัง วางแผ่นนอกและแผ่นในให้ถูกตำแหน่งพับ ช่องที่พับเข้าแคบกว่า 3 มม.",
        "defaults": {},
        "keys": {"ACCENT": "สีหัวข้อ"},
        "apps": [
            [
                "Canva",
                [
                    "เลือกเทมเพลต Brochure (Tri-fold)",
                    "ใส่ปกหน้าที่ช่องขวาของด้านนอก ข้อมูลติดต่อที่ช่องกลาง",
                    "Download PDF Print",
                ],
            ]
        ],
        "cli": "# ระบบวางหกช่องบนสองหน้า A4 แนวนอน (97/100/100 มม.) แล้วทำไฟล์ CMYK ด้วย prod print",
        "hard": "ข้อความยาวเกินช่องจะหยุดพร้อมบอกช่องที่ต้องตัด",
        "check": "ดู brochure_preview.jpg ว่าเส้นพับไม่ทับข้อความ",
    },
    "stationery": {
        "title": "หัวจดหมาย ซอง และลายเซ็นอีเมล",
        "what": "ทำหัวจดหมาย A4 (PDF และไฟล์ Word ไว้พิมพ์จดหมาย) ซอง DL และลายเซ็นอีเมลจาก stationery.txt (บรรทัดแบบเดียวกับ namecard.txt)",
        "defaults": {},
        "keys": {},
        "apps": [
            [
                "Microsoft Word",
                [
                    "Insert > Header ใส่โลโก้และชื่อบริษัท",
                    "Insert > Footer ใส่ที่อยู่และเบอร์ติดต่อ",
                    "Save As Word Template (.dotx)",
                ],
            ]
        ],
        "cli": "# ระบบวาดหัวและท้ายด้วย Pillow แล้วใส่ใน python-docx ตั้งฟอนต์ Sarabun",
        "hard": "ไม่มี แต่เครื่องที่เปิดไฟล์ Word ต้องมีฟอนต์ Sarabun",
        "check": "เปิด letterhead.docx ใน Word ดูว่าหัวกระดาษไม่ทับตัวพิมพ์",
    },
    "packaging": {
        "title": "กล่องบรรจุภัณฑ์ (dieline)",
        "what": "สร้างแบบกางกล่องฝาเสียบขนาด {SIZE} มม. (กว้าง x ลึก x สูง): เส้นตัดสีแดง เส้นพับเส้นประสีน้ำเงิน ระยะตัดตก 3 มม. วางภาพ front.png back.png left.png right.png top.png bottom.png ลงแต่ละด้าน ได้ไฟล์ CMYK และภาพกล่อง 3 มิติ",
        "defaults": {"SIZE": "60x40x120"},
        "keys": {"SIZE": "กว้างxลึกxสูง เป็นมิลลิเมตร 15-500"},
        "apps": [
            [
                "Adobe Illustrator หรือโรงพิมพ์กล่อง",
                [
                    "ขอ dieline จากโรงพิมพ์ตามขนาดกล่อง",
                    "วางงานแต่ละด้านในเลเยอร์ใต้ dieline",
                    "ส่ง PDF ที่แยกเลเยอร์ dieline (spot color)",
                ],
            ]
        ],
        "cli": "# ระบบคำนวณแผ่นกล่องเอง เขียน SVG แล้วแปลงเป็น PDF ด้วย cairosvg",
        "hard": "ฝาเสียบและลิ้นกันฝุ่นเป็นแบบมาตรฐาน กล่องแข็งหรือรูปทรงพิเศษต้องใช้ dieline ของโรงพิมพ์",
        "check": "พิมพ์ box_dieline.pdf ขนาดจริง ตัดพับลองก่อนสั่งพิมพ์จริง",
    },
    "iconset": {
        "title": "ไอคอนแอปและเว็บจากโลโก้",
        "what": "ทำไอคอนทุกขนาดจากโลโก้: favicon สำหรับเว็บ ไอคอน iPhone/iPad Android macOS Windows ไฟล์ site.webmanifest และบรรทัดสำหรับใส่ใน <head> ของเว็บ",
        "defaults": {"PAD": "0.12"},
        "keys": {
            "BG": "สีพื้นหลัง #RRGGBB หรือ none = โปร่งใส",
            "PAD": "ระยะห่างรอบโลโก้ 0-0.3",
        },
        "apps": [
            [
                "realfavicongenerator.net",
                [
                    "อัปโหลดโลโก้ขนาด 1024 px",
                    "ตั้งสีพื้นหลังแต่ละแพลตฟอร์ม",
                    "ดาวน์โหลดชุดไอคอนและโค้ด HTML",
                ],
            ]
        ],
        "cli": "# ระบบย่อโลโก้ด้วย Pillow ลงทุกขนาด เขียน .ico และ .icns เอง",
        "hard": "โลโก้เล็กกว่า 512 px จะเบลอในไอคอนใหญ่",
        "check": "ดู icons_sheet.jpg ว่าโลโก้อยู่กลาง ไม่ชิดขอบเกิน",
    },
    "pattern": {
        "title": "ลวดลายต่อเนื่อง (pattern)",
        "what": "ทำลายต่อเนื่องไม่มีรอยต่อจากภาพลาย (PNG พื้นใส) แบบ {LAYOUT} ได้ไฟล์ลายหนึ่งช่อง ภาพตัวอย่าง 3x3 และแผ่น A3 สำหรับพิมพ์หรือผ้า หรือ PHOTO=1 ทำภาพถ่ายพื้นผิวให้ต่อกันได้",
        "defaults": {"LAYOUT": "halfdrop", "TILE": "1200"},
        "keys": {
            "LAYOUT": "grid, halfdrop, brick, mirror, scatter",
            "TILE": "ขนาดช่อง px",
            "SCALE": "ขนาดลายในช่อง 0.05-1",
            "BG": "สีพื้น #RRGGBB",
            "SEED": "ตัวเลขอื่นได้การสุ่มใหม่ (scatter)",
            "PHOTO": "1 = ทำภาพถ่ายให้ต่อกันได้",
        },
        "apps": [
            [
                "Adobe Illustrator",
                [
                    "วาดลายแล้วเลือก Object > Pattern > Make",
                    "ตั้ง Tile Type เป็น Brick หรือ Hex",
                    "ลากลายเข้า Swatches ใช้เติมพื้นที่",
                ],
            ]
        ],
        "cli": "# ระบบวางลายบนช่องด้วย Pillow และวางซ้ำข้ามขอบ ให้ช่องต่อกันได้สนิท",
        "hard": "ไม่มี",
        "check": "ดู pattern_preview.jpg ว่าไม่มีเส้นรอยต่อระหว่างช่อง",
    },
    "signage": {
        "title": "ป้ายร้านและสื่อหน้าร้าน",
        "what": "ทำป้ายขนาดจริง {SIGN} จัดหน้าด้วย prod ai layout แล้วทำไฟล์พิมพ์ CMYK ที่ความละเอียดที่ร้านป้ายใช้ (ป้ายใหญ่ดูไกลจึงใช้ dpi ต่ำกว่า)",
        "defaults": {"SIGN": "rollup"},
        "keys": {
            "SIGN": "rollup, xstand, banner, aframe, poster, window, tabletent, shelf",
            "TITLE": "หัวเรื่อง",
            "PRICE": "ราคา",
            "CTA": "ปุ่มหรือข้อความชวน",
        },
        "apps": [
            [
                "Canva",
                [
                    "เลือกขนาดเอง เช่น 85x200 cm สำหรับโรลอัพ",
                    "ตัวอักษรหัวเรื่องให้อ่านได้จากระยะ 3-5 เมตร",
                    "Download PDF Print พร้อม bleed",
                ],
            ]
        ],
        "cli": "# ระบบใช้ prod ai layout จัดหน้า แล้ว prod print ทำไฟล์ตามขนาดจริง",
        "hard": "ไม่มี",
        "check": "ดูภาพ .jpg ว่าตัวอักษรใหญ่พอ และส่ง signage.txt ให้ร้านป้ายดูขนาด",
    },
    "grid": {
        "title": "กริดจัดหน้าและขนาดตัวอักษร",
        "what": "ทำกริดคอลัมน์ ช่องไฟ ขอบ และเส้นบรรทัด สำหรับวางทับงานออกแบบ (PNG พื้นใส และ SVG) และสเกลขนาดตัวอักษรจาก {BASE}px พร้อม CSS",
        "defaults": {"BASE": "16", "SCALE": "major-third"},
        "keys": {
            "GRID": "post, story, square, wide, web, mobile, a4",
            "BASE": "ขนาดตัวอักษรเนื้อความ px",
            "SCALE": "minor-third, major-third, perfect-fourth, golden",
        },
        "apps": [
            [
                "Figma",
                [
                    "เลือก Frame > Layout grid > Columns",
                    "ตั้ง Count, Margin, Gutter",
                    "ใช้ Text styles ตั้งขนาดตามสเกล",
                ],
            ]
        ],
        "cli": "# ระบบคำนวณความกว้างคอลัมน์และขนาดตัวอักษรเอง",
        "hard": "ไม่มี",
        "check": "วาง grid_<name>.png ทับงาน ดูว่าองค์ประกอบชิดเส้นคอลัมน์",
    },
    "contactsheet": {
        "title": "แผ่นรวมภาพให้ลูกค้าเลือก (contact sheet)",
        "what": "จัดภาพทั้งหมดเป็นหน้า A4 มีเลขลำดับและชื่อไฟล์ใต้ภาพ ลูกค้าตอบกลับเป็นเลขภาพที่เลือกได้ {COLS} ภาพต่อแถว",
        "defaults": {"COLS": "4", "ROWS": "5"},
        "keys": {"COLS": "ภาพต่อแถว 2-8", "ROWS": "แถวต่อหน้า 1-10", "TITLE": "หัวกระดาษ"},
        "apps": [
            [
                "Lightroom",
                [
                    "เลือกภาพทั้งหมดใน Library",
                    "Print module > Contact Sheet / Grid",
                    "เปิด Photo Info เป็น Filename แล้ว Print to File",
                ],
            ]
        ],
        "cli": "# ระบบจัดภาพด้วย Pillow และรวมเป็น PDF",
        "hard": "ไม่มี",
        "check": "ส่ง contactsheet.pdf ให้ลูกค้า ใช้ contactsheet.txt เทียบเลขกับชื่อไฟล์",
    },
    "restorephoto": {
        "title": "ซ่อมรูปเก่า",
        "what": "ซ่อมรูปเก่า: หารอยขีดข่วน รอยพับ ฝุ่น แล้วเติมจากรอบ ๆ ดึงสีและความคมชัดที่ซีดกลับ ลดสีเหลืองหรือแดงที่เพี้ยน ลดเม็ด รูปขาวดำยังคงเป็นขาวดำ FACE=1 เพิ่มความคมของหน้าคน",
        "defaults": {"STRENGTH": "0.6"},
        "keys": {
            "STRENGTH": "0.1-1 ยิ่งสูงยิ่งหารอยจาง ๆ",
            "COLOR": "0 = ไม่ปรับสี",
            "FACE": "1 = ทำหน้าให้คมด้วย prod ai face (GPU)",
        },
        "apps": [
            [
                "Photoshop",
                [
                    "Filter > Neural Filters > Photo Restoration",
                    "ใช้ Spot Healing Brush ลบรอยที่เหลือ",
                    "Image > Adjustments > Auto Color",
                ],
            ]
        ],
        "cli": "# ระบบหารอยด้วย top-hat/black-hat (OpenCV) แล้วเติมด้วย inpaint",
        "hard": "ส่วนที่ขาดหายใหญ่หรือมุมฉีกต้องใช้ prod ai edit MASK=",
        "check": "ดู <name>_compare.jpg และ <name>_mask.png ว่าไม่ได้ลบรายละเอียดจริง เช่น เส้นผม",
    },
    "keyframe": {
        "title": "แอนิเมชันด้วยคีย์เฟรม",
        "what": "ขยับเลเยอร์ (ภาพ ข้อความไทย รูปทรง) ตามเวลาที่เขียนใน keyframes.txt: ตำแหน่ง ขนาด หมุน ความโปร่ง และเผยจากซ้าย พร้อมการเร่ง-ชะลอ (ease) ได้ MP4, MOV พื้นใส และ Lottie สำหรับเว็บ/แอป",
        "defaults": {},
        "keys": {},
        "apps": [
            [
                "After Effects หรือ Final Cut Pro",
                [
                    "วางภาพแต่ละชิ้นเป็นเลเยอร์",
                    "กดตั้งคีย์เฟรม Position, Scale, Rotation, Opacity ที่เวลาต่าง ๆ",
                    "เลือก Easy Ease ให้การเคลื่อนไหวนุ่ม",
                ],
            ]
        ],
        "cli": "# ระบบคำนวณค่าทุกเฟรมจากคีย์เฟรม วาดด้วย Pillow แล้วส่งให้ ffmpeg",
        "hard": "ไม่มี",
        "check": "ดู keyframes_check.jpg และเปิด keyframes_lottie.html ดูว่าเหมือน MP4",
    },
    "logomotion": {
        "title": "โลโก้เคลื่อนไหว (logo intro)",
        "what": "ทำโลโก้เคลื่อนไหวแบบ {STYLE} สำหรับเปิดหรือปิดวิดีโอ ใส่สโลแกนใต้โลโก้ได้ ได้ MP4, MOV พื้นใส, GIF และ Lottie (STYLE=all ได้ทุกแบบให้เลือก)",
        "defaults": {"STYLE": "pop", "ASPECT": "16:9", "HOLD": "1.5"},
        "keys": {
            "STYLE": "pop, slide, wipe, spin, drop, fade หรือ all",
            "TAGLINE": "ข้อความใต้โลโก้",
            "ASPECT": "16:9, 9:16, 1:1, 4:5",
            "BG": "สีพื้น #RRGGBB",
            "HOLD": "วินาทีที่โลโก้ค้าง",
            "OUTRO": "1 = เฟดออกตอนจบ",
        },
        "apps": [
            [
                "Final Cut Pro",
                [
                    "ลากโลโก้ PNG ลง Timeline",
                    "ใส่คีย์เฟรม Scale จาก 0 ถึง 110 แล้ว 100",
                    "ใส่ Titles ใต้โลโก้แล้ว Export",
                ],
            ]
        ],
        "cli": "# ระบบเขียนคีย์เฟรมตามแบบที่เลือกให้เอง แล้วใช้ตัวเรนเดอร์เดียวกับ prod ai keyframe",
        "hard": "ไม่มี",
        "check": "ดู logo_<style>_check.jpg ว่าโลโก้ไม่ถูกตัดขอบ",
    },
    "lottie": {
        "title": "Lottie สำหรับเว็บและแอป",
        "what": "ส่งออกแอนิเมชันเป็นไฟล์ Lottie (.json) ใช้บนเว็บ (lottie-web) iOS และ Android ไฟล์เล็ก คมทุกขนาด จาก keyframes.txt หรือจาก logo.png ตามแบบ {STYLE}",
        "defaults": {"STYLE": "pop"},
        "keys": {"STYLE": "แบบโลโก้เมื่อไม่มี keyframes.txt: pop, slide, spin, drop, fade"},
        "apps": [
            [
                "After Effects + Bodymovin",
                [
                    "ทำแอนิเมชันใน After Effects",
                    "ติดตั้งปลั๊กอิน Bodymovin",
                    "Window > Extensions > Bodymovin > Render เป็น .json",
                ],
            ]
        ],
        "cli": "# ระบบเขียน JSON ตามรูปแบบ Lottie เอง ภาพฝังในไฟล์ ค่าขยับทุกเฟรม",
        "hard": "การเผยจากซ้าย (reveal) ยังไม่ส่งออกใน Lottie (ชิ้นนั้นแสดงเต็ม)",
        "check": "เปิด <name>_lottie.html ในเบราว์เซอร์ดูว่าเล่นเหมือน MP4",
    },
    "kinetictext": {
        "title": "ตัวอักษรเคลื่อนไหว (kinetic typography)",
        "what": "ทำวิดีโอข้อความที่คำค่อย ๆ โผล่ทีละคำแบบ {STYLE} จาก text.txt บรรทัดละหน้า ตัดคำไทยถูกที่ คำใน *ดอกจัน* เป็นสีเน้น ถ้ามีไฟล์เสียงจะยาวเท่าเสียงและใส่เสียงให้",
        "defaults": {"STYLE": "pop", "WPS": "2.5", "ASPECT": "9:16"},
        "keys": {
            "STYLE": "pop, slide, stack",
            "WPS": "คำต่อวินาที",
            "ASPECT": "9:16, 1:1, 4:5, 16:9",
            "BG": "สีพื้นหรือภาพ",
            "COLOR": "สีตัวอักษร",
            "ACCENT": "สีคำที่ใส่ *ดอกจัน*",
        },
        "apps": [
            [
                "CapCut",
                [
                    "ใส่ Text ทีละคำ",
                    "ใส่ Animation In แบบ Pop หรือ Slide ให้แต่ละคำ",
                    "เลื่อนจังหวะให้ตรงกับเสียงพูด",
                ],
            ]
        ],
        "cli": "# ระบบแบ่งคำไทยด้วย pythainlp แล้วเขียนคีย์เฟรมให้ทุกคำ",
        "hard": "ไม่มี",
        "check": "ดู kinetic_check.jpg ว่าคำไม่ล้นจอ",
    },
    "explainer": {
        "title": "วิดีโออธิบาย (explainer)",
        "what": "ทำวิดีโออธิบายจาก explainer.txt ฉากละบรรทัด: หัวข้อ ภาพประกอบ และข้อย่อยที่ค่อย ๆ โผล่ ฉากเปลี่ยนแบบเฟด ถ้ามีเสียงบรรยายจะยืดฉากให้ยาวเท่าเสียง ใส่เพลงเบา ๆ ด้วย MUSIC",
        "defaults": {"ASPECT": "16:9"},
        "keys": {
            "ASPECT": "16:9, 9:16, 1:1, 4:5",
            "BG": "สีพื้น",
            "ACCENT": "สีหัวข้อ",
            "MUSIC": "ไฟล์เพลงในโปรเจกต์",
        },
        "apps": [
            [
                "Canva หรือ Vyond",
                [
                    "เลือกเทมเพลต Explainer",
                    "ใส่หัวข้อและไอคอนทีละฉาก",
                    "อัปโหลดเสียงบรรยายแล้วปรับเวลาฉาก",
                ],
            ]
        ],
        "cli": "# ระบบเขียนคีย์เฟรมให้ทุกฉาก แล้วใช้ตัวเรนเดอร์เดียวกับ prod ai keyframe",
        "hard": "ไม่มี; เสียงบรรยายทำด้วย prod tts ได้ (ดูเรื่องสิทธิ์ใน prod rights)",
        "check": "ดู explainer_check.jpg ว่าข้อความไม่ทับภาพ",
    },
    "character2d": {
        "title": "ตัวละคร 2D ขยับได้ (puppet)",
        "what": "ส่งชิ้นส่วนตัวละครเป็น PNG ขนาดเท่าผืนผ้าใบ (body, head, arm_l, arm_r, leg_l ...) ระบบหาจุดหมุน (คอ ไหล่ สะโพก) เองหรือกำหนดใน rig.txt แล้วทำท่า {MOVE} กระพริบตาเมื่อมี eyes_closed.png ขยับปากตามเสียงเมื่อมี mouth_open.png",
        "defaults": {"MOVE": "idle", "SECONDS": "4"},
        "keys": {
            "MOVE": "idle, wave, nod, talk, dance หรือ all",
            "SECONDS": "ความยาว (talk ยาวเท่าเสียง)",
            "BG": "สีพื้น MP4",
        },
        "apps": [
            [
                "Adobe Character Animator",
                [
                    "นำเข้าไฟล์ PSD ที่แยกเลเยอร์ตามชื่อชิ้นส่วน",
                    "ตั้ง Handle จุดหมุนที่คอและไหล่",
                    "อัดท่าทางผ่านกล้องหรือใส่เสียงให้ปากขยับ",
                ],
            ]
        ],
        "cli": "# ระบบหมุนแต่ละชิ้นรอบจุดหมุนแบบลำดับชั้น (แขนตามตัว) ด้วย Pillow",
        "hard": "ชิ้นส่วนต้องวาดแยกและเผื่อส่วนที่ซ้อนใต้ข้อต่อ ไม่อย่างนั้นจะเห็นรอยตอนหมุน",
        "check": "ดู char_rig.jpg ว่าจุดแดงอยู่ที่คอ ไหล่ สะโพก ถ้าไม่ตรงแก้ใน rig.txt",
    },
    "anime": {
        "title": "ช็อตอนิเมะแยกชิ้น",
        "what": "ประกอบช็อตอนิเมะจากชิ้นส่วนใน anime.yaml (ภาพวาดตัวละคร ฉากหลัง เอฟเฟกต์ แสงและสี ตารางเวลา กล้อง) ภาพวาดใบเดียวงอตามข้อต่อ (joints) และเปลี่ยนสีหน้า (face) ได้ ปรับทีละปัจจัย เช่น คิ้ว ตา ปาก สายตา น้ำตา เปลี่ยนชิ้นไหน ทำใหม่เฉพาะช็อตที่ใช้ชิ้นนั้น",
        "defaults": {"LAYERS": "1"},
        "keys": {
            "LAYERS": "0 = ไม่ทำวิดีโอแยกเลเยอร์ (เร็วขึ้น ไฟล์เล็กลง)",
            "FORCE": "1 = ทำใหม่ทุกชิ้น",
        },
        "apps": [
            [
                "After Effects",
                [
                    "นำเข้าไฟล์ใน layers/<ช็อต>/ ทั้งหมด วางซ้อนตามเลขหน้าไฟล์ (01 อยู่ล่างสุด) และตั้งไฟล์ _shadow กับ _cast เป็นโหมด Multiply",
                    "ใส่ไฟล์ looks/<ชื่อ>.cube ด้วยเอฟเฟกต์ Apply Color LUT บน Adjustment Layer",
                    "ใส่ Glow และขอบมืดเอง เพราะสองอย่างนี้อยู่ในวิดีโอรวมเท่านั้น",
                ],
            ],
            [
                "Clip Studio Paint",
                [
                    "เปิด cels/<ชื่อ>/0001.png หรือไฟล์ line กับ color ที่แยกเส้นกับสีไว้",
                    "แก้แล้วบันทึกเป็น PNG ขนาดเดิม ส่งเข้าโปรเจกต์ แล้วใส่ชื่อไฟล์ใน anime.yaml",
                ],
            ],
        ],
        "cli": "",
        "hard": "ปานกลาง: ตัวละครต้องพื้นหลังใส ต้องบอกตำแหน่งตา คิ้ว ปาก และข้อต่อเป็นพิกเซลของภาพ ส่วนที่ภาพไม่ได้วาดไว้ (ด้านหลัง มือที่ซ่อน หันตัวจริง) ยังต้องวาดเพิ่ม",
        "check": "ดู cels/<ชื่อ>/moods.jpg ว่าสีหน้าทุกแบบสะอาด เปิด anime.txt ดูว่าชิ้นไหนทำใหม่ แล้วดูวิดีโอทุกช็อต อยากแก้การแสดงทีละเฟรมให้แก้ acting/<ช็อต>/<เลเยอร์>.csv แล้วส่งกลับ",
    },
    "brief": {
        "title": "Creative brief จากโน้ตลูกค้า",
        "what": "อ่านโน้ตลูกค้าใน brief.txt แล้วเขียน brief: เป้าหมาย กลุ่มเป้าหมาย สารหลัก น้ำเสียง สิ่งที่ต้องทำพร้อมเครื่องมือ prod ที่ใช้ ลำดับงาน วิธีวัดผล ความเสี่ยง และคำถามที่ต้องถามลูกค้า ไม่แต่งข้อมูลที่โน้ตไม่ได้บอก",
        "defaults": {"TEXT_LANG": "th"},
        "keys": {"TEXT_LANG": "ภาษาของ brief (th, en)"},
        "apps": [
            [
                "Google Docs",
                [
                    "เปิดเทมเพลต Creative Brief",
                    "กรอกเป้าหมาย กลุ่มเป้าหมาย สารหลัก ช่องทาง",
                    "ลิสต์คำถามที่ยังไม่รู้แล้วส่งลูกค้า",
                ],
            ]
        ],
        "cli": "# ระบบใช้ Qwen3-4B แบบออฟไลน์บน GPU ตัวเดียวกับ prod ai posttext",
        "hard": "โมเดลเล็กอาจเลือกเครื่องมือไม่ตรง ตรวจ plan.txt ก่อนสั่งงาน",
        "check": "อ่าน brief.md ส่วนคำถาม แล้วถามลูกค้าให้ครบก่อนเริ่ม",
    },
    "storyboard": {
        "title": "Storyboard จากสคริปต์",
        "what": "แบ่ง script.txt เป็นช็อต (หรืออ่าน shots.csv) แล้วทำหน้า storyboard: ภาพร่างการจัดเฟรมตามขนาดภาพ มุม และการเคลื่อนกล้อง หรือใช้ภาพ shot01.png ที่ส่งมา พร้อมสิ่งที่เกิด คำพูด ข้อความบนจอ และเสียง ได้ shots.csv ไว้แก้ใน Excel",
        "defaults": {"ASPECT": "16:9", "PER_PAGE": "6"},
        "keys": {
            "ASPECT": "16:9, 9:16, 1:1, 4:5",
            "PER_PAGE": "4, 6, 9 ช่องต่อหน้า",
            "KIND": "งานอะไร เช่น โฆษณา 30 วินาที",
        },
        "apps": [
            [
                "Boords หรือ Canva",
                [
                    "แบ่งสคริปต์เป็นช็อต",
                    "วาดหรือวางภาพอ้างอิงแต่ละช็อต",
                    "ใส่คำอธิบายขนาดภาพ การเคลื่อนกล้อง และบทพูด",
                ],
            ]
        ],
        "cli": "# ระบบใช้ Qwen3-4B แบ่งช็อต (ข้ามได้ด้วย shots.csv) แล้ววาดหน้าด้วย Pillow",
        "hard": "ภาพร่างเป็นภาพคนแบบง่ายบอกขนาดภาพ ไม่ใช่ภาพจริง",
        "check": "แก้ shots.csv แล้วส่งกลับมารันใหม่ได้",
    },
    "shotlist": {
        "title": "Shot list และใบนัดกองถ่าย (call sheet)",
        "what": "จัดช็อตเป็นลำดับถ่ายจริง: รวมตามสถานที่และ set-up ถ่ายภาพกว้างก่อนแล้วค่อยใกล้ ไฟและกล้องย้ายน้อยที่สุด บอกนักแสดง ของประกอบ อุปกรณ์ และเวลาแต่ละ set-up เริ่ม {START}",
        "defaults": {"START": "09:00", "TAKES": "3"},
        "keys": {"START": "เวลาเริ่มถ่าย", "TAKES": "จำนวนเทคที่เผื่อต่อช็อต"},
        "apps": [
            [
                "StudioBinder หรือ Google Sheets",
                [
                    "ลิสต์ช็อตจาก storyboard",
                    "จัดกลุ่มตามสถานที่และขนาดภาพ",
                    "ใส่เวลาและส่ง call sheet ให้ทีม",
                ],
            ]
        ],
        "cli": "# ระบบจัดกลุ่มและคำนวณเวลาเอง จาก shots.csv หรือจากสคริปต์ผ่าน Qwen3-4B",
        "hard": "เวลาเป็นค่าประมาณ ปรับ TAKES ตามทีม",
        "check": "เปิด callsheet.html แล้วพิมพ์หรือส่งให้ทีม",
    },
    "optimize": {
        "title": "ลดขนาดไฟล์สำหรับเว็บ อีเมล LINE",
        "what": "ลดขนาดภาพเป็น WebP, AVIF และ JPEG ที่คุณภาพสูงสุดที่ยังไม่เกิน {MAXKB} KB และวิดีโอเป็น MP4 สำหรับเว็บไม่เกิน {MAXMB} MB บอกขนาดก่อน-หลังและ SSIM (0.98 ขึ้นไปตาดูไม่ต่าง)",
        "defaults": {"MAXKB": "300", "MAXMB": "10"},
        "keys": {
            "FOR": "web, email, line",
            "MAXKB": "ขนาดสูงสุดต่อภาพ",
            "MAXSIDE": "ด้านยาวสูงสุด px",
            "MAXMB": "ขนาดสูงสุดต่อวิดีโอ",
        },
        "apps": [
            [
                "Squoosh (เว็บ)",
                [
                    "ลากภาพเข้า squoosh.app",
                    "เลือก WebP หรือ AVIF ปรับ Quality ดูขนาด",
                    "ดาวน์โหลด",
                ],
            ]
        ],
        "cli": "ffmpeg -i in.mp4 -c:v libx264 -b:v 2M -pass 1/2 -movflags +faststart out.mp4",
        "hard": "ไม่มี",
        "check": "ดู optimize.txt ว่า SSIM ไม่ต่ำกว่า 0.95",
    },
    "variants": {
        "title": "ทำหลายเวอร์ชันไว้ทดสอบ A/B",
        "what": "ทำงานออกแบบหลายแบบจากหัวเรื่องหลายแบบ (TITLES คั่นด้วย ||) คูณสไตล์ จัดหน้าด้วย prod ai layout ติดตัวอักษร A B C ... ไว้โพสต์เทียบกัน",
        "defaults": {"SIZE": "post"},
        "keys": {
            "TITLES": "หัวเรื่อง คั่นด้วย ||",
            "STYLES": "overlay, split, frame",
            "SIZE": "ขนาด (ตาม prod ai layout)",
        },
        "apps": [
            [
                "Canva",
                [
                    "ทำแบบแรกเสร็จแล้ว Duplicate page",
                    "เปลี่ยนหัวเรื่องหรือสีทีละแบบ",
                    "ตั้งชื่อ A, B, C",
                ],
            ]
        ],
        "cli": "# ระบบเรียก prod ai layout ทีละชุดค่า",
        "hard": "ไม่มี",
        "check": "ดู variants.jpg แล้วโพสต์แต่ละแบบให้คนเห็นพอ ๆ กัน จากนั้นใช้ prod ai abtest",
    },
    "abtest": {
        "title": "สรุปผล A/B test",
        "what": "อ่านตัวเลขแต่ละเวอร์ชันใน abtest.txt (ชื่อ จำนวนคนเห็น จำนวนคนกด) แล้วทดสอบทางสถิติว่าต่างกันจริงไหม ถ้ายังไม่พอบอกว่าต้องมีคนเห็นอีกเท่าไร",
        "defaults": {},
        "keys": {},
        "apps": [
            [
                "Google Sheets",
                [
                    "ใส่จำนวนคนเห็นและคนกดของแต่ละแบบ",
                    "คำนวณอัตรา (กด/เห็น)",
                    "ใช้เครื่องคำนวณ A/B significance บนเว็บ",
                ],
            ]
        ],
        "cli": "# ระบบใช้ two-proportion z-test และคำนวณขนาดตัวอย่างที่ power 80%",
        "hard": "ไม่มี",
        "check": "อย่าประกาศผู้ชนะจากตัวเลขน้อย ดูคำว่า 'ดีกว่าจริง' ใน abtest.txt",
    },
    "brandcheck": {
        "title": "ตรวจว่างานตรงแบรนด์",
        "what": "ตรวจภาพและวิดีโอเทียบกับชุดแบรนด์: สัดส่วนสีที่ไม่ใช่สีแบรนด์ มีโลโก้หรือไม่ โลโก้ชิดขอบเกินไปหรือไม่ ได้ OK หรือ WARN พร้อมเหตุผล",
        "defaults": {},
        "keys": {"PALETTE": "สีแบรนด์ #RRGGBB คั่นด้วยจุลภาค (ไม่ใส่ = จากชุดแบรนด์)"},
        "apps": [
            ["ตาคนตรวจ", ["เปิดคู่มือแบรนด์ข้างงาน", "เทียบสี โลโก้ ระยะขอบ", "จดสิ่งที่ไม่ตรง"]]
        ],
        "cli": "# ระบบวัดระยะสีแบบ Delta E และหาโลโก้ด้วย template matching (OpenCV)",
        "hard": "ภาพถ่ายที่มีสีธรรมชาติเยอะจะได้สัดส่วนสีนอกแบรนด์สูงโดยไม่ผิด",
        "check": "อ่าน brandcheck.txt แล้วดูไฟล์ที่ WARN",
    },
    "a11y": {
        "title": "ตรวจการเข้าถึง (accessibility)",
        "what": "ภาพ: จำลองการมองของคนตาบอดสี 3 แบบ และวัดความต่างสีตัวอักษรกับพื้น (WCAG ต้อง 4.5:1) วิดีโอ: ตรวจแสงกระพริบที่อาจทำให้ชัก (เกิน 3 ครั้งต่อวินาที) และมีซับหรือไม่ ALT=1 เขียนคำบรรยายภาพสำหรับผู้พิการทางสายตา",
        "defaults": {},
        "keys": {"ALT": "1 = เขียนคำบรรยายภาพด้วยโมเดลภาพ (GPU)"},
        "apps": [
            [
                "Stark (Figma) หรือ Coblis",
                [
                    "อัปโหลดภาพเข้า Color Blindness Simulator",
                    "ตรวจ contrast ด้วย WebAIM Contrast Checker",
                    "ใช้ PEAT ตรวจแสงกระพริบในวิดีโอ",
                ],
            ]
        ],
        "cli": "# ระบบจำลองตาบอดสีแบบ Machado (2009) และนับแสงกระพริบตามเกณฑ์ WCAG 2.3.1",
        "hard": "ค่า contrast เป็นการประมาณจากเส้นที่ดูเหมือนตัวอักษร",
        "check": "แก้ไฟล์ที่ได้ LOW, FAIL หรือ NONE ใน a11y.txt",
    },
    "roi": {
        "title": "กำไรต่องานและรายได้ต่อชั่วโมง",
        "what": "อ่านรายได้ ค่าใช้จ่ายอื่น และชั่วโมงทำงานจาก roi.txt รวมกับต้นทุนเครื่องจาก prod cost แล้วบอกกำไร ผลตอบแทนต่อเงินที่จ่าย และได้ชั่วโมงละกี่บาท",
        "defaults": {"DAYS": "90"},
        "keys": {
            "DAYS": "ดูต้นทุนเครื่องย้อนหลังกี่วัน",
            "PROJECT": "ชื่อโปรเจกต์ (ถ้าไม่ตรงกับชื่อโฟลเดอร์)",
        },
        "apps": [
            [
                "Google Sheets",
                ["ใส่รายได้และค่าใช้จ่ายของงาน", "ใส่ชั่วโมงที่ทำ", "หารกำไรด้วยชั่วโมง"],
            ]
        ],
        "cli": "# ระบบใช้ข้อมูลจาก prod cost (ค่าไฟและ cloud) ไม่รวมค่าเวลาเว้นแต่ใส่ใน roi.txt",
        "hard": "ไม่มี",
        "check": "ใช้ตัวเลขบาทต่อชั่วโมงตั้งราคางานครั้งถัดไป",
    },
    "optimize3d": {
        "title": "ลดขนาดโมเดล 3D",
        "what": "ทำโมเดลให้เบาสำหรับเว็บ AR และเกม: รวมจุดซ้ำ ลดสามเหลี่ยมเหลือ {TRIS} ย่อ texture ไม่เกิน {TEXMAX} px และบีบอัดแบบ Draco บอกขนาดก่อน-หลัง",
        "defaults": {"TRIS": "20000", "TEXMAX": "1024"},
        "keys": {
            "TRIS": "จำนวนสามเหลี่ยมเป้าหมาย",
            "RATIO": "หรือสัดส่วน 0-1",
            "TEXMAX": "ด้านยาว texture สูงสุด",
            "DRACO": "0 = ไม่บีบอัด (โปรแกรมดูที่ไม่รองรับ)",
        },
        "apps": [
            [
                "Blender",
                [
                    "เลือกโมเดล Add Modifier > Decimate",
                    "ตั้ง Ratio แล้ว Apply",
                    "File > Export > glTF เปิด Draco compression",
                ],
            ]
        ],
        "cli": "# ระบบสั่ง Blender แบบไม่มีหน้าจอ: weld, Decimate, ย่อภาพ, ส่งออก glTF + Draco",
        "hard": "ลดมากเกินรูปทรงจะเหลี่ยม",
        "check": "ดู optimize3d.txt แล้วเปิด .glb ในเว็บ gltf-viewer ดูรูปทรง",
    },
    "lod": {
        "title": "LOD สำหรับเกม",
        "what": "ทำโมเดลหลายระดับรายละเอียด ({LEVELS} ของสามเหลี่ยม) ตั้งชื่อ _LOD0 _LOD1 ... ในไฟล์เดียวให้ Unity, Unreal, Godot ใช้สลับตามระยะ พร้อมภาพเทียบแต่ละระดับ",
        "defaults": {"LEVELS": "1,0.5,0.25,0.1"},
        "keys": {
            "LEVELS": "สัดส่วนสามเหลี่ยมแต่ละระดับ คั่นด้วยจุลภาค",
            "FBX": "1 = ส่งออก .fbx ด้วย",
        },
        "apps": [
            [
                "Unity",
                [
                    "นำเข้าโมเดลแต่ละระดับ",
                    "Add Component > LOD Group",
                    "ลากโมเดลแต่ละระดับใส่ช่อง LOD 0-3",
                ],
            ]
        ],
        "cli": "# ระบบทำสำเนาและ Decimate ทีละระดับใน Blender ตั้งชื่อตามแบบ _LOD<n>",
        "hard": "ไม่มี",
        "check": "ดู <name>_lods.jpg ว่าระดับต่ำยังเห็นรูปทรงชัด",
    },
    "retopo": {
        "title": "Retopology (ผิวโมเดลสี่เหลี่ยมเรียบ)",
        "what": "สร้างผิวโมเดลใหม่เป็นสี่เหลี่ยมเรียงสวยราว {FACES} หน้า จากโมเดลสแกนหรือโมเดลจาก AI (รูโหว่ถูกปิด) แล้ว bake สีเดิมลง texture ใหม่ ใช้ต่อในการปั้น rig หรือเกมได้ดีขึ้น",
        "defaults": {"FACES": "4000", "TEXTURE": "1024"},
        "keys": {
            "FACES": "จำนวนหน้าเป้าหมาย",
            "TEXTURE": "ขนาด texture ที่ bake",
            "BAKE": "0 = ไม่ bake สี",
        },
        "apps": [
            [
                "Blender",
                [
                    "Object Data > Remesh > Voxel ปิดรู",
                    "Remesh > QuadriFlow ตั้งจำนวนหน้า (ในแอป)",
                    "Bake Diffuse color จากโมเดลเดิม (Selected to Active)",
                ],
            ]
        ],
        "cli": "# ระบบใช้ Voxel Remesh (ขนาด voxel ตามจำนวนหน้า) และ Cycles bake ใน Blender",
        "hard": "ชิ้นบางมากหรือรายละเอียดเล็กอาจหายเมื่อ FACES ต่ำ",
        "check": "ดู <name>_retopo.jpg เทียบก่อน | หลัง",
    },
    "sculpt": {
        "title": "ปั้นรายละเอียดให้โมเดล 3D",
        "what": "เติมผิวละเอียดให้โมเดล เช่น ผิวหนัง เกล็ด เปลือกไม้ หิน ผ้า ริ้วรอย ขน และลงแปรงปั้น นูน บุ๋ม สัน ร่อง เรียบ ตาม sculpt.yaml ได้ทั้งไฟล์ละเอียดสำหรับพิมพ์และไฟล์เบาสำหรับเกม",
        "defaults": {},
        "keys": {},
        "apps": [
            [
                "Blender",
                [
                    "เพิ่ม Multiresolution แล้วกด Subdivide หลายครั้ง",
                    "เข้า Sculpt Mode ใช้ Draw, Crease, Smooth เปิด Mirror ถ้าสองข้างเหมือนกัน",
                    "Bake Normal จากโมเดลละเอียดลงโมเดลเบา",
                ],
            ]
        ],
        "cli": "",
        "hard": "เติมรายละเอียดได้ แต่ไม่ได้สร้างรูปทรงใหม่ เริ่มจากโมเดลที่ทรงดีอยู่แล้ว",
        "check": "รอบแรกยังไม่มี sculpt.yaml จะได้ <name>_guide.jpg มีตารางบอกตำแหน่ง ใช้เขียนจุดที่จะลงแปรง แล้วดูภาพก่อนกับหลังใน <name>_sculpt.jpg",
    },
    "facerig": {
        "title": "ทำให้หน้าโมเดล 3D ขยับและพูดได้",
        "what": "หาตาและปากของโมเดลเอง ผ่าปาก ใส่ฟันกับลิ้น แล้วทำท่าหน้า 38 แบบชื่อมาตรฐาน ARKit กะพริบตา ยิ้ม โกรธ พูดตามไฟล์เสียง หรือเล่นตามหน้าคนจริงจาก prod ai mocap FACE=1",
        "defaults": {"FPS": "24", "SIZE": "720", "SAMPLES": "24"},
        "keys": {
            "FACE": "หน้าอยู่ด้านไหน: front, back, left, right (ปกติหาเอง)",
            "SUB_LANG": "ภาษาของเสียง: th, en, ja",
            "FPS": "เฟรมต่อวินาทีของคลิป",
            "SIZE": "ขนาดคลิป",
            "SAMPLES": "ความละเอียดของแสง",
            "CLIP": "0 = ทำแค่ท่าหน้า ไม่ทำคลิปพูด",
        },
        "apps": [
            [
                "Blender",
                [
                    "Object Data > Shape Keys เลื่อนค่า jawOpen หรือ eyeBlinkLeft ดูได้เลยใน <name>_face.blend",
                    "แก้ท่าที่ไม่สวย: เลือก shape key แล้วเข้า Edit Mode ขยับจุด",
                ],
            ]
        ],
        "cli": "",
        "hard": "ปากที่ปั้นอ้าไว้ หนวด หรือผมบังตาจะออกมาไม่ดี และยังไม่ได้ลองกับโมเดลที่มีกระดูก",
        "check": "ดู <name>_shapes.jpg ครบ 12 สีหน้า และ <name>_look.jpg ว่าหาตากับปากถูกที่ ถ้าหาไม่เจอให้บอกตำแหน่งใน face.yaml",
    },
    "uv": {
        "title": "UV Mapping",
        "what": "คลี่ UV ใหม่แบบ {METHOD} ให้โมเดล ได้ภาพผัง UV และสำเนาที่ติดลายตารางหมากรุกพร้อมภาพเรนเดอร์ ดูว่ายืดตรงไหน",
        "defaults": {"METHOD": "smart"},
        "keys": {
            "METHOD": "smart, lightmap (ไม่ซ้อนกัน สำหรับ bake แสง), cube (กล่อง อาคาร)",
            "ANGLE": "มุมแบ่งเกาะ UV (smart)",
        },
        "apps": [
            [
                "Blender",
                [
                    "เข้า Edit Mode เลือกทั้งหมด",
                    "UV > Smart UV Project",
                    "UV > Export UV Layout",
                ],
            ]
        ],
        "cli": "# ระบบใช้ Smart UV Project / Lightmap Pack / Cube Projection ของ Blender",
        "hard": "ไม่มี",
        "check": "ดูภาพ checker ว่าสี่เหลี่ยมขนาดเท่ากันทั่วโมเดล",
    },
    "material": {
        "title": "ใส่วัสดุให้โมเดล",
        "what": "ใส่วัสดุแบบ {PRESET} (ทอง เงิน โครเมียม ทองแดง พลาสติก ด้าน เซรามิก ยาง แก้ว ดินเหนียว) เลือกสีได้ ส่งออก .glb ที่ใช้บนเว็บและ AR ได้ พร้อมภาพเรนเดอร์ 3 มุม",
        "defaults": {"PRESET": "plastic"},
        "keys": {
            "PRESET": "gold, silver, chrome, copper, plastic, matte, ceramic, rubber, glass, clay",
            "COLOR": "สี #RRGGBB",
        },
        "apps": [
            [
                "Blender",
                [
                    "เลือกโมเดล Material Properties > New",
                    "ตั้ง Metallic, Roughness, Transmission",
                    "Export glTF",
                ],
            ]
        ],
        "cli": "# ระบบตั้งค่า Principled BSDF ตามแบบที่เลือก (ค่าที่ glTF รองรับ)",
        "hard": "ไม่มี",
        "check": "ดู <name>_<preset>.jpg ว่าวัสดุดูสมจริง",
    },
    "light3d": {
        "title": "จัดแสงโมเดล 3D",
        "what": "เรนเดอร์โมเดลด้วยชุดไฟแบบ {LIGHT} (สตูดิโอ ไฟนุ่ม ไฟแข็งด้านข้าง ไฟบน นีออน กลางแจ้ง หรือทั้งหมด) 3 มุม พื้นใสหรือมีฉากหลัง",
        "defaults": {"LIGHT": "studio", "ASPECT": "1:1", "SAMPLES": "96"},
        "keys": {
            "LIGHT": "studio, soft, dramatic, top, neon, outdoor, all",
            "ASPECT": "1:1, 4:5, 9:16, 16:9",
            "SAMPLES": "ความละเอียดของแสง",
            "BG": "สีฉากหลัง (ไม่ใส่ = ใส)",
        },
        "apps": [
            [
                "Blender",
                [
                    "วางไฟ Area 3 ดวง: key, fill, rim",
                    "ตั้งกล้องมุม 3/4",
                    "Render ด้วย Cycles",
                ],
            ]
        ],
        "cli": "# ระบบวางไฟและกล้องตามขนาดโมเดล เรนเดอร์ด้วย Cycles บน GPU",
        "hard": "ไม่มี",
        "check": "ดู light3d.jpg เลือกชุดไฟ",
    },
    "product3d": {
        "title": "ภาพโฆษณาสินค้า 3 มิติ",
        "what": "ถ่ายภาพสินค้าจากโมเดล 3D บนฉากโค้งไร้รอยต่อสีแบรนด์: หน้า 3/4 ข้าง บน และใกล้ ขนาดโพสต์และสตอรี่ พร้อมวิดีโอหมุนรอบ 5 วินาที",
        "defaults": {"ASPECT": "4:5,9:16", "SAMPLES": "128"},
        "keys": {
            "BG": "สีฉาก (ไม่ใส่ = สีแบรนด์อ่อน)",
            "LIGHT": "ชุดไฟ (ตาม light3d)",
            "ASPECT": "ขนาด คั่นด้วยจุลภาค",
            "SAMPLES": "ความละเอียดของแสง",
            "TURN": "0 = ไม่ทำวิดีโอหมุน",
            "COLOUR": "true = คงสีแบรนด์ตามโมเดล (ค่าเดิมทำให้สีแดงจัดซีดลง)",
        },
        "apps": [
            [
                "Blender",
                [
                    "วางสินค้าบนฉากโค้ง (cyclorama)",
                    "จัดไฟสตูดิโอ ตั้งกล้องหลายมุม",
                    "เรนเดอร์และทำ turntable",
                ],
            ]
        ],
        "cli": "# ระบบสร้างฉากโค้งและกล้องหลายมุมเอง เรนเดอร์ Cycles บน GPU",
        "hard": "โมเดลจาก AI ด้านหลังเป็นการเดา ตรวจภาพมุมข้างก่อนส่ง",
        "check": "ดู product3d.jpg และ turntable",
    },
    "physics": {
        "title": "จำลองฟิสิกส์ (ของตกกระทบพื้น)",
        "what": "ทำวิดีโอสินค้าหลายชิ้น ({COUNT} ชิ้น) ตกลงพื้น เด้ง และนิ่ง ด้วยการจำลองวัตถุแข็งใน Blender เหมาะทำคลิปโฆษณาสั้น",
        "defaults": {"COUNT": "6", "SECONDS": "4", "BOUNCE": "0.35"},
        "keys": {
            "COUNT": "จำนวนชิ้น",
            "SECONDS": "ความยาว",
            "BOUNCE": "ความเด้ง 0-1",
            "SEED": "ตัวเลขอื่นได้การตกแบบใหม่",
            "ASPECT": "ขนาดวิดีโอ",
            "FLOOR": "สีพื้น",
        },
        "apps": [
            [
                "Blender",
                [
                    "Object > Rigid Body > Add Active ให้สินค้า",
                    "พื้นเป็น Passive",
                    "Bake แล้ว Render Animation",
                ],
            ]
        ],
        "cli": "# ระบบตั้ง rigid body ใน Blender แล้วเรนเดอร์ทีละเฟรมด้วย Cycles",
        "hard": "ใช้เวลานาน (หลายนาทีต่อวินาที) ใช้ --night สำหรับงานยาว",
        "check": "ดูว่าชิ้นงานไม่ทะลุกัน",
    },
    "scene": {
        "title": "ฉาก 3D แยกชิ้น",
        "what": "ประกอบฉาก 3D จากชิ้นส่วนใน scene.yaml (ตัวละคร ของ แสง กล้อง ช็อต) เปลี่ยนชิ้นไหน ทำใหม่เฉพาะช็อตที่ใช้ชิ้นนั้น",
        "defaults": {"PASSES": "still", "USD": "1"},
        "keys": {
            "PASSES": "ไฟล์ EXR แยกชั้นภาพ: still ช็อตละ 1 เฟรม, all ทุกเฟรม (ไฟล์ใหญ่), 0 ไม่ทำ",
            "USD": "0 = ไม่ทำไฟล์ USD",
            "UNREAL": "1 = แพ็กไฟล์สำหรับ Unreal Engine 5 ไว้ใน unreal/ พร้อมสคริปต์ประกอบฉาก",
            "SAMPLES": "ความละเอียดของแสง มากขึ้น = เนียนขึ้นแต่ช้าลง",
            "FORCE": "1 = ทำใหม่ทุกชิ้น",
        },
        "apps": [
            [
                "Blender",
                [
                    "เก็บของแต่ละชิ้นเป็นไฟล์ .blend ของตัวเอง ใส่ใน Collection ที่ตั้งชื่อไว้",
                    "ไฟล์ช็อต: File > Link เลือก Collection จากไฟล์ของชิ้นนั้น",
                    "แก้ไฟล์ชิ้นส่วนแล้วเปิดไฟล์ช็อตใหม่ ทุกช็อตที่ใช้ชิ้นนั้นเปลี่ยนตาม",
                    "Render Properties > Cycles แล้ว Render > Render Animation",
                ],
            ]
        ],
        "cli": "",
        "hard": "ปานกลาง",
        "check": "เปิด scene.txt ดูว่าชิ้นไหนทำใหม่ ชิ้นไหนใช้ของเดิม แล้วดูภาพทุกช็อต ถ้ามีผ้าหรือผม ดูว่าไม่ทะลุตัว",
    },
    "stickman": {
        "title": "คลิปตัวก้าน 3D 2.5D หรือ 2D จากบทไฟล์เดียว",
        "what": "ทำคลิปเล่าเรื่องด้วยตัวก้านจากไฟล์ stickman.yaml ไฟล์เดียว เลือกแบบภาพได้ด้วย look: 3d, 2.5d (การ์ตูนมีเส้นขอบ เงาสองโทน ฉากลึก) หรือ 2d (สีเรียบ มองตรง) หน้าตาแสดงได้ 15 อารมณ์ด้วย mood: โดยใช้บทเดิม (39 ท่า และแต่งท่าเองได้ด้วย moves: นิ้วมือด้วย hand: ไฟ ควัน น้ำ ระเบิด พลุ ของแตกด้วย effect: ภาพเบลอตามการเคลื่อนไหวด้วย blur: อารมณ์ ของที่ถือ 17 อย่าง ชุดอาชีพ ตัวหัวโตด้วย style: chibi แบ่งจอเทียบสองคนด้วย split: ป้ายชื่อเหนือหัวด้วย tag: การ์ดตัวเลข พาดหัวด้วย headline: เน้นคำด้วย *คำ* ฉาก 20 แบบ กล้อง ซับไทย ตัวละคร 3 ตัวคุยโต้ตอบกันได้ เด็ก คนแก่ กอด จับมือ มุมกล้อง POV เห็นจากตาคนดูด้วย camera: pov (มือ ของในมือ กระดาษหรือมือถือที่อ่านข้อความได้ แผงร้าน) สัตว์ 6 ชนิด ฝน พายุ หิมะ ลม หัวและท้ายคลิป ตัวเชื่อมฉาก ฝูงชนได้ถึง 300 คน เมืองมุมสูง แผนที่ไทยรายจังหวัดและแผนที่โลก กราฟแท่ง เส้น วงกลม ตัวเลขวิ่ง ขับรถ ซ้อนมอเตอร์ไซค์ ตุ๊กตุ๊ก รถเมล์ ฉากตลาด โรงเรียน โรงพยาบาล ทะเล วัด เสียงพากย์ เสียงประกอบ เพลง) แก้ช็อตไหน เรนเดอร์ใหม่เฉพาะช็อตนั้น แก้แค่ซับหรือเสียงไม่ต้องเรนเดอร์ภาพใหม่",
        "defaults": {"SAMPLES": "40", "QUALITY": "0.67", "LUFS": "-14"},
        "keys": {
            "PREVIEW": "1 = ทำแค่ภาพเล็กช็อตละ 3 ภาพให้ดูก่อน (preview.jpg)",
            "COLORS": "1 = แผ่นวางสีและแผ่นฉากจากบท ดูอารมณ์ทั้งเรื่องก่อนเรนเดอร์ ไม่ต้องมีเสียงพากย์ (ราว 1-2 นาที)",
            "ANIMATIC": "1 = ภาพร่างจับเวลาทั้งเรื่อง มีเสียงพากย์ ซับ และเพลงจริง ใช้ดูจังหวะก่อนเรนเดอร์ (ราว 1 นาที)",
            "SEEN": "1 = ให้ AI ที่ไม่เคยอ่านบทดูภาพเทียบคำพูดทีละช็อต ว่าของที่พูดถึงเห็นจริงไหม (seen.txt) ต้องผ่านก่อนทำตัวเต็ม ทุกช็อตที่มีคำพูดใส่ see: [ของที่ต้องเห็น] หรือ see: none และ hidden: [ของที่ตั้งใจไม่ให้เห็น หรือตั้งใจให้แปลก]",
            "OK": "1 = เจ้าของดูร่างแล้วและให้ทำตัวเต็มได้ (ใช้ได้เมื่อ SEEN=1 ผ่านแล้ว)",
            "UNSEEN": "1 = ข้ามด่านทั้งสอง ใช้กับงานทดสอบ หรือเมื่อเจ้าของสั่ง",
            "STEP": "ภาพร่างเปลี่ยนภาพทุกกี่วินาที (ปกติ 0.5)",
            "FILM": "1 = ทำคลังมุมกล้อง library.html: เทคนิคกว่า 300 แบบ มีภาพจากตัวละครในบท ความรู้สึก เวลาที่ควรใช้ และตัวช่วยประกอบช็อต ใส่ชื่อหมวดแทนได้ เช่น FILM=light",
            "SHEET": "1 = วาดแผ่นตัวละครและสถานที่ของซีรีส์ที่บทใช้ (sheet.jpg)",
            "INTO": "ทำฉบับภาษาอื่น เช่น en: รอบแรกได้ไฟล์ words.en.yaml ให้เติมคำแปล push แล้วสั่งซ้ำ เสียงพากย์ใส่เป็น a1.en.wav คู่กับ a1.wav",
            "MASTER": "1 = ไฟล์มาสเตอร์ ProRes มีซับและไม่มีซับ เสียงแยกชิ้น เสียง 5.1 ไฟล์ .srt และชุดสื่อ (press.zip)",
            "RECORD": "1 = ทำ record.pdf ไว้อ่านอัดเสียงรวดเดียว ตั้งชื่อไฟล์ take.m4a แล้ว push ระบบตัดแยกประโยคให้ และบอกใน takes/takes.txt ว่าประโยคไหนต้องอัดใหม่",
            "WATCH": "1 = ให้เครื่องดูสีหน้า จังหวะ และตอนจบก่อน (watch.txt, acting.jpg) เป็นข้อสังเกต คนเป็นผู้ตัดสิน ใส่ endings.txt เพื่อเทียบหลายตอนจบ",
            "DRAW": "ชื่อช็อต = ทำแผ่นไว้วาดมือทีละภาพ (guides/) วาดแล้วใช้ prod ai drawn อ่านกลับ",
            "HOLD": "วาดหนึ่งภาพค้างกี่เฟรม เมื่อใช้ DRAW กับช็อตที่ยังไม่มี drawn: (ปกติ 2)",
            "HDR": "1 = ได้คลิป HDR เพิ่ม (<โปรเจกต์>_hdr.mp4) ไฟและแสงสว่างกว่าจริงบนจอที่รองรับ",
            "CINEMA": "1 = ภาพและเสียงแยกไฟล์สำหรับส่งแล็บทำไฟล์ฉายโรง (cinema/) ใช้ fps: 24",
            "SAMPLES": "ความละเอียดของแสง มากขึ้น = เนียนขึ้นแต่ช้าลง",
            "QUALITY": "เรนเดอร์ที่กี่ส่วนของขนาดจริงแล้วขยาย (1 = เต็มขนาด ช้ากว่าราว 2 เท่า)",
            "LUFS": "ความดังของคลิป",
            "FORCE": "1 = ทำใหม่ทุกช็อต",
        },
        "apps": [
            [
                "Blender",
                [
                    "เปิด shots/<ช็อต>.blend ทุกท่าทางมีคีย์ทุกเฟรมอยู่แล้ว แก้กล้อง แสง หรือสีได้เลย",
                    "เลือกชิ้นที่จะแก้ เช่น hand_l หรือ head แล้วแก้คีย์ใน Dope Sheet",
                    "Render > Render Animation แล้วเอาคลิปไปแทนช็อตเดิมในโปรแกรมตัดต่อ",
                ],
            ]
        ],
        "cli": "",
        "hard": "ง่าย เขียนบทเป็นข้อความ แต่เรนเดอร์นาน ราว 7 วินาทีต่อเฟรม (คลิป 10 วินาทีราวครึ่งชั่วโมง) คลิปยาวใช้ --night",
        "check": "สั่ง PREVIEW=1 ดูท่าทางและฉากก่อน แล้วสั่ง ANIMATIC=1 ดูจังหวะทั้งเรื่อง อ่าน continuity.txt ว่ามีอะไรไม่ต่อเนื่อง และสั่ง SEEN=1 ให้ผ่าน พอเจ้าของโอเคกับร่างจึงสั่ง OK=1 ทำตัวเต็ม ถ้ามีเสียงพากย์ ดูว่าปากขยับตรงคำ (แก้คำใน words/<เสียง>.srt แล้ว push กลับได้) แล้วดู check.jpg ว่าซับไม่ทับหน้าและสะกดถูก ฟังเพลงกับเสียงพากย์ก่อนเผยแพร่ ถ้าจะอัดเสียงเอง เขียนชื่อไฟล์เสียงในบทก่อน สั่ง PREVIEW=1 แล้วอ่านตาม record.txt พอ push ไฟล์ครบให้ใส่ recorded: true",
    },
    "drawn": {
        "title": "ภาพเคลื่อนไหววาดมือ",
        "what": "เอาภาพที่วาดมือทีละภาพมาทำเป็นคลิป รูปถ่ายแผ่นวาดถูกจัดให้ตรง ลบกระดาษและเส้นร่างสีฟ้าออก เรียงตามเลขบนแผ่น ภาพละ {HOLD} เฟรม",
        "defaults": {"HOLD": "2", "FPS": "24", "NAME": "drawing", "FILL": "white"},
        "keys": {
            "NAME": "ชื่อชุดภาพ ใช้ในบทว่า drawn: <ชื่อ>",
            "HOLD": "หนึ่งภาพค้างกี่เฟรม 1 = ลื่นสุดแต่วาดเยอะ 2 = แบบที่การ์ตูนวาดมือใช้กันมาก",
            "FPS": "เฟรมต่อวินาทีของคลิปตัวอย่าง",
            "FILL": "สีในเส้นที่ปิดรอบ: white, none (เหลือแต่เส้น) หรือ #rrggbb",
            "SIZE": "ขนาดภาพ เช่น 1080x1920",
        },
        "apps": [
            [
                "Krita หรือ Procreate",
                [
                    "เปิดภาพ guides/<ชื่อ>_guide_001.png เป็นชั้นล่าง ลดความเข้ม แล้ววาดชั้นใหม่ทับ",
                    "เปิด Onion Skin (Krita) หรือ Animation Assist (Procreate) ให้เห็นภาพก่อนหน้าจาง ๆ",
                    "ซ่อนชั้นร่าง แล้วส่งออกทีละภาพเป็น PNG พื้นใส เรียงเลข",
                ],
            ]
        ],
        "cli": "",
        "hard": "เครื่องช่วยเรียง ลบพื้น และจับเวลาให้ แต่เส้นและท่าทางเป็นฝีมือคนวาด หนึ่งวินาทีใช้ราว 12 ภาพ",
        "check": "ดู <ชื่อ>.jpg ว่าเส้นครบและไม่มีเงากระดาษติดมา อ่าน drawn.txt ว่าภาพไหนหาย ดินสออ่อนจะหาย ให้ตัดเส้นด้วยปากกาดำก่อนถ่าย",
    },
    "channelkit": {
        "title": "ชุดเปิดช่อง",
        "what": "ทำรูปโปรไฟล์ ภาพหัวช่อง YouTube ภาพปกเพจ ลายน้ำ ข้อความแนะนำตัวที่นับตัวอักษรให้ครบทุกแอป และรายการขั้นตอน จาก channel.yaml ไฟล์เดียว เจ้าของเปิดบัญชีเอง",
        "defaults": {},
        "keys": {},
        "apps": [
            [
                "Canva",
                [
                    "สร้างภาพ YouTube Banner 2560x1440 วางชื่อและหน้าตัวละครไว้กลางภาพ ในกรอบ 1235x338",
                    "สร้างรูปโปรไฟล์ 800x800 เผื่อขอบให้แอปตัดเป็นวงกลม",
                ],
            ]
        ],
        "cli": "",
        "hard": "ง่าย ระบบไม่สมัครบัญชีและไม่ถามรหัสผ่าน",
        "check": "ดู kit.jpg ว่าชื่ออยู่ในกรอบขาวและหน้าไม่ถูกวงกลมตัด อ่าน texts.txt ว่ามีบรรทัด ต้องแก้ หรือไม่ แล้วทำตาม steps.txt",
    },
    "photostory": {
        "title": "คลิปสารคดีหรือเรื่องลึกลับจากบทไฟล์เดียว",
        "what": "ทำคลิปเล่าเรื่องด้วยภาพนิ่งที่กล้องเคลื่อนเข้าไปในภาพ จากไฟล์ photostory.yaml ไฟล์เดียว เลือก style: documentary (ภาพข่าวขาวดำเก่า) หรือ mystery (กลางคืน ไฟกะพริบ) ให้ AI วาดภาพหรือใช้รูปจริงของเรา ใส่ซับไทย เสียงพากย์ และเพลงให้ แก้ซับหรือเสียงไม่ต้องวาดภาพใหม่",
        "defaults": {"LUFS": "-14"},
        "keys": {
            "PREVIEW": "1 = วาดภาพอย่างเดียวแล้วหยุดให้เลือก (preview.jpg) ภาพที่วาดแล้วใช้ต่อในรอบจริง",
            "LUFS": "ความดังของคลิป",
            "FORCE": "1 = ทำใหม่ทั้งหมด",
        },
        "apps": [
            [
                "DaVinci Resolve",
                [
                    "ลาก shots/*.mp4 ลง timeline ตามลำดับ ซ้อนปลายกัน 0.4 วินาทีแล้วใส่ Cross Dissolve",
                    "แนวสารคดี: ลด Saturation เป็น 0 เติม Film Grain และ Vignette ส่วนแนวลึกลับ: ดึงสีไปทางน้ำเงิน กดเงาให้มืด",
                    "พิมพ์ซับด้วย Text+ ฟอนต์ Kanit Bold วางล่างภาพ แล้วใส่ music.wav",
                ],
            ]
        ],
        "cli": "",
        "hard": "ง่าย เขียนบทเป็นข้อความ วาดภาพราว 1 นาทีต่อภาพ (ช็อตละ 2 ภาพ) ส่วนที่เหลือราวนาทีครึ่งต่อคลิป 10 วินาที",
        "check": "สั่ง PREVIEW=1 ดูทุกภาพก่อน (มือ ตัวหนังสือปลอม สิ่งที่ผิดยุค) ภาพไหนไม่ดีใส่ pick: หรือแก้ picture: แล้วดู check.jpg ว่าซับสะกดถูก เรื่องจริงควรใช้รูปจริง (file:) และถ้าใช้ภาพ AI ให้บอกผู้ชม (label:)",
    },
    "mocap": {
        "title": "จับการเคลื่อนไหวจากวิดีโอ",
        "what": "อ่านท่าทางของคนในวิดีโอ (1-4 คน) ออกมาเป็นโครงกระดูกที่ขยับ (.bvh) คนละไฟล์ จับนิ้วและสีหน้าแยกได้ เอาไปใส่ตัวละคร 3D หรือภาพวาดอนิเมะ",
        "defaults": {
            "PEOPLE": "1",
            "CAMERA": "still",
            "HANDS": "0",
            "FACE": "0",
            "SMOOTH": "0.2",
            "START": "0",
            "LENGTH": "60",
            "FLOOR": "1",
        },
        "keys": {
            "PEOPLE": "จับกี่คน 1-4 ได้ไฟล์แยกคนละไฟล์",
            "CAMERA": "moving = กล้องหันหรือสั่น จะหักการขยับของกล้องออก",
            "HANDS": "1 = จับนิ้วด้วย",
            "FACE": "1 = จับสีหน้า ได้ไฟล์ _face.csv",
            "PARTS": "เก็บเฉพาะส่วนไหน เช่น arms,head",
            "GAIN": "ขยับมากน้อยแต่ละส่วน เช่น arms=1.2,head=0.5 ส่งไฟล์ _raw.bvh กลับมาปรับใหม่ได้โดยไม่ต้องอ่านวิดีโออีก",
            "SMOOTH": "ความนุ่มของการขยับ เป็นวินาที มากขึ้น = สั่นน้อยลงแต่ท่าเร็วจะหาย",
            "START": "เริ่มอ่านที่วินาทีไหน",
            "LENGTH": "อ่านยาวกี่วินาที",
            "FLOOR": "1 = ให้เท้าอยู่บนพื้น 0 = ตามที่อ่านได้",
        },
        "apps": [
            [
                "Blender",
                [
                    "File > Import > Motion Capture (.bvh) เลือกไฟล์ ตั้ง Scale เป็น 0.01",
                    "ใส่ท่าให้โมเดล: เลือกกระดูกของโมเดล เพิ่ม Bone Constraints > Copy Rotation จากโครงที่นำเข้า ทีละชิ้น",
                    "Pose > Animation > Bake Action เพื่อเก็บเป็นคีย์",
                ],
            ]
        ],
        "cli": "",
        "hard": "ยาก",
        "check": "ดู <name>_mocap.mp4 เส้นสีส้มคือส่วนที่เดา ถ่ายให้เห็นเต็มตัว ถ้าหลายคนดูว่าป้าย p1 p2 ไม่สลับกัน",
    },
    "export3d": {
        "title": "แปลงไฟล์ 3D",
        "what": "แปลงโมเดลเป็น {TO}: GLB สำหรับเว็บ FBX สำหรับเกม OBJ STL สำหรับพิมพ์ 3 มิติ USDZ สำหรับ AR บน iPhone",
        "defaults": {"TO": "glb,fbx,obj,stl,ply,usdz"},
        "keys": {"TO": "นามสกุลที่ต้องการ คั่นด้วยจุลภาค"},
        "apps": [
            [
                "Blender",
                [
                    "File > Import โมเดล",
                    "File > Export เลือกรูปแบบ",
                    "OBJ เลือก Path Mode: Copy เพื่อแนบ texture",
                ],
            ]
        ],
        "cli": "# ระบบนำเข้าและส่งออกด้วย Blender แบบไม่มีหน้าจอ",
        "hard": "STL และ PLY ไม่เก็บ texture",
        "check": "เปิดไฟล์ในโปรแกรมปลายทางดูว่า texture และขนาดถูก",
    },
    "texture": {
        "title": "Texture PBR จากภาพถ่าย",
        "what": "ทำภาพพื้นผิว (ไม้ หิน ผ้า อิฐ หนัง) ให้ต่อกันไร้รอย แล้วแยกเป็นชุด PBR: สี (ตัดเงาแสงออก) normal map ความหยาบ ความสูง ขนาด {SIZE} px พร้อมภาพตัวอย่างบนลูกบอลและกล่อง",
        "defaults": {"SIZE": "2048", "NORMAL": "2"},
        "keys": {"SIZE": "ขนาดภาพแต่ละชุด", "NORMAL": "ความลึกของ normal map 0.5-8"},
        "apps": [
            [
                "Adobe Substance Sampler",
                ["นำเข้าภาพพื้นผิว", "ใช้ Image to Material", "ปรับ Tiling ให้ต่อกันแล้ว Export"],
            ]
        ],
        "cli": "# ระบบทำภาพต่อกันไร้รอย แล้วคำนวณ normal จากความสูง (Sobel) ด้วย OpenCV",
        "hard": "ภาพที่มีเงาแรงหรือถ่ายเฉียงจะได้ผลไม่ดี ถ่ายตรงในแสงสม่ำเสมอ",
        "check": "ดู <name>_preview.png ว่าลายต่อกันไม่มีรอย",
    },
    "ebook": {
        "title": "ทำ eBook และหนังสือพิมพ์",
        "what": "จัดหนังสือจากไฟล์ Markdown: ได้ EPUB สำหรับ Meb, Kindle, Apple Books และ PDF ขนาด {SIZE} สำหรับโรงพิมพ์ (เริ่มบทหน้าขวา มีเลขหน้า) และปกสำหรับร้านค้า 1600 x 2560",
        "defaults": {"SIZE": "A5", "FONT": "serif", "PT": "11"},
        "keys": {
            "SIZE": "A5, B5, A4",
            "FONT": "serif (อ่านง่ายในเล่ม), sans, brand",
            "PT": "ขนาดตัวอักษรเนื้อหา",
            "TITLE": "ชื่อเรื่อง (แทนในไฟล์)",
            "AUTHOR": "ชื่อผู้เขียน",
        },
        "apps": [
            [
                "Sigil + Affinity Publisher",
                [
                    "Sigil: นำเข้าข้อความ แบ่งบท ใส่ภาพ ทำสารบัญ แล้วบันทึก EPUB",
                    "Affinity Publisher: ตั้งหน้า A5 วาง text frame ไหลต่อหน้า ใส่เลขหน้า",
                    "ส่งออก PDF ให้โรงพิมพ์",
                ],
            ]
        ],
        "cli": "# ระบบอ่าน book.md (บรรทัด title:, author: ด้านบน, # บท, ## หัวข้อ, ![คำบรรยาย](ภาพ.jpg))",
        "hard": "ตัวอักษรไทยใน EPUB ขึ้นกับฟอนต์ของเครื่องอ่าน",
        "check": "เปิด .epub ใน Apple Books หรือ epubcheck ก่อนส่งร้าน และดู PDF ทุกหน้า",
    },
    "magazine": {
        "title": "ทำนิตยสาร",
        "what": "จัดนิตยสาร A4 จาก magazine.md: ปกมีชื่อนิตยสารและหัวเรื่องเด่น หน้าสารบัญ แต่ละบทความมีภาพใหญ่ บทนำ และข้อความ {COLUMNS} คอลัมน์ ได้ PDF และไฟล์โรงพิมพ์ CMYK",
        "defaults": {"COLUMNS": "2", "PT": "9.5"},
        "keys": {
            "COLUMNS": "2 หรือ 3",
            "PT": "ขนาดตัวอักษรเนื้อหา",
            "FONT": "sans, serif, brand",
        },
        "apps": [
            [
                "Affinity Publisher / InDesign",
                [
                    "ตั้งหน้า A4 และ master page มีเลขหน้า",
                    "วางภาพหัวบทความ ชื่อเรื่อง และ text frame 2 คอลัมน์",
                    "ส่งออก PDF/X พร้อม bleed",
                ],
            ]
        ],
        "cli": "# ระบบอ่าน magazine.md: title:, issue: แล้ว # ชื่อบทความ ย่อหน้าแรกเป็นบทนำ",
        "hard": "ชื่อบทความยาวเกิน 2 บรรทัดบนปกจะหยุดพร้อมบอก",
        "check": "ดู magazine.jpg และ print/<name>_proof.jpg",
    },
    "worksheet": {
        "title": "ใบงานและเฉลย",
        "what": "ทำใบงาน A4 จาก worksheet.txt: ตอบสั้น ตอบยาว ปรนัย ถูกผิด เติมคำ จับคู่ และคำถามจากภาพ เลขข้อเรียงเอง พร้อมไฟล์เฉลยสีแดง",
        "defaults": {},
        "keys": {"FONT": "sans, serif, brand"},
        "apps": [
            [
                "Canva / Word",
                [
                    "เลือกเทมเพลตใบงาน",
                    "พิมพ์คำถามและเว้นเส้นให้เขียน",
                    "ทำสำเนาแล้วเติมเฉลยสีแดง",
                ],
            ]
        ],
        "cli": "# worksheet.txt: title:, subject:, level:, name: 1, note:, section:, q:, long:, mc: ข้อ | ก; *ข; ค, tf:, fill: [คำตอบ], match: ซ้าย = ขวา, pic: ภาพ.jpg | คำถาม | คำตอบ",
        "hard": "ไม่มี",
        "check": "เทียบ worksheet_key.pdf กับคำตอบที่ตั้งใจ",
    },
    "chart": {
        "title": "กราฟและแดชบอร์ด",
        "what": "ทำกราฟจากไฟล์ .csv ตามสีแบรนด์ (แท่ง แท่งแนวนอน ซ้อน เส้น พื้นที่ วงกลม โดนัท เลือกให้เองจากข้อมูลหรือกำหนดใน <name>.txt) ได้ PNG ลงโซเชียล SVG ขยายไม่แตก และหน้า dashboard.html รวมทุกกราฟกับตัวเลขสำคัญจาก kpi.txt",
        "defaults": {"ASPECT": "1:1", "THEME": "light"},
        "keys": {
            "ASPECT": "1:1, 16:9, 4:5, 9:16",
            "THEME": "light, dark",
            "TITLE": "ชื่อหน้าแดชบอร์ด",
        },
        "apps": [
            [
                "Google Sheets / Flourish",
                [
                    "วางข้อมูลแล้ว Insert > Chart",
                    "ตั้งสี ชื่อกราฟ หน่วย และที่มา",
                    "Download เป็น PNG/SVG",
                ],
            ]
        ],
        "cli": "# <name>.txt: type: bar|hbar|stacked|line|area|pie|donut, title:, unit:, source:, note:  kpi.txt: ชื่อ | ค่า | เปลี่ยนแปลง",
        "hard": "ชื่อหมวดยาวมากจะเปลี่ยนเป็นแท่งแนวนอน ถ้ายังไม่พอจะหยุดพร้อมบอก",
        "check": "ตรวจตัวเลขบนกราฟกับ .csv และใส่ source: ทุกครั้ง",
    },
    "tokens": {
        "title": "Design tokens และ style guide",
        "what": "แปลง brand kit เป็น design tokens ให้นักพัฒนาใช้ต่อ: ไล่สี 50-900 สีรอง สีกลาง สีสถานะ ขนาดตัวอักษร ระยะห่าง มุมโค้ง เงา เป็น JSON (มาตรฐาน W3C) CSS (สว่างและมืด) Tailwind และหน้า style guide ที่บอกค่าความต่างสี WCAG",
        "defaults": {},
        "keys": {
            "tokens.txt": "primary: #hex, secondary:, font:, heading:, radius: 8, base: 16"
        },
        "apps": [
            [
                "Figma",
                [
                    "สร้าง Variables สำหรับสี ขนาด ระยะ",
                    "ทำหน้า style guide วางตัวอย่างสีและตัวอักษร",
                    "Dev Mode ส่งค่าให้นักพัฒนา",
                ],
            ]
        ],
        "cli": "# ระบบไล่สีจากสีแบรนด์ (คงสีแบรนด์ไว้ที่ 500) และเลือกสีโหมดมืดที่อ่านได้ 4.5:1",
        "hard": "ไม่มี",
        "check": "เปิด styleguide.html ดูสีที่ขึ้น fail และอย่าใช้กับตัวอักษรเล็ก",
    },
    "wireframe": {
        "title": "Wireframe และ prototype",
        "what": "วาด wireframe สีเทาทุกหน้าจอจาก wireframe.txt เป็นภาพมือถือและเดสก์ท็อป และหน้า prototype.html ที่กดลิงก์ไปมาระหว่างหน้าจอได้ บอกหน้าที่ไม่มีลิงก์มาถึง",
        "defaults": {},
        "keys": {"TITLE": "ชื่อโปรเจกต์บนแถบด้านบน"},
        "apps": [
            [
                "Figma",
                [
                    "วาด frame ต่อหน้าจอด้วยกล่องสีเทา",
                    "ใส่ปุ่มและลิงก์ใน Prototype",
                    "Present ให้ลูกค้ากดดู",
                ],
            ]
        ],
        "cli": "# wireframe.txt: # ชื่อหน้า แล้ว nav:, hero:, title:, text:, image:, cards:, list:, form:, button:, tabs:, search:, table:, footer:, note:  และ 'ข้อความ -> หน้า' เป็นลิงก์",
        "hard": "ไม่มี",
        "check": "เปิด prototype.html กดทุกลิงก์ และดู flow.txt",
    },
    "prototype": {
        "title": "Prototype จากภาพหน้าจอ",
        "what": "ทำ prototype ที่กดได้จากภาพหน้าจอที่ออกแบบเสร็จแล้ว ตามจุดกดใน flow.txt แตะที่ว่างจะเห็นจุดที่กดได้ ได้โฟลเดอร์และ zip ส่งลูกค้าเปิดบนมือถือ",
        "defaults": {},
        "keys": {"flow.txt": "home.png 10,80,90,92 -> cart.png (กล่องเป็น % ของภาพ)"},
        "apps": [
            [
                "Figma",
                [
                    "วางภาพหน้าจอเป็น frame",
                    "ลากลิงก์จากปุ่มไปหน้าถัดไปใน Prototype",
                    "แชร์ลิงก์ Present",
                ],
            ]
        ],
        "cli": "# ภาพเรียงตามชื่อ ภาพแรกเป็นหน้าเริ่ม",
        "hard": "ไม่มี",
        "check": "เปิด prototype/index.html บนมือถือแล้วกดทุกจุด",
    },
    "htmlad": {
        "title": "โฆษณาแบนเนอร์ HTML5",
        "what": "ทำแบนเนอร์เคลื่อนไหว HTML5 ทุกขนาดมาตรฐาน (300x250, 728x90, 160x600, 300x600, 320x50 ...) จากภาพสินค้า มี clickTag สำหรับ Google Ads ไฟล์ zip ไม่เกิน 150 KB และภาพสำรองทุกขนาด ข้อความย่อให้พอดีเองและหยุดถ้าไม่พอ",
        "defaults": {"CTA": "ซื้อเลย"},
        "keys": {
            "TITLE": "ข้อความหลัก (ต้องมี)",
            "PRICE": "ราคา",
            "CTA": "คำบนปุ่ม",
            "URL": "หน้าที่กดแล้วไป",
            "SIZES": "ขนาดที่ต้องการ คั่นด้วยจุลภาค",
        },
        "apps": [
            [
                "Google Web Designer",
                [
                    "สร้าง Banner ตามขนาด",
                    "วางภาพ ข้อความ ปุ่ม และแอนิเมชัน",
                    "Publish เป็น zip พร้อม clickTag",
                ],
            ]
        ],
        "cli": "# ระบบเขียน HTML/CSS เอง ถ่ายภาพสำรองด้วย Chromium",
        "hard": "ไม่มีฟอนต์เว็บ (ใช้ฟอนต์ไทยของเครื่องผู้ชม) เพื่อให้ไฟล์เล็ก",
        "check": "เปิด <ชื่อสินค้า>_ads.html ดูทุกขนาด และตรวจ URL ใน <ชื่อสินค้า>_htmlad.txt",
    },
    "story": {
        "title": "เรื่องแบบเลือกทางได้",
        "what": "ทำหน้าเว็บเรื่องเล่าที่ผู้อ่านเลือกทางเองจาก story.txt มีภาพ ปุ่มย้อนกลับและเริ่มใหม่ เป็นไฟล์เดียวเปิดได้แบบออฟไลน์ ได้ไฟล์ Twine ไปแก้ต่อ และรายการตอนจบกับตอนที่ไม่มีทางมาถึง",
        "defaults": {},
        "keys": {
            "story.txt": "title:, # ชื่อตอน, ข้อความ, ![](ภาพ.jpg), [[ทางเลือก -> ชื่อตอน]]"
        },
        "apps": [
            [
                "Twine",
                [
                    "สร้าง Story ใหม่",
                    "เขียน passage และลิงก์ [[ทางเลือก->ตอน]]",
                    "Publish to File",
                ],
            ]
        ],
        "cli": "# ตอนแรกในไฟล์คือจุดเริ่ม ตอนที่ไม่มีทางเลือกคือตอนจบ",
        "hard": "ไม่มีตัวแปรหรือเงื่อนไข (ใช้ Twine ต่อถ้าต้องการ)",
        "check": "อ่าน story_map.txt และเล่นทุกทางใน story.html",
    },
    "arview": {
        "title": "หน้าเว็บดูสินค้า 3D และ AR",
        "what": "ทำหน้าเว็บที่หมุนดูโมเดล 3D ได้และกดดูในห้องจริงด้วย AR บนมือถือ (Android และ iPhone ทำ USDZ ให้) พร้อมภาพตัวอย่างและปุ่มลิงก์ซื้อ อัปโหลดโฟลเดอร์ขึ้นเว็บ https ได้เลย",
        "defaults": {"POSTER": "1"},
        "keys": {
            "TITLE": "ชื่อบนหน้า",
            "TEXT": "คำอธิบาย",
            "LINK": "https://ลิงก์|คำบนปุ่ม",
            "POSTER": "0 = ไม่ทำภาพตัวอย่าง",
        },
        "apps": [
            [
                "Shopify / Sketchfab",
                [
                    "อัปโหลด .glb ไปที่สินค้า",
                    "อัปโหลด .usdz สำหรับ iPhone",
                    "เปิดหน้าบนมือถือแล้วกด View in your space",
                ],
            ]
        ],
        "cli": "# ระบบแปลง USDZ และเรนเดอร์ภาพตัวอย่างด้วย Blender ใช้ model-viewer 3.5",
        "hard": "AR เปิดได้เฉพาะบนเว็บ https ไม่เปิดจากไฟล์",
        "check": "เปิดหน้าบนมือถือจริงแล้วกดปุ่ม AR",
    },
    "config3d": {
        "title": "หน้าเลือกสีและชิ้นส่วนสินค้า 3D",
        "what": "ทำหน้าเว็บที่ลูกค้าหมุนดูสินค้า 3D แล้วเลือกสีหรือชิ้นส่วนเอง ด้วย React Three Fiber และ Drei ปุ่มสั่งซื้อส่งตัวเลือกไปด้วยในลิงก์ (?choice=) และได้ภาพของทุกตัวเลือกไว้ลงขาย",
        "keys": {
            "TITLE": "ชื่อสินค้า",
            "TEXT": "คำอธิบาย",
            "LINK": "https://ลิงก์|คำบนปุ่ม",
            "BG": "สีพื้น #rrggbb",
            "config3d.txt": "title:, bg:, view: หมุน,สูง, ข้อความ, # กลุ่ม | ชื่อวัสดุ แล้วบรรทัดละตัวเลือก เช่น แดง #b3261e หรือ กลม @ชื่อวัตถุ, note: ขวา,บน,หน้า | คำอธิบาย",
        },
        "apps": [
            ["Blender", ["ตั้งชื่อวัสดุและวัตถุของแต่ละชิ้น", "ทำสีแต่ละแบบเป็นวัสดุ", "ส่งออก .glb"]]
        ],
        "cli": "# source.jsx คือคอมโพเนนต์ <Configurator> เอาไปใช้ในเว็บ React หรือ Next ได้",
        "hard": "โมเดลที่เป็นชิ้นเดียววัสดุเดียวจะเปลี่ยนสีทั้งชิ้นรวมลายด้วย ถ้าจะเปลี่ยนเฉพาะส่วนต้องแยกวัสดุในโมเดลก่อน",
        "check": "เปิดบนมือถือจริง กดทุกตัวเลือก แล้วกดปุ่มสั่งดูว่าลิงก์มีตัวเลือกติดไป",
    },
    "webmotion": {
        "title": "หน้าแลนดิงที่ขยับตามการเลื่อน",
        "what": "ทำหน้าแลนดิงจาก webmotion.txt กับรูป ให้ขยับตามการเลื่อนด้วย GSAP: หัวเรื่องขึ้นทีละคำ ข้อความสว่างตามที่อ่าน รูปเลื่อนช้ากว่าหน้า แถวรูปเลื่อนข้าง และตัวเลขวิ่ง ปิดสคริปต์แล้วยังอ่านครบ",
        "keys": {
            "LINK": "https://ลิงก์|คำบนปุ่ม",
            "BG": "สีพื้น #rrggbb",
            "webmotion.txt": "title:, bg:, # หัวข้อ, ข้อความ, ![คำบอกภาพ](ไฟล์.jpg), stat: 1,250 | ร้านค้า",
        },
        "apps": [
            [
                "Webflow / Framer",
                [
                    "วางหน้าแต่ละช่วง",
                    "ตั้ง Scroll interaction ให้แต่ละชิ้น",
                    "ตรวจบนมือถือแล้ว Publish",
                ],
            ]
        ],
        "cli": "# source.js คือโค้ด GSAP ที่อ่านและแก้ต่อได้",
        "hard": "ผู้ที่ตั้งเครื่องให้ลดการเคลื่อนไหวจะเห็นหน้านิ่ง เป็นความตั้งใจ",
        "check": "เลื่อนจนสุดบนมือถือจริงและจอคอม ตัวเลขสุดท้ายต้องตรงกับที่เขียน",
    },
    "playable": {
        "title": "เกมโฆษณาเล่นได้",
        "what": "ทำเกมสั้นจากรูปสินค้าด้วย PixiJS เป็นไฟล์ HTML ไฟล์เดียว ใช้เป็นโฆษณาแบบเล่นได้หรือวางบนเว็บ มีสองแบบ: รับสินค้าด้วยตะกร้า และจับคู่การ์ด พร้อมคลิปตัวอย่าง",
        "defaults": {
            "KIND": "catch",
            "TIME": "20",
            "GOAL": "10",
            "ASPECT": "9:16",
            "VIDEO": "1",
        },
        "keys": {
            "KIND": "catch = รับของ, match = จับคู่ (2-8 รูป)",
            "TITLE": "ชื่อเกม",
            "CTA": "คำบนปุ่ม",
            "URL": "https://ลิงก์ปลายทาง",
            "TIME": "เวลาเล่น 5-120 วินาที",
            "GOAL": "จำนวนที่ต้องรับให้ครบ",
            "ACCENT": "สีหลัก #rrggbb",
            "BG": "สีพื้น #rrggbb",
            "WON": "ข้อความตอนชนะ",
            "LOST": "ข้อความตอนหมดเวลา",
            "ASPECT": "สัดส่วนคลิป 9:16, 1:1, 16:9",
            "VIDEO": "0 = ไม่ทำคลิป",
        },
        "apps": [
            [
                "Construct / Playable Maker",
                ["วางรูปสินค้าและตะกร้า", "ตั้งกติกาและเวลา", "ส่งออก HTML5 ไฟล์เดียว"],
            ]
        ],
        "cli": "",
        "hard": "ใช้รูปตัดพื้นหลัง (.png) จะสวยที่สุด ทำได้ด้วย prod ai rmbg แต่ละเครือข่ายโฆษณามีตัวตรวจไฟล์ของตัวเอง ต้องลองอัปโหลดก่อนยิงจริง",
        "check": "เล่นจนชนะและจนหมดเวลาบนมือถือจริง แล้วกดปุ่มปลายทาง",
    },
    "dataclip": {
        "title": "คลิปจากตารางข้อมูล",
        "what": "เปลี่ยนไฟล์ .csv เป็นคลิปกราฟเคลื่อนไหวด้วย Remotion: แท่งค่อย ๆ ยาว เส้นค่อย ๆ ลาก หรือแท่งแซงกันตามปี เลือกแบบให้เองจากข้อมูล",
        "defaults": {"ASPECT": "9:16", "DURATION": "8", "THEME": "light"},
        "keys": {
            "ASPECT": "9:16, 1:1, 4:5, 16:9",
            "DURATION": "ความยาว 4-60 วินาที",
            "THEME": "light หรือ dark",
            "ACCENT": "สีหลัก #rrggbb",
            "<ชื่อ>.txt": "type: bar|line|race, title:, sub:, unit:, source:, note:",
        },
        "apps": [
            [
                "Flourish / After Effects",
                ["นำเข้าตาราง", "เลือกกราฟแบบ Bar chart race หรือ Line", "ส่งออกวิดีโอ"],
            ]
        ],
        "cli": "",
        "hard": "คลิปไม่มีเสียง ใส่เพลงต่อด้วย prod ai music หรือ mix ใช้ฟรีได้เมื่อเป็นบุคคลหรือบริษัทไม่เกิน 3 คน บริษัทใหญ่กว่านั้นที่เอาไปเรนเดอร์เองต้องซื้อสิทธิ์ Remotion",
        "check": "หยุดที่เฟรมสุดท้ายแล้วเทียบตัวเลขกับตาราง และต้องบอกที่มาของข้อมูล",
    },
    "web3d": {
        "title": "หน้าเว็บ 3D แบบโต้ตอบ",
        "what": "ทำหน้าเว็บจากโมเดล 3D ด้วย Three.js และ GSAP ลากเพื่อหมุนโมเดลได้ ถ้ามี web3d.txt กล้องจะเคลื่อนไปมุมใหม่เมื่อเลื่อนอ่านแต่ละช่วง และได้คลิปของการเคลื่อนกล้องเดียวกัน ไฟล์ทุกอย่างอยู่ในโฟลเดอร์ อัปโหลดขึ้นเว็บได้เลย",
        "defaults": {"VIDEO": "1", "DURATION": "8", "ASPECT": "16:9"},
        "keys": {
            "TITLE": "ชื่อบนหน้า",
            "TEXT": "คำอธิบาย (เมื่อไม่มี web3d.txt)",
            "LINK": "https://ลิงก์|คำบนปุ่ม",
            "BG": "สีพื้น #rrggbb",
            "VIDEO": "0 = ทำเฉพาะหน้าเว็บ",
            "DURATION": "ความยาวคลิป 1-60 วินาที",
            "ASPECT": "สัดส่วนคลิป 16:9, 1:1, 4:5, 9:16",
            "web3d.txt": "title:, bg:, # หัวข้อ, ข้อความ, view: front|back|left|right|top|3/4 หรือ หมุน,ก้ม,ซูม เช่น 40,15,1.6",
        },
        "apps": [
            [
                "three.js editor / Spline",
                [
                    "นำเข้า .glb และจัดแสง",
                    "ตั้งมุมกล้องของแต่ละช่วง",
                    "ผูกมุมกล้องกับการเลื่อนหน้า แล้ว Publish",
                ],
            ]
        ],
        "cli": "# แก้มุมกล้องต่อได้ที่ window.SCENE.views ใน index.html (Three.js 0.188, GSAP 3.15)",
        "hard": "ต้องเปิดผ่านเว็บ ไม่เปิดจากไฟล์โดยตรง และคลิปไม่มีตัวหนังสือของหน้าเว็บ ซูมเกิน 2 โมเดลอาจชนตัวหนังสือบนจอแคบ",
        "check": "เปิดหน้าบนมือถือจริง เลื่อนจนสุด และลากหมุนโมเดล",
    },
    "character": {
        "title": "Character library",
        "what": "คลังตัวละครกลาง: เก็บประวัติ หมวดหมู่ หน้าตา รุ่น และไฟล์ของตัวละคร แล้ววาดให้ทั้งชุด (ภาพแนวคิด แผ่นแบบ รอบตัว สีหน้า รูปปาก มือ ท่าทาง เสื้อผ้า ท่าเคลื่อนไหว sprite ชิ้นส่วน โมเดลสามมิติพร้อมกระดูก) เลือกเฉพาะที่งานชนิดนั้นต้องใช้",
        "defaults": {"TEXT_LANG": "th"},
        "keys": {
            "CHARACTER": "ชื่อย่อของตัวละครในคลัง ถ้าไม่ใส่จะสร้างตัวใหม่จาก brief.txt",
            "KINDS": "ชนิดไฟล์ที่จะทำ คั่นด้วยลูกน้ำ ไม่ใส่คือทำเฉพาะที่ยังขาด",
            "WORK": "ชนิดงาน เช่น animation-2d, game-2d, game-3d, webtoon, stop-motion",
            "FOR": "งานที่ตัวละครนี้อยู่ ใช้หน้าตาของงานนั้น",
            "VARIANT": "ตัวแปร เช่นชุดอื่นหรือวัยอื่น",
            "STYLE": "ลองสไตล์อื่น เช่น clay, pixel-art, watercolor",
            "IDEAS": "ทำหน้าตาแบบอื่นให้เลือก 1 ถึง 12 แบบ",
        },
        "apps": [
            [
                "Blender / Clip Studio Paint",
                [
                    "เขียนบรีฟและบุคลิกก่อนวาด",
                    "ลองเงาหลายแบบแล้วเลือกหนึ่ง",
                    "ทำแผ่นแบบ ปั้น ใส่กระดูก แล้วทำท่าทาง",
                    "ตั้งชื่อไฟล์และเก็บรุ่นเอง",
                ],
            ]
        ],
        "cli": "# prod character help บอกทุกคำสั่งของคลัง ใช้ในบทได้เลย: character: {from: somjeed}",
        "hard": "ภาพเป็นลายของเราเอง (ตัวการ์ตูนหัวโต) งานเหมือนจริงใช้ prod ai gen แล้วเก็บเข้าคลังด้วย prod character add",
        "check": "ดู prod character show <ชื่อ> ว่าขาดอะไร แล้วเปิดแผ่นแบบเทียบกับที่ตั้งใจ",
    },
    "charsheet": {
        "title": "Character sheet",
        "what": "ทำแผ่นอ้างอิงตัวละคร A3: ภาพด้านหน้า เฉียง ข้าง หลัง ยืนบนเส้นเดียวกันพร้อมเส้นวัดความสูง สีหน้าและท่าทางอื่น ชุดสีพร้อมรหัส และโน้ต ส่งให้ทีมวาดหรือทำ 3D ต่อได้ตรงกัน",
        "defaults": {},
        "keys": {
            "character.txt": "name:, height:, แล้วโน้ตทีละบรรทัด",
            "ชื่อภาพ": "front, three-quarter (หรือ 34), side, back; ภาพอื่นเป็นสีหน้าและท่าทาง",
        },
        "apps": [
            [
                "Clip Studio Paint / Procreate",
                [
                    "วางภาพแต่ละมุมเรียงบนเส้นพื้น",
                    "ลากเส้นแนวนอนบอกระดับหัว ไหล่ เอว",
                    "ดูดสีทำ palette และเขียนโน้ต",
                ],
            ]
        ],
        "cli": "# พื้นหลังสีเรียบถูกตัดออกเอง ภาพ PNG โปร่งใสใช้ตามเดิม",
        "hard": "พื้นหลังลายจะไม่ถูกตัด",
        "check": "ดูว่าทุกมุมสูงเท่ากันและสีตรง",
    },
    "comicpage": {
        "title": "หน้าการ์ตูนสำหรับพิมพ์",
        "what": "จัดหน้าการ์ตูนหรือมังงะสำหรับพิมพ์จากภาพช่องและสคริปต์ (แบบเดียวกับ webtoon เพิ่มบรรทัด page:) วางช่องตามจำนวน ใส่บอลลูนคำพูดภาษาไทย ได้ PDF และไฟล์โรงพิมพ์ CMYK",
        "defaults": {"SIZE": "B5", "GUTTER": "4", "FONT": "mali"},
        "keys": {
            "SIZE": "B5 (มังงะ), A4, A5, US",
            "GUTTER": "ช่องว่างระหว่างช่อง (มม.)",
            "LETTERS": "ขนาดตัวอักษร 0.6-1.8",
            "RTL": "1 = อ่านขวาไปซ้าย",
            "page: 1 2 2": "จำนวนช่องต่อแถวในหน้านั้น",
        },
        "apps": [
            [
                "Clip Studio Paint",
                [
                    "New > Comic ตั้งขนาด B5",
                    "Frame border แบ่งช่อง",
                    "วางภาพ ใส่บอลลูนและตัวอักษร แล้ว Export",
                ],
            ]
        ],
        "cli": "# สคริปต์: page: แล้วชื่อภาพ ตามด้วย say/think/shout/box/sfx [ตำแหน่ง]: ข้อความ",
        "hard": "ภาพถูกครอปให้เต็มช่อง วางส่วนสำคัญไว้กลางภาพ",
        "check": "ดู <name>.jpg และ print/<name>_proof.jpg",
    },
    "floorplan": {
        "title": "แปลนบ้านสำหรับนำเสนอ",
        "what": "ทำแปลนให้พร้อมนำเสนอลูกค้าจากภาพแปลน (สแกน ถ่ายตรง หรือ export): ลงสีแต่ละห้องตามประเภท ใส่ชื่อและพื้นที่ คำอธิบายสี ทิศเหนือ และสเกลบาร์",
        "defaults": {"GAP": "5"},
        "keys": {
            "rooms.txt": "ห้องนอน | 30,40 | 12 ตร.ม. (จุดในห้องเป็น % ของภาพ), title:, scale: 1:100, metre: <พิกเซลต่อเมตร>, north: <องศา>",
            "GAP": "ปิดช่องประตู (% ของความกว้างแปลน)",
            "DPI": "dpi ของภาพสแกน สำหรับสเกลบาร์",
        },
        "apps": [
            [
                "Photoshop / Canva",
                [
                    "เปิดภาพแปลน ใช้ Paint Bucket ลงสีแต่ละห้อง",
                    "พิมพ์ชื่อห้องและพื้นที่",
                    "วางลูกศรทิศเหนือและสเกลบาร์",
                ],
            ]
        ],
        "cli": "# ระบบหาผนังจากเส้นทึบ ปิดช่องประตู แล้วเติมสีจากจุดที่บอก",
        "hard": "สีรั่วถ้าผนังขาด: เพิ่ม GAP หรือขีดปิดช่องในภาพ",
        "check": "ตรวจชื่อห้องและพื้นที่กับแบบจริง",
    },
    "feed": {
        "title": "โฆษณาหลายแบบจากตาราง",
        "what": "ทำโพสต์และแบนเนอร์หลายเวอร์ชันจาก feed.csv แถวละเวอร์ชัน (รูป หัวข้อ ราคา ปุ่ม ขนาด สไตล์ สี ลิงก์) เช่น หลายสินค้า หลายภาษา หลายราคา ตรวจทุกแถวก่อนเริ่ม ได้ภาพรวมทุกเวอร์ชันและรายงานว่าแถวไหนต้องดู",
        "defaults": {"ADS": "0"},
        "keys": {
            "feed.csv": "id,image,title,sub,price,cta,info,size,style,accent,url",
            "ADS": "1 = ทำโฆษณา HTML5 ทุกแถวด้วย",
        },
        "apps": [
            [
                "Canva (Bulk Create)",
                [
                    "ทำแบบโพสต์ 1 แบบ",
                    "Apps > Bulk create > อัปโหลดตาราง",
                    "เชื่อมช่องข้อความกับคอลัมน์แล้วสร้างทุกแถว",
                ],
            ]
        ],
        "cli": "# ระบบใช้ prod ai layout กับทุกแถว (และ prod ai htmlad เมื่อ ADS=1)",
        "hard": "หัวข้อยาวเกินจะถูกย่อตัวอักษรและขึ้น WARN ในรายงาน",
        "check": "เปิด feed_sheet.jpg และ feed_report.csv ดูแถวที่ขึ้น WARN",
    },
    "menu": {
        "title": "เมนูร้านอาหารหรือคาเฟ่ สำหรับพิมพ์และโพสต์",
        "what": "อ่านเมนูจาก menu.txt (หมวด รายการ ราคา คำอธิบาย เมนูแนะนำ ★) แล้วจัดเป็นเมนู A4 "
        "ธีม {THEME} แบ่งหมวดเป็นคอลัมน์สูงพอ ๆ กัน มีจุดไข่ปลาจากชื่อไปถึงราคา รูปอาหารเรียงด้านบน "
        "แล้วทำไฟล์ CMYK สำหรับโรงพิมพ์ พร้อมเมนูขนาดโพสต์ 4:5 และสตอรี่ 9:16 เมนูยาวแบ่งหลายหน้าให้เอง",
        "defaults": {"THEME": "light", "COLUMNS": "auto"},
        "keys": {
            "THEME": "light = พื้นครีม / dark = พื้นเข้ม",
            "ACCENT": "สีหัวข้อหมวดและเมนูแนะนำ (ไม่ใส่: สีของแบรนด์)",
            "COLUMNS": "auto, 1 หรือ 2 คอลัมน์บนหน้า A4",
            "PAPER": "coated = กระดาษเคลือบ / uncoated = ไม่เคลือบ",
        },
        "apps": [
            (
                "Canva",
                [
                    "เลือกเทมเพลต Menu ขนาด A4 ใส่ชื่อร้านและเวลาเปิด",
                    "จัดหมวดเป็นคอลัมน์ ชื่ออาหารชิดซ้าย ราคาชิดขวาตรงกันทุกบรรทัด",
                    "เมนูแนะนำใช้สีหลักของร้าน แล้ว Export PDF Print (มี bleed และ crop marks)",
                ],
            ),
        ],
        "cli": "# ระบบวัดความสูงทุกหมวด แบ่งคอลัมน์และหน้า วาดด้วย Pillow แล้วส่งให้ prod print ทำไฟล์ CMYK",
        "hard": "ไม่มี แต่ต้องตรวจราคาและชื่ออาหารทุกบรรทัดกับร้าน",
        "check": "ตรวจราคาทุกบรรทัด และดู menu_a4_01_proof.jpg ว่าตัวอักษรอยู่ในกรอบสีน้ำเงิน",
    },
    "infographic": {
        "title": "อินโฟกราฟิกจากโครงร่างข้อความ",
        "what": "อ่านโครงร่างจากไฟล์ .txt แล้วจัดเป็นอินโฟกราฟิกขนาด {ASPECT} ธีม {THEME}: "
        "หัวข้อ ตัวเลขเด่นในกล่อง ขั้นตอนมีเลขลำดับต่อกันด้วยเส้น กราฟแท่ง เช็กลิสต์ และที่มาของข้อมูล "
        "ตัวอักษรใหญ่ที่สุดเท่าที่ใส่ได้ครบในหน้าเดียว ใช้สีและโลโก้ของแบรนด์",
        "defaults": {"ASPECT": "4:5", "THEME": "light"},
        "keys": {
            "ASPECT": "4:5 (ฟีด), 9:16 (สตอรี่), 1:1 หรือ A4 (พิมพ์ 300 dpi ได้ PDF ด้วย)",
            "THEME": "light = พื้นสว่าง / dark = พื้นเข้ม",
            "ACCENT": "สีตัวเลข แท่งกราฟ และเครื่องหมายถูก (ไม่ใส่: สีของแบรนด์)",
        },
        "apps": [
            (
                "Canva",
                [
                    "เลือกเทมเพลต Infographic ขนาด 1080x1350",
                    "ตัวเลขสำคัญทำให้ใหญ่และใช้สีหลักของแบรนด์ ขั้นตอนใส่เลขในวงกลม",
                    "ใส่ที่มาของข้อมูลตัวเล็กไว้ด้านล่างเสมอ",
                ],
            ),
        ],
        "cli": "# ระบบจัดหน้าเป็นบล็อกต่อกันจากบนลงล่าง วัดความสูงก่อน แล้วย่อขยายตัวอักษรให้พอดีหน้า",
        "hard": "ไม่มี แต่ต้องตรวจว่าตัวเลขถูกและมีที่มา",
        "check": "ตรวจตัวเลขทุกตัวกับแหล่งข้อมูล และดูว่าตัวอักษรไม่เล็กเกินอ่านบนมือถือ",
    },
    "namecard": {
        "title": "นามบัตรพร้อมส่งโรงพิมพ์",
        "what": "อ่านข้อมูลแต่ละคนจาก namecard.txt แล้ววาดนามบัตรขนาด {SIZE} ทั้งหน้าและหลัง "
        "แบบ {STYLE}: หน้าบัตรเป็นโลโก้บนสีแบรนด์ หลังบัตรเป็นชื่อ ตำแหน่ง และช่องทางติดต่อ "
        "เผื่อตัดตก 3 มม. ข้อความอยู่ในระยะปลอดภัย 5 มม. แล้วทำไฟล์ CMYK PDF และ TIFF มีครอปมาร์ก "
        "พร้อม proof สำหรับส่งโรงพิมพ์",
        "defaults": {"SIZE": "card", "STYLE": "color"},
        "keys": {
            "STYLE": "color = หน้าบัตรสีแบรนด์ / white = พื้นขาวทั้งสองด้าน มีแถบสี",
            "SIZE": "card = 90x55 มม. (ไทย) / card-eu = 85x55 มม.",
            "ACCENT": "สีหลัก (ไม่ใส่: สีของแบรนด์)",
            "PAPER": "coated = กระดาษเคลือบ / uncoated = ไม่เคลือบ",
        },
        "apps": [
            (
                "Canva หรือ Affinity Designer",
                [
                    "สร้างงานขนาด 96x61 มม. (90x55 บวกขอบตัดตกข้างละ 3 มม.)",
                    "วางข้อความห่างขอบบัตรอย่างน้อย 5 มม. และพื้นหลังเลยขอบตัดออกไป",
                    "Export เป็น PDF สำหรับพิมพ์ (CMYK, 300 dpi, มีครอปมาร์ก)",
                ],
            ),
        ],
        "cli": "# ระบบวาดหน้าและหลังบัตรด้วย Pillow ที่ 300 dpi แล้วส่งต่อให้ prod print ทำไฟล์ CMYK",
        "hard": "ไม่มี",
        "check": "ดู namecards.jpg และ <ชื่อ>_proof.jpg ว่าข้อความอยู่ในกรอบสีน้ำเงิน และสะกดเบอร์โทรกับอีเมลถูก",
    },
    "sticker": {
        "title": "ชุดสติกเกอร์ LINE จากรูปตัวละคร",
        "what": "ตัดพื้นหลังรูปตัวละครแต่ละรูป ใส่ขอบขาวแบบไดคัทกว้าง {OUTLINE} px "
        "และคำจาก stickers.txt ด้วยตัวอักษรใหญ่มีขอบ (ฟอนต์ {FONT}, วางไว้ด้าน {TEXT}) "
        "ได้ไฟล์ตามที่ LINE Creators Market รับ (ไม่เกิน 370x320 เลขคู่ พื้นโปร่งใส main 240x240 "
        "tab 96x74) รวมเป็น zip เดียว พร้อมชุด Telegram และ WhatsApp",
        "defaults": {"OUTLINE": "8", "TEXT": "bottom", "FONT": "mali"},
        "keys": {
            "OUTLINE": "ความกว้างขอบขาว (0 = ไม่มี)",
            "TEXT": "bottom = คำอยู่ด้านล่าง / top = ด้านบน",
            "FONT": "mali, itim, sarabun, kanit หรือไฟล์ .ttf ที่ส่งมา",
            "INK": "สีตัวอักษร",
            "CUT": "auto = ตัดพื้นหลังถ้ายังไม่โปร่งใส / 1 = ตัดเสมอ / 0 = ไม่ตัด",
        },
        "apps": [
            (
                "Procreate หรือ Ibis Paint (ฟรี)",
                [
                    "วาดตัวละครบนพื้นโปร่งใส แล้วเพิ่มเลเยอร์ขอบขาวด้านล่าง (Select ตัวละคร, Expand, เติมสีขาว)",
                    "พิมพ์คำด้วยฟอนต์ไทยตัวหนา ใส่ขอบขาวรอบตัวอักษร",
                    "Export เป็น PNG ขนาดไม่เกิน 370x320 (เลขคู่) เว้นขอบราว 10 px",
                ],
            ),
            (
                "LINE Creators Market",
                [
                    "ตั้งชื่อไฟล์ 01.png ถึง 40.png, main.png 240x240 และ tab.png 96x74 แล้วบีบเป็น zip",
                    "อัปโหลด zip ในหน้าสร้างสติกเกอร์ ชุดหนึ่งมี 8, 16, 24, 32 หรือ 40 ภาพ",
                ],
            ),
        ],
        "cli": "# ระบบตัดพื้นหลังด้วย BiRefNet ขยายขอบโปร่งใสเป็นขอบขาว ใส่คำ แล้วย่อให้ได้ขนาดตาม LINE",
        "hard": "ไม่มี แต่ต้องตรวจว่าภาพไม่ละเมิดลิขสิทธิ์ตัวละครของคนอื่น LINE จะปฏิเสธ",
        "check": "ดู stickers_sheet.jpg ว่าขอบขาวเรียบ ไม่มีพื้นหลังเดิมหลงเหลือ และคำอ่านง่ายบนพื้นสีแชต",
    },
    "webtoon": {
        "title": "เว็บตูน: ช่องภาพเรียงแนวตั้งพร้อมบอลลูนคำพูดภาษาไทย",
        "what": "อ่านสคริปต์ .txt ที่บอกว่าช่องไหนใช้รูปอะไร แล้วเรียงช่องต่อกันเป็นแนวยาวกว้าง {WIDTH} px "
        "ใส่บอลลูนพูด บอลลูนคิด บอลลูนตะโกน กล่องบรรยาย และตัวอักษรเสียง (sfx) ด้วยฟอนต์ {FONT} "
        "บอลลูนหลบกันเองไม่ให้ทับ แล้วตัดเป็นชิ้นสูงไม่เกิน 1280 px ไม่เกิน 2 MB ต่อชิ้น "
        "ตามที่ Webtoon Canvas รับ พร้อมภาพปก 1080x1080 และหน้าอ่านในเบราว์เซอร์",
        "defaults": {"WIDTH": "800", "FONT": "mali", "SIZE": "1", "GUTTER": "120"},
        "keys": {
            "FONT": "mali (กลม แนวการ์ตูน), itim (ลายมือ), sarabun หรือ kanit หรือไฟล์ .ttf ที่ส่งมา",
            "SIZE": "ขนาดตัวอักษร 0.6-1.8",
            "GUTTER": "ช่องว่างสีขาวระหว่างช่อง (px) บรรทัด --- เว้นมากกว่า 3 เท่า",
            "WIDTH": "ความกว้างของแถบภาพ",
            "ACCENT": "สีตัวอักษรเสียง (sfx)",
        },
        "apps": [
            (
                "Clip Studio Paint หรือ MediBang Paint (ฟรี)",
                [
                    "สร้างแคนวาสกว้าง 800 px สูงตามจำนวนช่อง วางรูปทีละช่องเว้นช่องว่างระหว่างช่อง",
                    "ใช้เครื่องมือ Balloon วาดบอลลูน แล้วพิมพ์ข้อความด้วยฟอนต์ไทย เช่น Mali",
                    "Export แล้วตัดเป็นชิ้นสูงไม่เกิน 1280 px ก่อนอัปโหลดขึ้น Webtoon",
                ],
            ),
        ],
        "cli": "# ระบบย่อทุกช่องให้กว้างเท่ากัน วาดบอลลูนด้วย Pillow ต่อเป็นแถบยาว แล้วตัดเป็นชิ้น",
        "hard": "ไม่มี แต่การวางบอลลูนไม่ให้บังหน้าตัวละครต้องดูทีละช่อง",
        "check": "เปิด <ชื่อ>.html ในมือถือ อ่านไล่ลงมา ดูว่าบอลลูนไม่บังหน้าหรือของสำคัญ ถ้าบัง เปลี่ยนตำแหน่ง (tl, t, tr ...) ในสคริปต์",
    },
    "slides": {
        "title": "สไลด์นำเสนอจากโครงร่าง Markdown",
        "what": "อ่านไฟล์ .md ที่ส่งมา แยกสไลด์ด้วยบรรทัด --- แล้วจัดหน้าให้ตามสิ่งที่แต่ละสไลด์มี: "
        "ปก หัวข้อพร้อมข้อย่อย ข้อย่อยคู่รูป รูปเต็มจอ ตัวเลขใหญ่ คำพูดลูกค้า และหน้าคั่น "
        "ขนาด {ASPECT} ธีม {THEME} ใช้ฟอนต์ สี และโลโก้ของแบรนด์ ได้ไฟล์ .pptx ที่แก้ต่อได้ "
        "(PowerPoint, Keynote, Google Slides) ไฟล์ .pdf และรูปทีละสไลด์",
        "defaults": {"ASPECT": "16:9", "THEME": "light"},
        "keys": {
            "ASPECT": "16:9, 4:3 หรือ 1:1, 4:5 (ใช้เป็นโพสต์แบบ carousel ได้)",
            "THEME": "light = พื้นสว่าง / dark = พื้นเข้ม",
            "ACCENT": "สีแถบ จุดหน้าข้อ และตัวเลขใหญ่ (ไม่ใส่: สีของแบรนด์)",
            "NUMBERS": "0 = ไม่ใส่เลขหน้า",
        },
        "apps": [
            (
                "Keynote (ฟรีบน Mac)",
                [
                    "เปิดไฟล์ .pptx ที่ได้ด้วย Keynote แก้คำหรือย้ายของได้ทุกชิ้น",
                    "ถ้าตัวอักษรไทยเพี้ยน ติดตั้งฟอนต์ Kanit (ฟรีจาก Google Fonts) แล้วเปิดใหม่",
                ],
            ),
            (
                "Canva หรือ Google Slides",
                [
                    "เลือกเทมเพลตนำเสนอ แล้ววางข้อความจากโครงร่างทีละหน้า",
                    "หน้าที่มีตัวเลขสำคัญ ทำตัวเลขให้ใหญ่และใช้สีหลักของแบรนด์",
                ],
            ),
        ],
        "cli": "# ระบบจัดหน้าเป็นกล่องข้อความและรูป แล้ววาดสองแบบ: python-pptx (.pptx) และ Pillow (.pdf, .jpg)",
        "hard": "ไม่มี แต่การจัดหน้าให้สวยเท่ากันทุกสไลด์ใช้เวลา",
        "check": "ดู <ชื่อ>_sheet.jpg ว่าข้อความไม่ล้น รูปไม่ถูกตัดส่วนสำคัญ แล้วเปิด .pptx ดูอีกครั้งในแอปที่จะใช้จริง",
    },
    "mograph": {
        "title": "โมชันกราฟิก: ข้อความเคลื่อนไหว ราคา ปุ่ม และโลโก้",
        "what": "อ่านฉากจาก mograph.txt ทีละบรรทัด (หรือ TITLE, PRICE, CTA) แล้ววาดเป็นวิดีโอ {ASPECT} "
        "ทีละเฟรม: หัวข้อตัวใหญ่เต็มจอขึ้นทีละบรรทัด คำขึ้นทีละคำ ตัวเลขนับขึ้นพร้อมบล็อกสี "
        "ราคาเดิมถูกขีดฆ่าแล้วราคาใหม่ขึ้นตัวใหญ่ ชื่อและตำแหน่งอยู่มุมล่าง ปุ่มขยับเบา ๆ แล้วจบด้วยโลโก้ "
        "พื้นหลังแบบ {BG} หรือรูปและวิดีโอที่ส่งมา (หรี่ลง {DIM} ตัวหนังสืออยู่บนบล็อกสีตรงที่ภาพโล่ง) "
        "ได้ไฟล์โปร่งใส mograph_alpha.mov ไว้วางบนคลิปของตัวเองใน Final Cut Pro ด้วย",
        "defaults": {"ASPECT": "9:16", "BG": "blocks", "DIM": "0.15", "FPS": "30"},
        "keys": {
            "ASPECT": "9:16, 1:1, 4:5 หรือ 16:9",
            "BG": "blocks = บล็อกสีเรียบสลับกันทีละฉาก / gradient = ไล่สีจากสีหลัก / หรือสีเช่น #101820",
            "ACCENT": "สีแถบ ป้ายราคา และปุ่ม (ไม่ใส่: สีของแบรนด์)",
            "INK": "สีตัวอักษร",
            "DIM": "หรี่รูปหรือวิดีโอพื้นหลัง 0-0.8",
            "AT": "top / middle / bottom: วางกราฟิกส่วนบน กลาง หรือล่าง (ไม่ใส่: ตรงที่ภาพโล่งที่สุด)",
            "TITLE": "ไม่มี mograph.txt: หัวข้อ|คำรอง",
            "PRICE": "ไม่มี mograph.txt: ราคาใหม่|ราคาเดิม",
            "CTA": "ไม่มี mograph.txt: ข้อความปุ่ม|บรรทัดใต้ปุ่ม",
            "ALPHA": "0 = ไม่ทำไฟล์โปร่งใส",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "เลือก Text แล้วพิมพ์ทีละฉาก ใส่ Animation In แบบ Pop หรือ Typewriter",
                    "ราคาเดิม: ใส่เส้นขีดฆ่าด้วย Shape แล้วตั้ง Animation In แบบ Wipe",
                    "ปุ่ม: Shape สี่เหลี่ยมมุมมน ใส่ Animation Loop แบบ Pulse",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "ใช้ Titles เช่น Basic Title หรือ Pop-up แก้ข้อความเป็นภาษาไทย ตั้งฟอนต์ Kanit",
                    "หรือวาง mograph_alpha.mov จากงานนี้บนคลิปของตัวเองได้เลย (โปร่งใสอยู่แล้ว)",
                ],
            ),
        ],
        "cli": "# ระบบวาดทุกเฟรมด้วย Pillow ส่งเข้า ffmpeg เป็น ProRes 4444 แล้ววางบนพื้นหลัง\n"
        "ffmpeg -i bg.mp4 -i mograph_alpha.mov -filter_complex overlay -c:v libx264 out.mp4",
        "hard": "ไม่มี แต่การทำท่าเคลื่อนไหวให้นุ่มทีละฉากใช้เวลา",
        "check": "ดู mograph_check.jpg (ภาพหนึ่งเฟรมต่อฉาก) ว่าตัวอักษรไม่ล้นจอ และไม่บังส่วนสำคัญของพื้นหลัง",
    },
    "voiceover": {
        "title": "เสียงบรรยายภาษาไทยจากสคริปต์ วางบนวิดีโอ",
        "what": "อ่านสคริปต์ใน <ชื่อ>_vo.txt (หรือ vo.txt ใช้กับทุกคลิป) ด้วยเสียง {VOICE} แล้ววางเสียงบนวิดีโอ "
        "เริ่มที่วินาที {START} แบบ {MIX} ถ้าเสียงยาวกว่าคลิป ภาพจะค้างเฟรมสุดท้ายจนพูดจบ "
        "ได้ไฟล์ซับ .srt ตรงกับคำพูดด้วย",
        "defaults": {"VOICE": "default", "START": "0.5", "MIX": "replace"},
        "keys": {
            "VOICE": "เสียงที่ทำไว้ด้วย prod voice",
            "START": "วินาทีที่เริ่มพูด",
            "MIX": "replace = เสียงบรรยายอย่างเดียว / over = บรรยายทับเสียงเดิมที่ลดลง (ORIGINAL dB)",
            "SPEED": "ความเร็วการอ่าน 0.5-1.5",
        },
        "apps": [
            (
                "CapCut (ฟรี)",
                [
                    "วางคลิปบนไทม์ไลน์ กด Text แล้วพิมพ์สคริปต์ เลือก Text to speech เสียงภาษาไทย",
                    "เลื่อนเสียงให้เริ่มตรงจังหวะ ถ้าเสียงยาวกว่าคลิป ลากภาพสุดท้ายให้ยาวขึ้น (Freeze frame)",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    "อัดเสียงอ่านสคริปต์เอง (Window > Record Voiceover) หรือนำไฟล์เสียงที่ได้จาก prod tts มาวาง",
                    "ถ้าเสียงยาวกว่าภาพ ใช้ Add Freeze Frame ที่เฟรมสุดท้าย แล้วลดเสียงคลิปเดิมด้วย Volume",
                ],
            ),
        ],
        "cli": "# ระบบอ่านสคริปต์ด้วย prod tts แล้วรวมกับวิดีโอด้วย ffmpeg (ค้างเฟรมสุดท้ายถ้าเสียงยาวกว่า)\n"
        "ffmpeg -i in.mp4 -i voice.wav -filter_complex "
        '"[0:v]tpad=stop_mode=clone:stop_duration=2[v];[1:a]adelay=500:all=1[a]" '
        "-map [v] -map [a] -c:v libx264 -c:a aac out_vo.mp4",
        "hard": "ไม่ยาก แต่ต้องอัดเสียงให้ชัดและจับจังหวะให้ตรงภาพ",
        "check": "ฟังว่าอ่านคำเฉพาะ (ชื่อแอป ชื่อร้าน ตัวเลข) ถูก ถ้าผิดให้เขียนสคริปต์แบบที่อ่านออกเสียง",
    },
    "grade": {
        "title": "ปรับสีด้วย LUT หรือเทียบสีให้เหมือนภาพตัวอย่าง",
        "what": "ใส่สีแบบเดียวกัน (LUT) ให้ทุกคลิปและรูป หรือปรับความสว่าง คอนทราสต์ และสีของทุกไฟล์ "
        "ให้เหมือนไฟล์ตัวอย่าง (MATCH) ความแรงเท่ากับ STRENGTH",
        "defaults": {"STRENGTH": "1.0"},
        "keys": {
            "LUT": "ชื่อสีสำเร็จรูป (film, warm, teal-orange ...) หรือไฟล์ .cube",
            "MATCH": "ไฟล์ที่ใช้เป็นตัวอย่างสี (first = ไฟล์แรก)",
            "STRENGTH": "ใส่สีแรงแค่ไหน (1 = เต็ม, 0.6 = ผสมกับภาพเดิม 60%)",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    (
                        "ใช้ไฟล์ .cube ที่อยู่ในงานนี้: ลาก effect Custom LUT (หมวด Color) ไปใส่คลิป "
                        "แล้วที่ Inspector เลือก LUT > Choose Custom LUT แล้วเลือกไฟล์ .cube"
                    ),
                    (
                        "ความแรง STRENGTH={STRENGTH}: ปรับช่อง Mix ของ effect ถ้ามี หรือวางคลิปซ้อนสองชั้น "
                        "ใส่ LUT ชั้นบน แล้วตั้ง Opacity เท่ากับ STRENGTH"
                    ),
                    (
                        "ถ้าใช้ MATCH: เลือกคลิปที่จะแก้ แล้วไปที่ปุ่มไม้กายสิทธิ์ (Enhance) > Match Color "
                        "จากนั้นคลิกที่ภาพตัวอย่าง แล้วกด Apply Match"
                    ),
                ],
            ),
            (
                "Pixelmator Pro (รูปนิ่ง)",
                [
                    (
                        "เปิดรูป ไปที่แท็บ Adjust แล้วนำเข้าไฟล์ .cube ของงานนี้เป็น LUT "
                        "(ชื่อเมนูนำเข้าต่างกันไปตามรุ่นของแอป)"
                    ),
                    "ปรับความแรงของ LUT ให้ใกล้ STRENGTH={STRENGTH}",
                    "ถ้าอยากเทียบสีกับภาพตัวอย่าง ใช้ Match Colors ในแท็บ Adjust",
                ],
            ),
        ],
        "cli": 'ffmpeg -i in.mp4 -vf "lut3d=file=look.cube:interp=tetrahedral" -c:a copy out_graded.mp4',
        "hard": "ไม่มี ไฟล์ .cube ในงานนี้คือสีที่ระบบใช้จริง ใส่ในแอปไหนก็ได้สีเดียวกัน",
        "check": "เปิด grade.jpg ของงานนี้ (ซ้ายเดิม ขวาหลังปรับ) เทียบกับภาพที่คุณปรับเอง",
    },
    "reframe": {
        "title": "เปลี่ยนวิดีโอแนวนอนเป็นแนวตั้ง โดยภาพตามหน้าคน",
        "what": "ตัดภาพให้เป็นสัดส่วน {ASPECT} แล้วเลื่อนกรอบตามหน้าคนในแต่ละช่วงให้หน้าอยู่ในภาพเสมอ",
        "defaults": {"ASPECT": "9:16"},
        "keys": {
            "ASPECT": "สัดส่วนที่ได้ (9:16, 4:5, 1:1)",
            "LUFS": "ความดังเสียง (ค่าเริ่ม -14, off = เสียงเดิม)",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    (
                        "File > Duplicate Project แล้วไปที่ Modify > Project Properties (หรือกด Cmd-J) "
                        "เปลี่ยนขนาดเป็น Vertical {ASPECT}"
                    ),
                    "เลือกคลิปทั้งหมด แล้วไปที่ Modify > Smart Conform ระบบของแอปจะเลื่อนกรอบตามสิ่งสำคัญให้",
                    "ช่วงที่กรอบหลุดหน้า: เปิด Transform ในภาพ (Shift-T) แล้วใส่ keyframe ที่ Position เอง",
                ],
            ),
        ],
        "cli": "# กรอบนิ่งตรงกลาง (ระบบจริงเลื่อนกรอบตามหน้าทุกช่วง)\n"
        'ffmpeg -i in.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920" -c:a copy out_9x16.mp4',
        "hard": "การหาหน้าคนทุกเฟรมใช้ AI แต่ Smart Conform ของ Final Cut Pro ทำได้คล้ายกัน",
        "check": "เปิดสองไฟล์คู่กัน ดูช่วงที่คนเดินหรือหันหน้า ว่ากรอบตามทันเหมือนกันไหม",
    },
    "clips": {
        "title": "ตัดคลิปสั้นแนวตั้งจากวิดีโอยาว",
        "what": "ฟังทั้งวิดีโอ ให้โมเดลภาษาเลือกช่วงที่ดีที่สุด {CLIPS} ช่วง (ยาว {MINLEN}-{MAXLEN} วินาที) "
        "ตัดแต่ละช่วงเป็นวิดีโอ 9:16 แล้วฝังซับ",
        "defaults": {"CLIPS": "3", "MINLEN": "15", "MAXLEN": "60", "FIT": "blur"},
        "keys": {
            "CLIPS": "จำนวนคลิป",
            "MINLEN": "สั้นสุด (วินาที)",
            "MAXLEN": "ยาวสุด (วินาที)",
            "FIT": "blur = ภาพเดิมวางบนพื้นหลังเบลอ / face = ตัดตามหน้า / crop = ตัดตรงกลาง",
            "BRIEF": "สิ่งที่บอกให้โมเดลเลือก",
            "LUFS": "ความดังเสียงของแต่ละคลิป (ค่าเริ่ม -14, off = เสียงเดิม)",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "เปิดไฟล์ *_clips.txt ของงานนี้ ในนั้นบอกเวลาเริ่ม-จบของแต่ละคลิปในวิดีโอเดิม และเหตุผลที่เลือก",
                    "ในวิดีโอเดิม กด I ที่เวลาเริ่ม และ O ที่เวลาจบ แล้วกด E เพื่อวางลง timeline",
                    (
                        "ทำ project ใหม่ขนาด 1080x1920 (9:16) แล้วใช้ Modify > Smart Conform "
                        "ถ้าอยากได้แบบ FIT=blur ให้วางคลิปเดียวกันซ้อนไว้ข้างล่าง ขยายให้เต็มจอ แล้วใส่ effect Gaussian Blur"
                    ),
                    "ใส่ซับ: Edit > Captions > Transcribe to Captions หรือนำเข้า .srt ของคลิปนั้น แล้วตอน Share เลือก Burn in captions",
                ],
            ),
        ],
        "cli": "# ตัดหนึ่งคลิปตามเวลาใน *_clips.txt แล้วทำเป็นแนวตั้งแบบพื้นหลังเบลอ\n"
        "ffmpeg -ss START -to END -i in.mp4 -filter_complex "
        '"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20[bg];'
        '[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2" clip.mp4',
        "hard": "การเลือกช่วงที่น่าสนใจใช้โมเดลภาษา (Qwen3) อ่านทั้งเรื่อง ทำมือต้องดูวิดีโอเองทั้งเรื่อง "
        "แต่ใช้รายการใน *_clips.txt เป็นแนวทางได้",
        "check": "เทียบเวลาเริ่ม-จบของคลิปคุณกับที่อยู่ใน *_clips.txt",
    },
    "jumpcut": {
        "title": "ตัดช่วงเงียบและคำติดปาก",
        "what": "ตัดช่วงเงียบที่ยาวเกิน {GAP} วินาที (เหลือขอบเงียบไว้ข้างละ {PAD} วินาที) "
        "และตัดคำอย่าง เอ่อ อ่า อืม ออก แต่ละจุดตัดใส่เสียงค่อย ๆ หาย 10 ms เพื่อไม่ให้มีเสียงคลิก",
        "defaults": {"GAP": "0.4", "PAD": "0.12"},
        "keys": {
            "GAP": "ช่วงเงียบยาวเกินกี่วินาทีจึงตัด",
            "PAD": "เหลือความเงียบไว้ข้างละกี่วินาที คำจะได้ไม่ขาด",
            "FILLERS": "0 = ตัดแค่ช่วงเงียบ ไม่ตัดคำติดปาก",
            "WORDS": "คำอื่นที่ให้ตัดด้วย",
            "LUFS": "ความดังเสียง (ค่าเริ่ม -14, off = เสียงเดิม)",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    'เปิดไฟล์ *_cuts.txt ของงานนี้ ในนั้นบอกทุกจุดที่ตัด เวลาในวิดีโอเดิม และเหตุผล (pause, word "อืม")',
                    "ขยายรูปคลื่นเสียงใน timeline (ปุ่ม Clip Appearance) จะเห็นช่วงเงียบเป็นเส้นแบน",
                    "กด B (Blade) ตัดที่หัวและท้ายช่วงเงียบ โดยเว้นไว้ข้างละประมาณ {PAD} วินาที แล้วกด Delete",
                    "หรือกด R (Range) ลากคลุมช่วงที่จะตัด แล้วกด Delete",
                    "ถ้าได้ยินเสียงคลิกตรงรอยต่อ ลากจุดเล็ก ๆ ที่หัวและท้ายคลิปเสียงให้ค่อย ๆ เบาลงสั้น ๆ",
                ],
            ),
        ],
        "cli": "# หาช่วงเงียบแบบง่าย (ระบบจริงใช้โมเดลฟังเสียงพูด ซึ่งแม่นกว่า)\n"
        "ffmpeg -i talk.mp4 -af silencedetect=noise=-35dB:d={GAP} -f null - 2>&1 | grep silence_",
        "hard": "การหาคำติดปากใช้ Whisper ฟังทีละคำ ทำมือต้องฟังเอง แต่ใช้ *_cuts.txt เป็นแผนที่ได้",
        "check": "ความยาวของวิดีโอที่คุณตัดควรใกล้กับ *_cut.mp4 ของงานนี้",
    },
    "text": {
        "title": "เขียนสิ่งที่พูดเป็นบรรทัด เพื่อตัดวิดีโอด้วยการลบข้อความ",
        "what": "ฟังวิดีโอแล้วเขียนสิ่งที่พูดเป็นวลี ใส่เลขบรรทัด (*_text.txt) "
        "ให้คุณลบบรรทัดที่ไม่ต้องการ แล้วใช้ prod textcut ตัดวิดีโอตาม",
        "keys": {"MODEL": "โมเดล Whisper", "SUB_LANG": "ภาษาที่ฟัง"},
        "apps": [
            (
                "Final Cut Pro",
                [
                    "Edit > Captions > Transcribe to Captions เพื่อให้เห็นข้อความใต้ timeline",
                    "ไล่อ่านซับ ช่วงไหนจะตัดก็กด R ลากคลุมช่วงนั้นแล้ว Delete",
                ],
            ),
            (
                "แอปที่ตัดด้วยข้อความได้",
                [
                    "DaVinci Resolve รุ่น Studio และ Descript (เสียเงิน) ลบข้อความแล้ววิดีโอถูกตัดตามได้เลย",
                ],
            ),
        ],
        "cli": "",
        "hard": "การเขียนเสียงเป็นข้อความใช้ Whisper",
        "check": "-",
    },
    "textcut": {
        "title": "ตัดวิดีโอตามข้อความที่แก้แล้ว",
        "what": "เทียบไฟล์ *_text.txt ที่คุณลบบรรทัดออก กับเวลาของแต่ละวลี แล้วตัดช่วงที่ลบออกจากวิดีโอ "
        "รายการทุกจุดที่ตัดอยู่ใน *_textcuts.txt",
        "defaults": {"PAD": "0.08"},
        "keys": {
            "PAD": "เว้นขอบไว้ข้างละกี่วินาที",
            "LUFS": "ความดังเสียง (ค่าเริ่ม -14, off = เสียงเดิม)",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "เปิด *_textcuts.txt ของงานนี้ ในนั้นมีเวลาและคำของทุกช่วงที่ตัด",
                    "ในวิดีโอเดิม กด R ลากคลุมแต่ละช่วงตามเวลาในไฟล์ (เว้นขอบไว้ {PAD} วินาที) แล้ว Delete",
                ],
            ),
        ],
        "cli": "",
        "hard": "ไม่มี ถ้ามีรายการเวลาแล้ว ทำมือได้ทั้งหมด",
        "check": "ความยาวรวมควรใกล้กับ *_textcut.mp4",
    },
    "broll": {
        "title": "วางภาพประกอบ (B-roll) ทับวิดีโอคนพูด",
        "what": "ฟังว่าแต่ละช่วงพูดเรื่องอะไร แล้วค้นภาพที่เข้ากันจากคลังฟุตเทจ (prod footage) "
        "มาวางทับภาพคนพูด เสียงพูดเดิมอยู่ต่อเนื่อง",
        "keys": {
            "MINSCORE": "ภาพต้องเข้ากับคำพูดแค่ไหนจึงใช้",
            "MAXLEN": "ภาพประกอบยาวสุดกี่วินาที",
            "GAP": "เว้นระหว่างภาพประกอบอย่างน้อยกี่วินาที",
            "START": "เริ่มวางหลังวินาทีที่เท่าไร",
            "SHARE": "สัดส่วนสูงสุดที่ภาพประกอบทับได้",
            "LUFS": "ความดังเสียง (ค่าเริ่ม -14, off = เสียงเดิม)",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "เปิด *_broll.txt ของงานนี้ ในนั้นบอกว่าวางภาพไหน ตรงวินาทีไหน เพราะคำว่าอะไร",
                    "วางวิดีโอคนพูดเป็นแถวหลัก แล้ววาง B-roll เป็น connected clip ด้านบน (กด Q) ตรงเวลานั้น",
                    "ปิดเสียงของ B-roll (ลากเส้นเสียงลงสุด หรือแยกเสียงออกแล้วลบ)",
                    "ใส่ Cross Dissolve สั้น ๆ ที่หัวและท้าย B-roll ถ้าอยากให้นุ่ม",
                ],
            ),
        ],
        "cli": "",
        "hard": "การจับคู่คำพูดกับภาพใช้ AI สองตัว (Whisper ฟัง และ SigLIP ดูภาพ) "
        "ทำมือต้องเลือกภาพเอง แต่ใช้ *_broll.txt เป็นตัวช่วยได้",
        "check": "เทียบจุดที่วางภาพกับรายการใน *_broll.txt",
    },
    "assemble": {
        "title": "ต่อคลิปเป็นวิดีโอเดียว (intro, outro, ชื่อคน, ภาพจางต่อกัน)",
        "what": "เรียงคลิปตามชื่อหรือตาม order.txt ใส่ intro และ outro ของแบรนด์ ชื่อคนกับตำแหน่ง (lower third) "
        "ภาพจางต่อกัน {XFADE} วินาที แล้วเขียน chapters.txt สำหรับ YouTube",
        "defaults": {"XFADE": "0.3", "ASPECT": "auto"},
        "keys": {
            "XFADE": "ช่วงที่ภาพจางต่อกันยาวกี่วินาที (0 = ตัดชนกัน)",
            "ASPECT": "สัดส่วนภาพ",
            "TITLE": "ชื่อเรื่อง",
            "NAME": "ชื่อ|ตำแหน่ง ที่ขึ้นเป็น lower third",
            "INTRO": "0 = ไม่ใส่ intro",
            "TRANSITION": "แบบของการเปลี่ยนภาพ",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "ลากคลิปลง timeline ตามลำดับใน order.txt (หรือตามชื่อไฟล์)",
                    (
                        "เลือกรอยต่อทั้งหมด แล้วกด Cmd-T เพื่อใส่ Cross Dissolve จากนั้นตั้งความยาวเป็น {XFADE} วินาที "
                        "(คลิกขวาที่ transition > Change Duration)"
                    ),
                    "ใส่ชื่อคน: เปิด Titles browser > Lower Thirds แล้วลากไปวางเหนือคลิป พิมพ์ {NAME}",
                    "วาง intro และ outro ของแบรนด์ที่หัวและท้าย",
                    (
                        "ทำ chapter: ไปที่เวลาตาม chapters.txt กด M สองครั้ง เลือก Chapter Marker แล้วพิมพ์ชื่อ "
                        "ตอน Share แอปจะใส่ chapter ให้"
                    ),
                ],
            ),
        ],
        "cli": "# ต่อสองคลิปแบบภาพจาง (ระบบทำแบบนี้ทุกรอยต่อ); OFFSET = ความยาวคลิปแรก ลบ {XFADE}\n"
        "ffmpeg -i a.mp4 -i b.mp4 -filter_complex "
        '"[0:v][1:v]xfade=transition=fade:duration={XFADE}:offset=OFFSET[v];'
        '[0:a][1:a]acrossfade=d={XFADE}[a]" -map "[v]" -map "[a]" joined.mp4',
        "hard": "ไม่มี ทุกขั้นทำมือได้",
        "check": "เทียบเวลาใน chapters.txt กับ chapter ในไฟล์ที่คุณ export",
    },
    "multicam": {
        "title": "ตัดวิดีโอหลายกล้องให้ภาพอยู่ที่คนที่กำลังพูด",
        "what": "เรียงทุกกล้องให้ตรงกันโดยเทียบเสียงที่แต่ละกล้องได้ยิน แล้วดูว่าใครพูดอยู่ทุกช่วง "
        "(จากไมค์ของแต่ละคน หรือให้ AI Light-ASD ดูปากคู่กับเสียง) จากนั้นตัดไปกล้องของคนที่พูด "
        "แต่ละช็อตยาวอย่างน้อย {MIN} วินาที ถ้ามีกล้องมุมกว้าง จะตัดไปมุมกว้างเมื่อพูดซ้อนกันหรือเงียบนาน "
        "และเมื่ออยู่กับคนเดียวนาน {WIDEAFTER} วินาที (0 = ไม่ตัด) ครั้งละ {WIDEFOR} วินาที ใช้เสียงไฟล์เดียวทั้งคลิป "
        "ปรับความดังไปที่ {LUFS} LUFS",
        "defaults": {"MIN": "2", "WIDEAFTER": "30", "WIDEFOR": "4", "LUFS": "-14"},
        "keys": {
            "MIN": "ช็อตสั้นที่สุดกี่วินาที มากขึ้น = ตัดน้อยลง ดูสบายขึ้น",
            "WIDEAFTER": "อยู่กับคนเดียวนานเท่านี้แล้วตัดไปมุมกว้างสักพัก (0 = ไม่ตัด)",
            "WIDEFOR": "มุมกว้างนั้นยาวกี่วินาที",
            "WIDE": "ชื่อกล้องมุมกว้าง (none = ไม่มี) ไม่ตั้งก็หาเองจากชื่อไฟล์ที่มีคำว่า wide "
            "หรือกล้องที่เห็นหลายหน้าที่สุด",
            "SOUND": "ไฟล์ที่ใช้เป็นเสียงของคลิป ไม่ตั้งก็หาไฟล์ชื่อ mix, master, main, sound, audio "
            "หรือ recorder ก่อน",
            "LUFS": "ความดังเป้าหมาย (-14 = YouTube, Instagram / off = ตามที่อัด)",
        },
        "when": {
            "WIDE": "งานนี้ใช้กล้อง {WIDE} เป็นมุมกว้าง",
            "SOUND": "งานนี้ใช้เสียงจากไฟล์ {SOUND} ทั้งคลิป: ในแอปให้ปิดเสียงของกล้องอื่นทั้งหมด",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "นำเข้าวิดีโอทุกกล้องและไฟล์เสียง เลือกทั้งหมดใน Browser แล้วคลิกขวา > New Multicam Clip",
                    "ติ๊ก Use audio for synchronization เพื่อให้เรียงกล้องจากเสียง (แบบเดียวกับระบบ)",
                    "เปิด Angle Editor เลือกมุมที่เป็นเสียงหลัก (เช่นไฟล์ mix หรือ {SOUND}) เป็น Monitoring Audio",
                    "ลาก Multicam Clip ลง Timeline แล้วเปิด Angle Viewer (Shift-Cmd-7)",
                    (
                        "เล่นวิดีโอ แล้วกดเลข 1, 2, 3 ... ตามกล้องของคนที่กำลังพูด (Option-เลข = ตัดเฉพาะภาพ) "
                        "อย่าให้ช็อตสั้นกว่า {MIN} วินาที"
                    ),
                    "เมื่อพูดซ้อนกันหรือเงียบนาน หรืออยู่กับคนเดียวนาน ให้ตัดไปกล้องมุมกว้างสักช่วง",
                    "ปรับความดังทั้งคลิปให้อยู่แถว {LUFS} LUFS ด้วยมิเตอร์ Loudness",
                ],
            ),
            (
                "DaVinci Resolve (ฟรี)",
                [
                    "นำเข้าทุกไฟล์ เลือกใน Media Pool แล้วคลิกขวา > Create New Multicam Clip Using Selected Clips",
                    "ตั้ง Angle Sync เป็น Sound แล้วกด Create",
                    "ลงใน Timeline แล้วเปลี่ยน Viewer เป็น Multicam (เมนู View > Viewer Mode)",
                    "เล่นแล้วคลิกภาพมุมที่ต้องการ หรือกดเลขกล้อง ตามคนที่กำลังพูด",
                    "Resolve Studio (เสียเงิน) มี SmartSwitch ที่เลือกมุมตามคนพูดให้อัตโนมัติ ใกล้กับระบบที่สุด",
                ],
            ),
        ],
        "cli": (
            "# ตัดช็อตหนึ่งจากกล้องหนึ่ง: เริ่มที่วินาทีที่ 12.4 ยาว 3 วินาที\n"
            "# (เวลาบนกล้องต้องบวกลบค่าเหลื่อมของกล้องนั้น ดูได้ใน multicam.txt)\n"
            'ffmpeg -ss 12.4 -i cam1.mp4 -t 3 -an -vf "scale=1920:1080:force_original_aspect_ratio=decrease,'
            'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p" -r 30 shot01.mp4\n'
            "# ทำทุกช็อตตาม cuts.txt แล้วต่อกัน ใส่เสียงไฟล์เดียว และปรับความดัง\n"
            "printf \"file 'shot01.mp4'\\nfile 'shot02.mp4'\\n\" > list.txt\n"
            "ffmpeg -f concat -safe 0 -i list.txt -i mix.wav -map 0:v -map 1:a -c:v copy "
            "-af loudnorm=I={LUFS}:TP=-1 -c:a aac -b:a 192k -shortest out_multicam.mp4"
        ),
        "hard": "การเรียงกล้องจากเสียงทำในแอปได้ดี การดูว่าใครพูดจากหน้าและปาก (Light-ASD) เป็นงานของ AI "
        "ถ้าทำมือ คุณต้องฟังเองแล้วกดเลือกกล้องเอง ซึ่งใช้เวลาเท่ากับความยาวคลิปขึ้นไป",
        "check": "เปิด multicam.jpg ดูว่าช่วงไหนใครพูดและระบบเลือกกล้องไหน แล้วเทียบกับจังหวะที่คุณตัด "
        "อยากแก้แค่บางช็อต ไม่ต้องทำใหม่ทั้งหมด: แก้ cuts.txt (เวลาเริ่มและชื่อกล้อง) แล้ว push "
        "กลับเข้าโปรเจกต์ ระบบจะตัดตามไฟล์นั้นในรอบถัดไป",
    },
    "music": {
        "title": "ใส่เพลงประกอบ และลดเพลงลงตอนมีคนพูด",
        "what": "เลือกเพลงจากคลัง (หรือเพลงที่ส่งมา) วางใต้วิดีโอ ดังน้อยกว่าเสียงพูด {LEVEL} dB "
        "และลดลงอีก {DUCK} dB ตอนมีคนพูด หัวท้ายค่อย ๆ ดังขึ้นและเบาลง เครดิตเพลงอยู่ในไฟล์ .txt",
        "defaults": {"LEVEL": "-8", "DUCK": "10"},
        "keys": {
            "TRACK": "เพลงที่ใช้",
            "MOOD": "อารมณ์เพลงที่ให้ระบบค้นหา",
            "LEVEL": "เพลงเบากว่าเสียงพูดกี่ dB",
            "DUCK": "ตอนพูด เพลงลดลงอีกกี่ dB",
            "START": "end = ให้เพลงจบพร้อมวิดีโอ",
        },
        "apps": [
            (
                "Final Cut Pro",
                [
                    "ลากเพลงไปไว้ใต้ timeline (เป็น connected clip)",
                    "ลดเสียงเพลงลงประมาณ {LEVEL} dB ใน Inspector > Audio > Volume",
                    (
                        "ตอนมีคนพูด: กด R ลากคลุมช่วงนั้นบนแถบเพลง แล้วลากเส้นเสียงลงอีก {DUCK} dB "
                        "แอปจะใส่จุดปรับเสียงหัวท้ายให้เอง"
                    ),
                    "ลากจุดเล็ก ๆ ที่หัวและท้ายแถบเพลงเพื่อให้ค่อย ๆ ดังขึ้นและเบาลง",
                ],
            ),
            (
                "GarageBand (ฟรี)",
                [
                    "วางเสียงพูดหนึ่ง track และเพลงอีกหนึ่ง track",
                    "เปิด Automation (กด A) แล้ววาดเส้นเสียงของเพลงให้ต่ำลงช่วงที่มีคนพูด",
                ],
            ),
        ],
        "cli": "# ให้เพลงเบาลงเองตอนมีเสียงพูด (sidechain)\n"
        "ffmpeg -i talk.mp4 -i song.mp3 -filter_complex "
        '"[1:a]volume={LEVEL}dB[m];[m][0:a]sidechaincompress=threshold=0.03:ratio=8[d];'
        '[0:a][d]amix=inputs=2:duration=first[a]" -map 0:v -map "[a]" -c:v copy out_music.mp4',
        "hard": "การเลือกเพลงตามอารมณ์ใช้ AI (CLAP) ส่วนการผสมเสียงทำมือได้หมด",
        "check": "ฟังช่วงที่เริ่มพูดในทั้งสองไฟล์ ว่าเพลงลดลงเร็วและลึกพอ ๆ กันไหม",
    },
    "stems": {
        "title": "แยกเสียงพูดออกจากดนตรี",
        "what": "แยกเสียงร้องหรือเสียงพูดออกจากดนตรี (และแยกกลอง เบส ฯลฯ ถ้าตั้ง STEMS) ด้วย AI (Demucs)",
        "keys": {
            "STEMS": "4 = กลอง เบส อื่น ๆ / 6 = เพิ่มกีตาร์และเปียโน",
            "QUALITY": "best = ช้าแต่สะอาดกว่า",
        },
        "apps": [
            ("Logic Pro", ["คลิกขวาที่ไฟล์เสียง แล้วเลือก Stem Splitter (Logic Pro 11 ขึ้นไป)"]),
            (
                "Ultimate Vocal Remover (ฟรี)",
                ["เลือกไฟล์ เลือกโมเดล Demucs แล้วกด Start Processing"],
            ),
            (
                "Final Cut Pro 11 (เฉพาะเสียงพูด)",
                [
                    "Inspector > Audio > Voice Isolation เก็บเสียงพูดและลดเสียงอื่น แต่ไม่ได้ไฟล์ดนตรีแยก",
                ],
            ),
        ],
        "cli": "# รันโมเดลเดียวกับระบบบนเครื่องตัวเอง\npip install demucs && demucs --two-stems=vocals song.mp3",
        "hard": "การแยกเสียงเป็นงานของ AI ทั้งหมด ไม่มีวิธีทำมือที่ได้ผลเท่ากัน",
        "check": "ฟังไฟล์ _vocals.wav ของงานนี้เทียบกับของคุณ ว่ามีเสียงดนตรีหลุดมามากน้อยต่างกันไหม",
    },
    "dub": {
        "title": "พากย์เป็นภาษาอื่นด้วยเสียงของคนพูดเอง",
        "what": "ฟังเสียงพูด แปลเป็นภาษา {TO} สร้างเสียงพูดภาษาใหม่ด้วยเสียงของคนพูดเดิม "
        "แล้ววางทับบนดนตรีพื้นหลังเดิม (MIX=replace) หรือทับเสียงเดิมเบา ๆ (MIX=over)",
        "defaults": {"TO": "en", "MIX": "replace"},
        "keys": {
            "TO": "ภาษาที่พากย์",
            "FROM": "ภาษาเดิม",
            "VOICE": "เสียงที่ใช้พากย์",
            "MIX": "replace = แทนเสียงเดิม / over = วางทับเสียงเดิมที่เบาลง",
            "MAXSPEED": "ยอมพูดเร็วขึ้นได้กี่เท่าเพื่อให้ทันภาพ",
        },
        "apps": [
            (
                "ทำเองแบบอัดเสียง",
                [
                    "ใช้ไฟล์ .txt หรือ .srt ภาษา {TO} ของงานนี้เป็นบท แก้คำแปลถ้าต้องการ",
                    "อัดเสียงอ่านบททีละประโยคใน QuickTime (File > New Audio Recording) หรือ GarageBand",
                    "แยกดนตรีพื้นหลังออกจากเสียงพูดเดิมก่อน (ดูคู่มือ stems)",
                    "ใน Final Cut Pro วางเสียงที่อัดให้ตรงเวลาในไฟล์ .srt แล้วปิดเสียงพูดเดิม เหลือแต่ดนตรี",
                ],
            ),
            ("แอปเสียเงิน", ["ElevenLabs Dubbing ทำทั้งขั้นตอนเหมือนระบบ"]),
        ],
        "cli": "",
        "hard": "การเลียนเสียงคนพูดใช้ AI ทำมือได้แค่อัดเสียงตัวเองหรือจ้างคนพากย์",
        "check": "เทียบเวลาที่ประโยคขึ้นกับไฟล์ .srt ภาษา {TO} ของงานนี้",
    },
    "tts": {
        "title": "เสียงพากย์ภาษาไทยจากบท",
        "what": "อ่านบทในไฟล์ .txt เป็นเสียงพูดภาษาไทยด้วย AI แล้วทำไฟล์ .wav, .mp3 และซับ .srt ที่ตรงกับเสียง",
        "keys": {
            "ENGINE": "eleven (เสียงหลัก ไม่เกินโควตาของแพ็กเกจ), gemini (ตัวสำรอง โควตาฟรี) หรือ f5 (อ่านในเครื่อง)",
            "VOICE": "เสียงที่ใช้ เช่น Bella, Will, Jessica (eleven), Sulafat, Achird (gemini) หรือชื่อจาก prod voice",
            "MOOD": "น้ำเสียง เขียนเป็นภาษาอังกฤษ เช่น warm, teasing (eleven, gemini)",
            "SPEED": "ความเร็วในการพูด",
            "LUFS": "ความดังเป้าหมาย",
        },
        "apps": [
            (
                "macOS (มีอยู่แล้ว)",
                [
                    (
                        "เปิด Terminal แล้วพิมพ์: say -v Kanya -o voice.aiff -f script.txt "
                        "(Kanya คือเสียงภาษาไทยของ Mac)"
                    ),
                    "เปิด voice.aiff ใน QuickTime แล้ว File > Export As ถ้าต้องการไฟล์อื่น",
                ],
            ),
            (
                "อัดเสียงเอง",
                [
                    "QuickTime > File > New Audio Recording แล้วอ่านบท",
                    "ทำความสะอาดเสียงตามคู่มือ denoise และปรับความดังตามคู่มือ loudness",
                ],
            ),
        ],
        "cli": "say -v Kanya -r 170 -o voice.aiff -f script.txt",
        "hard": "เสียงที่เป็นธรรมชาติและการเลียนเสียงคน (VOICE) ใช้ AI เสียง Kanya ของ Mac ฟังเป็นหุ่นยนต์กว่า",
        "check": "-",
    },
    "voice": {
        "title": "ทำเสียงจากตัวอย่างเสียงพูด",
        "what": "เก็บเสียงตัวอย่าง 3-12 วินาที พร้อมข้อความที่พูด ไว้ให้ prod tts ใช้เลียนเสียงนั้น",
        "keys": {},
        "apps": [("ไม่มีแอปทำมือ", ["ส่วนนี้เป็นงานของ AI ล้วน ทำมือได้แค่อัดเสียงคนนั้นพูดบทจริง"])],
        "cli": "",
        "hard": "การเลียนเสียงคนเป็นงานของ AI",
        "check": "-",
    },
    "talk": {
        "title": "วิดีโอคนพูดจากรูปหน้าและบท",
        "what": "สร้างเสียงพากย์จากบทด้วย prod tts แล้วส่งรูปหน้ากับเสียงไปที่ fal.ai เพื่อขยับปากให้ตรงกับเสียง",
        "keys": {"VOICE": "เสียงที่ใช้", "MODEL": "โมเดลขยับปาก"},
        "apps": [
            (
                "ทำเองบางส่วน",
                [
                    "ทำเสียงตามคู่มือ tts",
                    (
                        "ใน Final Cut Pro วางรูปหน้าแล้วซูมช้า ๆ (Ken Burns ใน Inspector > Video > Crop) "
                        "ภาพจะไม่ขยับปาก แต่ใช้แทนได้"
                    ),
                    "ถ้าอยากให้ปากขยับจริง ต้องอัดวิดีโอคนพูดจริง หรือทำแอนิเมชัน (Adobe Character Animator)",
                ],
            ),
        ],
        "cli": "",
        "hard": "การขยับปากให้ตรงเสียงเป็นงานของ AI",
        "check": "-",
    },
    "lipsync": {
        "title": "ขยับปากในวิดีโอให้ตรงกับเสียงใหม่",
        "what": "ส่งวิดีโอหรือรูปหน้า กับไฟล์เสียง ไปที่ fal.ai ให้ AI วาดปากใหม่ให้ตรงกับเสียง",
        "keys": {"MODEL": "latentsync หรือ sync"},
        "apps": [
            (
                "ไม่มีวิธีทำมือที่ได้ผลเท่ากัน",
                [
                    "ทางที่ใกล้ที่สุดคืออัดวิดีโอคนพูดบทใหม่จริง หรือตัดภาพไปที่ภาพอื่นตอนที่เสียงไม่ตรงปาก",
                ],
            )
        ],
        "cli": "",
        "hard": "เป็นงานของ AI ทั้งหมด",
        "check": "-",
    },
    "sfx": {
        "title": "เสียงประกอบจากคำบรรยาย (บน fal.ai)",
        "what": "สร้างเสียงประกอบจากคำบรรยาย หรือฟังภาพในวิดีโอแล้วสร้างเสียงที่เข้ากัน (เสียเงินต่อวินาที)",
        "keys": {
            "SECONDS": "ความยาว",
            "COUNT": "จำนวนเสียงที่สร้าง",
            "MIX": "ผสมกับเสียงเดิม",
            "VOL": "ความดัง",
        },
        "apps": [
            (
                "ทำเอง",
                [
                    (
                        "หาเสียงจากคลังฟรี เช่น freesound.org หรือ Sound Effects ที่มากับ Final Cut Pro "
                        "(Photos and Audio browser > Sound Effects)"
                    ),
                    "หรืออัดเสียงจริงด้วยมือถือ (Foley) เช่นเคาะประตู ขยำกระดาษ",
                    "วางเสียงใน Final Cut Pro ให้ตรงกับภาพ แล้วปรับความดัง",
                ],
            ),
        ],
        "cli": "",
        "hard": "การสร้างเสียงใหม่จากคำบรรยายเป็นงานของ AI",
        "check": "-",
    },
    "sound": {
        "title": "เสียงประกอบจากคำบรรยาย (ฟรี บนการ์ดจอ)",
        "what": "สร้างเสียงประกอบ {COUNT} เสียง ยาว {SECONDS} วินาที จากคำบรรยาย "
        "LOOP=1 ทำให้วนซ้ำได้แบบไม่มีรอยต่อ",
        "defaults": {"SECONDS": "5", "COUNT": "2"},
        "keys": {
            "SECONDS": "ความยาวต่อเสียง",
            "COUNT": "จำนวนเสียงที่สร้าง",
            "LOOP": "1 = วนซ้ำได้ไม่มีรอยต่อ",
            "SEED": "เลขตั้งต้น ใช้เลขเดิมได้เสียงเดิม",
            "LUFS": "ความดัง",
        },
        "apps": [
            (
                "ทำเอง",
                [
                    "หาเสียงจาก freesound.org หรือ Sound Effects ใน Final Cut Pro หรืออัดเสียงจริง",
                    "ทำให้วนได้ (LOOP=1) ใน Audacity: ตัดหัวท้ายให้เสียงต่อกันได้ แล้วใส่ Crossfade Clips ที่รอยต่อ",
                ],
            ),
        ],
        "cli": "",
        "hard": "การสร้างเสียงใหม่จากคำบรรยายเป็นงานของ AI",
        "check": "-",
    },
    "compose": {
        "title": "แต่งเพลงใหม่จากคำบรรยาย",
        "what": "แต่งเพลงจากคำบรรยาย (เพลงบรรเลง หรือเพลงร้องจากไฟล์เนื้อเพลง) ยาว {SECONDS} วินาที {COUNT} แบบ",
        "defaults": {"SECONDS": "60", "COUNT": "2"},
        "keys": {
            "PROMPT": "คำบรรยายเพลง",
            "SECONDS": "ความยาว",
            "COUNT": "จำนวนแบบ",
            "BPM": "ความเร็วจังหวะ",
            "KEY": "คีย์เพลง",
            "LYRICS": "ไฟล์เนื้อเพลง",
            "SEED": "เลขตั้งต้น ใช้เลขเดิมได้เพลงเดิม",
        },
        "apps": [
            (
                "GarageBand (ฟรี)",
                [
                    "สร้าง project ใหม่ ตั้ง Tempo = BPM และ Key ให้ตรงกับงานนี้ (ดูค่าด้านบน)",
                    "ใช้ Apple Loops (ปุ่ม Loop Browser) ค้นตามแนวเพลงในคำบรรยาย แล้วลากมาต่อกัน",
                    "Logic Pro มี Session Players (มือกลอง มือเบส มือคีย์บอร์ด) ช่วยเล่นตามคอร์ดให้",
                ],
            ),
        ],
        "cli": "",
        "hard": "การแต่งเพลงทั้งเพลงจากคำบรรยายเป็นงานของ AI (ACE-Step) ทำมือคือแต่งเพลงเองจริง ๆ",
        "check": "-",
    },
    "video": {
        "title": "คลิปวิดีโอจากคำบรรยาย",
        "what": "สร้างคลิปสั้นยาว {SECONDS} วินาที สัดส่วน {ASPECT} จากคำบรรยายด้วย AI (Wan2.1) ไม่มีเสียง",
        "defaults": {"SECONDS": "2", "ASPECT": "16:9"},
        "keys": {
            "PROMPT": "คำบรรยาย",
            "SECONDS": "ความยาว",
            "ASPECT": "สัดส่วน",
            "SEED": "เลขตั้งต้น ใช้เลขเดิมได้ภาพเดิม",
            "STEPS": "จำนวนรอบที่วาด",
            "CFG": "ทำตามคำบรรยายเคร่งแค่ไหน",
            "NEG": "สิ่งที่ไม่อยากให้มี",
        },
        "apps": [
            (
                DRAW_THINGS,
                [
                    "เลือกโมเดล Wan 2.1 แบบ text-to-video แล้วใส่คำบรรยายเดียวกัน และ Seed, Steps, CFG ตามค่าด้านบน",
                ],
            ),
            (
                "ถ่ายหรือทำเอง",
                [
                    "ถ่ายจริง หรือใช้ฟุตเทจฟรี (Pexels) หรือทำแอนิเมชันใน Blender หรือ Apple Motion",
                ],
            ),
        ],
        "cli": "",
        "hard": "การสร้างวิดีโอจากคำบรรยายเป็นงานของ AI",
        "check": "-",
    },
    "i2v": {
        "title": "รูปนิ่งเป็นคลิปเคลื่อนไหว (บน fal.ai)",
        "what": "ส่งรูปไปที่ fal.ai ให้ AI ทำเป็นคลิป {SECONDS} วินาทีตามคำบรรยาย (เสียเงินต่อคลิป)",
        "defaults": {"SECONDS": "5"},
        "keys": {
            "PROMPT": "คำบรรยายการเคลื่อนไหว",
            "SECONDS": "ความยาว",
            "MODEL": "โมเดล",
            "END": "รูปที่ให้จบ",
        },
        "apps": [
            (
                "Final Cut Pro (ภาพเคลื่อนแบบกล้อง)",
                [
                    (
                        "วางรูปลง timeline แล้วที่ Inspector > Video > Crop เลือก Ken Burns "
                        "ตั้งกรอบเริ่มและกรอบจบ ภาพจะซูมหรือเลื่อนช้า ๆ"
                    ),
                    "ถ้าอยากได้ความลึก ดูคู่มือ motion (แยกรูปเป็นชั้นหน้าและหลัง)",
                ],
            ),
        ],
        "cli": "",
        "hard": "การทำให้สิ่งในภาพขยับเอง (คนเดิน น้ำไหล) เป็นงานของ AI",
        "check": "-",
    },
    "rmbg": {
        "title": "ลบพื้นหลัง",
        "what": "รูป: ตัดพื้นหลังออก ได้ PNG พื้นใส / วิดีโอ: ตัดคนออกจากพื้นหลังทุกเฟรม "
        "ได้ไฟล์ ProRes 4444 พื้นใส หรือใส่พื้นใหม่ตาม BG",
        "keys": {
            "BG": "พื้นหลังใหม่ (สี เช่น #00B140, blur หรือไฟล์รูป)",
            "CLOUD": "1 = ทำบน fal.ai (วิดีโอ)",
            "RMBG_MODEL": "โมเดลที่ใช้ตัด",
        },
        "when": {"CLOUD": "งานนี้ตัดพื้นหลังวิดีโอบน fal.ai (CLOUD=1 เสียเงินตามความยาว)"},
        "apps": [
            (
                "Pixelmator Pro (รูป)",
                [
                    "เปิดรูป แล้วไปที่ Layer > Remove Background",
                    "เก็บขอบด้วย Select > Select Subject หรือใช้ยางลบ แล้ว Export เป็น PNG",
                ],
            ),
            (
                "Final Cut Pro (วิดีโอ)",
                [
                    "Final Cut Pro 11: ลาก effect Magnetic Mask (หมวด Masks) ไปใส่คลิป แล้วกด Analyze ให้แอปตามคนทุกเฟรม",
                    "วางพื้นหลังใหม่ไว้แถวล่าง ถ้าต้องการ",
                    "Export แบบพื้นใส: Share > Export File > Video codec: Apple ProRes 4444",
                ],
            ),
            (
                "Keynote หรือ Preview (รูปแบบเร็ว)",
                ["Keynote: เลือกรูปแล้วกด Remove Background ในแถบ Image"],
            ),
        ],
        "cli": '# ใช้ตัวเดียวกับระบบบนเครื่องตัวเอง\npip install "rembg[cli]" && rembg i in.jpg out.png',
        "hard": "การหาขอบของคนหรือของเป็นงานของ AI แต่เครื่องมือในแอปก็ใช้ AI เหมือนกัน ผลจึงใกล้กัน",
        "check": "ซูมดูขอบผมหรือขอบที่โปร่งใสในสองไฟล์",
    },
    "edit": {
        "title": "แก้บางส่วนของรูป ขยายรูป หรือลบของออกจากวิดีโอ",
        "what": "รูป: EXTEND วาดขอบเพิ่ม / MASK หรือ BOX เลือกส่วนหนึ่ง แล้วลบออกหรือวาดใหม่ตาม PROMPT "
        "ไฟล์ *_mask.png บอกส่วนที่เปลี่ยน / วิดีโอ: ตามของชิ้นนั้นทุกเฟรมแล้วลบออก เติมพื้นจากเฟรมอื่น",
        "keys": {
            "EXTEND": "ขยายเป็นสัดส่วนไหน หรือกี่ %",
            "MASK": "สิ่งที่จะเลือก (คำบรรยาย)",
            "BOX": "กรอบที่เลือก (เป็น % ของภาพ)",
            "PROMPT": "สิ่งที่จะวาดแทน (ไม่มี = ลบออก)",
            "STRENGTH": "เปลี่ยนจากเดิมมากแค่ไหน",
            "GROW": "ขยายส่วนที่เลือกออกไปกี่พิกเซล",
            "WHEN": "วิดีโอ: ช่วงเวลาที่ลบ",
            "TRACK": "วิดีโอ: 0 = กรอบอยู่กับที่",
        },
        "apps": [
            (
                "Pixelmator Pro (ลบของ)",
                [
                    "ใช้ Repair Tool ระบายทับสิ่งที่จะลบ แอปจะเติมพื้นจากรอบ ๆ ให้ (แบบเดียวกับที่ระบบลบด้วย LaMa)",
                    "ใช้ *_mask.png ของงานนี้เป็นแนว: วางเป็น layer บนสุด ลด Opacity แล้วระบายตาม",
                ],
            ),
            (
                DRAW_THINGS + " (วาดใหม่ หรือขยายขอบ)",
                [
                    "เปิดรูป ใช้แปรง Inpaint ระบายส่วนที่จะเปลี่ยน แล้วใส่คำบรรยาย {PROMPT}",
                    "ขยายขอบ (EXTEND): ขยายผืนผ้าใบให้ใหญ่กว่ารูป แล้วให้แอปวาดส่วนที่ว่าง (outpainting)",
                ],
            ),
            (
                "วิดีโอ",
                [
                    "DaVinci Resolve Studio (เสียเงิน): Magic Mask ตามของชิ้นนั้น แล้วใช้ Object Removal",
                    "Adobe After Effects: Content-Aware Fill",
                    "ทางฟรีคือครอปหรือซูมให้ของนั้นหลุดกรอบใน Final Cut Pro",
                ],
            ),
        ],
        "cli": "",
        "hard": "การวาดส่วนที่หายไปใหม่ใช้ AI (SDXL, LaMa, Wan VACE) Repair Tool ของ Pixelmator Pro "
        "ทำได้ดีกับพื้นเรียบ ๆ แต่ไม่วาดของใหม่",
        "check": "เทียบส่วนที่แก้กับ *_mask.png และดูภาพก่อน-หลังใน *_check.jpg (ถ้ามี)",
    },
    "product": {
        "title": "วางรูปสินค้าในฉากใหม่",
        "what": "ตัดพื้นหลังรูปสินค้า วางสินค้าในกรอบ {ASPECT} ที่ตำแหน่ง POS แล้วให้ AI วาดฉากรอบ ๆ ตาม PROMPT "
        "พร้อมเงา ตัวสินค้าใช้พิกเซลเดิม ไม่ถูกวาดใหม่",
        "defaults": {"ASPECT": "1:1", "SIZE": "0.6"},
        "keys": {
            "PROMPT": "ฉากที่ต้องการ",
            "ASPECT": "สัดส่วนรูป",
            "SIZE": "สินค้ากินพื้นที่กี่ส่วนของภาพ",
            "POS": "ตำแหน่งสินค้า",
            "SHADOW": "เงาเข้มแค่ไหน",
        },
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "เปิดรูปสินค้า แล้ว Layer > Remove Background",
                    "หารูปฉากหลัง (ถ่ายเอง หรือใช้รูปจาก gen) แล้ววางสินค้าเป็น layer ด้านบน ขนาดประมาณ {SIZE} ของภาพ",
                    (
                        "ทำเงา: ทำสำเนา layer สินค้า เติมสีดำ (Edit > Fill) เบลอ (Gaussian Blur) "
                        "ลด Opacity ให้เท่า SHADOW แล้ววางใต้สินค้า"
                    ),
                    "ปรับสีสินค้าให้เข้ากับฉาก (แท็บ Adjust > Match Colors)",
                ],
            ),
            (
                DRAW_THINGS,
                [
                    "วางสินค้าบนภาพว่าง แล้ว Inpaint เฉพาะพื้นหลัง (ระบายทุกส่วนยกเว้นสินค้า) ด้วยคำบรรยาย {PROMPT}",
                ],
            ),
        ],
        "cli": "",
        "hard": "การวาดฉากให้เข้ากับแสงของสินค้าเป็นงานของ AI ทำมือต้องหาหรือถ่ายฉากที่แสงไปทางเดียวกัน",
        "check": "เทียบกับ product.jpg ของงานนี้",
    },
    "face": {
        "title": "หน้าคมและสะอาดขึ้น",
        "what": "หาหน้าในรูป แล้วให้ AI วาดหน้าให้คมขึ้น ผสมกับหน้าเดิม {STRENGTH} ส่วน "
        "มีภาพก่อน-หลังให้ดู",
        "defaults": {"STRENGTH": "0.8"},
        "keys": {
            "STRENGTH": "ผสมหน้าที่ AI วาดกี่ส่วน (1 = เต็ม)",
            "SCALE": "ขยายทั้งรูป 2 หรือ 4 เท่า",
        },
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "Image > ML Enhance เพื่อลด noise และเพิ่มความคม",
                    "ถ้ารูปเล็ก: Image > ML Super Resolution",
                    "เก็บผิวด้วย Retouch tools (Repair, Clone) แล้วเพิ่มความคมเฉพาะตาด้วย Sharpen",
                ],
            ),
        ],
        "cli": "",
        "hard": "การวาดรายละเอียดหน้าที่หายไปเป็นงานของ AI ทำมือได้แค่เพิ่มความคมและเก็บผิว",
        "check": "เทียบกับภาพก่อน-หลังของงานนี้",
    },
    "upscale": {
        "title": "ขยายรูปให้ใหญ่และคม",
        "what": "ขยายรูป {SCALE} เท่าด้วย AI (Real-ESRGAN) ที่เติมรายละเอียดให้คม",
        "defaults": {"SCALE": "4"},
        "keys": {"SCALE": "ขยายกี่เท่า (2 หรือ 4)"},
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "เปิดรูป แล้ว Image > ML Super Resolution (ขยาย 3 เท่า)",
                    "หรือ Image > Image Size ตั้งขนาดใหม่ แล้วเลือกวิธีขยายเป็น ML Super Resolution",
                ],
            ),
            ("Preview (ขยายธรรมดา)", ["Tools > Adjust Size ภาพจะใหญ่ขึ้นแต่ไม่คมขึ้น"]),
        ],
        "cli": "# ขยายธรรมดาไว้เทียบ\nmagick in.png -filter Lanczos -resize {SCALE}00% out.png",
        "hard": "การเติมรายละเอียดเป็นงานของ AI ซึ่ง ML Super Resolution ของ Pixelmator Pro ก็ทำแบบเดียวกัน",
        "check": "ซูม 100% ที่ขอบตัวหนังสือหรือลายผ้าในสองไฟล์",
    },
    "thumb": {
        "title": "ภาพปก YouTube",
        "what": "เลือกเฟรมที่ดีที่สุดในวิดีโอ (หน้าชัด ไม่เบลอ) ทำภาพ 1280x720 ใส่ชื่อเรื่องตัวใหญ่และโลโก้แบรนด์ {COUNT} แบบ",
        "defaults": {"COUNT": "3"},
        "keys": {
            "TITLE": "ข้อความบนปก (| = ขึ้นบรรทัดใหม่)",
            "COUNT": "จำนวนแบบ",
            "AT": "ใช้เฟรมที่วินาทีนี้",
            "STYLE": "auto = เลือกให้ / panel = ชื่อเรื่องบนแถบสีทึบข้างภาพ / over = วางบนภาพด้านที่โล่ง",
            "SIDE": "ข้อความอยู่ฝั่งไหน",
        },
        "apps": [
            (
                "Final Cut Pro + Pixelmator Pro",
                [
                    "ใน Final Cut Pro เลื่อนไปที่เฟรมที่ต้องการ (เช่นวินาที AT) แล้ว File > Share > Save Current Frame",
                    "ใน Pixelmator Pro สร้างภาพใหม่ 1280x720 แล้ววางเฟรมนั้นลงไป",
                    "ใส่ข้อความ {TITLE} ตัวใหญ่ หนา ไว้ฝั่ง {SIDE} ตรงที่ภาพโล่ง ถ้าภาพรกให้วางบนแถบสีทึบ ไม่ใส่ขอบดำ",
                    "วางโลโก้ที่มุม แล้ว Export เป็น JPG",
                ],
            ),
        ],
        "cli": "ffmpeg -ss 12.5 -i in.mp4 -frames:v 1 frame.png",
        "hard": "การเลือกเฟรมที่หน้าชัดที่สุดใช้ AI ส่วนการจัดหน้าทำมือได้หมด",
        "check": "วางปกของคุณกับของงานนี้คู่กันในขนาดเล็ก (แบบที่เห็นใน YouTube)",
    },
    "social": {
        "title": "ทำไฟล์หลายสัดส่วนสำหรับโซเชียล พร้อมโลโก้",
        "what": "ทำแต่ละไฟล์เป็น 9:16, 1:1, 4:5 และ 16:9 วางภาพบนพื้นหลังเบลอ ใส่โลโก้และชื่อเรื่องตามชุดแบรนด์",
        "keys": {
            "TITLE": "ข้อความบนภาพ",
            "LOUD": "auto = ปรับเสียงวิดีโอให้ดัง -14 LUFS ยอดไม่เกิน -1.5 เมื่อเสียงดังหรือเบาเกิน / keep = เสียงเดิม",
        },
        "apps": [
            (
                "Final Cut Pro (วิดีโอ)",
                [
                    "File > Duplicate Project สำหรับแต่ละสัดส่วน แล้ว Modify > Project Properties เปลี่ยนขนาด",
                    "เลือกคลิปทั้งหมด แล้ว Modify > Smart Conform",
                    "อยากได้พื้นหลังเบลอ: วางคลิปเดียวกันซ้อนไว้ข้างล่าง ขยายให้เต็มจอ ใส่ Gaussian Blur และลดความสว่าง",
                    "วางรูปโลโก้ PNG เป็น connected clip ที่มุม แล้วใส่ Title สำหรับชื่อเรื่อง",
                ],
            ),
            (
                "Pixelmator Pro (รูป)",
                [
                    "Image > Canvas Size ตั้งขนาดตามแต่ละสัดส่วน (เช่น 1080x1920 สำหรับ 9:16)",
                    "วางรูปเดิมซ้อนเป็นพื้นหลัง ขยายให้เต็ม แล้วใส่ Gaussian Blur",
                    "วางโลโก้และข้อความ แล้ว Export",
                ],
            ),
        ],
        "cli": "ffmpeg -i in.mp4 -filter_complex "
        '"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20,eq=brightness=-0.08[bg];'
        '[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2" -c:a copy out_9x16.mp4',
        "hard": "ไม่มี ทุกขั้นทำมือได้",
        "check": "เทียบแต่ละสัดส่วนกับไฟล์ของงานนี้",
    },
    "footage": {
        "title": "ใส่ฟุตเทจเข้าคลัง",
        "what": "เก็บวิดีโอหรือรูปไว้ในคลังบน WSL แล้วให้ AI ดูทุกช็อตและฟังเสียงพูด เพื่อให้ค้นด้วยคำได้",
        "keys": {},
        "apps": [
            (
                "Final Cut Pro",
                [
                    "เก็บฟุตเทจไว้ใน Library แล้วใส่ Keyword (Cmd-K) ให้แต่ละช่วง ค้นด้วย keyword ได้",
                ],
            )
        ],
        "cli": "",
        "hard": "การให้ค้นด้วยสิ่งที่อยู่ในภาพ โดยไม่ต้องใส่ keyword เอง เป็นงานของ AI (SigLIP)",
        "check": "-",
    },
    # ---------------------------------------------------------------- pictures and design
    "gen": {
        "title": "สร้างรูปจากคำบรรยาย",
        "what": "แปลคำบรรยายเป็นภาษาอังกฤษ (ถ้าเป็นไทย) แล้ววาด {COUNT} รูป สัดส่วน {ASPECT} "
        "ด้วย Stable Diffusion XL บนการ์ดจอ คำบรรยายและ seed ของทุกรูปอยู่ใน gen.txt",
        "defaults": {"COUNT": "4", "ASPECT": "1:1", "STEPS": "30", "CFG": "6.5"},
        "keys": {
            "PROMPT": "คำบรรยาย (|| = หลายคำบรรยาย)",
            "COUNT": "จำนวนรูป",
            "ASPECT": "สัดส่วน",
            "SEED": "เลขตั้งต้น ใช้เลขเดิมกับคำบรรยายเดิมได้รูปเดิม",
            "STEPS": "จำนวนรอบที่วาด",
            "CFG": "ทำตามคำบรรยายเคร่งแค่ไหน",
            "NEG": "สิ่งที่ไม่อยากให้มี",
            "LORA": "ใช้ LoRA ที่สอนไว้ (จาก prod lora ที่บ้าน หรือ prod ai lora บน fal.ai)",
            "STRENGTH": "LoRA แรงแค่ไหน (0.3-1.5, ค่าเริ่มต้น 1)",
        },
        "when": {
            "LORA_SDXL": "งานนี้ใช้ LoRA `{LORA}` ที่สอนที่บ้าน (SDXL) จึงวาดด้วย SDXL บนการ์ดจอเหมือนเดิม ไม่เสียเงิน "
            "ถ้าทำใน Draw Things ให้นำเข้าไฟล์ LoRA (จากงาน lora หรือ ~/art/loras/{LORA}/lora.safetensors) "
            "ตั้งน้ำหนักตาม STRENGTH (ค่าเริ่มต้น 1) และใส่คำเรียกของ LoRA ในคำบรรยาย",
            "LORA_OTHER": "งานนี้ใช้ LoRA `{LORA}` ดูใน ~/art/loras/{LORA}/info.json ว่าสอนบนโมเดลไหน "
            "แล้วเลือกโมเดลนั้นใน Draw Things (SDXL Base 1.0 หรือ FLUX.1 dev) ก่อนโหลดไฟล์ LoRA",
            "LORA_FLUX": "งานนี้ใช้ LoRA `{LORA}` ที่สอนบน fal.ai จึงวาดด้วย FLUX.1 dev บน fal.ai ไม่ใช่ SDXL "
            "ถ้าทำใน Draw Things ให้เลือกโมเดล FLUX.1 dev แล้วโหลดไฟล์ {LORA}.safetensors จากงาน lora "
            "และใส่คำเรียกของ LoRA ในคำบรรยาย",
        },
        "apps": [
            (
                DRAW_THINGS,
                [
                    "เลือกโมเดล SDXL Base 1.0 (ตัวเดียวกับระบบ ถ้างานนี้ใช้ LoRA ที่สอนบน fal.ai ให้เลือก FLUX.1 dev แทน)",
                    "เปิด gen.txt ของงานนี้ คัดลอกคำบรรยายภาษาอังกฤษของรูปที่ชอบไปใส่ช่อง Prompt",
                    (
                        "ตั้ง Seed ตามที่อยู่ใน gen.txt, Steps = {STEPS}, Text Guidance (CFG) = {CFG} "
                        "และขนาดภาพให้เป็นสัดส่วน {ASPECT}"
                    ),
                    "กด Generate จะได้รูปที่ใกล้กับของระบบมาก (ตัวสุ่มของ Mac กับการ์ดจอต่างกัน จึงอาจไม่ตรงทุกพิกเซล)",
                    "จากนั้นเปลี่ยนทีละอย่าง เช่นคำในคำบรรยาย เพื่อเรียนรู้ว่าแต่ละคำมีผลอย่างไร",
                ],
            ),
            (
                "วาดเองใน Pixelmator Pro หรือ Procreate",
                [
                    "ใช้รูปของงานนี้เป็นภาพอ้างอิงเรื่ององค์ประกอบ สี และแสง แล้ววาดหรือตัดต่อเอง",
                ],
            ),
        ],
        "cli": "",
        "hard": "การวาดรูปจากคำบรรยายเป็นงานของ AI แต่ Draw Things ใช้โมเดลเดียวกันบน Mac ได้",
        "check": "วางรูปของคุณกับของงานนี้คู่กัน ถ้าใช้ seed เดียวกัน องค์ประกอบควรคล้ายกันมาก",
    },
    "lora": {
        "title": "สอนโมเดลวาดรูปให้รู้จักสินค้า คน หรือสไตล์",
        "what": "ใช้รูปที่ส่งขึ้นไป (สอนที่บ้าน 6-60 รูป หรือบน fal.ai 4-60 รูป) สอนโมเดลให้รู้จัก {NAME} "
        "ด้วยคำเรียก {WORD} ได้ไฟล์ LoRA (.safetensors) ที่ใช้กับ prod gen และ prod sketch โดยใส่ LORA={NAME}",
        "keys": {
            "NAME": "ชื่อ LoRA (ตัวอักษรเล็ก ตัวเลข และ -)",
            "WORD": "คำที่ใช้เรียกในคำบรรยาย (ค่าเริ่มต้น: NAME เป็นตัวพิมพ์ใหญ่)",
            "STYLE": "1 = สอนสไตล์ภาพ ไม่ใช่สิ่งของ",
            "STEPS": "จำนวนรอบที่สอน (ที่บ้าน 1200, fal.ai 1000) มากไปจะลอกรูปต้นฉบับ รวมทั้งพื้นหลัง",
            "RANK": "ขนาดของ LoRA (4-64, ค่าเริ่มต้น 16) ใหญ่ขึ้นจำรายละเอียดได้มากขึ้น ไฟล์ก็ใหญ่ขึ้น",
            "LR": "ความเร็วในการเรียน (ค่าเริ่มต้น 0.0002) ต่ำลงเรียนช้าแต่นุ่มนวลกว่า",
            "RES": "ขนาดรูปที่ใช้สอน (768 หรือ 1024 ซึ่งช้ากว่าราว 8 เท่า)",
            "CAPTION": "0 = ไม่เขียนคำบรรยายรูป ใช้แค่คำเรียก",
            "REPLACE": "1 = สอนทับ LoRA ชื่อเดิม",
            "SEED": "เลขตั้งต้น ใช้เลขเดิมได้ผลใกล้เดิม",
            "LOCAL": "1 = สอนบนการ์ดจอของ WSL (SDXL ฟรี) แทน fal.ai (FLUX.1 dev เสียเงิน)",
            "CLOUD_MAX": "งบสูงสุดเป็นดอลลาร์ (fal.ai)",
        },
        "when": {
            "LOCAL": "งานนี้สอนบนการ์ดจอของ WSL เอง (LOCAL=1) ไม่เสียเงิน: โมเดลฐาน SDXL 1.0 "
            "ตัวสอน kohya-ss sd-scripts (ค่าเริ่มต้น rank 16, ขนาด 768 px, 1200 รอบ ราว 1 ชั่วโมง) "
            "คำบรรยายของแต่ละรูปเขียนโดย Qwen3-VL-2B และอยู่ใน lora.txt "
            "เสร็จแล้ววาดรูปทดสอบ 4 รูปไว้ใน test.jpg",
        },
        "apps": [
            (
                DRAW_THINGS,
                [
                    (
                        "เปิดส่วนสอน LoRA (ชื่อเมนูอาจต่างกันตามเวอร์ชัน) เลือกโมเดลฐาน SDXL Base 1.0 "
                        "ถ้างานนี้สอนที่บ้าน (LOCAL=1) หรือ FLUX.1 dev ถ้าสอนบน fal.ai"
                    ),
                    "ใส่รูปชุดเดียวกับที่ส่งให้ระบบ (ดูรายชื่อในโฟลเดอร์ต้นฉบับด้านบน)",
                    (
                        "ใส่คำบรรยายของแต่ละรูปตามใน lora.txt ขึ้นต้นด้วย {WORD} "
                        "คำบรรยายบอกแค่ฉากรอบ ๆ ไม่บอกตัวสิ่งของ คำเรียกจึงจำตัวสิ่งของไป"
                    ),
                    (
                        "ตั้งคำเรียก (trigger word) เป็น {WORD} แล้วตั้งค่าตามตารางด้านบน "
                        "(ค่าเริ่มต้นที่บ้าน: 1200 รอบ, rank 16, learning rate 0.0002, ขนาด 768)"
                    ),
                    (
                        "เมื่อเสร็จ วาดด้วยคำบรรยายแบบเดียวกับ test.jpg เช่น "
                        "'{WORD} on a sandy beach at sunset' แล้วเทียบกับ test.jpg"
                    ),
                ],
            ),
            (
                "kohya_ss (โปรแกรมสอน LoRA แบบมีหน้าจอ ฟรี ใช้การ์ดจอ NVIDIA บน Windows หรือ Linux)",
                [
                    (
                        "ทำโฟลเดอร์รูปชื่อ 1_{WORD} วางรูปทุกรูป และไฟล์ .txt ชื่อเดียวกับรูปที่มีคำบรรยาย "
                        "(คัดลอกจาก lora.txt)"
                    ),
                    "แท็บ LoRA: เลือกโมเดล stabilityai/stable-diffusion-xl-base-1.0 และติ๊ก SDXL",
                    (
                        "ตั้ง Network Rank และ Network Alpha = 16, Optimizer = AdamW8bit, "
                        "Learning rate = 0.0002, LR scheduler = cosine, Max train steps = 1200, "
                        "Resolution = 768,768 และเปิด Enable buckets (หรือใช้ค่าตามตารางด้านบน)"
                    ),
                    (
                        "การ์ดจอ 6-8 GB: เปิด Cache latents, Cache text encoder outputs, "
                        "Gradient checkpointing และ fp8 base และสอนเฉพาะ UNet"
                    ),
                    "กด Start training แล้วเอาไฟล์ .safetensors ที่ได้ไปใช้ใน Draw Things หรือ ComfyUI",
                ],
            ),
        ],
        "cli": (
            "# ที่ระบบใช้ (kohya-ss sd-scripts, งานที่สอนที่บ้าน): data/1_{WORD}/ มีรูปและ .txt\n"
            "accelerate launch sdxl_train_network.py \\\n"
            "  --pretrained_model_name_or_path stabilityai/stable-diffusion-xl-base-1.0 \\\n"
            "  --train_data_dir data --caption_extension .txt \\\n"
            "  --resolution 768,768 --enable_bucket --min_bucket_reso 512 --max_bucket_reso 1280 \\\n"
            "  --network_module networks.lora --network_dim 16 --network_alpha 16 --network_train_unet_only \\\n"
            "  --cache_latents --cache_text_encoder_outputs --fp8_base --gradient_checkpointing --sdpa \\\n"
            "  --mixed_precision fp16 --save_precision fp16 --no_half_vae \\\n"
            "  --optimizer_type AdamW8bit --learning_rate 2e-4 --lr_scheduler cosine \\\n"
            "  --max_train_steps 1200 --train_batch_size 1 \\\n"
            "  --output_dir out --output_name {NAME} --save_model_as safetensors"
        ),
        "hard": "การสอนเป็นงานของ AI ทั้งหมด ทำมือไม่ได้ แต่ทำเองได้ครบด้วย Draw Things บน Mac (ช้ากว่า) "
        "หรือ kohya_ss บนเครื่องที่มีการ์ดจอ NVIDIA ส่วนที่ต้องใช้ฝีมือคือเลือกรูป: "
        "หลายมุม หลายแสง หลายพื้นหลัง 10-20 รูป",
        "check": "วาดจาก LoRA ของคุณกับของงานนี้ด้วยคำบรรยายและ seed เดียวกัน แล้วเทียบกับ test.jpg: "
        "ถ้าตัวสิ่งของไม่เหมือน ให้เพิ่มรอบหรือเพิ่มรูป ถ้าพื้นหลังของรูปต้นฉบับติดมาด้วย "
        "ให้ลดรอบหรือใช้รูปที่หลากหลายขึ้น ถ้าบางฉากไม่มีตัวสิ่งของเลย (มักเป็นฉากกว้าง) "
        "ลองตั้ง STRENGTH ตอนวาดให้สูงขึ้น หรือเปลี่ยน seed",
    },
    "sketch": {
        "title": "เปลี่ยนภาพร่างเป็นรูปเสร็จ โดยเก็บเส้นเดิมไว้",
        "what": "อ่านเส้นของภาพร่าง แล้วให้ AI (SDXL + T2I-Adapter) วาดรูปเสร็จตามคำบรรยายโดยยึดเส้นนั้น "
        "FOLLOW={FOLLOW} ความแรงที่ยึดเส้น {STRENGTH}",
        "defaults": {"FOLLOW": "loose", "STRENGTH": "0.6", "COUNT": "2"},
        "keys": {
            "PROMPT": "คำบรรยายของรูปเสร็จ",
            "FOLLOW": "loose = ยึดเส้นหลวม ๆ / strict = ยึดเส้นเคร่ง",
            "STRENGTH": "ยึดเส้นแรงแค่ไหน",
            "COUNT": "จำนวนรูป",
            "SEED": "เลขตั้งต้น",
            "LORA": "ใช้ LoRA ที่สอนที่บ้านด้วย prod lora",
            "LORA_STRENGTH": "LoRA แรงแค่ไหน (0.3-1.5, ค่าเริ่มต้น 1)",
        },
        "when": {
            "LORA": "งานนี้ใช้ LoRA `{LORA}` (SDXL) ด้วย ถ้าทำใน Draw Things ให้นำเข้าไฟล์ "
            "~/art/loras/{LORA}/lora.safetensors ตั้งน้ำหนักตาม LORA_STRENGTH (ค่าเริ่มต้น 1) "
            "และใส่คำเรียกของ LoRA ในคำบรรยาย",
        },
        "apps": [
            (
                DRAW_THINGS,
                [
                    "เลือกโมเดล SDXL แล้วเปิด Control เลือกแบบ Lineart หรือ Sketch (T2I-Adapter หรือ ControlNet)",
                    "ใส่ภาพร่างเป็นภาพควบคุม ตั้งน้ำหนักใกล้ {STRENGTH} แล้วใส่คำบรรยาย",
                ],
            ),
            (
                "ลงสีเองใน Pixelmator Pro หรือ Procreate",
                [
                    "ทำเส้นให้สะอาดก่อน (ดูคู่มือ lineart) วางเส้นเป็น layer บนสุดตั้ง blend เป็น Multiply",
                    "ลงสีพื้นใน layer ข้างล่าง แล้วเพิ่มแสงเงาทีละ layer โดยดูรูปของงานนี้เป็นตัวอย่าง",
                ],
            ),
        ],
        "cli": "",
        "hard": "การวาดรายละเอียดตามคำบรรยายเป็นงานของ AI ทำมือคือลงสีเอง",
        "check": "วางรูปของคุณกับของงานนี้คู่กัน",
    },
    "lineart": {
        "title": "ทำเส้นขาวดำที่สะอาดจากภาพร่างหรือรูป",
        "what": "ทำภาพให้เป็นเส้นดำบนพื้นขาว เอาเงาและรอยกระดาษออก (LINES={LINES}) พร้อมสำเนาพื้นใส",
        "defaults": {"LINES": "fine"},
        "keys": {
            "LINES": "fine = เส้นบาง / bold = เส้นหนา",
            "KIND": "scan = สแกน / photo = รูปถ่าย",
        },
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "เปิดรูปภาพร่าง แท็บ Adjust > Black & White",
                    "ใช้ Levels ดึงจุดขาวเข้ามาจนกระดาษขาวสนิท และดึงจุดดำจนเส้นดำชัด",
                    "ถ้าอยากได้เส้นหนา (bold): ทำสำเนา layer เส้น แล้วตั้ง blend เป็น Multiply เส้นจะเข้มและหนาขึ้น",
                    "ทำพื้นใส: ใช้เครื่องมือ Color Selection คลิกที่สีขาว แล้วกด Delete จากนั้น Export เป็น PNG",
                ],
            ),
        ],
        "cli": "magick sketch.jpg -colorspace Gray -level 25%,75% -threshold 60% lines.png",
        "hard": "การแยกเส้นจากรูปถ่ายที่ไม่ใช่ภาพร่าง (KIND=photo) ใช้ AI ส่วนภาพสแกนทำมือได้ใกล้มาก",
        "check": "ซูมดูเส้นบางและมุมกระดาษในสองไฟล์",
    },
    "fetch": {
        "title": "เก็บหน้าการ์ตูนบนเว็บลงโปรเจกต์ โดยกดหน้าถัดไปให้เอง",
        "what": "เปิดหน้าแรกที่ให้มา เก็บรูปการ์ตูนทีละหน้าเป็น 0001.jpg ... แล้วตามลิงก์หน้าถัดไปจนหมด "
        "(สูงสุด {MAX} หน้า รอ {DELAY} วินาทีต่อหน้า ทำตาม robots.txt ของเว็บ)",
        "defaults": {"MAX": "300", "DELAY": "2"},
        "keys": {
            "MAX": "จำนวนหน้าสูงสุดในรอบนี้",
            "DELAY": "วินาทีที่รอระหว่างหน้า",
            "MATCH": "เลือกเฉพาะรูปที่ที่อยู่มีคำนี้ (เมื่อมันเลือกรูปผิด)",
            "NEXT": "คำบนปุ่มหน้าถัดไป (เมื่อเว็บใช้คำแปลก)",
        },
        "apps": [
            (
                "Safari",
                [
                    "เปิดหน้าแรกของตอน คลิกขวาที่รูปการ์ตูน เลือก Save Image As... ตั้งชื่อ 001",
                    "กดปุ่ม Next ของเว็บ แล้วทำซ้ำ ตั้งชื่อ 002, 003 ... ในโฟลเดอร์เดียวกัน",
                    "prod push <project> ~/Downloads/<folder>/*",
                ],
            ),
        ],
        "cli": "prod fetch book https://example.com/comic/page-1 MAX=50",
        "hard": "ไม่ยาก แต่หลายร้อยหน้ากินเวลามากถ้าทำมือ",
        "check": "ดู fetch.txt ว่าทุกหน้าได้รูปการ์ตูนจริง ไม่ใช่โลโก้ (ถ้าผิดใช้ MATCH=) "
        "ใช้กับการ์ตูนที่อ่านและเก็บไว้ได้ (เว็บของผู้เขียนเอง หรือที่ซื้อมา) เพื่ออ่านเองเท่านั้น",
    },
    "manga": {
        "title": "แปลการ์ตูนหรือมังงะเป็นภาษาไทยลงในช่องคำพูด",
        "what": "อ่านข้อความทุกช่องในหน้า แปลเป็นไทยทีละหน้า ลบตัวอักษรเดิม แล้ววางคำไทยลงในช่องคำพูด "
        "(ภาษาต้นฉบับ {FROM}) ได้ไฟล์ .cbz และหน้า reader.html",
        "defaults": {"FROM": "auto", "SFX": "0"},
        "keys": {
            "FROM": "ภาษาในหน้า: ja, en, zh, ko หรือ auto",
            "SFX": "1 = แปลเสียงประกอบที่วาดบนภาพด้วย",
            "FONT": "sarabun = อ่านง่าย / mali = กลมแบบการ์ตูน / itim = ลายมือ แคบ / kanit หรือไฟล์ .ttf ที่ push มา",
            "MINSIZE": "ขนาดตัวอักษรเล็กสุด (พิกเซล)",
            "VL": "โมเดลอ่านภาพ 2b / 4b / 8b",
            "LLM": "qwen = แปลภาษาอังกฤษด้วย Qwen แทน Typhoon",
        },
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "เปิดหน้าการ์ตูน ใช้ Repair (หรือแปรงสีขาว) ลบตัวอักษรเดิมในช่องคำพูด",
                    "ใช้เครื่องมือ Type คลิกในช่องคำพูด พิมพ์คำแปล ตั้งฟอนต์ไทย (เช่น Sarabun SemiBold) จัดกึ่งกลาง",
                    "ปรับขนาดตัวอักษรให้พอดีช่อง ถ้าข้อความอยู่บนภาพ ใส่ Stroke สีขาวที่ตัวอักษร",
                    "Export ทุกหน้าเป็น JPEG แล้วบีบรวมเป็น .zip เปลี่ยนนามสกุลเป็น .cbz",
                ],
            ),
        ],
        "cli": "zip -0 book_th.cbz *_th.jpg",
        "hard": "การอ่านตัวอักษรญี่ปุ่นแนวตั้งและการแปลให้เป็นธรรมชาติใช้ AI ส่วนการวางตัวอักษรทำมือได้ดีกว่า",
        "check": "เปิด reader.html ดูทุกหน้าว่าไม่มีช่องที่ลืมแปล หรือคำไทยล้นช่อง แก้ใน manga.txt",
    },
    "vector": {
        "title": "เปลี่ยนโลโก้หรือภาพวาดเป็นไฟล์เวกเตอร์",
        "what": "ลากเส้นรอบรูป (VTracer) ให้เป็นไฟล์เวกเตอร์ .svg, .pdf และ .eps ที่ขยายได้ไม่แตก "
        "ใช้ {COLORS} สี มีภาพเทียบ รูป | เวกเตอร์",
        "defaults": {"COLORS": "auto"},
        "keys": {
            "MODE": "color = หลายสี / bw = ขาวดำ",
            "COLORS": "จำนวนสี",
            "BG": "เก็บหรือทิ้งพื้นหลัง",
            "DETAIL": "เก็บรายละเอียดมากแค่ไหน",
        },
        "apps": [
            (
                "Inkscape (ฟรี)",
                [
                    "File > Import รูปเข้ามา แล้วเลือกรูป",
                    (
                        "Path > Trace Bitmap เลือก Multiple scans > Colors แล้วตั้ง Scans = {COLORS} "
                        "(ขาวดำ: เลือก Single scan > Brightness cutoff)"
                    ),
                    "กด Apply แล้วลบรูปเดิมออก จากนั้น File > Save As เป็น .svg หรือ .pdf",
                ],
            ),
            (
                "วาดเองด้วยปากกา",
                [
                    (
                        "ใน Inkscape หรือ Affinity Designer วางรูปเป็นพื้นหลัง แล้ววาดทับด้วย Pen tool "
                        "ได้เส้นที่สะอาดที่สุด เหมาะกับโลโก้"
                    ),
                ],
            ),
        ],
        "cli": "# ตัวเดียวกับระบบ\ncargo install vtracer && vtracer --input logo.png --output logo.svg --colormode color",
        "hard": "ไม่มี การลากเส้นเป็นวิธีคำนวณธรรมดา ไม่ใช่ AI",
        "check": "เปิดสองไฟล์ .svg แล้วซูมดูโค้งและมุม",
    },
    "mockup": {
        "title": "ภาพดีไซน์บนเสื้อ แก้ว กรอบรูป หรือจอมือถือ",
        "what": "วางดีไซน์ลงบนรูปสินค้า (เสื้อ ถุงผ้า แก้ว กรอบ ผ้าใบ จอมือถือ) ให้ตามรูปทรงและแสงของสินค้า "
        "ตัวดีไซน์ใช้พิกเซลเดิม",
        "keys": {
            "ON": "สินค้าที่วาง",
            "FIT": "cover = เต็มพื้นที่ / contain = ทั้งดีไซน์อยู่ในพื้นที่",
            "SIZE": "ขนาดดีไซน์",
            "WHITE": "เก็บหรือทิ้งพื้นขาวของดีไซน์",
        },
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "เปิดรูปสินค้า แล้ววางดีไซน์เป็น layer ด้านบน",
                    "ใช้โหมด Transform ของ layer แบบ Distort หรือ Perspective ดึงมุมทั้งสี่ให้ตรงกับพื้นที่บนสินค้า",
                    "ตั้ง blend mode ของดีไซน์เป็น Multiply ให้รอยยับและเงาของผ้าโผล่ผ่านดีไซน์",
                    "สินค้าโค้ง (แก้ว): ใช้เครื่องมือ Warp ดัดดีไซน์ให้โค้งตาม",
                    "ถ้าพื้นขาวของดีไซน์ไม่อยากเห็น (WHITE=drop) ลบพื้นขาวออกก่อน",
                ],
            ),
            (
                "Canva หรือ Photoshop",
                ["ใช้เทมเพลต mockup แบบ smart object วางดีไซน์แทนได้เลย"],
            ),
        ],
        "cli": "",
        "hard": "ไม่มี ทุกขั้นทำมือได้",
        "check": "เทียบกับภาพของงานนี้ ดูว่าเงาผ้าและมุมเอียงใกล้กันไหม",
    },
    "layout": {
        "title": "จัดหน้าโปสเตอร์ โพสต์ แบนเนอร์ หรือ carousel",
        "what": "จัดรูปกับข้อความไทย (ชื่อ คำรอง ราคา ปุ่ม) ตามชุดแบรนด์ ขนาด {SIZE} แบบ {STYLE}",
        "defaults": {"SIZE": "post", "STYLE": "overlay"},
        "keys": {
            "TITLE": "หัวข้อ",
            "SUB": "คำรอง",
            "PRICE": "ราคา",
            "CTA": "ข้อความปุ่ม",
            "SIZE": "ขนาด (post, story, A4 ...)",
            "STYLE": "overlay = ข้อความทับรูป / split = แบ่งครึ่ง / frame = มีกรอบ",
            "CAROUSEL": "1 = ทำหลายหน้าต่อกัน",
        },
        "apps": [
            (
                "Pixelmator Pro",
                [
                    "File > New เลือกขนาด (โพสต์ 1080x1080, สตอรี่ 1080x1920)",
                    "วางรูปเต็มพื้น แล้วใส่ข้อความ: หัวข้อตัวใหญ่สุด คำรองเล็กลง ราคาและปุ่มเด่นด้วยสีหลักของแบรนด์",
                    "แบบ overlay: ใส่แถบสีหรือไล่สีโปร่งใสใต้ข้อความให้อ่านง่าย",
                    "ใช้ฟอนต์และสีเดียวกับชุดแบรนด์ (prod brand) แล้ว Export",
                ],
            ),
            ("Canva หรือ Keynote", ["เลือกเทมเพลตขนาดเดียวกัน แล้วใส่รูปและข้อความเดียวกัน"]),
        ],
        "cli": "",
        "hard": "ไม่มี ทุกขั้นทำมือได้",
        "check": "วางคู่กันแล้วดูลำดับความสำคัญ: ตาไปที่หัวข้อก่อนเหมือนกันไหม",
    },
    "print": {
        "title": "ไฟล์ส่งโรงพิมพ์",
        "what": "ทำ PDF และ TIFF แบบ CMYK ขนาด {SIZE} มีขอบเผื่อตัด (bleed) {BLEED} มม. "
        "เส้นตัด และภาพ proof ข้อมูลที่ต้องบอกโรงพิมพ์อยู่ใน print.txt",
        "defaults": {"SIZE": "A4", "BLEED": "3", "DPI": "300", "PAPER": "coated"},
        "keys": {
            "SIZE": "ขนาดงานพิมพ์",
            "BLEED": "ขอบเผื่อตัด (มม.)",
            "DPI": "ความละเอียด",
            "PAPER": "coated = กระดาษเคลือบ / uncoated = ไม่เคลือบ",
            "MARKS": "0 = ไม่ใส่เส้นตัด",
            "FIT": "วางรูปให้เต็มหรือให้ครบ",
        },
        "apps": [
            (
                "Pixelmator Pro (เตรียมภาพ)",
                [
                    "Image > Image Size ตั้งขนาดเป็น {SIZE} บวกขอบ {BLEED} มม. ทุกด้าน ที่ {DPI} DPI",
                    "ขยายพื้นหลังให้เต็มถึงขอบที่เผื่อ และเก็บข้อความให้ห่างขอบตัดอย่างน้อย 3-5 มม.",
                    "Export เป็น TIFF แล้วดูในตัวเลือกสีว่าเลือก CMYK ได้หรือไม่",
                ],
            ),
            (
                "Scribus (ฟรี ทำ PDF ส่งโรงพิมพ์)",
                [
                    "File > New ขนาด {SIZE} ตั้ง Bleeds = {BLEED} มม. ทุกด้าน",
                    "วางภาพให้ล้นออกไปถึงเส้น bleed",
                    "File > Export > Save as PDF แท็บ Pre-Press: ติ๊ก Crop Marks และ Use Document Bleeds",
                    (
                        "แท็บ Color: Output Intended For = Printer แล้วเลือกโปรไฟล์ CMYK "
                        "(กระดาษเคลือบใช้ Coated FOGRA39)"
                    ),
                ],
            ),
        ],
        "cli": "# เปลี่ยนเป็น CMYK แบบง่าย (ระบบจริงใช้โปรไฟล์สีตามกระดาษ)\n"
        "magick in.png -profile sRGB.icc -profile CoatedFOGRA39.icc -density {DPI} out_cmyk.tif",
        "hard": "ไม่มี แต่การแปลงสีให้ตรงกระดาษต้องใช้โปรไฟล์สีที่ถูกตัว",
        "check": "เปิด *_proof.jpg ของงานนี้ ดูกรอบตัดและพื้นที่ปลอดภัย แล้วเทียบกับไฟล์ของคุณ",
    },
    "animate": {
        "title": "แอนิเมชัน 2D จากภาพวาดที่เรียงเลข",
        "what": "เรียงภาพวาดตามเลขเป็นวิดีโอ {FPS} fps เติมภาพระหว่างกลางด้วย AI {TWEEN} เท่า "
        "แล้วทำ MP4, GIF และ sprite sheet (.png + .json) สำหรับเกม",
        "defaults": {"FPS": "12", "TWEEN": "1"},
        "keys": {
            "FPS": "จำนวนภาพต่อวินาที",
            "TWEEN": "เติมภาพระหว่างกลางกี่เท่า (1 = ไม่เติม)",
            "LOOP": "1 = วน / 0 = ไม่วน / pingpong = เล่นไปแล้วกลับ",
            "BG": "สีพื้นหลัง",
            "WIDTH": "ความกว้างของไฟล์ที่ได้",
        },
        "apps": [
            (
                "Procreate (iPad)",
                [
                    "Canvas > Animation Assist แล้ววาดแต่ละเฟรมเป็น layer ตั้ง Frames per second = {FPS}",
                    "Share > Animated MP4 หรือ Animated GIF",
                ],
            ),
            (
                "Krita (ฟรี)",
                [
                    "File > Import Animation Frames เลือกภาพที่เรียงเลข",
                    "ตั้ง Frame rate = {FPS} ในแผง Animation แล้ว File > Render Animation",
                ],
            ),
            (
                "Final Cut Pro",
                [
                    (
                        "นำเข้าภาพทั้งหมด เลือกแล้วตั้งความยาวต่อภาพเป็น 1 เฟรม (Ctrl-D แล้วพิมพ์ 1) "
                        "ใน project ที่ {FPS} fps"
                    ),
                ],
            ),
        ],
        "cli": 'ffmpeg -framerate {FPS} -pattern_type glob -i "frames/*.png" -pix_fmt yuv420p anim.mp4\n'
        "# sprite sheet\nmagick montage frames/*.png -tile 8x -geometry +0+0 -background none sprites.png",
        "hard": "การวาดภาพระหว่างกลาง (TWEEN) ใช้ AI ทำมือคือวาดภาพระหว่างกลางเอง (in-between)",
        "check": "เล่นสองไฟล์คู่กัน ดูความลื่นและจังหวะ",
    },
    "motion": {
        "title": "ทำให้รูปนิ่งเคลื่อนไหว",
        "what": "แบบปกติ: AI เดาความลึกของภาพ แล้วกล้องเคลื่อนผ่านภาพแบบ 3D ({MOVE}) ยาว {SECONDS} วินาที "
        "/ AI=1: ให้ AI ทำให้สิ่งในภาพขยับตามคำบรรยาย",
        "defaults": {"MOVE": "push", "SECONDS": "6", "FPS": "30"},
        "keys": {
            "MOVE": "การเคลื่อนกล้อง (push = ซูมเข้า, left, orbit ...)",
            "SECONDS": "ความยาว",
            "STRENGTH": "เคลื่อนแรงแค่ไหน",
            "ASPECT": "สัดส่วน",
            "LOOP": "1 = วนกลับจุดเดิม",
            "AI": "1 = ให้สิ่งในภาพขยับ (Wan VACE)",
            "PROMPT": "คำบรรยายการเคลื่อนไหว (AI=1)",
        },
        "apps": [
            (
                "Pixelmator Pro + Final Cut Pro (ภาพลึกแบบ 2.5D)",
                [
                    "ใน Pixelmator Pro: Select > Select Subject แล้ว Copy เป็น layer ใหม่ (ชั้นหน้า)",
                    "ที่ชั้นหลัง ลบตัวแบบออกด้วย Repair Tool ให้พื้นเต็ม แล้ว Export ทั้งสองชั้นเป็น PNG",
                    "ใน Final Cut Pro วางชั้นหลังไว้ล่าง ชั้นหน้าไว้บน",
                    (
                        "ใส่ keyframe ที่ Scale และ Position ให้ชั้นหน้าขยับมากกว่าชั้นหลัง ภาพจะดูลึก (parallax) "
                        "ยาว {SECONDS} วินาที"
                    ),
                ],
            ),
            (
                "Blender",
                [
                    "นำรูปเข้าเป็นระนาบ (Import Images as Planes) แล้วใส่ Displace modifier ที่ใช้ภาพความลึก",
                    "ขยับกล้องช้า ๆ แล้ว Render Animation",
                ],
            ),
        ],
        "cli": "# ซูมเข้าแบบ 2D ธรรมดา ไว้เทียบกับแบบ 3D ของระบบ\n"
        "ffmpeg -i pic.jpg -vf \"zoompan=z='min(zoom+0.0015,1.2)':d={SECONDS}*{FPS}:s=1920x1080:fps={FPS}\" "
        "-pix_fmt yuv420p push.mp4",
        "hard": "การเดาความลึกและเติมส่วนที่ถูกบังใช้ AI ทำมือได้ใกล้ ๆ ด้วยการแยกชั้นเอง",
        "check": "เล่นสองไฟล์คู่กัน ดูว่าชั้นหน้าและหลังขยับต่างกันพอ ๆ กันไหม",
    },
    "model3d": {
        "title": "โมเดล 3D จากรูปเดียว",
        "what": "ตัดพื้นหลัง แล้วให้ AI (TripoSR) เดารูปทรง 3D ของสิ่งของจากรูปเดียว "
        "ได้ .glb, .usdz, .stl (สำหรับพิมพ์ 3D) และวิดีโอหมุนรอบ ด้านหลังเป็นการเดา เว้นแต่ใส่รูปด้านอื่นด้วย (<ชื่อ>_back.png, _left, _right, _top) "
        "รูปทรง สี ผิวนูน ความด้าน และความเป็นโลหะแยกเป็นไฟล์ในโฟลเดอร์ <ชื่อ>_parts แก้ไฟล์เดียวแล้วส่งโฟลเดอร์กลับมารันใหม่ได้",
        "defaults": {"TEXTURE": "2048", "DETAIL": "256"},
        "keys": {
            "TEXTURE": "ขนาดลายผิว",
            "DETAIL": "ความละเอียดของรูปทรง",
            "SMOOTH": "0-1 รีดผิวขรุขระให้เรียบ (ค่าตั้งต้น 0.5; hunyuan 0)",
            "TILT": "auto = ตั้งของที่ถ่ายจากมุมสูงให้ตรง หรือใส่องศาเอง",
            "RELIEF": "0-1 ผิวนูนจากลายในรูป (ช่วยได้น้อย)",
            "DELIGHT": "0-1 ลดแสงเงาที่ติดมากับรูป",
            "ROUGH": "0-1 ความด้านของผิว",
            "METAL": "0-1 ความเป็นโลหะ; กำหนดเฉพาะบางสีได้ใน <ชื่อ>_material.txt เช่น #c8a860: metal 1, rough 0.25",
            "COAT": "0-1 ชั้นเคลือบเงา",
            "FILL": "สิ่งของกินพื้นที่ภาพกี่ส่วน",
            "CUTOUT": "1 = ตัดพื้นหลังก่อน",
            "ENGINE": "hunyuan = รูปทรงเรียบและเป็นรูปกว่า (Hunyuan3D-2mini) สีจากรูปเดิม "
            "ห้ามใช้งานในยุโรป อังกฤษ และเกาหลีใต้",
            "FACES": "จำนวนหน้าสูงสุดของโมเดล",
            "LIGHT": "real = วิดีโอและภาพตัวอย่างมีแสงเงาจริง สีตรง (ช้ากว่านิดหน่อย) / studio = แบบเรียบ เร็ว",
        },
        "apps": [
            (
                "Reality Composer บน iPhone (Object Capture)",
                [
                    "ถ่ายรอบสิ่งของจริงหลายสิบรูป แอปจะสร้างโมเดล 3D ที่ด้านหลังเป็นของจริง ไม่ใช่การเดา",
                ],
            ),
            (
                "Blender (ปั้นเอง)",
                [
                    "File > Import > glTF เปิด .glb ของงานนี้เป็นจุดเริ่ม",
                    "แก้รูปทรงใน Sculpt Mode แล้วปรับลายผิวใน Texture Paint",
                    "หรือปั้นใหม่: วางรูปเป็นภาพอ้างอิง (Add > Image > Reference) แล้วขึ้นรูปตาม",
                ],
            ),
        ],
        "cli": "",
        "hard": "การเดารูปทรง 3D จากรูปเดียวเป็นงานของ AI ทำมือคือปั้นเองหรือถ่ายหลายมุม",
        "check": "เปิด .usdz ด้วย Quick Look (กด Space) หมุนดูเทียบกับวิดีโอหมุนรอบ",
    },
    "rig": {
        "title": "ใส่กระดูกให้โมเดล 3D แล้วทำให้ขยับเป็นวงวน",
        "what": "ให้ AI (UniRig) วางโครงกระดูกให้เข้ากับรูปร่างโมเดล (สัตว์ ของเล่น ตัวละคร ต้นไม้ สิ่งของ) "
        "และคิดว่ากระดูกแต่ละท่อนขยับผิวส่วนไหนเท่าไร จากนั้น Blender ขยับกระดูกเองเป็นท่า {MOVE} "
        "ยาว {SECONDS} วินาที วนได้ไม่สะดุด ได้ไฟล์ .glb และ .fbx ที่มีกระดูกและท่าขยับ กับวิดีโอตัวอย่าง",
        "defaults": {
            "MOVE": "idle",
            "SECONDS": "4",
            "STRENGTH": "1",
            "SEED": "12345",
            "SIZE": "720",
            "LIGHT": "real",
        },
        "keys": {
            "MOVE": "ท่าขยับ: idle = หายใจและโยกช้า ๆ / wiggle = ขยับคึกคัก หูหางแกว่ง / hop = กระโดดอยู่กับที่ "
            "/ walk = เดินอยู่กับที่ / run = วิ่งอยู่กับที่ (walk และ run ต้องมีขาสองหรือสี่ขา) "
            "(ใส่หลายท่าคั่นด้วย , ได้คลิปละท่า)",
            "FACE": "ถ้าโมเดลหันหลังให้กล้อง หรือเดินถอยหลัง ใส่ back ให้หมุนกลับ (left หรือ right หมุนหนึ่งในสี่รอบ)",
            "SECONDS": "ความยาวของแต่ละคลิป (2-12 วินาที) ทุกคลิปวนได้",
            "STRENGTH": "กระดูกแกว่งกว้างแค่ไหน (0.3-2)",
            "SEED": "เลขตั้งต้น เปลี่ยนเลขได้โครงกระดูกแบบใหม่ เมื่อแบบเดิมวางผิด",
            "SIZE": "ขนาดวิดีโอตัวอย่างเป็นพิกเซล (256-1080)",
            "LIGHT": "real = วิดีโอมีแสงเงาจริง (ช้ากว่านิดเดียว) / studio = แบบเรียบ เร็ว",
        },
        "apps": [
            (
                "Blender (ฟรี) ใช้กระดูกที่ระบบทำให้",
                [
                    "File > Import > glTF 2.0 แล้วเลือกไฟล์ <ชื่อ>_rig.glb (มีกระดูกแล้ว แต่ยังไม่ขยับ)",
                    "เลือกโครงกระดูก (Armature) แล้วเข้า Pose Mode (Ctrl-Tab)",
                    "เฟรม 1: เลือกกระดูกทั้งหมด (A) แล้วกด I > Rotation เพื่อจำท่าเริ่ม",
                    (
                        "ไปกลางคลิป หมุนกระดูก (R) ให้ปลาย เช่นหางหรือหู แกว่งมากกว่าโคน "
                        "แล้วกด I อีกครั้ง ท่าที่ระบบใช้แกว่งราว 6 องศา (idle) 16 องศา (wiggle) "
                        "หรือ 8 องศา (hop) คูณ STRENGTH={STRENGTH}"
                    ),
                    (
                        "คัดลอกคีย์ของเฟรม 1 ไปวางที่เฟรมสุดท้าย (ที่ 24 เฟรมต่อวินาที {SECONDS} วินาที) "
                        "คลิปจะวนได้ไม่สะดุด"
                    ),
                    (
                        "อยากให้ขยับเป็นคลื่นแบบระบบ: ใน Dope Sheet เลื่อนคีย์ของกระดูกที่อยู่ลึกลงไป "
                        "ให้ช้ากว่ากระดูกแม่เล็กน้อย ท่า hop ให้ยกกระดูกราก (root) ขึ้นลงด้วย"
                    ),
                    "File > Export > glTF 2.0 (.glb) หรือ FBX ติ๊กให้ส่งออกท่าขยับ (Animation) ด้วย",
                ],
            ),
            (
                "Blender (ฟรี) ทำท่าเดินเอง",
                [
                    "นำเข้า <ชื่อ>_rig.glb เข้า Pose Mode แล้วหาขาแต่ละขา (กระดูกที่ปลายแตะพื้น)",
                    (
                        "เฟรม 1: เหวี่ยงกระดูกสะโพกขาซ้ายไปหน้า ขาขวาไปหลัง (ราว 24 องศาสำหรับเดิน "
                        "38 องศาสำหรับวิ่ง) กด I > Rotation"
                    ),
                    "กลางรอบก้าว: สลับข้าง และงอเข่าของขาที่กำลังยกไปหน้า แล้วกด I",
                    (
                        "สี่ขา: ขยับทีละขาตามลำดับ หลังซ้าย หน้าซ้าย หลังขวา หน้าขวา ห่างกันหนึ่งในสี่รอบ "
                        "ถ้าวิ่งให้ขาทแยงคู่กันขยับพร้อมกัน"
                    ),
                    "ยกกระดูกราก (root) ขึ้นลงเล็กน้อยสองครั้งต่อรอบก้าว แล้วคัดลอกเฟรม 1 ไปเฟรมสุดท้ายให้วน",
                ],
            ),
            (
                "Blender (ฟรี) ใส่กระดูกเองทั้งหมด",
                [
                    "นำเข้าโมเดลต้นฉบับ แล้ว Add > Armature วางกระดูกเองทีละท่อนใน Edit Mode (E = ต่อกระดูกท่อนใหม่)",
                    "เลือกโมเดลก่อน แล้ว Shift เลือกกระดูก กด Ctrl-P > With Automatic Weights",
                    "เข้า Weight Paint ตรวจและระบายแก้จุดที่ขยับผิด แล้วทำท่าตามวิธีที่ 1",
                    "ถ้าเป็นคนหรือสัตว์สี่ขา ใช้ Rigify (add-on ที่มากับ Blender) จะได้โครงกระดูกสำเร็จรูป",
                ],
            ),
            (
                "Mixamo (เว็บ ฟรี ต้องมีบัญชี Adobe เฉพาะรูปร่างคน)",
                [
                    "อัปโหลดโมเดลเป็น .fbx หรือ .obj แล้ววางจุดคาง ข้อมือ ข้อศอก เข่า และเป้า ตามที่เว็บบอก",
                    "เลือกท่าจากคลังท่า (เดิน วิ่ง เต้น) แล้วดาวน์โหลดเป็น .fbx",
                    "ใช้กับสัตว์ ของเล่น หรือสิ่งของไม่ได้ อันนี้ระบบทำได้แต่ Mixamo ทำไม่ได้",
                ],
            ),
        ],
        "cli": (
            "# ที่ระบบใช้: UniRig (ในโฟลเดอร์ของมัน) วางกระดูก คิดน้ำหนักผิว แล้วรวมกับโมเดลเดิม\n"
            "bash launch/inference/generate_skeleton.sh --input model.glb --output skeleton.fbx --seed {SEED}\n"
            "bash launch/inference/generate_skin.sh --input skeleton.fbx --output skin.fbx\n"
            "bash launch/inference/merge.sh --source skin.fbx --target model.glb --output rigged.glb\n"
            "# แล้ว Blender ทำท่า ส่งออก .glb .fbx และภาพตัวอย่าง (ทีละท่า: idle, wiggle, hop, walk หรือ run)\n"
            "# +Y = ด้านหน้าของโมเดลจาก prod model3d (ไฟล์ glTF อื่นใช้ -Y)\n"
            "blender -b --factory-startup -P prod_rig_blend.py -- "
            "rigged.glb out/model_<ท่า> <ท่า> {SECONDS} {STRENGTH} {SIZE} 1 +Y"
        ),
        "hard": "การวางกระดูกและคิดน้ำหนักผิวให้เข้ากับรูปร่างอะไรก็ได้เป็นงานของ AI "
        "ทำเองได้ใน Blender แต่ใช้เวลานานกว่ามาก ส่วนท่าขยับ (รวมถึงเดินและวิ่ง) ทำมือได้หมด "
        "ระบบแค่หาขาแขนหางจากรูปร่างโครงกระดูกให้เอง ท่าแสดงอารมณ์ระบบไม่ได้ทำ ต้องจัดท่าเองใน Blender",
        "check": "ดู <ชื่อ>_bones.jpg ก่อนว่ากระดูกวางถูกไหม (ถ้าผิด สั่งใหม่ด้วย SEED เลขอื่น) "
        "แล้วเปิดวิดีโอ .mp4 ของงานนี้คู่กับของคุณ ดูว่าส่วนที่แกว่ง ความกว้าง และจังหวะใกล้กันไหม "
        "และคลิปวนกลับมาที่ท่าเริ่มโดยไม่กระตุก ท่าเดินให้ดู rig.txt ว่าระบบเจอขากี่ขา "
        "และในวิดีโอขาก้าวไปทางที่หน้าหันไป",
    },
    # ---------------------------------------------------------------- raw jobs
    "blend": {
        "title": "เรนเดอร์ฉาก Blender",
        "what": "เปิดฉาก .blend บน WSL แล้วเรนเดอร์ด้วยการ์ดจอตามค่าของฉากเอง "
        "(FRAMES, SAMPLES, RES ถ้าตั้งไว้) ถ้าหลายเฟรมจะทำเป็นวิดีโอ .mp4 ให้ด้วย",
        "keys": {
            "FRAMES": "เฟรมที่เรนเดอร์ (all = ทั้งฉาก)",
            "SAMPLES": "จำนวน sample ของ Cycles (มาก = เนียน แต่ช้า)",
            "RES": "ขนาดภาพกี่ % ของขนาดในฉาก",
        },
        "apps": [
            (
                "Blender",
                [
                    "เปิดไฟล์ฉากเดียวกัน",
                    "Render Properties > Sampling > Render: Max Samples = SAMPLES (ถ้าตั้งไว้)",
                    "Output Properties > Resolution % = RES และ Frame Start/End = FRAMES",
                    "ภาพเดียว: F12 / ทั้งเรื่อง: Render > Render Animation",
                    "ต่อภาพเป็นวิดีโอ: ลากโฟลเดอร์เฟรมเข้า Final Cut Pro หรือใช้คำสั่งด้านล่าง",
                ],
            ),
        ],
        "cli": "blender -b scene.blend -f 1                       # ภาพเดียว\n"
        "blender -b scene.blend -a                         # ทั้งเรื่อง\n"
        'ffmpeg -framerate 24 -pattern_type glob -i "frames/*.png" -pix_fmt yuv420p out.mp4',
        "hard": "ไม่มี ระบบแค่สั่ง Blender แทนคุณ",
        "check": "เปิดภาพสองภาพเทียบกัน ถ้าค่าเท่ากันควรได้ภาพเดียวกัน",
    },
    "py": {
        "title": "สร้างฉาก Blender ด้วย Python",
        "what": "รันโค้ด Python (_script.py ในงานนี้) ใน Blender เพื่อสร้างฉากและเรนเดอร์",
        "keys": {},
        "apps": [
            (
                "Blender",
                [
                    "เปิด Blender ไปที่แท็บ Scripting แล้วเปิดไฟล์ _script.py ของงานนี้",
                    "กด Run Script แล้วดูฉากที่ถูกสร้าง อ่านโค้ดทีละส่วนเพื่อดูว่าแต่ละบรรทัดสร้างอะไร",
                    "ลองทำฉากเดียวกันด้วยมือ: Add mesh, ใส่ material, ตั้งกล้องและแสงตามค่าในโค้ด",
                ],
            ),
        ],
        "cli": "blender -b -P _script.py -- out/",
        "hard": "ไม่มี",
        "check": "เทียบภาพที่คุณเรนเดอร์กับภาพของงานนี้",
    },
    "sh": {
        "title": "งานคำสั่ง (.sh)",
        "what": "รันชุดคำสั่ง (ffmpeg, ImageMagick ฯลฯ) ใน _script.sh ของงานนี้",
        "keys": {},
        "apps": [
            (
                "อ่านสคริปต์",
                [
                    "เปิด _script.sh ของงานนี้ ทุกบรรทัดคือขั้นตอนที่ระบบทำ เรียงจากบนลงล่าง",
                    "ลองรันทีละบรรทัดใน Terminal แล้วดูผลของแต่ละขั้น",
                ],
            ),
        ],
        "cli": "bash _script.sh out/",
        "hard": "ไม่มี",
        "check": "-",
    },
}

# What each kind of side file in a job is good for when you redo the job by hand.
SIDE_FILES = [
    (
        "*.cube",
        "สีที่ระบบใช้จริง (LUT) ใส่ใน Final Cut Pro (Custom LUT) หรือ Pixelmator Pro (Color Lookup) ได้สีเดียวกัน",
    ),
    (
        "gen.txt",
        "คำบรรยายภาษาอังกฤษและ seed ของทุกรูป ใส่ใน Draw Things เพื่อได้รูปเดิมหรือใกล้เคียง",
    ),
    ("*_cuts.txt", "ทุกจุดที่ตัด พร้อมเวลาในวิดีโอเดิมและเหตุผล ใช้ตัดตามใน Final Cut Pro"),
    ("*_textcuts.txt", "ทุกช่วงที่ตัด พร้อมเวลาและคำ"),
    ("*_clips.txt", "เวลาเริ่ม-จบของแต่ละคลิปในวิดีโอเดิม และเหตุผลที่เลือก"),
    ("*_broll.txt", "ภาพประกอบแต่ละอัน วางตรงวินาทีไหน เพราะคำว่าอะไร"),
    ("chapters.txt", "เวลาของแต่ละช่วง ใช้วาง Chapter Marker ใน Final Cut Pro"),
    ("order.txt", "ลำดับคลิป"),
    ("print.txt", "ค่าที่ใช้ทำไฟล์พิมพ์ และข้อความที่ส่งให้โรงพิมพ์"),
    ("*.srt", "ซับพร้อมเวลา นำเข้า Final Cut Pro ได้ที่ File > Import > Captions"),
    ("*.vtt", "ซับพร้อมเวลา (แบบเว็บ)"),
    ("*_mask.png", "ส่วนที่ระบบเลือกแก้ (สีขาว) ใช้เป็นแนวตอนเลือกหรือระบายเอง"),
    ("*_ab.mp3", "ฟังก่อน | หลัง: 10 วินาทีแรกก่อนซ่อม เสียงบี๊บ แล้ว 10 วินาทีเดียวกันหลังซ่อม"),
    ("studio.txt", "ค่าที่ใช้ ความดังก่อนและหลัง เวลาที่ใช้ และบรรทัดลิขสิทธิ์ของโมเดล"),
    ("*_bones.jpg", "ภาพกระดูกบนโมเดล เช็กก่อนว่ากระดูกวางถูกไหม"),
    ("*_rig.glb", "โมเดลที่มีกระดูกแล้วแต่ยังไม่ขยับ นำเข้า Blender เพื่อทำท่าเองได้เลย"),
    ("rig.txt", "ค่าที่ใช้ จำนวนกระดูกของแต่ละโมเดล และเวลาที่ใช้"),
    (
        "cuts.txt",
        "เวลาเริ่มและกล้องของทุกช็อต แก้แล้ว push กลับเข้าโปรเจกต์ ระบบจะตัดตามนั้นในรอบถัดไป",
    ),
    ("multicam.jpg", "เส้นเวลา: ใครพูดช่วงไหน และระบบเลือกกล้องไหน"),
    ("multicam.txt", "แต่ละกล้องเหลื่อมกับเสียงกี่วินาที แต่ละกล้องถูกใช้นานเท่าไร และคำเตือน"),
    ("*_check.jpg", "ภาพก่อน | หลัง"),
    ("*_compare.mp4", "วิดีโอก่อน | หลัง"),
    ("grade.jpg", "ภาพก่อน | หลังปรับสี"),
    ("*_proof.jpg", "ภาพ proof: บนจอ | บนกระดาษ | สีที่เพี้ยน พร้อมเส้นตัดและพื้นที่ปลอดภัย"),
    ("test.jpg", "รูปทดสอบ 4 รูปที่วาดด้วย LoRA นี้ ใช้เทียบกับ LoRA ที่คุณสอนเอง"),
    ("lora.txt", "ค่าที่ใช้สอนและคำบรรยายของทุกรูป ใช้เป็นคำบรรยายตอนสอนเองได้เลย"),
    ("*.safetensors", "ไฟล์ LoRA นำเข้า Draw Things หรือโปรแกรมวาดรูปอื่นที่รองรับ LoRA ได้"),
    ("*.json", "ข้อมูลตัวเลขที่ระบบเขียน (เช่นตำแหน่งแต่ละเฟรมใน sprite sheet)"),
]


TOKEN = re.compile(r"\{([A-Z][A-Z0-9_]*)\}")


def fill(text, values, code=False):
    """Put this job's values (or the tool's defaults) in place of {KEY}; a key with
    neither is shown by name: `KEY` in text, <KEY> in a command (code=True)."""
    return TOKEN.sub(
        lambda m: values.get(m[1], f"<{m[1]}>" if code else f"`{m[1]}`"), text
    )


def read_env(folder):
    env = {"script": "", "name": "", "settings": []}
    path = folder / "_job.env"
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        key, _, value = line.partition("=")
        if key == "setting":
            k, _, v = value.partition("=")
            env["settings"].append((k, v))
        elif key in ("script", "name"):
            env[key] = value
    return env


def tool_of(env):
    settings = dict(env["settings"])
    if settings.get("TOOL"):
        return settings["TOOL"]
    script = pathlib.Path(env["script"]).name
    if script == "social.sh":
        return "social"
    if script == "footage.sh":
        return "footage"
    return pathlib.Path(script).suffix.lstrip(".") or "sh"


def files_in(folder, limit=40):
    out = []
    for p in sorted(folder.iterdir()):
        if p.name.startswith("_") or p.name == NAME:
            continue
        if p.is_dir():
            n = sum(1 for _ in p.iterdir())
            out.append(f"{p.name}/ ({n} ไฟล์)")
        else:
            out.append(p.name)
        if len(out) >= limit:
            out.append("...")
            break
    return out


def side_files(folder):
    """Side files in the job that help redo it, with what each one is for."""
    seen, rows = set(), []
    for pattern, why in SIDE_FILES:
        for p in sorted(folder.glob(pattern)):
            if p.name in seen or p.name.startswith("_"):
                continue
            seen.add(p.name)
            rows.append((p.name, why))
    for p in sorted(folder.glob("*.txt")):
        if p.name not in seen and not p.name.startswith("_") and p.name != NAME:
            rows.append((p.name, "ข้อความหรือรายการที่ระบบเขียนไว้ (เปิดดูได้)"))
    return rows[:30]


def cell(text):
    text = str(text).replace("|", "\\|").replace("\n", " ")
    return text if len(text) <= 160 else text[:157] + "..."


def lora_kind(name):
    """SDXL (prod lora, drawn at home), FLUX (prod ai lora, drawn on fal.ai) or OTHER:
    the base in ~/art/loras/<name>/info.json."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", name or ""):
        return "OTHER"
    try:
        base = json.loads((ROOT / "loras" / name / "info.json").read_text()).get(
            "base", ""
        )
    except (OSError, ValueError):
        return "OTHER"
    return (
        "SDXL"
        if base.startswith("SDXL")
        else "FLUX"
        if base.startswith("FLUX")
        else "OTHER"
    )


def render(tool, folder=None, env=None):
    guide = GUIDES.get(tool)
    lines = []
    settings = [
        (k, v)
        for k, v in (env["settings"] if env else [])
        if k not in ("TOOL", "PROJECT")
    ]
    values = dict(guide.get("defaults", {})) if guide else {}
    values.update(dict(settings))
    if tool == "gen" and values.get("LORA"):  # which note applies: the LoRA's own model
        values["LORA_" + lora_kind(values["LORA"])] = "1"
    title = guide["title"] if guide else f"งาน {tool}"
    lines.append(f"# ทำเองโดยไม่ใช้ระบบ: {title}")
    lines.append("")
    if env:
        when = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        rel = (
            str(folder.relative_to(ROOT / "renders"))
            if folder.is_relative_to(ROOT / "renders")
            else str(folder)
        )
        lines.append(f"งาน `{rel}` · เครื่องมือ `{tool}` · เขียนเมื่อ {when}")
    else:
        lines.append(f"คู่มือทั่วไปของเครื่องมือ `{tool}` (ยังไม่ได้ผูกกับงานไหน ค่าที่เห็นเป็นค่าเริ่มต้น)")
    lines.append("")
    lines.append(
        ("ไฟล์นี้บอกว่าระบบทำอะไรกับงานนี้" if env else "คู่มือนี้บอกว่าเครื่องมือนี้ทำอะไร")
        + " และถ้าอยากทำเองในแอป ต้องทำขั้นไหนบ้าง เพื่อให้แกะวิธีทำไปฝึกเองได้"
    )
    lines.append("")
    if not guide:
        lines += ["ยังไม่มีคู่มือของเครื่องมือนี้ ดูค่าและไฟล์ด้านล่าง กับ `_job.log` ในโฟลเดอร์งาน", ""]
    else:
        lines += ["## ระบบทำอะไรไป", "", fill(guide["what"], values), ""]
        for key, note in guide.get("when", {}).items():
            if values.get(key) not in (None, "", "0"):
                lines += [fill(note, values), ""]

    if env:
        lines += ["## ค่าที่งานนี้ใช้", ""]
        if settings:
            lines += ["| ค่า | งานนี้ใช้ | ความหมาย |", "|---|---|---|"]
            for k, v in settings:
                lines.append(
                    f"| `{k}` | {cell(v)} | {cell((guide or {}).get('keys', {}).get(k, ''))} |"
                )
            lines.append("")
            lines.append("ค่าที่ไม่ได้อยู่ในตารางใช้ค่าเริ่มต้นของระบบ")
        else:
            lines.append("ไม่ได้ตั้งค่าเพิ่ม ใช้ค่าเริ่มต้นของระบบทั้งหมด")
        defaults = {
            k: v
            for k, v in (guide or {}).get("defaults", {}).items()
            if k not in dict(settings)
        }
        if defaults:
            lines.append(
                "ค่าเริ่มต้นที่ใช้: " + ", ".join(f"`{k}={v}`" for k, v in defaults.items())
            )
        lines.append("")
        project = dict(env["settings"]).get("PROJECT")
        inbox = ROOT / "inbox" / project if project else None
        if inbox and inbox.is_dir():
            src = files_in(inbox)
            if src:
                lines += [
                    f"**ไฟล์ในโฟลเดอร์ต้นฉบับ** (`~/art/inbox/{project}/`): "
                    + ", ".join(f"`{s}`" for s in src),
                    "",
                ]
        out = files_in(folder)
        if out:
            lines += ["**ไฟล์ที่ได้:** " + ", ".join(f"`{s}`" for s in out), ""]
        helpers = side_files(folder)
        if helpers:
            lines += ["## ไฟล์ในงานนี้ที่ช่วยให้ทำตามได้ตรง", ""]
            lines += [f"- `{name}`: {why}" for name, why in helpers]
            lines.append("")
    elif guide and guide.get("keys"):
        lines += ["## ค่าที่ตั้งได้", ""]
        lines += [f"- `{k}`: {why}" for k, why in guide["keys"].items()]
        lines.append("")

    if guide:
        for n, (app, steps) in enumerate(guide["apps"], 1):
            lines += [f"## วิธีทำเองที่ {n}: {app}", ""]
            lines += [f"{i}. {fill(step, values)}" for i, step in enumerate(steps, 1)]
            lines.append("")
        if guide.get("cli"):
            lines += [
                "## คำสั่งแบบเดียวกับระบบ (ไว้แกะดู)",
                "",
                (
                    "ลองรันใน Terminal (ต้องมี ffmpeg หรือ ImageMagick: `brew install ffmpeg imagemagick`) "
                    "แล้วเปลี่ยนชื่อไฟล์ให้ตรงกับของคุณ"
                    if re.search(r"\b(ffmpeg|magick|ffprobe)\b", guide["cli"])
                    else "คำสั่งที่ระบบใช้ ไว้ดูว่าตั้งค่าอะไรบ้าง "
                    "(ต้องติดตั้งเครื่องมือในคำสั่งก่อน และเปลี่ยนชื่อไฟล์ให้ตรงกับของคุณ)"
                ),
                "",
                "```bash",
                fill(guide["cli"], values, code=True),
                "```",
                "",
            ]
        lines += ["## ส่วนที่ทำมือได้ยาก", "", fill(guide["hard"], values), ""]
        if guide.get("check") and guide["check"] != "-":
            lines += ["## เช็กว่าทำได้ใกล้ของระบบไหม", "", fill(guide["check"], values), ""]
    if env:
        lines += [
            "---",
            "",
            "สิ่งที่ระบบรันจริงทั้งหมดอยู่ใน `_job.log` (บันทึก) และ `_script.*` (สคริปต์) ในโฟลเดอร์เดียวกัน",
            "",
        ]
    return "\n".join(lines)


def write(folder):
    env = read_env(folder)
    if env is None:
        sys.exit(f"no {folder}/_job.env: not a prod job folder")
    text = render(tool_of(env), folder, env)
    (folder / NAME).write_text(text, encoding="utf-8")
    return text


def main(argv):
    if argv[:1] == ["--list"]:
        print(" ".join(sorted(GUIDES)))
        return
    if argv[:1] == ["--tool"] and len(argv) == 2:
        if argv[1] not in GUIDES:
            sys.exit(f"no guide for {argv[1]}; tools: {' '.join(sorted(GUIDES))}")
        print(render(argv[1]))
        return
    if len(argv) in (1, 2) and (len(argv) == 1 or argv[1] == "--print"):
        folder = pathlib.Path(argv[0]).expanduser().resolve()
        if not folder.is_dir():
            sys.exit(f"not a folder: {folder}")
        if len(argv) == 2 and (folder / NAME).is_file():
            print((folder / NAME).read_text(encoding="utf-8"))
            return
        text = write(folder)
        if len(argv) == 2:
            print(text)
        else:
            print(f"how-to guide: {folder / NAME}")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
