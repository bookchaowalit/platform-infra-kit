"""Characters of prod ai stickman that are no plain people: animals that talk, creatures, robots, ghosts, things
and food with a face. Plain numbers, no Blender (prod_stickman_being_blend.py has the shapes).

  character: {being: fox}                      one of KINDS, as it is
  character: {being: {kind: fox, color: "#5b7fd6", tail: dragon, wings: bat}, outfit: casual, body: child}

  kind    one of KINDS: everything below has a usual value for it
  color second dark    the skin or fur, what is paler (belly, muzzle, paws), what is darker (ears, marks)
  under   what it stands or goes on: UNDERS. two: legs, as people have
  arms    true or false. Without arms it carries things in its mouth and waves a paw, a wing or a tentacle
  head ears horns muzzle tail wings marks stuff    one of the lists below
  extra   a list: EXTRAS
  size    0.4 to 1.8: beside the others. body: adult, child .. still says how it is built

What makes one frightening, all of it only with the big head (style: chibi):

  eyes    EYES: blank pinprick glow hollow slit button none; eye_color: what glows, or the colour of the eyeball
  maw     the mouth, MAWS: ripped jagged grin stitched sewn_smile none
  extra   veil (hair over the face), hood, mask, scars, black_tears, claws
  limbs   0.7 to 1.5: how long the arms are; thin: 0.4 to 1.3: how thick arms, legs and body are
  head_size   0.6 to 1.2: a small head looks less like a toy

Everything a person does works for them too: moves, moods, words with lips, looks, the camera. frame() turns the pose
of a person into the pose of such a body, in metres before the size of the body: forward, to its left, up.
"""

import math

import prod_stickman_moves as moves

VERSION = 1  # raise it when they are drawn in another way
HEADS = ("ball", "box", "egg", "drop", "flame", "triangle", "square", "star", "heart", "cloud", "leaf", "gear", "can", "pumpkin", "gem", "apple")  # fmt: skip
EARS = ("human", "none", "cat", "fox", "dog", "rabbit", "bear", "mouse", "elf", "cow", "elephant", "fin", "bat")  # fmt: skip
HORNS = ("none", "small", "ram", "bull", "antlers", "unicorn", "dragon", "antennae", "antenna", "sprout", "crest", "comb", "flower", "flame")  # fmt: skip
MUZZLES = ("none", "short", "long", "pig", "beak", "bill", "trunk", "snout", "nose", "grille")  # fmt: skip
TAILS = ("none", "cat", "fox", "dog", "rabbit", "lizard", "dragon", "devil", "horse", "feathers", "monkey", "fish")  # fmt: skip
WINGS = ("none", "feather", "bat", "insect", "energy")
MARKS = ("none", "stripes", "spots", "scales", "seams", "stitches", "cracks", "bones", "circuit", "patch")  # fmt: skip
STUFFS = ("skin", "fur", "scales", "metal", "jelly", "glow", "stone", "wood", "cloth", "leaf", "glass")  # fmt: skip
EXTRAS = ("halo", "fangs", "third_eye", "bolts", "visor", "gills", "whiskers", "beard", "mane", "petals", "crystal", "orbit", "tusks", "aura", "cap", "strings", "pale_face",
          "veil", "hood", "mask", "scars", "black_tears", "claws")  # fmt: skip
# Eyes in the place of the two dark dots: half their size in metres, their ground, the dot in them; tints: what
# eye_color colours; shuts: they blink; brow: there are brows over them.
EYES = {
    "blank": {"size": (0.047, 0.056), "ground": [243, 243, 236], "tints": "ground"},
    "pinprick": {"size": (0.053, 0.064), "ground": [248, 248, 242], "dot": (0.0085, 0.0105), "tints": "ground"},
    "glow": {"size": (0.05, 0.057), "ground": [12, 9, 13], "dot": (0.019, 0.023), "dot_color": [255, 62, 44]},
    "hollow": {"size": (0.057, 0.074), "ground": [7, 5, 8], "dot": (0.0065, 0.0075), "dot_color": [240, 240, 255], "shuts": False, "brow": False},
    "slit": {"size": (0.05, 0.055), "ground": [255, 206, 58], "dot": (0.0085, 0.046), "tints": "ground", "shines": 0.7},
    "button": {"size": (0.05, 0.05), "ground": [24, 22, 27], "tints": "ground", "shuts": False, "brow": False},
    "none": {"shuts": False, "brow": False},
}  # fmt: skip
MAWS = ("ripped", "jagged", "grin", "stitched", "sewn_smile", "none")
SPANS = {"limbs": (0.7, 1.5), "thin": (0.4, 1.3), "head_size": (0.6, 1.2)}
UNDERS = ("two", "quad", "hexa", "octo", "many", "snake", "fish", "octopus", "bird", "ghost", "slime", "wheels", "plant", "float", "blocks")  # fmt: skip
PARTS = {"head": HEADS, "ears": EARS, "horns": HORNS, "muzzle": MUZZLES, "tail": TAILS, "wings": WINGS, "marks": MARKS, "stuff": STUFFS, "under": UNDERS}  # fmt: skip
NO_HAIR = ("box", "drop", "flame", "triangle", "square", "star", "heart", "cloud", "leaf", "gear", "can", "gem")  # fmt: skip


def _k(color, second=None, dark=None, **more):
    return {"color": color, **({"second": second} if second else {}), **({"dark": dark} if dark else {}), **more}  # fmt: skip


FUR = {"stuff": "fur"}
# What each kind usually is. What a row does not say is as people have it.
KINDS = {
    # people and those like them
    "human": _k("#f6d3ae", ears="human"),
    "superhuman": _k("#f2c79c", ears="human", extra=["aura"]),
    "mutant": _k("#9ccf8a", "#c8e8b4", "#4f7d45", ears="human", marks="spots", extra=["third_eye"]),
    "elf": _k("#f7dcc0", ears="elf"),
    "dwarf": _k("#e9b48c", ears="human", muzzle="nose", extra=["beard"], size=0.8),
    "orc": _k("#7fa35a", "#a5c47f", "#46602f", ears="elf", muzzle="nose", extra=["tusks"], size=1.2),
    "giant": _k("#d9a77c", ears="human", muzzle="nose", size=1.7),
    "fairy": _k("#fbe0cf", ears="elf", wings="insect", size=0.6),
    "clone": _k("#e8d5c8", ears="human", marks="seams"),
    "android": _k("#efe3da", "#cfd6de", "#8d99a8", ears="human", marks="circuit"),
    "cyborg": _k("#e9bf98", "#9aa7b5", "#55606e", ears="human", marks="seams", extra=["visor"]),
    # animals
    "cat": _k("#a7a9b4", "#f1eee9", "#6b6d78", ears="cat", muzzle="short", tail="cat", marks="stripes", extra=["whiskers"], **FUR),
    "tiger": _k("#f0a040", "#fff3df", "#3a2a20", ears="bear", muzzle="short", tail="cat", marks="stripes", extra=["whiskers"], **FUR),
    "lion": _k("#e7b25a", "#fbe6bd", "#a4602a", ears="bear", muzzle="short", tail="horse", extra=["mane"], **FUR),
    "dog": _k("#d59a5c", "#fbeedd", "#8a5a30", ears="dog", muzzle="long", tail="dog", **FUR),
    "wolf": _k("#7d8796", "#e6e9ee", "#4a5362", ears="fox", muzzle="long", tail="fox", **FUR),
    "fox": _k("#e8792b", "#fff2e2", "#5a2f1c", ears="fox", muzzle="long", tail="fox", **FUR),
    "rabbit": _k("#f4ece6", "#ffffff", "#f2a9a9", ears="rabbit", muzzle="short", tail="rabbit", **FUR),
    "bear": _k("#9a6a43", "#d9b58c", "#5f3e25", ears="bear", muzzle="short", tail="rabbit", **FUR),
    "panda": _k("#fafafa", "#ffffff", "#2a2a30", ears="bear", muzzle="short", tail="rabbit", marks="patch", **FUR),
    "mouse": _k("#b9b3ad", "#eee6df", "#e59a9a", ears="mouse", muzzle="short", tail="monkey", size=0.6, **FUR),
    "monkey": _k("#8a5d3b", "#f0cfa6", "#5a3a22", ears="mouse", muzzle="short", tail="monkey", extra=["pale_face"], **FUR),
    "pig": _k("#f3aeb4", "#fbd3d6", "#d98088", ears="fox", muzzle="pig", tail="monkey"),
    "cow": _k("#f7f3ee", "#f3c4b8", "#3d3532", ears="cow", muzzle="pig", horns="small", tail="horse", marks="spots", under="quad", arms=False, **FUR),
    "buffalo": _k("#565a66", "#8c8f9b", "#2c2e36", ears="cow", muzzle="pig", horns="bull", tail="horse", under="quad", arms=False, **FUR),
    "horse": _k("#a8683a", "#e6cfb4", "#4a2a16", ears="fox", muzzle="long", tail="horse", extra=["mane"], under="quad", arms=False, **FUR),
    "elephant": _k("#93a0b4", "#c9d1de", "#69748a", ears="elephant", muzzle="trunk", tail="horse", extra=["tusks"], under="quad", arms=False),
    "bird": _k("#4aa3df", "#eaf6ff", "#f2a33c", ears="none", muzzle="beak", tail="feathers", wings="feather", under="bird", arms=False, stuff="fur"),
    "chicken": _k("#fbf6ec", "#ffffff", "#f0a330", ears="none", muzzle="beak", horns="comb", tail="feathers", wings="feather", under="bird", arms=False, stuff="fur"),
    "duck": _k("#ffd447", "#fff0b0", "#f2902c", ears="none", muzzle="bill", tail="feathers", wings="feather", under="bird", arms=False, stuff="fur"),
    "owl": _k("#8a6a4f", "#e9d8bd", "#e0a030", ears="fox", muzzle="beak", wings="feather", under="bird", arms=False, stuff="fur"),
    "turtle": _k("#7dbb6a", "#d7e8b0", "#4b7a44", ears="none", tail="lizard", marks="scales", under="quad", arms=False, stuff="scales", size=0.8),
    "frog": _k("#6cc24a", "#d8f0b8", "#3d7f2a", ears="none", under="two", marks="spots", size=0.7),
    "snake": _k("#5fae57", "#e3efb0", "#2f6b34", ears="none", under="snake", arms=False, marks="scales", stuff="scales", extra=["fangs"]),
    "fish": _k("#ff8a3c", "#ffe2c4", "#d2501e", ears="none", under="fish", arms=False, tail="fish", marks="stripes", stuff="scales", extra=["gills"]),
    "shark": _k("#7f95a8", "#eef3f6", "#4d6072", ears="none", under="fish", arms=False, tail="fish", horns="crest", stuff="scales", extra=["gills", "fangs"]),
    "octopus": _k("#e06a8c", "#f7c3cf", "#a53f63", ears="none", under="octopus", arms=False, marks="spots", stuff="jelly"),
    "jellyfish": _k("#9f8cf0", "#ded6ff", "#6a55c8", ears="none", under="octopus", arms=False, stuff="jelly", extra=["aura"]),
    "bee": _k("#ffce3a", "#fff2c0", "#2d2620", ears="none", horns="antennae", wings="insect", marks="stripes", under="hexa", arms=False, size=0.6),
    "beetle": _k("#c0392b", "#f3c9c0", "#1f1a1a", ears="none", horns="antennae", marks="spots", under="hexa", arms=False, size=0.6),
    "butterfly": _k("#f7e6d0", "#ffd3e4", "#e0559a", ears="none", horns="antennae", wings="insect", under="hexa", arms=False, size=0.6),
    "spider": _k("#4b4458", "#8d84a0", "#2a2436", ears="none", marks="spots", under="octo", arms=False, extra=["fangs", "third_eye"], size=0.7, **FUR),
    "crab": _k("#e2553a", "#ffd9b8", "#8e2a1c", ears="none", horns="antennae", marks="spots", under="hexa", stuff="scales", size=0.8),
    "centipede": _k("#c9683a", "#f3cda9", "#7c3517", ears="none", horns="antennae", under="many", arms=False, size=0.7),
    "dinosaur": _k("#6fb06b", "#e2edb9", "#3e7a4d", ears="none", muzzle="snout", horns="crest", tail="dragon", marks="spots", stuff="scales", size=1.2),
    # fantasy
    "naga": _k("#3fa58a", "#f2dca0", "#c9962e", ears="fin", horns="crest", under="snake", arms=False, marks="scales", stuff="scales", extra=["beard"], size=1.2),
    "garuda": _k("#e2674a", "#ffe2b8", "#d49a2a", ears="none", muzzle="beak", horns="crest", wings="feather", tail="feathers", stuff="fur"),
    "unicorn": _k("#fdf6ff", "#ffe1f1", "#c58be8", ears="fox", muzzle="long", horns="unicorn", tail="horse", extra=["mane"], under="quad", arms=False, **FUR),
    "centaur": _k("#eec39a", "#a8683a", "#4a2a16", ears="elf", tail="horse", under="quad"),
    "mermaid": _k("#f7d7bb", "#38a6a5", "#1f6f7c", ears="fin", under="fish", tail="fish", stuff="scales"),
    "monster": _k("#7a5bc7", "#cdbcf5", "#43307c", ears="bat", horns="small", tail="devil", marks="spots", extra=["fangs"], size=1.2, **FUR),
    "dragon": _k("#d8483e", "#ffe0a3", "#8e2430", ears="fin", horns="dragon", muzzle="snout", tail="dragon", wings="bat", marks="scales", stuff="scales", under="quad", arms=False, size=1.2),
    "demon": _k("#c8443c", "#e88f7f", "#4e1620", ears="elf", horns="ram", tail="devil", wings="bat", extra=["fangs"]),
    "angel": _k("#fbe3cc", ears="human", wings="feather", extra=["halo"]),
    "deity": _k("#f7d58a", "#fff3cf", "#c98f1e", ears="human", wings="energy", extra=["halo", "aura", "third_eye"], size=1.3),
    "ghost": _k("#eef3fb", "#ffffff", "#b9c6de", ears="none", under="ghost", stuff="glow"),
    "spirit": _k("#a7e6f0", "#e9fcff", "#5cb7cc", ears="none", head="flame", under="ghost", stuff="glow", extra=["aura"], size=0.8),
    "undead": _k("#a9b7a0", "#cfd8c4", "#5f6b58", ears="human", marks="cracks"),
    "zombie": _k("#8fb083", "#bcd0ae", "#4f6b49", ears="human", marks="stitches"),
    "skeleton": _k("#f4f1e6", "#ffffff", "#2f2f35", ears="none", marks="bones"),
    "vampire": _k("#ece4ea", ears="elf", wings="bat", extra=["fangs"]),
    "werewolf": _k("#6e6259", "#b8aa9b", "#3b332d", ears="fox", muzzle="long", tail="fox", extra=["fangs"], size=1.2, **FUR),
    "elemental": _k("#ff7a2c", "#ffd45a", "#c23a12", ears="none", head="flame", horns="flame", stuff="glow", extra=["aura"]),
    "golem": _k("#9a9384", "#c4bdab", "#5d574b", ears="none", head="box", marks="cracks", stuff="stone", size=1.4),
    "slime": _k("#5fd0a2", "#c9f6e2", "#2f8f6d", ears="none", head="drop", under="slime", arms=False, stuff="jelly", size=0.8),
    # science fiction
    "robot": _k("#c3cedb", "#eef3f8", "#3f6fb5", ears="none", head="box", horns="antenna", muzzle="grille", marks="seams", stuff="metal", extra=["bolts"]),
    "rover": _k("#e9b949", "#fff1c9", "#45505e", ears="none", head="box", horns="antenna", marks="seams", stuff="metal", under="wheels"),
    "ai": _k("#5aa9ff", "#dcefff", "#2f5fd0", ears="none", head="ball", stuff="glow", under="float", arms=False, marks="circuit", extra=["orbit", "aura"]),
    "alien": _k("#8fd694", "#d2f5c9", "#3f7f58", ears="none", head="egg", horns="antennae"),
    "bioengineered": _k("#79c7b8", "#e6f7d8", "#b04a86", ears="bat", horns="crest", tail="lizard", marks="circuit", extra=["third_eye"], stuff="scales"),
    "nanobot": _k("#7f8da6", "#cfe0ff", "#38d0ff", ears="none", head="gem", under="blocks", stuff="metal", extra=["orbit"]),
    # things
    "cup": _k("#f5f7fa", "#bcd8f5", "#6b4a34", ears="none", head="can", stuff="glass", size=0.8),
    "book": _k("#3f7fbf", "#fdf8ea", "#24507e", ears="none", head="square", stuff="cloth", size=0.8),
    "lamp": _k("#ffe08a", "#fff7d6", "#8a6d3b", ears="none", head="drop", stuff="glow", under="blocks"),
    "car": _k("#e2453c", "#dff0ff", "#22262e", ears="none", head="box", stuff="metal", under="wheels", arms=False),
    "tree": _k("#6fae4f", "#a9d67e", "#7a5232", ears="none", head="cloud", stuff="leaf", under="plant"),
    "flower": _k("#ffd75e", "#fff3c0", "#e2578f", ears="none", extra=["petals"], stuff="leaf", under="plant"),
    "mushroom": _k("#fbeedd", "#ffffff", "#d8402f", ears="none", extra=["cap"], size=0.7),
    "onigiri": _k("#fdfcf7", "#ffffff", "#23332b", ears="none", head="triangle", marks="patch", size=0.8),
    "toast": _k("#f2c887", "#ffe9c4", "#a86a30", ears="none", head="square", size=0.8),
    "tomato": _k("#e5402f", "#ffb3a0", "#4c9a3a", ears="none", head="apple", horns="sprout", size=0.8),
    "pumpkin": _k("#f08a24", "#ffd7a0", "#4f7d2c", ears="none", head="pumpkin", horns="sprout"),
    "mascot": _k("#ff9ec4", "#fff1f6", "#7a4be0", ears="bear", horns="sprout", muzzle="short", tail="rabbit", **FUR),
    "star": _k("#ffd23c", "#fff4c2", "#e09a12", ears="none", head="star", size=0.8),
    "cube": _k("#4f8cff", "#d5e4ff", "#2449a8", ears="none", head="box", size=0.8),
    "abstract": _k("#7b5cff", "#ffd1f0", "#19c2b0", ears="none", head="gem", under="blocks", extra=["orbit"]),
    "energy": _k("#ffe35c", "#fffbe0", "#ff9d1e", ears="none", head="flame", under="ghost", stuff="glow", extra=["aura", "crystal"]),
    "death": _k("#e9e6dd", "#ffffff", "#25222e", ears="none", under="ghost", marks="bones"),
    "love": _k("#ff6f91", "#ffd6e0", "#c22a5a", ears="none", head="heart", wings="feather", size=0.8),
    "time": _k("#d9b45b", "#fff8e2", "#6b4b16", ears="none", head="gear", stuff="metal", marks="seams"),
    "puppet": _k("#d9a066", "#f0d3a8", "#8a5a30", ears="none", stuff="wood", marks="seams", muzzle="nose", extra=["strings"]),
}  # fmt: skip
# The species of the character library (prod_character_terms.yaml), each as one of KINDS.
SPECIES = {
    "human": "human", "superhuman": "superhuman", "mutant": "mutant", "humanoid": "elf", "elf": "elf", "dwarf": "dwarf", "orc": "orc",
    "giant": "giant", "fairy": "fairy", "beastfolk": "fox", "merfolk": "mermaid", "animal": "dog", "domestic-animal": "cat",
    "wild-animal": "wolf", "aquatic-creature": "fish", "bird": "bird", "reptile": "turtle", "insect": "bee",
    "prehistoric-creature": "dinosaur", "anthropomorphic": "fox", "hybrid": "centaur", "mythological-creature": "naga", "monster": "monster",
    "dragon": "dragon", "demon": "demon", "angel": "angel", "deity": "deity", "ghost": "ghost", "spirit": "spirit", "undead": "undead",
    "zombie": "zombie", "skeleton": "skeleton", "vampire": "vampire", "werewolf": "werewolf", "elemental": "elemental", "slime": "slime",
    "robot": "robot", "android": "android", "cyborg": "cyborg", "artificial-intelligence": "ai", "alien": "alien", "clone": "clone",
    "bioengineered-creature": "bioengineered", "nanotech-entity": "nanobot", "living-object": "cup", "living-vehicle": "car",
    "living-plant": "tree", "living-food": "onigiri", "mascot": "mascot", "shape-character": "star", "abstract-entity": "abstract",
    "energy-being": "energy", "personification": "time",
}  # fmt: skip
# Words for beings that are drawn as one of KINDS
LIKE = {
    "lobster": "crab", "shrimp": "crab", "scorpion": "crab", "ant": "beetle", "ladybug": "beetle", "wasp": "bee", "moth": "butterfly",
    "crocodile": "dinosaur", "lizard": "dinosaur", "tortoise": "turtle", "whale": "shark", "dolphin": "shark", "squid": "octopus",
    "penguin": "duck", "goose": "duck", "parrot": "bird", "eagle": "bird", "crow": "bird", "deer": "horse", "goat": "cow", "sheep": "cow",
    "ox": "buffalo", "rat": "mouse", "hamster": "mouse", "squirrel": "mouse", "leopard": "tiger", "witch": "human", "wizard": "human",
    "person": "human", "man": "human", "woman": "human", "child": "human", "cyclops": "monster", "devil": "demon", "goddess": "deity",
    "god": "deity", "computer": "robot", "drone": "robot", "plant": "flower", "cactus": "tree", "rice ball": "onigiri", "bread": "toast",
}  # fmt: skip
# and the body structures: what it goes on
STRUCTURE = {"bipedal": "two", "quadrupedal": "quad", "hexapedal": "hexa", "multipedal": "octo", "serpentine": "snake", "tentacled": "octopus", "floating": "ghost", "finned": "fish", "wheeled": "wheels", "rooted": "plant", "modular": "blocks", "amorphous-body": "slime"}  # fmt: skip


def read(v, where, fail, color):
    """being: as it is drawn, everything said. color: reads one colour."""
    v = {"kind": v} if isinstance(v, str) else v
    keys = {
        "kind",
        "color",
        "second",
        "dark",
        "arms",
        "extra",
        "size",
        "eyes",
        "eye_color",
        "maw",
        *SPANS,
        *PARTS,
    }
    if not isinstance(v, dict) or set(v) - keys:
        fail(f"{where}: one of {', '.join(KINDS)}, or a table of {', '.join(sorted(keys))}, not {v!r}")  # fmt: skip
    kind = v.get("kind", "human")
    if not isinstance(kind, str) or kind not in KINDS:
        fail(f"{where}.kind: one of {', '.join(KINDS)}, not {kind!r}")
    out = {**dict.fromkeys(PARTS, "none"), "head": "ball", "under": "two", "stuff": "skin", "ears": "human", "arms": True, "extra": [], "size": 1.0, **KINDS[kind], **{k: x for k, x in v.items() if k != "kind"}}  # fmt: skip
    for k, names in PARTS.items():
        if not isinstance(out[k], str) or out[k] not in names:
            fail(f"{where}.{k}: one of {', '.join(names)}, not {out[k]!r}")
    extra = [out["extra"]] if isinstance(out["extra"], str) else out["extra"] or []
    if not isinstance(extra, list) or [x for x in extra if x not in EXTRAS]:
        fail(f"{where}.extra: a list of {', '.join(EXTRAS)}, not {extra!r}")
    out["extra"] = sorted(set(extra))
    if not isinstance(out["arms"], bool):
        fail(f"{where}.arms: true or false")
    size = out["size"]
    if isinstance(size, bool) or not isinstance(size, int | float) or not 0.4 <= size <= 1.8:  # fmt: skip
        fail(f"{where}.size: 0.4 to 1.8, not {size!r}")
    out["size"] = float(size)
    if "mask" in out["extra"]:  # it has a face of its own
        out |= {"eyes": "none", "maw": "none"}
    for k, names in (("eyes", tuple(EYES)), ("maw", MAWS)):
        if out.get(k) in (None, "usual"):
            out.pop(k, None)
        elif not isinstance(out[k], str) or out[k] not in names:
            fail(f"{where}.{k}: usual, {', '.join(names)}, not {out[k]!r}")
    if out.get("eye_color") is not None:
        if "eyes" not in out:
            fail(f"{where}.eye_color: it goes with eyes: {', '.join(EYES)}")
        out["eye_color"] = color(out["eye_color"], f"{where}.eye_color")
    for k, (least, most) in SPANS.items():
        n = out.get(k)
        if n is None:
            out.pop(k, None)
        elif isinstance(n, bool) or not isinstance(n, int | float) or not least <= n <= most:  # fmt: skip
            fail(f"{where}.{k}: {least} to {most}, not {n!r}")
        else:
            out[k] = float(n)
    out["color"] = color(out["color"], f"{where}.color")
    for k, much in (("second", 0.55), ("dark", -0.5)):
        c = out["color"]
        out[k] = color(out[k], f"{where}.{k}") if out.get(k) else [round(x + (255 - x) * much if much > 0 else x * (1 + much)) for x in c]  # fmt: skip
    return out


def scary(b):
    """What a being has that only the simple face of the big head can show."""
    new = {"veil", "hood", "mask", "scars", "black_tears", "claws"}
    return sorted({k for k in ("eyes", "maw", *SPANS) if k in (b or {})} | new & set((b or {}).get("extra", [])))  # fmt: skip


def sized(size, b):
    """(along and across, up, the head) of a body, for a being."""
    wide, high, head = (x * b["size"] for x in size)
    return wide, high, head * b.get("head_size", 1.0)


# ---------- how it stands and goes ----------

HIP = moves.HIP
HEAD = 1.84  # how high the middle of the head of a person with a big head is, before its size
# where the head of a body without arms is (forward, up), and how far its middle is off the ground
SHAPE = {
    "quad": {"head": (0.5, 1.2), "body": (0.0, 0.6), "half": (0.44, 0.24, 0.26), "legs": 4},
    "hexa": {"head": (0.46, 1.0), "body": (-0.05, 0.46), "half": (0.34, 0.25, 0.24), "legs": 6},
    "octo": {"head": (0.42, 0.98), "body": (-0.05, 0.5), "half": (0.3, 0.26, 0.24), "legs": 8},
    "many": {"head": (0.3, 0.98), "body": (0.0, 0.3), "half": (0.2, 0.2, 0.2), "legs": 12},
    "bird": {"head": (0.14, 1.26), "body": (0.0, 0.68), "half": (0.36, 0.28, 0.3), "legs": 2},
    "fish": {"head": (0.3, 1.06), "body": (-0.12, 1.02), "half": (0.5, 0.22, 0.3), "legs": 0},
    "snake": {"head": (0.12, 1.24), "body": (0.0, 0.2), "half": (0.17, 0.17, 0.17), "legs": 0},
    "octopus": {"head": (0.0, 1.02), "body": (0.0, 0.62), "half": (0.26, 0.26, 0.2), "legs": 0},
    "slime": {"head": (0.0, 0.5), "body": (0.0, 0.15), "half": (0.42, 0.44, 0.15), "legs": 0},
    "wheels": {"head": (0.05, 0.98), "body": (0.0, 0.4), "half": (0.46, 0.3, 0.2), "legs": 0},
    "plant": {"head": (0.0, 1.3), "body": (0.0, 0.2), "half": (0.26, 0.26, 0.2), "legs": 0},
    "ghost": {"head": (0.0, 1.25), "body": (0.0, 0.8), "half": (0.24, 0.24, 0.3), "legs": 0},
    "float": {"head": (0.0, 1.35), "body": (0.0, 1.3), "half": (0.0, 0.0, 0.0), "legs": 0},
    "blocks": {"head": (0.0, 1.3), "body": (0.0, 0.5), "half": (0.2, 0.2, 0.2), "legs": 0},
    "two": {"head": (0.04, 1.3), "body": (0.0, 0.84), "half": (0.26, 0.28, 0.3), "legs": 2},
}  # fmt: skip
FLOATS = {
    "ghost": 0.07,
    "float": 0.09,
    "fish": 0.06,
    "octopus": 0.03,
}  # metres up and down
HOPS = ("slime", "plant", "blocks")  # they go in jumps


def lifted(p, i):
    """How far a hand is raised to show something, 0 to 1."""
    return moves.ease((p["hands"][i][2] - 0.98) / 0.4) * (1 - p["side"])


def going(p):
    """How much its feet move just now, and how far its left one is in its step."""
    a, b = p["feet"]
    apart = a[0] - b[0]
    air = max(a[2], b[2]) - 0.05
    return min(1.0, abs(apart) / 0.25 + max(0.0, air) / 0.12), apart


def frame(b, p, t, go=0.0):
    """Where the parts of a body are for the pose p of a person: {head, body, pitch, legs: [(hip, foot)], chain, bob,
    raised, beat}. b: what read() gives; head: None for who has arms: the head stays on its neck."""
    under, arms = b["under"], b["arms"]
    s = SHAPE[under]
    down = min(0.0, p["hip"] - HIP)  # sitting, lying
    up = max(0.0, p["hip"] - HIP) * (under != "two")  # in the air
    lie, move = p["side"], going(p)[0]
    bob = FLOATS.get(under, 0.0) * math.sin(t * 2.1) * (1 - lie)
    if under in HOPS:
        hop = abs(math.sin(t * 5.2)) * 0.16 * move
        bob += hop
    x0, z0 = s["body"]
    pitch = min(0.5, max(0.0, -down * 1.1)) * (1 - lie) - 0.4 * (p["lean"] - 0.05) * (1 - lie)  # fmt: skip
    raised = [lifted(p, i) for i in (0, 1)]
    if under == "quad" and not arms:
        pitch += 0.32 * min(raised)
    else:
        pitch *= 0.4
    z = z0 + up + bob + down * (0.32 if s["legs"] else 0.12) * (1 - lie)
    if lie and under not in ("snake", "slime", "plant"):
        z = moves.mix(z, max(0.06, s["half"][2] * 0.95), lie)
    out = {"body": [x0, 0.0, z], "pitch": pitch, "bob": bob, "raised": raised, "move": move, "legs": [], "chain": [], "beat": 0.0}  # fmt: skip
    hx, hz = s["head"]
    c, n = math.cos(pitch), math.sin(pitch)
    dx, dz = hx - x0, hz - z0
    top = [x0 + dx * c - dz * n * 0.5, p["sway"] * 0.6, z + dz * c + dx * n]
    top[0] += 0.5 * (p["lean"] - 0.05) * (1 - lie)
    if lie:
        top = moves.mix(top, [hx + 0.12, 0.0, 0.34], lie)
    out["head"] = None if arms else top
    # the wings beat faster in the air and when it is glad
    wild = max(min(1.0, up / 0.08), max(raised), 0.6 * move)
    out["beat"] = (0.18 + 0.55 * wild) * math.sin(t * (4 + 15 * wild)) + 0.25 * wild
    out["legs"] = legs(under, p, out, s, arms)
    out["chain"] = chain(under, p, out, t, go, arms)
    return out


def legs(under, p, now, s, arms):
    n, (long, wide, high) = s["legs"], s["half"]
    x0, _y, z = now["body"]
    lie, rows = p["side"], []
    if under == "two" or not n:
        return rows
    for i in range(n):
        pair, side = i // 2, 1 if i % 2 == 0 else -1
        k = pair / max(1, n // 2 - 1) if n > 2 else 0.5
        a = p["feet"][(i + pair) % 2]  # each pair the other way round
        step, air = a[0], max(0.0, a[2] - 0.05)
        if under == "many":
            hx = -0.12 * pair - 0.05
            hip, foot = [x0 + hx, side * 0.1, z], [x0 + hx + 0.3 * step, side * 0.3, 0.3 * air]  # fmt: skip
        elif under in ("hexa", "octo"):
            hx = long * (0.75 - 1.5 * k)
            out = 0.5 if under == "hexa" else 0.66
            hip = [x0 + hx, side * wide * 0.7, z - 0.05]
            foot = [x0 + hx * (1.9 if under == "octo" else 1.5) + 0.45 * step, side * out, 0.6 * air]  # fmt: skip
        elif under == "bird":
            hip, foot = [x0, side * 0.12, z - high * 0.5], [x0 + 0.6 * step + 0.03, side * 0.12, 0.8 * air]  # fmt: skip
        else:
            hx = long * (0.66 - 1.32 * k)
            turn = now["pitch"]
            hip = [x0 + hx * math.cos(turn), side * wide * 0.62, z - high * 0.45 + hx * math.sin(turn)]  # fmt: skip
            foot = [x0 + hx + 0.6 * step, side * wide * 0.66, 0.8 * air]
            if turn > 0.12 and k > 0.5:  # it sits on its back legs
                foot[0] += 0.18
        if lie:
            foot = moves.mix(foot, [foot[0] + 0.12, foot[1] * 1.3, 0.0], lie)
        r = now["raised"][0 if side > 0 else 1]
        if pair == 0 and r and not arms and under != "bird":  # it waves
            hand = p["hands"][0 if side > 0 else 1]
            foot = moves.mix(foot, [x0 + long + 0.22 + 0.4 * hand[0], side * 0.3 + 0.35 * (hand[1] - side * 0.2), z + 0.35 + 0.4 * (hand[2] - 1.0)], r)  # fmt: skip
        hip[2] = max(0.05, hip[2])
        rows.append((hip, foot))
    return rows


def chain(under, p, now, t, go, arms):
    """Rows of (forward, left, up, how thick) for what is made of many balls."""
    top = [0.0, p["sway"], p["hip"]] if arms else now["head"]
    lie, w = p["side"], t * 2.4 + go * 5
    out = []
    if under == "snake":
        r, n = 0.15, 18
        for i in range(n):
            q = i / (n - 1)
            if q < 0.4:  # it stands up from the ground
                k = q / 0.4
                z = moves.mix(
                    max(r, top[2] - (0.05 if arms else 0.2)), r, moves.ease(k)
                )
                x = moves.mix(top[0], -0.12, moves.ease(k)) - 0.1 * math.sin(math.pi * k)  # fmt: skip
                y = top[1] * (1 - k) + 0.03 * math.sin(w - k * 2) * k
            else:
                k = (q - 0.4) / 0.6
                x, y, z = -0.12 - 0.85 * k, 0.24 * math.sin(k * 6.5 - w) * min(1.0, k * 3), r * (1 - 0.7 * k)  # fmt: skip
            out.append((x, y, z, r * (1.0 if q < 0.45 else 1.12 - 1.45 * (q - 0.45))))
    elif under == "fish" and arms:  # a mermaid: from the hip down and back
        n = 10
        for i in range(n):
            q = i / (n - 1)
            z = moves.mix(top[2] + 0.04, 0.16, q**0.8) + 0.05 * math.sin(w - q * 3) * q + now["bob"]  # fmt: skip
            out.append((top[0] - 0.55 * q**1.8 + 0.08 * math.sin(w - q * 3) * q, top[1] * (1 - q), max(z, 0.05), 0.15 * (1 - 0.68 * q)))  # fmt: skip
    elif under == "ghost":
        n = 14  # a sheet that hangs, wider below, with a hem in waves

        def at(q):
            z = moves.mix(top[2] + (0.4 if arms else -0.1), 0.34 if not lie else 0.16, q) + now["bob"]  # fmt: skip
            return top[0] - 0.24 * q**2 * (0.4 + 1.2 * now["move"]) + 0.04 * math.sin(w - 3 * q) * q, top[1] + 0.05 * math.sin(w * 0.8 - 3.2 * q) * q, max(0.08, z)  # fmt: skip

        for i in range(n):
            q = i / (n - 1)
            out.append((*at(q), 0.13 + 0.13 * q**0.8))
        x, y, z = at(1.0)
        for i in range(8):
            a = i * math.pi / 4
            down = 0.13 if i % 2 else 0.06
            out.append((x + 0.18 * math.cos(a), y + 0.18 * math.sin(a), max(0.06, z - down + 0.025 * math.sin(w * 1.5 + i * 2)), 0.092))  # fmt: skip
    elif under == "octopus":
        base = (top[2] - 0.16) if not arms else top[2]
        for arm in range(8):
            a = (arm + 0.5) * math.pi / 4
            side = 0 if math.sin(a) > 0 else 1
            up = now["raised"][side] if arm in (0, 7) and not arms else 0.0
            hand = p["hands"][side]
            for i in range(18):
                q = i / 17
                far = 0.14 + 0.5 * q
                wave = 0.05 * math.sin(w * 1.4 - 3 * q + arm * 1.7) * q
                spot = [top[0] + math.cos(a) * far + wave, top[1] + math.sin(a) * far + wave, max(0.05, moves.mix(base, 0.05, min(1.0, q * 1.5)) + (0.1 * q * q if q > 0.6 else 0) + abs(wave) * (0.5 + now["move"]))]  # fmt: skip
                if up:
                    spot = moves.mix(spot, [top[0] + 0.12 + (0.25 + 0.5 * hand[0]) * q, (0.12 + 0.5 * q) * (1 if side == 0 else -1), base + (0.55 + 0.5 * (hand[2] - 1.1)) * q], up)  # fmt: skip
                out.append((*spot, 0.085 * (1 - 0.62 * q)))
    elif under == "many":
        for i in range(8):
            q = i / 7
            if i < 2:
                out.append(
                    (0.1 - 0.06 * i, 0.0, moves.mix(top[2] - 0.3, 0.3, i / 1.0), 0.17)
                )
            else:
                out.append((-0.12 * i + 0.08, 0.07 * math.sin(i * 0.9 - w) * (0.3 + now["move"]), 0.28 + 0.02 * math.sin(i - w), 0.18 - 0.05 * q))  # fmt: skip
    elif under == "plant":
        for i in range(5):
            q = i / 4
            low, high = 0.42 + now["bob"], (top[2] - 0.2 if not arms else top[2])
            out.append((top[0] * q + 0.03 * math.sin(w * 0.5) * q * (1 - q), top[1] * q, moves.mix(low, max(low, high), q), 0.055))  # fmt: skip
    elif under == "blocks":
        high = (top[2] - 0.42) if not arms else top[2]
        for i in range(3):
            q = i / 2
            z = moves.mix(0.18, max(0.2, high), q) + now["bob"] * (0.4 + 0.6 * q) + 0.02 * math.sin(w + i * 2)  # fmt: skip
            out.append((0.04 * math.sin(w * 0.6 + i * 2.1), 0.04 * math.cos(w * 0.5 + i * 2.1), z, 0.17 - 0.03 * abs(q - 0.5)))  # fmt: skip
    return [tuple(round(v, 5) for v in row) for row in out]


def lower_than(b, high):
    """How much lower than on a person of that size the head is, in metres. high: how tall the body is drawn."""
    return 0.0 if b["arms"] else (HEAD - SHAPE[b["under"]]["head"][1]) * high


# ---------- the shape of the head: how far out it goes in each direction, a ball is 1 ----------


def _corners(turn, n, sharp):
    """The outline of a shape with n sides, its corners rounded; one corner is at the top."""
    a = (turn - math.pi / 2 + math.pi / n) % (2 * math.pi / n) - math.pi / n
    side = math.cos(math.pi / n) / math.cos(a)
    return side * sharp + (1 - sharp)


def outline(kind, turn):
    """The flat ones seen from the front: how far the edge is at turn (0: its left, pi/2: the top)."""
    if kind == "triangle":
        return 1.3 * _corners(turn + math.pi, 3, 0.55)
    if kind == "square":
        return 1.22 * _corners(turn, 4, 0.8)
    if kind == "star":
        return 1.2 + 0.24 * math.cos(5 * (turn - math.pi / 2))
    if kind == "heart":
        a = abs(
            (turn - math.pi / 2 + math.pi) % (2 * math.pi) - math.pi
        )  # from the top
        return 0.88 + 0.46 * math.exp(-(((a - 0.7) / 0.45) ** 2)) + 0.42 * math.exp(-(((a - math.pi) / 0.32) ** 2))  # fmt: skip
    if kind == "cloud":
        return 1.2 + 0.1 * abs(math.sin(3.5 * (turn - math.pi / 2)))
    if kind == "leaf":
        a = abs((turn - math.pi / 2 + math.pi) % (2 * math.pi) - math.pi)
        return 1.04 + 0.42 * math.exp(-((a / 0.34) ** 2))
    return 1.12 + 0.09 * max(-1.0, min(1.0, 3 * math.cos(10 * turn)))  # gear


FLAT = ("triangle", "square", "star", "heart", "cloud", "leaf", "gear")


def out_to(kind, x, y, z):
    """x, y, z: a way of length 1."""
    if kind == "box":
        n = 6
        return 0.94 * (abs(x) ** n + abs(y) ** n + abs(z) ** n) ** (-1 / n)
    if kind == "can":
        n = 7
        return 0.96 * (math.hypot(x, y) ** n + abs(z) ** n) ** (-1 / n) * (1.06 + 0.05 * z)  # fmt: skip
    if kind == "gem":
        return 1.28 / (abs(x) ** 1.6 + abs(y) ** 1.6 + abs(z) ** 1.6) ** (1 / 1.6)
    if kind == "egg":
        return 1 + 0.2 * max(0.0, z) ** 2
    if kind == "drop":
        return 1 + 0.55 * max(0.0, z) ** 7
    if kind == "flame":
        turn = math.atan2(y, x)
        return 1 + 0.6 * max(0.0, z) ** 6 + 0.12 * max(0.0, z) * math.sin(3 * turn + 0.6)  # fmt: skip
    if kind == "pumpkin":
        return 1.02 + 0.05 * abs(math.cos(4 * math.atan2(y, x))) * (1 - z * z) - 0.12 * z * z  # fmt: skip
    if kind == "apple":
        return 1.05 - 0.2 * abs(z) ** 5
    if kind in FLAT:
        edge, n = outline(kind, math.atan2(z, y)), 3.2
        return ((abs(x) / 0.94) ** n + (math.hypot(y, z) / edge) ** n) ** (-1 / n)
    return 1.0


def muzzle_of(kind):
    """The egg of a muzzle: ((forward, up) of its middle, half its size), for a head of radius 1; or None."""
    return {
        "short": ((0.74, -0.42), (0.34, 0.46, 0.33)), "long": ((0.74, -0.4), (0.62, 0.42, 0.34)),
        "pig": ((0.76, -0.36), (0.42, 0.52, 0.4)), "snout": ((0.72, -0.38), (0.72, 0.52, 0.36)),
    }.get(kind)  # fmt: skip


def surface(kind, muzzle, way):
    """How far out the face is in a direction, with the muzzle on it."""
    r = out_to(kind, *way)
    m = muzzle_of(muzzle)
    if m:
        (cx, cz), (a, b, c) = m
        x, y, z = way
        q = (x / a) ** 2 + (y / b) ** 2 + (z / c) ** 2
        h = x * cx / a**2 + z * cz / c**2
        k = (cx / a) ** 2 + (cz / c) ** 2 - 1
        root = h * h - q * k
        if root > 0:
            r = max(r, (h + math.sqrt(root)) / q)
    return r


def ahead(kind, y, z):
    """The front of a head at (left, up), as a share of its radius; the eyes lie on it."""
    x = math.sqrt(max(0.0, 1 - y * y - z * z))
    for _ in range(12):
        n = math.sqrt(x * x + y * y + z * z) or 1.0
        r = out_to(kind, x / n, y / n, z / n)
        x = math.sqrt(max(0.0, r * r - y * y - z * z))
    return x


def fits(b, worn):
    """The clothes that such a body can have on: no trousers without legs, nothing but hats without arms."""
    worn = {k: v for k, v in worn.items()}
    if b["under"] != "two":
        worn.pop("bottom", None)
        worn.pop("shoes", None)
        if worn.get("top", {}).get("kind") == "dress":
            worn.pop("top")
    if not b["arms"]:
        for k in ("top", "bottom", "shoes", "extra"):
            worn.pop(k, None)
    if b["head"] in NO_HAIR:
        worn.pop("hair", None)
    return worn
