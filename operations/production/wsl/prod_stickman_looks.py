"""What the characters of prod ai stickman can wear: names, usual colours and whole outfits. Plain
data, no Blender (prod_stickman_clothes.py makes the clothes, prod_stickman_test.py checks this)."""

TOPS = {"tshirt": "#3b82c4", "shirt": "#f2f4f7", "polo": "#2f8f5b", "hoodie": "#6b5bd2", "suit": "#26324a", "coat": "#f4f6f8", "vest": "#ff7a1a", "dress": "#d9467a", "scrubs": "#2f9c95"}  # fmt: skip
BOTTOMS = {
    "trousers": "#39424f",
    "jeans": "#35578c",
    "shorts": "#c7a15a",
    "skirt": "#26324a",
}
SHOES = {
    "sneakers": "#f5f5f5",
    "leather": "#2a1a12",
    "boots": "#5a3a22",
    "slippers": "#e59aa8",
}
HAIR = {"short": "#2b1d16", "long": "#2b1d16", "bob": "#2b1d16", "ponytail": "#2b1d16", "bun": "#2b1d16", "spiky": "#2b1d16", "curly": "#2b1d16"}  # fmt: skip
WEAR = {"cap": "#2f7de1", "beanie": "#c0392b", "helmet": "#ff7a1a", "chef": "#fafafa", "crown": "#e8b321", "bow": "#c22a5a",
        "glasses": "#1b1b1f", "sunglasses": "#0b0b0d", "headphones": "#22252b", "mustache": "#2b1d16", "blush": "#ff9d9d", "tired": "#8d7a9c"}  # fmt: skip
EXTRA = {"tie": "#b3202c", "bowtie": "#b3202c", "backpack": "#d2463c", "apron": "#3f6b57", "belt": "#3a2416", "badge": "#2f7de1", "stethoscope": "#33415c"}  # fmt: skip
BODIES = (
    "adult",
    "child",
    "teen",
    "elder",
    "big",
    "tall",
)  # their sizes: prod_stickman_body.py
ONE = {"top": TOPS, "bottom": BOTTOMS, "shoes": SHOES, "hair": HAIR}  # one of each
MANY = {"wear": WEAR, "extra": EXTRA}  # one or a list
HATS = ("cap", "beanie", "helmet", "chef", "crown", "bow")

OUTFITS = {
    "casual": {"top": "tshirt", "bottom": "jeans", "shoes": "sneakers"},
    "hoodie": {"top": "hoodie", "bottom": "trousers", "shoes": "sneakers"},
    "office": {"top": "shirt", "bottom": "trousers", "shoes": "leather", "extra": ["tie", "belt"]},
    "suit": {"top": "suit", "bottom": {"kind": "trousers", "color": "#26324a"}, "shoes": "leather", "extra": "tie"},
    "student": {"top": "shirt", "bottom": {"kind": "shorts", "color": "#1f3a7a"}, "shoes": {"kind": "sneakers", "color": "#1d1d20"}, "extra": "backpack"},
    "schoolgirl": {"top": "shirt", "bottom": "skirt", "shoes": "leather", "extra": ["bowtie", "backpack"]},
    "doctor": {"top": "coat", "bottom": {"kind": "trousers", "color": "#5f93a8"}, "shoes": {"kind": "sneakers", "color": "#f5f5f5"}, "extra": ["badge", "stethoscope"]},
    "nurse": {"top": "scrubs", "bottom": {"kind": "trousers", "color": "#2f9c95"}, "shoes": {"kind": "sneakers", "color": "#f5f5f5"}, "extra": "badge"},
    "engineer": {"top": "vest", "bottom": "jeans", "shoes": "boots", "wear": {"kind": "helmet", "color": "#f2b632"}, "extra": "badge"},
    "teacher": {"top": {"kind": "shirt", "color": "#f6e7c1"}, "bottom": {"kind": "trousers", "color": "#6b4a35"}, "shoes": "leather", "wear": "glasses", "extra": ["tie", "badge"]},
    "seller": {"top": {"kind": "polo", "color": "#e2574c"}, "bottom": "jeans", "shoes": "sneakers", "extra": "apron"},
    "chef": {"top": {"kind": "shirt", "color": "#fafafa"}, "bottom": "trousers", "shoes": "leather", "wear": "chef", "extra": "apron"},
    "rider": {"top": "vest", "bottom": "trousers", "shoes": "boots", "wear": "helmet", "extra": {"kind": "backpack", "color": "#ff7a1a"}},
    "pajamas": {"top": {"kind": "shirt", "color": "#8fb7e8"}, "bottom": {"kind": "trousers", "color": "#8fb7e8"}, "shoes": "slippers"},
    "sport": {"top": {"kind": "tshirt", "color": "#e23b3b"}, "bottom": {"kind": "shorts", "color": "#1d1d20"}, "shoes": "sneakers"},
    "party": {"top": "dress", "shoes": {"kind": "leather", "color": "#8a1f4a"}},
}  # fmt: skip


def dressed(given, fail, where):
    """{top, bottom, shoes, hair, wear, extra} as {kind, color} (wear and extra: lists of it), from an
    outfit: and what is said beside it, which goes before the outfit. none takes a part away."""
    name = given.get("outfit")
    if name is not None and (not isinstance(name, str) or name not in OUTFITS):
        fail(f"{where}.outfit: {', '.join(OUTFITS)}, not {name!r}")
    want, out = (
        {**OUTFITS.get(name, {}), **{k: given[k] for k in (*ONE, *MANY) if k in given}},
        {},
    )

    def piece(v, k, names):
        v = {"kind": v} if isinstance(v, str) else v
        if (
            not isinstance(v, dict)
            or set(v) - {"kind", "color"}
            or not isinstance(v.get("kind"), str)
            or v["kind"] not in names
        ):
            fail(
                f'{where}.{k}: none, {", ".join(names)}, or {{kind: .., color: "#rrggbb"}}, not {v!r}'
            )
        return {"kind": v["kind"], "color": v.get("color", names[v["kind"]])}

    for k, names in ONE.items():
        if want.get(k) not in (None, "none", False):
            out[k] = piece(want[k], k, names)
    for k, names in MANY.items():
        rows = want.get(k)
        rows = rows if isinstance(rows, list) else [rows]
        rows = [piece(v, k, names) for v in rows if v not in (None, "none", False)]
        if len({r["kind"] for r in rows}) < len(rows):
            fail(f"{where}.{k}: the same thing twice")
        if rows:
            out[k] = rows
    if sum(r["kind"] in HATS for r in out.get("wear", [])) > 1:
        fail(f"{where}.wear: one thing on top of the head: {', '.join(HATS)}")
    return out
