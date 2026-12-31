"""From the record of a character to what the renderer draws, and the list of pictures of every sheet and move
(a part of prod_character.py). No Blender here."""

import prod_character_rules as rules
import prod_character_terms as words
import prod_stickman_being as beings
import prod_stickman_feel as feel
import prod_stickman_library as library
import prod_stickman_moves as moves
from prod_character_terms import Wrong

VERSION = 1
# How each art style is made: style and drawn are the renderer's, finish what is done with the shapes in
# Blender (solid) or with the finished picture (ink). prod_character_style.py knows the second kind.
STYLES = {
    "chibi": ("chibi", "2.5d", None), "super-deformed": ("chibi", "2.5d", None), "cartoon": ("chibi", "2.5d", None),
    "cel-shaded": ("chibi", "2.5d", None), "webtoon": ("chibi", "2.5d", None), "caricature": ("chibi", "2.5d", "caricature"),
    "flat-design": ("chibi", "2d", "flat"), "stylized-3d": ("chibi", "3d", None), "stick-figure": ("line", "2.5d", None),
    "line-art": ("chibi", "2.5d", "lineart"), "silhouette": ("chibi", "2d", "silhouette"), "pixel-art": ("chibi", "2.5d", "pixel"),
    "low-poly": ("chibi", "3d", "lowpoly"), "voxel": ("chibi", "3d", "voxel"), "clay": ("chibi", "3d", "clay"),
    "felt": ("chibi", "3d", "felt"), "puppet": ("chibi", "3d", "wood"), "paper-cutout": ("chibi", "2d", "paper"),
    "comic": ("chibi", "2.5d", "comic"), "manga": ("chibi", "2.5d", "manga"), "rubber-hose": ("chibi", "2d", "film1930"),
    "watercolor": ("chibi", "2d", "watercolor"), "horror-stylized": ("chibi", "3d", "horror"), "abstract": ("chibi", "2d", "abstract"),
    "experimental": ("chibi", "2d", "riso"), "surrealist": ("chibi", "3d", "dream"),
}  # fmt: skip
SOLID = ("lowpoly", "voxel", "clay", "felt", "wood")
METHOD = {"clay-animation": "clay", "puppet-animation": "wood", "paper-cutout-animation": "paper", "pixel-animation": "pixel"}  # fmt: skip
BODY = {"infant": "child", "toddler": "child", "child": "child", "preteen": "child", "teenager": "teen", "elderly": "elder"}  # fmt: skip
BUILD = {"heavyset": "big", "stocky": "big", "muscular": "big", "tall": "tall", "elongated": "tall"}  # fmt: skip
SIZE = {"giant": 1.45, "petite": 0.75, "short": 0.82}
OWN = {"build", "style", "drawn", "finish", "face", "hands", "action", "mood", "note"}  # what is not for the body  # fmt: skip
PERSON = {"skin", "scarf", "pitch", "body", "being", "outfit", "top", "bottom", "shoes", "hair", "wear", "extra"}  # fmt: skip
FPS = 12
VIEWS = ("front", "three-quarter", "side", "back-quarter", "back")
GESTURES = {"open": "hand open", "fist": "fist", "point": "point", "peace": "two", "three": "three", "four": "four", "thumb": "good", "together": "together", "mitten": "rest"}  # fmt: skip
# the mouth of a sound: how far it is open, how wide it is, and that it speaks
VISEMES = {"rest": (0.0, 0.0, 0.0), "A": (1.0, 0.3, 1.0), "E": (0.5, 1.0, 1.0), "I": (0.28, 1.0, 1.0), "O": (0.75, -0.75, 1.0), "U": (0.35, -1.0, 1.0),
           "MBP": (-0.06, 0.0, 1.0), "FV": (0.12, 0.4, 1.0), "L": (0.42, 0.2, 1.0), "S": (0.16, 0.8, 1.0)}  # fmt: skip
POSES = ("stand", "wave", "point", "think", "cheer", "shock", "sit", "cry", "laugh", "wai", "hips", "punch", "kick", "bow", "show", "shrug")  # fmt: skip
SCARES = ("lurk", "reach", "twitch", "crawl")  # only for who frightens
MID = {"stand": 0.2, "punch": 0.35, "kick": 0.4, "jump": 0.42, "sit": 0.9, "bow": 0.6, "wai": 0.6, "shock": 0.4, "lurk": 1.6, "reach": 1.1, "twitch": 0.97, "crawl": 0.7}  # when a pose is at its clearest  # fmt: skip


def fail(msg):
    raise Wrong(msg)


def color(v, where="a colour"):
    """[r, g, b] from "#rrggbb" or a list."""
    if isinstance(v, str) and len(v) == 7 and v[0] == "#":
        try:
            return [int(v[i : i + 2], 16) for i in (1, 3, 5)]
        except ValueError:
            pass
    if isinstance(v, list | tuple) and len(v) == 3 and all(isinstance(x, int) and 0 <= x <= 255 for x in v):  # fmt: skip
        return list(v)
    raise Wrong(f"{where}: a colour is #rrggbb, not {v!r}")


def first(tags, table, *dims):
    return next((table[t] for d in dims for t in tags.get(d, []) if t in table), None)


def given(c):
    """The drawing recipe of a record: what its look: says, and for the rest what follows from its tags and its
    colours, in the words of a story of prod ai stickman."""
    look, tags, colours = c.get("look", {}), c.get("tags", {}), c.get("palette", {})
    odd = set(look) - OWN - PERSON
    if odd:
        raise Wrong(f"look: no {', '.join(sorted(odd))}: {', '.join(sorted(OWN | PERSON))}")  # fmt: skip
    out = {k: v for k, v in look.items() if k in PERSON}
    kinds = [beings.SPECIES[t] for t in tags.get("species", []) if t in beings.SPECIES]
    kind = next((k for k in kinds if k != "human"), None)
    if "being" not in out and look.get("build") != "person" and (kind or look.get("build") == "creature"):  # fmt: skip
        b = {"kind": kind or "monster"}
        want = [beings.STRUCTURE[t] for t in tags.get("structure", []) if t in beings.STRUCTURE]  # fmt: skip
        has = beings.KINDS[b["kind"]].get("under", "two")
        if want and has not in want:
            b["under"] = want[0]
            if want[0] not in ("two", "quad", "snake", "fish", "ghost", "wheels", "plant", "blocks"):  # fmt: skip
                b["arms"] = False
        for k, names in (("color", ("main", "skin", "fur", "body")), ("second", ("second", "belly", "light")), ("dark", ("dark", "accent"))):  # fmt: skip
            if v := next((colours[n] for n in names if n in colours), None):
                b[k] = v
        if size := first(tags, SIZE, "body", "scale"):
            b["size"] = size
        out["being"] = b
    if "being" not in out and "skin" in colours:
        out.setdefault("skin", colours["skin"])
    if body := first(tags, BODY, "age") or first(tags, BUILD, "body"):
        out.setdefault("body", body)
    for k in ("top", "bottom", "shoes", "hair"):
        if k in out and isinstance(out[k], str) and out[k] != "none" and k in colours:
            out[k] = {"kind": out[k], "color": colours[k]}
    return out


def recipe(c, finish=None):
    """{look: read and checked, style, drawn, finish, given} of a record. finish: another art style instead."""
    import prod_stickman as story

    look, tags = c.get("look", {}), c.get("tags", {})
    styles = [finish] if finish else tags.get("style", [])
    way = next((STYLES[t] for t in styles if t in STYLES), None)
    if finish and not way:
        raise Wrong(f"{finish}: {', '.join(STYLES)}")
    style, drawn, ink = way or ("chibi", "2.5d", None)
    if not finish:
        ink = ink or first(tags, METHOD, "method")
        style, drawn = look.get("style", style), look.get("drawn", drawn)
        ink = look.get("finish", ink)
        if ink in SOLID:
            drawn = "3d"
    for v, names, where in ((style, ("chibi", "round", "line", "block"), "style"), (drawn, ("3d", "2.5d", "2d"), "drawn")):  # fmt: skip
        if v not in names:
            raise Wrong(f"look.{where}: one of {', '.join(names)}, not {v!r}")
    known = {f for _s, _d, f in STYLES.values()}
    if ink not in known and ink != "none":
        raise Wrong(f"look.finish: one of {', '.join(sorted(f for f in known if f))}, not {ink!r}")  # fmt: skip
    g = given(c)
    if "being" in g and style in ("line", "block"):
        raise Wrong(f"look.style: a being is drawn as chibi or round, not {style}")
    if style != "chibi" and isinstance(g.get("being"), dict) and (odd := beings.scary({**g["being"], "extra": g["being"].get("extra") or []})):  # fmt: skip
        raise Wrong(f"look.being: {', '.join(odd)} needs style: chibi")
    try:
        read = story.read_look(g, "look", "#ffdcb8", "none", "none")
    except SystemExit as e:
        raise Wrong(str(e)) from None
    return {"version": VERSION, "look": read, "given": g, "style": style, "drawn": None if drawn == "3d" else drawn, "finish": None if ink == "none" else ink}  # fmt: skip


def story_look(c):
    """What a story writes under character: to have this one in it."""
    out, pitch = dict(recipe(c)["given"]), c.get("voice", {}).get("pitch")
    if pitch is not None:
        out.setdefault("pitch", pitch)
    return out


def act(move, mood="calm", hold="none", hand=None, at=0.0):
    a = {"at": at, "move": move, "mood": mood, "hold": hold, "fx": "none"}
    if hand:
        a["hand"] = hand
    return a


def holds(c):
    """The things of the record that can be drawn in a hand."""
    out = []
    for p in c.get("props", []):
        for w in p.lower().replace(",", " ").split():
            if w in moves.HOLDS and w != "none" and w not in out:
                out.append(w)
    return out


def action_of(c):
    """The move that shows best who it is."""
    own = c.get("look", {}).get("action")
    if own:
        if own not in moves.MOVES:
            raise Wrong(f"look.action: one of {', '.join(sorted(moves.MOVES))}, not {own!r}")  # fmt: skip
        return own
    tags = c.get("tags", {})
    for d, t, m in (("role", "villain", "punch"), ("role", "antagonist", "punch"), ("archetype", "warrior", "punch"), ("archetype", "jester", "dance"),
                    ("occupation", "entertainer", "dance"), ("archetype", "sage", "think"), ("archetype", "caregiver", "show"), ("role", "comic-relief", "laugh")):  # fmt: skip
        if t in tags.get(d, []):
            return m
    return "cheer"


def mood_of(c, usual="happy"):
    """How it looks when nothing else is asked for: look: {mood: evil}; one that is to be feared does not smile."""
    own = c.get("look", {}).get("mood")
    if own is None:
        return usual
    if own not in feel.FEELS:
        raise Wrong(f"look.mood: one of {', '.join(feel.FEELS)}, not {own!r}")
    return own


def dark(c):
    """Whether it is shown in the dark: it is made to frighten."""
    return mood_of(c) in ("evil", "angry") or "horror-stylized" in c.get("tags", {}).get("style", []) and "villain" in c.get("tags", {}).get("role", [])  # fmt: skip


def cycle(kind, c):
    """(acts, seconds, does it go round) of an animation."""
    if kind == "anim_idle":
        return [act("stand", mood_of(c))], 2.0, True
    if kind == "anim_walk":
        return [act("walk", mood_of(c))], 1.0, True
    if kind == "anim_run":
        return [act("run", mood_of(c, "excited"))], 1 / 1.7, True
    if kind == "anim_jump":
        return [act("jump", mood_of(c, "excited"))], 1.0, False
    if kind == "anim_action":
        return [act(action_of(c), mood_of(c, "excited"))], 1.5, False  # fmt: skip
    if kind == "anim_face":
        row = ("calm", "evil", "angry", "shocked", "smug", "evil") if dark(c) else ("calm", "happy", "shocked", "sad", "angry", "love")  # fmt: skip
        return [act("stand", m, at=round(i * 0.7, 2)) for i, m in enumerate(row)], 4.2, False  # fmt: skip
    raise Wrong(f"{kind}: no animation")


ANIMS = ("anim_idle", "anim_walk", "anim_run", "anim_jump", "anim_action", "anim_face")


def frames(kind, c, fps=FPS):
    acts, long, loop = cycle(kind, c)
    n = max(4, round(long * fps))
    return [{"do": acts, "t": round(i * long / n + (0.0 if loop else 1e-3), 4)} for i in range(n)]  # fmt: skip


def pictures(c, kinds, big=640):
    """Every picture that the sheets of kinds are made of: [{name, set, do, t, view, size ..}]. What is in the same
    set has the same scale and place."""
    out, kinds = [], set(kinds)
    hands = rules.traits(c)["hands"]

    def add(name, group, do, t=0.2, view="front", size=(big, big), **more):
        out.append({"name": name, "set": group, "do": do, "t": t, "view": view, "size": list(size), **more})  # fmt: skip

    tall = (round(big * 0.75), big)
    calm = [act("stand", "calm")]
    round_ = {"model_sheet", "turnaround", "silhouette", "anatomy", "heights", "concept", "costumes", "style_guide"}  # fmt: skip
    if kinds & round_:
        for v in VIEWS:
            add(f"view_{v}", "views", calm, view=v, size=tall, still=True)
    if "concept" in kinds:
        a = action_of(c)
        hold = next(iter(holds(c)), "none")
        if a in moves.BUSY and hold in moves.BOTH:
            hold = "none"
        add("concept_a", "concept_a", [act("hips" if hands and not dark(c) else "stand", mood_of(c, "smug" if "villain" in c.get("tags", {}).get("role", []) else "happy"), hold if hands and hold not in moves.BOTH else "none")], 0.9, "front" if dark(c) else "three-quarter", (big, big))  # fmt: skip
        add("concept_b", "concept_b", [act(a, mood_of(c, "excited"))], MID.get(a, 0.7), "three-quarter", (big, big))  # fmt: skip
    if kinds & {"expressions", "model_sheet"}:
        for m in feel.FEELS:
            add(f"mood_{m}", "face", [act("stand", m)], 0.9, size=(360, 360), part="head", still=True, shut=0.0)  # fmt: skip
    if "mouths" in kinds:
        for n, lips in VISEMES.items():
            add(f"mouth_{n}", "face", calm, 0.9, size=(360, 360), part="head", still=True, shut=0.0, lips=list(lips))  # fmt: skip
    if "hands" in kinds and hands:
        for h in library.SHAPES:
            add(f"hand_{h}", f"hand_{h}", [act("wave", "happy", hand=h)], 0.9, size=(360, 360), part="hand")  # fmt: skip
    if "poses" in kinds:
        usual = mood_of(c)
        for m in (*POSES, *SCARES) if dark(c) else POSES:
            add(f"pose_{m}", "poses", [act(m, "angry" if m in ("punch", "kick") else {"cry": "sad", "shock": "shocked", "laugh": "happy"}.get(m, usual))], MID.get(m, 0.7), "three-quarter", (400, 480))  # fmt: skip
        for m, t in (("walk", 0.0), ("walk", 0.25), ("run", 0.08), ("jump", 0.42)):
            add(f"pose_{m}{round(t * 100)}", "poses", [act(m, usual)], t, "three-quarter", (400, 480))  # fmt: skip
    if "props" in kinds and hands:
        for h in holds(c) or ["phone"]:
            add(f"prop_{h}", f"prop_{h}", [act("stand", "happy", h)], 0.9, "three-quarter", (400, 480))  # fmt: skip
    for k in ANIMS:
        if k in kinds or ("sprites" in kinds and k != "anim_face"):
            # a game sees them from the side
            view = "front" if k == "anim_face" else "side" if k in ("anim_walk", "anim_run") else "three-quarter"  # fmt: skip
            part = {"part": "head"} if k == "anim_face" else {}
            for i, x in enumerate(frames(k, c)):
                add(f"{k}_{i:02d}", "face" if part else "moves", x["do"], x["t"], view, (384, 384), **part)  # fmt: skip
    return out


def wants(kinds):
    """What else than pictures has to be made in Blender."""
    k = set(kinds)
    return {"model": bool(k & {"model3d", "rig", "blend_shapes", "texture"}), "parts": "parts2d" in k}  # fmt: skip


def words_of(c, dim, most=4):
    """The Thai names of its terms."""
    names = words.terms()["dimensions"].get(dim, {}).get("terms", {})
    return [names[t]["th"] for t in c.get("tags", {}).get(dim, [])[:most] if t in names]


def shapes():
    """{name of a blend shape: how the face is then}, for the model."""
    out = {f"mood_{m}": {"do": [act("stand", m)], "t": 0.9} for m in feel.FEELS if m != "calm"}  # fmt: skip
    out |= {f"mouth_{n}": {"lips": list(v)} for n, v in VISEMES.items() if n != "rest"}
    out["blink"] = {"shut": 1.0}
    return out


def clips(c, kinds):
    """The moves that go into the model."""
    out = []
    for k in kinds:
        if k in ANIMS and k != "anim_face":
            acts, long, loop = cycle(k, c)
            out.append({"name": k.removeprefix("anim_"), "do": acts, "long": round(long, 4), "loop": loop})  # fmt: skip
    return out
