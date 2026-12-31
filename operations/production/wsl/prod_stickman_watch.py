"""WATCH=1 of prod ai stickman: a first audience for the acting, the timing and the ending, before people
look at it (a part of prod_stickman.py). It advises; it never stops or changes anything.

  watch.txt    what a person should look at again: faces that read as another feeling than the story says,
               time without anything new, an ending without a pause before it or time after it, an ending that
               can be guessed, how the ending was understood, and five questions for real people
  acting.jpg   each person in each move, cut out, with the mood of the story and what the machine read

Two small models on this machine look at it: Qwen3-VL-2B at the faces, Qwen3-4B at the words. On our own
characters the first had 12 of 15 moods among its first two guesses; the second told the ending with
a turn from the flat one in 6 of 6 pairs we wrote, but whether a joke is funny it cannot say.

endings.txt, pushed with the story: other last lines, one on each line; they are compared with the one
in the story, the least expected first."""

import itertools
import pathlib
import re
import tempfile

import prod_stickman_check as checking
import prod_stickman_colors as colours
import prod_stickman_words as writing

STILL, HOOK, PAUSE, AFTER = 4.0, 2.0, 0.35, 0.8  # seconds
MOST = 36  # moves that are looked at
# how readily the model says yes to a mood, whatever the picture (the mean over all of our moods)
USUAL = {'calm': -1.7, 'happy': -2.3, 'sad': -2.0, 'angry': -6.7, 'worried': -3.5, 'shocked': -6.9, 'sleepy': -2.3, 'excited': -5.1, 'scared': -5.2, 'confused': -3.1, 'annoyed': -3.1, 'smug': -4.6, 'shy': -0.2, 'bored': -3.9, 'love': -5.1, 'evil': -5.6}  # fmt: skip
ALWAYS = ("happy", "sad", "angry", "shocked", "worried", "calm")  # asked of every face
ASK = "Does the face of this cartoon character look {}?"
WORDS = {"love": "in love"}
TURN = "Does the last line turn the story around in a way the reader did not expect?"
PLAIN = "Is the last line an ordinary answer with nothing surprising in it?"
PEOPLE = """ให้คนจริงดู 3 คนที่ไม่รู้เรื่องมาก่อน ดูรอบเดียวแล้วถามทีละข้อ (จดคำตอบตามที่เขาพูด)
  1. เรื่องนี้เล่าว่าอะไร (เล่าไม่ได้ = เรื่องยังไม่ชัด)
  2. ขำหรือสะดุดใจตรงไหน (ไม่ตรงกับที่ตั้งใจ = จังหวะหรือบทต้องแก้)
  3. เดาตอนจบได้ตั้งแต่ตอนไหน
  4. มีช่วงไหนอยากเลื่อนผ่าน
  5. ตัวละครรู้สึกอย่างไรในช็อตสุดท้าย"""


# ---------- what can be measured ----------


def news(spec, begin):
    """The seconds of the clip at which something new comes: a shot, a move, a line, words, an effect."""
    out = set()
    for n, s in spec["shots"].items():
        b = begin[n]
        out.add(b)
        for one in s.get("split") or [s]:
            for who in ("do", "friend", "third"):
                out |= {b + a["at"] for a in one.get(who) or []}
            for k in ("effects", "touch"):
                out |= {b + x["at"] for x in one.get(k) or []}
            if one.get("number"):
                out.add(b + one["number"].get("at", 0))
            if one.get("zoom") is not None:
                out.add(b + one["zoom"])
        out |= {b + x["at"] for k in ("lines", "say") for x in s.get(k) or []}
        if s.get("chart"):  # its bars grow all the time
            out |= {b + i for i in range(int(s["seconds"]))}
    return sorted(out)


def said(spec, begin, name=None):
    """[(from, to, who or "", words, shot)] of the whole clip in its order."""
    out = []
    for n, s in spec["shots"].items():
        if s.get("lines"):
            out += [(begin[n] + x["at"], begin[n] + x["end"], name(x["who"]) if name else x["who"], flat(x["text"]), n) for x in s["lines"]]  # fmt: skip
        else:
            out += [(begin[n] + x["at"], begin[n] + x["to"], "", flat(x["text"]), n) for x in s.get("say") or []]  # fmt: skip
    return sorted((x for x in out if x[3]), key=lambda x: x[0])


def flat(text):
    return " ".join(writing.plain(text or "").split())


def timing(spec, begin, total):
    """[(shot, what)] from the times alone."""
    out, at = [], [*news(spec, begin), total]
    order = list(begin)

    def shot(t):
        return next((n for n in reversed(order) if begin[n] <= t + 1e-6), order[0])

    for a, b in itertools.pairwise(at):
        if b - a > STILL:
            out.append((shot(a), f"วินาที {a:.1f}-{b:.1f} ไม่มีอะไรใหม่ {b - a:.1f} วินาที: เพิ่มท่า ตัดภาพ หรือตัดให้สั้นลง"))  # fmt: skip
    words = said(spec, begin)
    first = min([x[0] for x in words] + [begin[n] for n, s in spec["shots"].items() if s.get("headline")] + [total])  # fmt: skip
    if first > HOOK:
        out.append((order[0], f"คำแรกมาที่วินาที {first:.1f}: คนเลื่อนผ่านในสองวินาทีแรก ให้พูดหรือขึ้นข้อความก่อนนั้น"))  # fmt: skip
    if len(words) > 1:
        a, b = words[-2:]
        if a[4] == b[4] and b[0] - a[1] < PAUSE:
            out.append((b[4], f"เว้นก่อนประโยคสุดท้ายแค่ {max(0, b[0] - a[1]):.2f} วินาที: ถ้าเป็นมุก เว้นราวครึ่งวินาทีให้คนตามทัน"))  # fmt: skip
        after = (
            begin[order[-1]] + spec["shots"][order[-1]]["seconds"] - b[1]
        )  # a silent shot after it is time too
        if after < AFTER and (
            b[2] or not spec.get("outro")
        ):  # words of a teller stay to the end, a card comes after
            out.append((b[4], f"จบประโยคสุดท้ายแล้วตัดใน {max(0, after):.2f} วินาที: ค้างหน้าหรือปฏิกิริยาไว้ราวหนึ่งวินาที"))  # fmt: skip
    felt = colours.feelings(spec, begin)
    values = [colours.FEEL[m][1] for rows in felt.values() for _a, _b, m in rows]
    if values and max(values) - min(values) < 1:
        out.append(("", "อารมณ์แทบไม่เปลี่ยนทั้งเรื่อง: ให้ต้นเรื่องกับท้ายเรื่องต่างกันชัด"))
    for who, rows in felt.items():
        if len(felt) > 1 and len(spec["shots"]) > 2 and len({m for *_x, m in rows}) == 1 and rows[-1][1] - rows[0][0] > 8:  # fmt: skip
            out.append(("", (who, rows[0][2])))
    return out


def moves(spec):
    """[(shot, part of a split or None, who, mood, move, frame)]: the acting to look at, the longest first."""
    out = []
    for n, half, there, _place in checking.scenes(spec):
        s = spec["shots"][n]
        side = None if half is None else ("left", "right")[s["split"].index(half)]
        for who, (_look, acts) in there.items():
            for a, end in zip(acts, [x["at"] for x in acts[1:]] + [s["seconds"]]):
                if end - a["at"] < 0.5:
                    continue
                # once the face has changed, and not in the last moment
                t = a["at"] + min(0.75 * (end - a["at"]), max(0.45, 0.5 * (end - a["at"])))  # fmt: skip
                out.append((end - a["at"], (n, side, who, a["mood"], a["move"], round(t * spec["fps"]) + 1)))  # fmt: skip
    if len(out) > MOST:
        out = sorted(out, key=lambda x: -x[0])[:MOST]
    order = list(spec["shots"])
    return sorted((x for _s, x in out), key=lambda x: (order.index(x[0]), x[5]))


# ---------- what the two models say ----------


def face(im, box):
    """The head and the shoulders, or nothing when too little of the head is seen."""
    w, h = im.size
    x0, y0, x1, y1 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    if x1 - x0 < 24 or x0 < -0.25 * (x1 - x0) or x1 > w + 0.25 * (x1 - x0) or y0 < -0.3 * (y1 - y0) or y1 > h:  # fmt: skip
        return None
    m, up = (x1 - x0) * 0.35, (y1 - y0) * 0.2
    return im.crop((max(0, round(x0 - m)), max(0, round(y0 - up)), min(w, round(x1 + m)), min(h, round(y1 + 3 * up))))  # fmt: skip


def read_as(odds, wanted):
    """(the mood it looks like most, is that another feeling than the wanted one). odds: {mood: log odds}"""
    seen = {m: v - USUAL.get(m, 0) for m, v in odds.items()}
    top = max(seen, key=seen.get)
    far = abs(colours.FEEL[top][1] - colours.FEEL[wanted][1])
    other = colours.FEEL[top][1] * colours.FEEL[wanted][1] < 0
    return top, top != wanted and other and far > 1.1 and seen[top] - seen[wanted] > 2


def faces(looker, rows):
    """Adds to each row {picture, mood} what it was read as."""
    for r in rows:
        if r["picture"] is None:
            r |= {"top": None, "off": False}
            continue
        ask = dict.fromkeys((*ALWAYS, r["mood"]))
        odds = {m: looker.log_odds(r["picture"], ASK.format(WORDS.get(m, m))) for m in ask}  # fmt: skip
        r["top"], r["off"] = read_as(odds, r["mood"])


class Reader:
    def __init__(self):
        import prod_clips

        self.clips = prod_clips
        self.tok, self.model = prod_clips.load_llm()

    def odds(self, lines, question):
        import torch

        text = self.tok.apply_chat_template([{"role": "user", "content": story(lines) + f"\n\n{question} Answer Yes or No."}],
                                            tokenize=False, add_generation_prompt=True)  # fmt: skip
        given = self.tok(text, return_tensors="pt").to("cuda")
        with torch.inference_mode():
            p = torch.log_softmax(self.model(**given).logits[0, -1].float(), -1)
        yes, no = ([self.tok.encode(w)[0] for w in pair] for pair in (("Yes", "yes"), ("No", "no")))  # fmt: skip
        return float(torch.logsumexp(p[yes], 0) - torch.logsumexp(p[no], 0))

    def ending(self, lines):
        """(how unexpected the end is, how plain)"""
        return self.odds(lines, TURN), self.odds(lines, PLAIN)

    def understood(self, lines):
        ask = "\n\nIn Thai, in one short sentence: what does the last line mean, seen against what was said before it? Only the sentence."  # fmt: skip
        got = str(self.clips.ask(self.tok, self.model, story(lines) + ask))
        got = re.sub("[\u3400-\u9fff\u3000-\u303f]+", "", got)  # it slips into Chinese
        return next((x.strip() for x in got.splitlines() if x.strip()), "")[:240]


def story(lines):
    return "A short Thai clip:\n" + "\n".join(lines)


# ---------- the sheet ----------


def sheet(rows, dest):
    from PIL import Image, ImageDraw, ImageFont
    from prod_layout import kanit

    size, tall, cols = 230, 330, min(8, max(1, len(rows)))
    page = Image.new("RGB", (cols * size, -(-len(rows) // cols) * tall), "#faf9f6")
    d = ImageDraw.Draw(page)
    big, small = (ImageFont.truetype(str(kanit("Kanit-Bold.ttf")), k) for k in (17, 15))
    for i, r in enumerate(rows):
        x, y = i % cols * size, i // cols * tall
        if r["picture"] is None:
            d.rectangle((x + 8, y + 8, x + size - 8, y + size), fill="#e6e4de")
            d.text(
                (x + size / 2, y + size / 2), "ไม่เห็นหน้า", "#777777", small, anchor="mm"
            )
        else:
            im = r["picture"].copy()
            im.thumbnail((size - 16, size - 12))
            page.paste(im, (x + (size - im.width) // 2, y + 8))
        name = colours.FEEL[r["mood"]][0]
        d.text((x + 10, y + size + 2), f"{r['shot']} {r['name']}"[:24], "#20222a", big)
        d.text((x + 10, y + size + 26), f"บท: {name} ({r['move']})", "#5a5e68", small)
        if r["top"]:
            d.text((x + 10, y + size + 48), f"อ่านได้: {colours.FEEL[r['top']][0]}", "#c0392b" if r["off"] else "#168a5b", small)  # fmt: skip
        if r["off"]:
            d.rectangle((x + 3, y + 3, x + size - 4, y + tall - 6), outline="#c0392b", width=4)  # fmt: skip
    page.save(dest, quality=88)


def in_words(rows, found, end, others, last):
    out = ["ผู้ชมคนแรก (เครื่อง): ใช้เป็นข้อสังเกต คนเป็นผู้ตัดสิน", ""]
    seen = [r for r in rows if r["top"]]
    off = [r for r in seen if r["off"]]
    out.append(f"สีหน้า: ดู {len(seen)} ท่า ตรงกับบท {len(seen) - len(off)}, อาจอ่านเป็นอารมณ์อื่น {len(off)}")  # fmt: skip
    out += [f"- {r['shot']}: {r['name']} ในบท{colours.FEEL[r['mood']][0]} แต่ดูเหมือน{colours.FEEL[r['top']][0]}" for r in off]  # fmt: skip
    if hidden := [r for r in rows if not r["top"]]:
        out.append(f"- ไม่เห็นหน้า {len(hidden)} ท่า: {', '.join(dict.fromkeys(r['shot'] for r in hidden))}")  # fmt: skip
    out += ["", f"จังหวะ: {len(found) or 'ไม่มี'}{' ' if found else ''}จุดที่ควรดู"]
    out += [f"- {f'{n}: ' if n else ''}{what}" for n, what in found]
    if end:
        out += ["", f"ตอนจบ: {last}"]
        out.append("- เดาได้หรือเป็นคำตอบธรรมดา: ลองหักมุมให้ต่างจากที่คนรอ" if end["turn"] < 0 else "- มีการหักมุมหรือพลิกจากที่ปูไว้")  # fmt: skip
        out.append(f"- เครื่องเข้าใจว่า: {end['understood']}")
        out.append("  (ถ้าไม่ตรงกับที่ตั้งใจ คนที่ไม่รู้เรื่องมาก่อนก็อาจไม่เข้าใจเหมือนกัน)")
    if others:
        out += ["", "ตอนจบที่เทียบกัน ที่คาดไม่ถึงมากสุดอยู่บน (ไม่ได้แปลว่าขำที่สุด)"]
        out += [f"{i}. {t}{'  (ในบทตอนนี้)' if t == last else ''}" for i, (_v, t) in enumerate(others, 1)]  # fmt: skip
    return "\n".join([*out, "", PEOPLE]) + "\n"


def make(spec, data, src, out):
    import prod_stickman as sm
    from PIL import Image

    begin, total = sm.starts(spec)
    name = checking.names(spec, data)
    found = []
    for n, what in timing(spec, begin, total):
        if not isinstance(what, str):
            what = f"{name(what[0])} อารมณ์เดียวทั้งเรื่อง ({colours.FEEL[what[1]][0]}): ให้มีปฏิกิริยากับสิ่งที่เกิดขึ้นบ้าง"  # fmt: skip
        found.append((n, what))
    small = {**spec, "samples": min(spec["samples"], 12), "quality": min(spec["quality"], 0.5)}  # fmt: skip
    rows, by = [], {}
    for x in moves(spec):
        by.setdefault(x[0], []).append(x)
    with tempfile.TemporaryDirectory(dir=out) as tmp:

        def look(item):
            n, them = item
            folder = pathlib.Path(tmp, n)
            folder.mkdir()
            heads = sm.drawn(small, n, folder, f"the acting of {n}", only=sorted({x[5] for x in them}))  # fmt: skip
            got = []
            for _n, side, who, mood, move, f in them:
                there = dict(heads.get(f"{n}.{side}" if side else n, []))  # fmt: skip
                boxes = there.get(f, {})
                box = boxes.get("me" if side or who not in boxes else who)
                with Image.open(folder / f"{f:04d}.png") as im:
                    im = im.convert("RGB")
                if side:
                    w = im.width // 2
                    im = im.crop((0, 0, w, im.height) if side == "left" else (w, 0, 2 * w, im.height))  # fmt: skip
                got.append({"shot": n, "name": name(who), "mood": mood, "move": move, "picture": face(im, box) if box else None})  # fmt: skip
            print(f"{n}: looked at", flush=True)
            return got

        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(2) as pool:
            for got in pool.map(look, by.items()):
                rows += got
    import gc

    import torch
    from prod_score import Looker

    looker = Looker()
    faces(looker, rows)
    del looker
    gc.collect()
    torch.cuda.empty_cache()
    if rows:
        sheet(rows, out / "acting.jpg")
    words, end, others, last = said(spec, begin, name), None, [], ""
    if len(words) > 1:
        lines = [f"{w}: {t}" if w else t for _a, _b, w, t, _n in words]
        reader, last = Reader(), lines[-1]
        turn, plain = reader.ending(lines)
        end = {"turn": turn, "understood": reader.understood(lines)}
        given = src / "endings.txt"
        more = [flat(x) for x in given.read_text(encoding="utf-8-sig").splitlines() if x.strip()][:12] if given.is_file() else []  # fmt: skip
        if more:
            who = f"{words[-1][2]}: " if words[-1][2] else ""
            others = [(turn - plain, last)]
            for x in more:
                x = x if ": " in x[:20] else who + x
                a, b = reader.ending([*lines[:-1], x])
                others.append((a - b, x))
            others.sort(reverse=True)
    text = in_words(rows, found, end, others, last)
    (out / "watch.txt").write_text(text, encoding="utf-8")
    print(text, flush=True)
