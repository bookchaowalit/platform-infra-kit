"""prod-ai stickman: a story played by a 3D stickman, from one text file (stickman.yaml).

  size: 1080x1920            # 1920x1080 for a wide clip; fps (30; 60 is smoother and takes twice as long), samples and quality are optional too
  place: {kind: street, time: night}     # street, room, office, cafe, city, map or studio (color: "#f2b632"); night, dusk, day
  character: {skin: "#f3f3f0", scarf: "#f27c1e"}
  music: {make: "playful quirky ukulele, light percussion", bpm: 112}    # or music: song.mp3 (pushed)
  shots:
    s01: {seconds: 3.5, do: walk, mood: happy, camera: side, say: "วันเงินเดือนออก"}
    s02:
      seconds: 3
      camera: close
      do:                    # one thing after another; at: seconds from the start of the shot
        - {move: stand, hold: phone}
        - {at: 1, move: shock, mood: shocked, hold: phone}
      say:
        - {text: "เช็กยอดสักหน่อย", to: 1}
        - {at: 1.2, text: "เหลือ 27 บาท?!", color: "#ffd030"}
    s03: {seconds: 3, do: sit, mood: sad, say: "เพิ่งวันที่ 3 เอง..."}

Two who talk to each other: say who speaks, the rest follows by itself (the time, the mouths, who
listens, whom the camera shows, the captions):

  friend: {skin: "#ffd98a", scarf: "#2f7de1", wear: cap}       # how the second one looks
  shots:
    s04:
      talk:
        - {who: me, voice: a1.wav, text: "ยืมเงินหน่อยสิ", mood: happy}
        - {who: friend, voice: b1.wav, text: "อีกแล้วเหรอ", mood: angry, do: point}
        - {who: me, text: "ครั้งสุดท้ายแล้ว", mood: sad}      # no voice: the mouth moves by itself

talk     the lines in order: who (me or friend) and text, voice or both; mood, do, hold and fx of who
         speaks; at and seconds to set the time by hand; camera: me, friend or both for that line
friend   on a shot: what the second one does, a move or {do, mood, hold, fx} as for the first. Both are
         in a shot that has friend or talk; do: walk for both makes them walk side by side
third    one more: third: on the story says how it looks, who: third speaks, and third: on a shot is what
         it does. It stands between the two; there is no ride, chart or map with three
body     of character, friend and third: adult child teen elder (a round back, grey hair) big tall
touch    two of them, on a shot: touch: hug or {do: hug, at: 1, seconds: 1.6, who: [me, friend]}. do: hug
         shake (hands) highfive push (by: who pushes); a list for one after another. at: when they meet,
         they come close and go back by themselves; both stand, with empty hands
pet      on a shot: pet: dog, or a list like [{kind: cat, do: sleep, at: 0.9, color: "#e8a14a"}]. kind: dog
         cat rabbit chicken buffalo elephant; do: stand sit sleep walk run jump call (with its voice). It
         goes along with who walks; at: metres to the right (-: left)
outfit   whole clothes for character, friend and third: casual hoodie office suit student schoolgirl doctor chef
         rider pajamas sport party nurse engineer teacher
         seller. On a shot, outfit: (and friend: {outfit: ..}) changes them for that
         shot; the skin stays, and the hair unless hair: is named there. A shot takes single pieces too: outfit: {top: polo, bottom: jeans}
top      tshirt shirt polo hoodie suit coat vest dress scrubs
bottom   trousers jeans shorts skirt
shoes    sneakers leather boots slippers
hair     short long bob ponytail bun spiky curly
wear     cap beanie helmet chef crown bow (one of these) glasses sunglasses headphones mustache blush tired (dark rings under
         the eyes): one or a list
extra    tie bowtie backpack apron belt badge stethoscope: one or a list
         a piece in another color: top: {kind: tshirt, color: "#e23b3b"}; none takes a piece of the
         outfit away. Who has a top wears no scarf unless scarf: has a color
pitch    how much higher (or lower: -) the voice of character or friend is made, in semitones: with
         friend: {pitch: 5} one person can speak both
do       stand walk run wave cheer shock sit point think talk listen type drink eat give take sleep fall laugh
         cry dance (type brings a desk with a laptop, sleep a bed), and: wai bow clap jump shrug facepalm
         salute crossed hips kneel yawn show punch kick squat agree refuse look
moves    moves of your own, on the story or in a series (then every episode has them), as key poses:
         moves: {fan: {keys: [{at: 0}, {at: 0.3, right: [0.34, -0.14, 1.42]}, {at: 0.5}], again: 0}}, then
         do: fan. A key says what is not as in standing (prod_stickman_library.py); again: repeats from there
hand     on a shot, a move, a line or friend: the fingers of a raised hand: point open fist peace three four thumb
         together mitten (none), or 0 to 5. fingers: true on the story gives each move the hand that fits it
effect   on a shot: effect: fire, or up to five {kind, at, seconds, x (metres to the right), up, back, size,
         color}. kind: fire smoke steam fountain splash explosion sparks dust confetti magic fireworks, or
         break with thing: vase glass plate egg heart (it falls from up: metres and breaks at at:)
blur     true, on the story or a shot: what moves fast is smeared, as in a film (it takes longer)
mood     calm happy sad angry worried shocked sleepy excited scared confused annoyed smug shy bored love evil
         (left out: what fits the move)
gaze     where the eyes look, beside mood on a shot, a move, a line or friend: ahead camera up down left
         right me friend third (left out: at who speaks, at the camera for one alone, as the mood goes)
face     on the story: cartoon (as usual: eyes with whites, pupils and lids, a mouth with teeth), simple (small dark
         eyes with a glint, thick brows, as chibi has) or dots
         (the plain one: two dots and a mouth)
hold     phone money cup burger bag box sign (sign: "..." on the shot has its words) book key flower
         umbrella cane gift balloon microphone trophy clipboard. drink, eat, give and
         take hold a cup, a burger or money by themselves; hold: none leaves the hand empty
fx       exclaim question sweat tears zzz over the head or on it (cry brings tears, sleep zzz; none)
zoom     the second at which the camera jumps in on the face, for the joke
sound    more effects on the shot: [{at: 1.2, play: cash}]. play: step thud whoosh pop ding keys sip bite
         boing cash sad tada clap rain wind thunder bark meow cluck moo trumpet horn bell creak whisper heart laugh knock breath lid, or a pushed file; level: dB;
         every: 0.8 (or [1, 0.5], faster and faster) and until: say it again and again. The moves have their own sounds: sounds: off
         on the story leaves those out
pov      on a shot, with camera: pov: the picture is what me sees. Nobody sees me, only my hands; friend: (and
         third:) stands in front and looks at the camera, talk: works as usual (what me says is heard)
         pov: {hands: [{at: 0, hold: paper, words: {title: "ใบจอง", big: "เตียงคู่", sub: "3 คืน", lines: ["เช็กอิน 10 ธ.ค."],
         color: "#2f6fd0"}}, {at: 2, do: give}, {at: 3.5, do: wai}], look: [ahead, ..], counter: true, shelf: garland}
         hands: do: none hold give take drink point press wave open thumb wai; hold: paper ticket phone (these have
         words) money cup burger bowl (of food) box gift key flower trophy shoes; side: right left both. A thing stays in the hand until
         give. look: ahead hands down feet up left right, or [{at: 1, to: down}]; come: the seconds it takes to walk up to
         friend; counter: true or {color, goods: [..]}: a table between the two; shelf: goods or {goods, color}: a
         stall full of things behind friend. goods: fruit bottle jar box bowl candle garland basket
camera   side front close wide (who walks is always seen going past); with two: talk (what talk: has by
         itself: both, then each who speaks), close (always who speaks), the others show both
film     on a shot, in place of camera: and zoom: any camera angle or technique by name, a few of them together:
         film: "Medium Close-up · Low Angle · Dolly In · 50mm · Shallow Focus · Low Key". The same in keys:
         {size, angle, side, on (me friend third both hand feet place), over (over the shoulder of), past, lens, focus,
         move (up to three; or {kind, at, seconds, much}), frame, roll, light, time, through, glass, special, cover}.
         A list is more than one camera in a shot: [{use: "Wide Shot"}, {use: "Close-up", at: 2, blend: 1}] (blend:
         it glides there; without it a cut). time: plays the shot slower, faster, backwards ...; nobody can talk in it.
         All names with pictures, in Thai: FILM=1 (library.html); FILM=move makes one group of them
morph    on a shot: somebody turns into another look while the camera runs. morph: suit, or {who: me, into:
         {body: elder, outfit: pajamas}, at: 1, seconds: 0.9, by: melt}. into: an outfit, the clothes and body as under
         character: (what is not named stays), or me, friend, third: it becomes that person. by: melt, or sweep (a line
         of light goes up the body). A list: up to 5 changes, child, teen, adult, elder. The body grows or shrinks
         with it. stays: true keeps the new look in the shots after it; else they have the usual one. Not with ride:
cut      on a shot with voice: j (its voice begins lap: seconds over the shot before, 0.5) or l (it goes on over
         the next one)
crowd    on a shot: many others, crowd: 40 or {count: 40, as: street, ...}. as: street (they walk past, both
         ways), queue (the character waits in a line), around (they stand and look), grid (in rows, in a
         studio: a share of 100 people). do: a move or a list; mood, hold; outfit: a name or a list (all
         mixed); body: a name or a list (child for a class); columns: of a grid (10); seed; groups: [{count: 20, at: 1.5, color: "#e23b3b", do: wave}]
         turn into one colour at that second, rest: "#8a8f98" what the others turn into.
         camera: crowd sees them all from above; the other cameras stay with the character
city     place: {kind: city} is a small city by a river. On a shot, houses that turn into one colour:
         city: {groups: [{share: 20, at: 1, color: "#e23b3b"}], rest: "#9aa3ad"} (share: of 100 houses)
map      place: {kind: map, of: thailand} (or world). On a shot: map: {stand: where the character is,
         areas: [{name: ภูเก็ต, at: 1, color: "#e23b3b", up: 2, label: "ภูเก็ต", people: 1}], rest: the
         colour of all others, show: [the areas that camera: above comes close to]}
         camera: above sees a city or a map from high up, fly comes down from there to the character
chart    in place: {kind: studio}, beside the character: chart: {kind: bars, title: "..", unit: " คน",
         data: [{label: "2567", value: 462240, color: "#2f7de1", at: 0.5}, ...]}. kind: bars (to 6), line
         (to 12 points; color, least: where it starts, 0) or pie (to 6; shares are worked out). at: when it
         begins; decimals; most: the value at the top. The parts grow and their numbers run by themselves
number   a big number that runs, over the picture of any shot without a chart: number: {to: 16830,
         from: 0, at: 0.3, seconds: 1.2, before: "+", after: "ล้านบาทต่อวัน", decimals: 0, color: "#ffe45c"}. title: ".." (or card: true) puts it on a card
ride     on a shot in place street, road or studio: what the characters are in or on, and the camera goes
         with it: ride: motorbike or {kind: tuktuk, color: "#2456c9", speed: 5, start: 1, stop: 4,
         driver: friend}. kind: car taxi pickup motorbike bicycle tuktuk bus; speed: metres a second (0:
         it stands); start, stop: the second it sets off, and stands again. With friend: both ride, me
         drives unless driver: friend (a bicycle has one seat, a bus is driven by somebody else). On a
         motorbike both get a helmet; helmet: false leaves it out. do: stand (hands on the wheel) wave cheer
         shock point think talk listen drink eat laugh cry
traffic  others behind the characters on a street, a road or in a studio: traffic: [{kind: taxi, at: -6,
         speed: 4, color: ..}]. at: metres from the middle; speed below 0 comes the other way, 0 is
         parked (a motorbike, a bicycle and a tuktuk only stand there)
voice    a pushed sound file of the shot: it plays over the music, which goes down under it, and
         a shot without seconds is as long as the voice. The mouth follows it
lips     words (what is said, heard by Whisper), loud (only how loud it is: quicker, and for sounds that
         are no words) or off; language: th, en or ja for the whole story. What was heard is in
         words/<voice>.srt: correct it and push it when the mouth is wrong
at       metres along the place (0): another spot of the same street or room
place    on a shot: another place for that shot alone. Also: classroom hospital market shop train beach park
         road temple curve (a road that winds up a hill) kitchen gym bank airport, and to be afraid in: forest ruin_yard ruin
         doorstep (outside, before the shut door of the ruin; shoes: 0 to 3 pairs of them; ruin_yard takes
         shoes too: on a mat before the eyes, for pov: {through: peephole}).
         ruin has a door: ajar (as usual), or shut; under: light or feet (somebody stands behind it); keys: 0 to 3 on
         the wall beside it; knob: turn (somebody tries it); bed: empty or paper (a sheet of paper on the
         pillow); peephole: true (a lens in the door); note: true (a sheet of rules stuck on the door) or 1.4 (until
         somebody takes it at that second); knocked: 0.5 (the door shakes with the sound knock at that second);
         table: empty, true (that sheet lies on a small table by the bed) or 2.1 (from that second on); sky: dark (a
         night without the bright moon in the window); lit: door, keys, clock or table, or a list (lamp light falls on
         what a viewer has to look at; the rest stays dark). ruin_yard: watcher: false (nobody stands in the lit window);
         feet: bare, tight (the heel stays out of the first pair) or fit (into the last one), for pov: {look: feet};
         bin: shut, open (and empty) or 2.5 (a pair drops into it, its lid shuts at that second); prints: true (muddy
         soles with a star in the heel go away from the door):
         place: {kind: ruin, door: shut, under: feet, keys: 2}. By day nobody stands in the window of ruin_yard, and feet
         need camera: pov. bus_stop (a shelter at a dark road, with weather: rain dry under its roof, for pov): view: road,
         bench (along the bench) or away (after the bus); bus: coming (its lamps, far away), stops (and opens its door),
         open, 3.2 (its door is shut at that second) or leaves: nobody drives it; woman: bench (at its end, wet, a puddle
         under her alone), gone (only the puddle is left) or steps (on the bus); hand: true (held out) or 1 (it sinks from then on); lit: true or 0.6 (from
         that second the light of the bus falls on her, before it she is a shape); says: 2.4 (her mouth moves until then);
         prints: true (muddy soles with that star go up the steps); feet: true (mine, in red shoes that are too small);
         step: 0.8 (one of them goes to the bus by itself and is pulled back); sign: words of the timetable. Outdoors: weather: rain storm (with lightning) snow wind
intro    a picture before the first shot: intro: "words", or {title, sub, name, logo: logo.png, color,
         seconds: 1.8, voice}; outro: the same at the end, with button: "กดติดตาม". channel: {name, logo,
         color} on the story is used by both; intro: true shows only the channel
look     how it is drawn, on the story or on a shot: 3d (as usual), 2.5d (a drawing with ink lines and two
         tones in a set with depth) or 2d (flat colours, seen straight from the front)
split    a shot of two pictures beside each other, to compare two people: split: [{do: stand, mood: sad,
         number: {to: 100000, title: "เงินเข้า", after: "บาท"}}, {do: wave, place: {kind: market}, ..}].
         The left one shows the character, the right one friend (who: says otherwise); each half has do,
         mood, hold, fx, gaze, outfit, place, camera, number, tag, sign, pet and zoom of its own. The shot
         itself has seconds or voice (told by nobody in the picture), say, sound, headline
tag      on character, friend and third: the name on a plate over the head: tag: หมอ, or {text, color}.
         tags: false on a shot leaves them out
headline big words at the top, on a shot or on the story for all of them; none on a shot leaves it out
*word*   in say, text and headline: a key word in another colour
backdrop on the story: full, or soft: a set in paler colours than the characters (as usual with chibi, in
         2.5d and 2d; not the studio, a map or the city from above)
style    the body, for the whole story: round (as usual), chibi (a head a little large, a simple face
         with pink cheeks and ears, a bold line and soft shading; look: 2.5d unless you say otherwise), line (thin black lines and a white head, on
         white, look: 2d and face: dots unless you say otherwise; of clothes only hair and what is on
         the head) or block (made of boxes, like a figure in a block game; clothes are its colours)
transition  how one shot goes over into the next: none fade black white slide up wipe right circle iris clock
         doors zoom blur pixel grain heart object (something dark goes past) whip flash glitch smash (a cut with a thud);
         on the story for all of them, on a shot for the change into that one. The clip stays as long
recorded true: the voices are recordings of a person: silence at the ends, hum and hiss are taken out and
         all are equally loud (the clean ones are in voices/). A voice that is not there yet: PREVIEW=1
         works without it, and record.txt says what to read into which file

series   the name of a series (prod series): cast: [ton, fah] puts its people in the place of character, friend
         and third, and their names can stand for me, friend and third everywhere; place: ton_room and outfit:
         gym are its places and clothes. What the story says itself goes before what the series says.
         episode: {number, title, happened: "what the next ones must know"} is kept with the series
who      on a shot with one alone: friend (or third): that one is in it instead of character

PREVIEW=1 makes three small pictures of each shot in a minute or two (preview.jpg): look at them
before the full render, which takes about 7 seconds a frame.

ANIMATIC=1 makes the whole clip as a draft, <project>_animatic.mp4: a small picture every half second
(STEP=0.5) with the real voices, captions, sounds and music, the name and the seconds of each shot below,
and timing.txt. Judge the pace with it before the full render; the music is kept for that one.

Every run looks whether the story holds together (continuity.txt): clothes, hair and things in the hand from
shot to shot, the time of day, words that differ from the voice, captions too fast to read, heads cut off or
over each other, captions over a face, and who looks different from the series. It never stops a job.

COLORS=1 shows how the whole story feels before it is rendered, in a minute or two and without the voices:
colors.jpg (the colours of each shot along the clip, the moods of each person, a picture of each shot),
places.jpg (every place in the light the story uses, and in the other times of day) and colors.txt (the
colour codes, and where colour and mood do not go together).

SHEET=1 with a series draws who and what is in it (sheet.jpg): each person in four moods and all named
clothes, and every place.

INTO=en makes the same clip in another language. The first run writes words.en.yaml, every text on the screen:
translate it, push it, run it again. Voices: a1.en.wav beside a1.wav, all or none (none: only the words change).

MASTER=1 also makes, from the finished shots, what others ask for: master/ (ProRes with and without captions,
voice, music and effects apart, 5.1 sound, .srt) and press/ (a picture of each shot, press.txt) as a zip.

HDR=1 also makes <project>_hdr.mp4 for bright screens (Rec.2100 PQ, 10 bit; YouTube takes it): the shots are drawn
once more, so fire, blasts and fireworks shine more than white. RECORD=1 makes record.pdf to read all of the voices from in one go; the one recording, pushed as take.m4a, is cut
into the voices by itself (prod_stickman_takes.py). WATCH=1 has two small models look at the acting, the timing and the ending first (prod_stickman_watch.py):
watch.txt and acting.jpg. DRAW=<shot> makes sheets to draw that shot on by hand, picture by picture
(prod_drawn.py, prod ai drawn reads them back; the shot then says  drawn: {files: name, hold: 2, at: 0, loop: false, over: true};
over: false shows the drawings alone). CINEMA=1 (with all of MASTER=1) makes cinema/: X'Y'Z'
pictures and six sounds for the lab that makes a cinema's package; fps: 24 suits every cinema, some GB for a minute.

SEEN=1 asks whether the pictures show what the words name (prod_stickman_seen.py, seen.txt). Each shot with words says
see: [a peephole in the door, two keys] or see: none, and hidden: [who knocks] for what is not shown, or is strange, on purpose.
The full clip is made only after SEEN=1 has passed for this very story and with OK=1, the owner's yes to the
draft. UNSEEN=1 goes past both, for a test or when the owner says so.

Output: <project>_stickman.mp4 (captions and sound in it), captions.ass, shots/<shot>.mp4 without
captions, shots/<shot>.blend to open in Blender, music.wav, check.jpg, stickman.json, stickman.txt.
A shot whose own lines did not change is taken from the job's earlier version, so new words, a new
voice or new music are made in seconds.

SAMPLES=40 (more: cleaner, slower); QUALITY=0.67: share of the size that is rendered, then enlarged;
LUFS=-14; FORCE=1: make everything again.
"""

import contextlib
import itertools
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from itertools import pairwise

import prod_drawn as byhand
import prod_character_cast as roster
import prod_scene as ps
import prod_stickman_being as beings
import prod_stickman_body as bodies
import prod_stickman_cards as cards
import prod_stickman_chart as charts
import prod_stickman_cinema as cinema
import prod_stickman_check as checking
import prod_stickman_crowd as people
import prod_stickman_effects as blasts
import prod_stickman_film as film
import prod_stickman_feel as feel
import prod_stickman_into as other
import prod_stickman_library as poses
import prod_stickman_looks as wardrobe
import prod_stickman_map as atlas
import prod_stickman_master as masters
import prod_stickman_morph as morph
import prod_stickman_moves as moves
import prod_stickman_pet as pets
import prod_stickman_pov as pov
import prod_stickman_ride as rides
import prod_stickman_seen as seeing
import prod_stickman_series as library
import prod_stickman_sounds as effects
import prod_stickman_takes as takes
import prod_stickman_talk as talk
import prod_stickman_voice as recordings
import prod_stickman_words as writing
from prod_3d import BLENDER, HERE, env_num, fail

MUSIC = 2  # the same for the music, which does not change with the pictures
VERSION = 3  # part of every key: raise it when the same input would give another result
NAMES = ("stickman.yaml", "stickman.yml", "stickman.txt")
SOUNDS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
LIPS, LANGUAGES = ("words", "loud", "off"), ("th", "en", "ja")
PLACES = ("street", "room", "office", "cafe", "studio", "city", "map",
          "classroom", "hospital", "market", "shop", "train", "beach", "park", "road", "temple", "curve",
          "kitchen", "gym", "bank", "airport", "forest", "ruin_yard", "ruin", "doorstep", "bus_stop")  # fmt: skip
WEATHER = ("none", "rain", "storm", "snow", "wind")
OPEN = (
    "street",
    "market",
    "beach",
    "park",
    "road",
    "temple",
    "curve",
    "forest",
    "ruin_yard",
    "bus_stop",
)  # where there is weather
TIMES = ("night", "dusk", "day")
SIGN = (1080, 660)  # the picture on a sign
CAMERAS = (
    "side",
    "front",
    "close",
    "wide",
    "talk",
    "crowd",
    "above",
    "fly",
    "chart",
    "pov",
)
HIGH = ("above", "fly")  # they see all of a city or a map
CLOTHES = {"outfit", "top", "bottom", "shoes", "hair", "wear", "extra"}
USUAL = {
    "character": ("#f3f3f0", "#f27c1e", "none"),
    "friend": ("#ffd98a", "#2f7de1", "cap"),
    "third": ("#ffc9b0", "#3fa35b", "bow"),
}
LINE_COLOR = {"me": "#ffffff", "friend": "#ffe08a", "third": "#a9e5ff"}
REACH = {
    "street": 26,
    "room": 24,
    "office": 24,
    "cafe": 24,
    "studio": 36,
    "city": 14,
    "map": 3,
    "classroom": 20,
    "hospital": 20,
    "market": 24,
    "shop": 20,
    "train": 18,
    "beach": 34,
    "park": 38,
    "road": 130,
    "temple": 36,
    "curve": 36,
    "kitchen": 18,
    "gym": 18,
    "bank": 18,
    "airport": 18,
    "forest": 32,
    "ruin_yard": 30,
    "bus_stop": 30,
    "ruin": 22,
    "doorstep": 22,
}  # metres from the middle that are built
FITS = {"walk": "happy", "run": "worried", "wave": "happy", "cheer": "happy", "shock": "shocked", "sit": "sad", "drink": "happy", "eat": "happy",
        "give": "happy", "take": "happy", "sleep": "sleepy", "fall": "shocked", "laugh": "happy", "cry": "sad", "dance": "happy", **poses.FITS}  # fmt: skip
LOOKS = ("3d", "2.5d", "2d")
FACES = ("cartoon", "simple", "dots")
STYLES = ("round", "line", "block", "chibi")
PALE = {"character": "#ffdcb8", "friend": "#ffe8d2", "third": "#e8b48c"}
BACKDROPS = ("full", "soft")
IN_BOXES = {"character": {"skin": "#f2c08f", "outfit": "casual", "hair": "short"}, "friend": {"skin": "#f7cfa6", "outfit": "party", "hair": "long"}, "third": {"skin": "#c98d5e", "outfit": "hoodie", "hair": "spiky"}}  # fmt: skip
PROPS = {"ruin": ("door", "under", "keys", "knob", "bed", "peephole", "note", "knocked", "table", "sky", "lit"), "doorstep": ("shoes",), "ruin_yard": ("shoes", "watcher", "feet", "bin", "prints"), "bus_stop": ("view", "bus", "woman", "hand", "lit", "says", "prints", "feet", "step", "sign")}  # fmt: skip
DOOR = list(dict.fromkeys(k for has in PROPS.values() for k in has))
KNOB = ("still", "turn")
BED = ("none", "empty", "paper")
SKY = ("moonlit", "dark")
LIT = ("door", "keys", "clock", "table")
FEET = ("none", "bare", "tight", "fit")
BIN = ("none", "shut", "open")
VIEWS = ("road", "bench", "away")  # of bus_stop: what the eyes look along
BUSES = ("none", "coming", "stops", "open", "leaves")
WOMAN = ("none", "bench", "gone", "steps")
DOORS = ("ajar", "shut")
UNDER = ("none", "light", "feet")
KEYS = {
    "top": {"size", "fps", "samples", "quality", "place", "character", "friend", "third", "music", "language", "sounds", "shots",
            "channel", "intro", "outro", "transition", "recorded", "look", "face", "style", "backdrop", "headline", "series", "cast", "episode",
            "moves", "fingers", "blur"},
    "place": {"kind", "time", "color", "seed", "of", "weather", *DOOR},
    "character": {"skin", "scarf", "pitch", "body", "tag", "being"} | CLOTHES,
    "tag": {"text", "color"},
    "headline": {"text", "color"},
    "half": {"effect", "who", "do", "mood", "hold", "fx", "gaze", "hand", "outfit", "place", "camera", "at", "sign", "pet", "zoom", "number", "tag", "film"},
    "channel": {"name", "logo", "color"},
    "card": {"title", "sub", "button", "name", "logo", "color", "seconds", "voice"},
    "touch": {"do", "at", "seconds", "who", "by"},
    "pet": {"kind", "do", "at", "color"},
    "friend": {"do", "mood", "hold", "fx", "outfit", "gaze", "hand"},
    "line": {"who", "text", "voice", "at", "seconds", "do", "mood", "hold", "fx", "color", "camera", "gaze", "hand"},
    "music": {"make", "bpm", "seed", "file", "level"},
    "shot": {"seconds", "do", "mood", "hold", "camera", "say", "voice", "lips", "at", "place", "fx", "sign", "zoom", "sound", "friend", "talk", "outfit", "crowd", "city", "map", "chart", "number", "ride", "traffic",
             "third", "touch", "pet", "morph", "transition", "look", "gaze", "split", "headline", "tags", "who", "hand", "effect", "blur", "drawn", "pov", "film", "cut", "lap", "see", "hidden"},
    "drawn": {"files", "hold", "at", "loop", "over"},
    "effect": {"kind", "at", "seconds", "x", "up", "back", "size", "color", "thing"},
    "map": {"stand", "areas", "rest", "show"},
    "area": {"name", "at", "color", "up", "label", "people", "do", "mood"},
    "city": {"groups", "rest"},
    "share": {"share", "at", "color"},
    "crowd": {"count", "as", "do", "mood", "hold", "outfit", "columns", "seed", "groups", "rest", "body"},
    "group": {"count", "at", "color", "do", "mood"},
    "chart": {"kind", "title", "unit", "decimals", "at", "most", "least", "color", "data"},
    "row": {"label", "value", "color", "at"},
    "number": {"from", "to", "at", "seconds", "before", "after", "decimals", "color", "title", "card"},
    "ride": {"kind", "color", "speed", "start", "stop", "driver", "helmet"},
    "vehicle": {"kind", "at", "speed", "color"},
    "morph": {"who", "into", "at", "seconds", "by", "stays"},
    "act": {"at", "move", "mood", "hold", "fx", "gaze", "hand"},
    "sound": {"at", "play", "level", "every", "until"},
    "say": {"at", "to", "text", "color", "where"},
}  # fmt: skip


# ---------- reading stickman.yaml ----------


def one_of(v, where, allowed):
    if v not in allowed:
        fail(f"{where}: {', '.join(allowed)}, not {v!r}")
    return v


def pushed(v, where, src):
    if not isinstance(v, str) or "/" in v or "\\" in v or v.startswith("."):
        fail(f"{where}: the name of a pushed sound file, not {v!r}")
    if pathlib.Path(v).suffix.lower() not in SOUNDS:
        fail(f"{where}: a sound file ({', '.join(sorted(SOUNDS))}), not {v}")
    if not (src / v).is_file():
        fail(f"{where}: {v} is not in the project; push it first")
    return v


def on_the_step(v, shoes, where):
    """What else lies before the door of ruin_yard: the feet of who looks, a dustbin, prints of muddy soles."""
    feet = one_of(v.get("feet") or FEET[0], f"{where}.feet", FEET)
    if feet in ("tight", "fit") and not shoes:
        fail(f"{where}.feet: {feet}: there have to be shoes to step into: shoes: 1")
    if not isinstance(v.get("prints", False), bool):
        fail(f"{where}.prints: true: muddy prints of shoes go away from the door")
    lid = v.get("bin")
    if lid is None or isinstance(lid, str | bool):
        lid = one_of(lid or BIN[0], f"{where}.bin", BIN)
    else:  # the second at which its lid shuts over the shoes
        lid = ps.number(lid, f"{where}.bin", 2, 60)
    return {
        **({"feet": feet} if feet != FEET[0] else {}),
        **({"bin": lid} if lid != BIN[0] else {}),
        **({"prints": True} if v.get("prints") else {}),
    }


def at_the_stop(v, where):
    """The bus stop: where the eyes look, the bus and its door, and the woman who waits there."""
    view = one_of(v.get("view") or VIEWS[0], f"{where}.view", VIEWS)
    bus = v.get("bus")
    if bus is None or isinstance(bus, str | bool):
        bus = one_of(bus or BUSES[0], f"{where}.bus", BUSES)
    else:  # the second at which its door is shut
        bus = ps.number(bus, f"{where}.bus", 0.6, 60)
    woman = one_of(v.get("woman") or WOMAN[0], f"{where}.woman", WOMAN)
    opens = bus not in ("none", "coming", "leaves")
    if woman == "steps" and bus != "open":
        fail(f"{where}.woman: steps: only on a bus whose door stays open: bus: open")
    out = {"view": view, "bus": bus, "woman": woman, "version": 2}
    for k, most in (("hand", 60), ("lit", 60), ("step", 60), ("says", 60)):
        x = v.get(k)
        if x is None or x is False:
            continue
        if k in ("hand", "lit") and x is True:
            out[k] = True
            continue
        out[k] = ps.number(x, f"{where}.{k}", 0, most)
    if "hand" in out and woman != "steps":
        fail(f"{where}.hand: only with woman: steps")
    if "says" in out and woman in ("none", "gone"):
        fail(
            f"{where}.says: the second until which the woman speaks: woman: bench or steps"
        )
    if "lit" in out and not opens:
        fail(f"{where}.lit: the light comes out of the door of the bus: bus: open")
    for k in ("prints", "feet"):
        if not isinstance(v.get(k, False), bool):
            fail(f"{where}.{k}: true or false")
        if v.get(k):
            out[k] = True
    if "prints" in out and not opens:
        fail(f"{where}.prints: on the steps of the bus: bus: open")
    if "step" in out and "feet" not in out:
        fail(f"{where}.step: the second at which a foot goes by itself: feet: true")
    if v.get("sign") is not None:
        out["sign"] = pov.words_of(v["sign"], f"{where}.sign", fail)
        if out["sign"].get("torn") or out["sign"].get("wet"):
            fail(f"{where}.sign: a timetable of tin is not torn and not wet")
        if part := pov.draw(out["sign"], "paper"):
            fail(f"{where}.sign.{part}: too long for the board: use fewer words")
    return out


def read_door(v, kind, where):
    """What the ruin and its doorstep have more: the door and what is by it, a bed, shoes before the door."""
    for k in DOOR:
        homes = [home for home, has in PROPS.items() if k in has]
        if k in v and kind not in homes:
            fail(f"{where}.{k}: only in the place {' or '.join(homes)}, not {kind}")

    def some(k, most, usual):
        n = ps.number(v.get(k, usual), f"{where}.{k}", 0, most)
        if n != int(n):
            fail(f"{where}.{k}: a whole number, 0 to {most}")
        return int(n)

    if kind == "doorstep":
        return {"shoes": some("shoes", 3, 1)}

    def moment(k):
        """true: all the time; a number: from or until that second of the shot."""
        if v.get(k) is None or v[k] is False:  # 0 is a second too
            return {}
        return {k: True if v[k] is True else ps.number(v[k], f"{where}.{k}", 0, 60)}

    if kind == "bus_stop":
        return at_the_stop(v, where)
    if kind == "ruin_yard":
        n = some("shoes", 3, 0)
        if not isinstance(v.get("watcher", True), bool):
            fail(f"{where}.watcher: false: nobody stands in the window")
        alone = {"watcher": False} if v.get("watcher") is False else {}
        # raise mat when they are drawn in another way
        return {
            **({"shoes": n, "mat": 3} if n else {}),
            **alone,
            **on_the_step(v, n, where),
            # raise by_day when its colours in daylight change
            **({"by_day": 2} if v.get("time") in ("day", "dusk") else {}),
        }
    if kind != "ruin":
        return {}
    under = one_of(UNDER[0] if v.get("under") in (None, False) else v["under"], f"{where}.under", UNDER)  # fmt: skip
    knob = one_of(v.get("knob", KNOB[0]), f"{where}.knob", KNOB)
    on = {**moment("note"), **moment("knocked")}
    if on.get("knocked") is True:
        fail(f"{where}.knocked: the second at which somebody begins to knock")
    if v.get("peephole") not in (None, False, True):
        fail(f"{where}.peephole: true: a lens to look out through is in the door")
    if v.get("peephole"):
        on["peephole"] = True
    needs = [*on, *(["under"] if under != "none" else []), *(["knob"] if knob != KNOB[0] else [])]  # fmt: skip
    shut = bool(needs)
    door = one_of(v.get("door", "shut" if shut else "ajar"), f"{where}.door", DOORS)
    if shut and door != "shut":
        fail(f"{where}.{needs[-1]}: only with a door that is shut: door: shut")
    bed = one_of(BED[0] if v.get("bed") in (None, False) else v["bed"], f"{where}.bed", BED)  # fmt: skip
    table = {"table": "empty"} if v.get("table") == "empty" else moment("table")
    sky = one_of(v.get("sky", SKY[0]), f"{where}.sky", SKY)
    lit = v.get("lit") or []
    lit = lit if isinstance(lit, list) else [lit]
    for x in lit:
        one_of(x, f"{where}.lit", LIT)
    return {
        **on,
        **table,
        **({"sky": sky} if sky != SKY[0] else {}),
        **({"lit": sorted(set(lit))} if lit else {}),
        "door": door,
        "under": under,
        "keys": some("keys", 3, 0),
        **({"knob": knob} if knob != KNOB[0] else {}),
        **({"bed": bed} if bed != BED[0] else {}),
    }


def read_place(v, where):
    v = ps.table(v, where, KEYS["place"])
    kind = one_of(v.get("kind", "street"), f"{where}.kind", PLACES)
    of = one_of(v.get("of", "thailand"), f"{where}.of", atlas.OF)
    sort = one_of({False: "none", None: "none"}.get(v.get("weather"), v.get("weather")), f"{where}.weather", WEATHER)  # fmt: skip
    if sort != "none" and kind not in OPEN:
        fail(f"{where}.weather: outdoors: {', '.join(OPEN)}, not {kind}")
    return {
        **({"weather": sort} if sort != "none" else {}),
        **({"of": of} if kind == "map" else {}),
        **read_door(v, kind, where),
        "kind": kind,
        "time": one_of(v.get("time", "night"), f"{where}.time", TIMES),
        "color": ps.colour(v.get("color", "#f2b632"), f"{where}.color"),
        "seed": int(ps.number(v.get("seed", 5), f"{where}.seed", 0, 1e6)),
    }


def read_music(v, src):
    if v is None:
        return None
    v = {"file": v} if isinstance(v, str) else ps.table(v, "music", KEYS["music"])
    level = ps.number(v.get("level", 0), "music.level", -30, 10)
    if ("file" in v) == ("make" in v):
        fail("music: a pushed file, or make: a description of new music")
    if "file" in v:
        return {"file": pushed(v["file"], "music", src), "level": level}
    if not isinstance(v["make"], str) or not v["make"].strip() or "||" in v["make"]:
        fail("music.make: one description, like 'calm lo-fi piano'")
    bpm = int(ps.number(v["bpm"], "music.bpm", 30, 300)) if "bpm" in v else None
    seed = int(ps.number(v.get("seed", 7), "music.seed", 0, 2**31 - 2))
    return {"make": v["make"].strip(), "bpm": bpm, "seed": seed, "level": level}


def picture_file(v, where, src):
    if not isinstance(v, str) or "/" in v or "\\" in v or v.startswith("."):
        fail(f"{where}: the name of a pushed picture, not {v!r}")
    if pathlib.Path(v).suffix.lower() not in cards.PICTURES:
        fail(f"{where}: a picture ({', '.join(sorted(cards.PICTURES))}), not {v}")
    if not (src / v).is_file():
        fail(f"{where}: {v} is not in the project; push it first")
    from PIL import Image

    try:
        with Image.open(src / v) as im:
            im.load()
    except (OSError, ValueError, Image.DecompressionBombError):
        fail(f"{where}: {v} is not a picture that can be read")
    return v


def read_card(v, kind, channel, src):
    """The opening or the closing picture: its words, or {title, sub, button, name, logo, ...}."""
    if v in (None, False):
        return None
    v = {} if v is True else {"title": v} if isinstance(v, str) else ps.table(v, kind, KEYS["card"])  # fmt: skip
    if v.get("name", 1) is None or v.get("logo", 1) is None:
        fail(f"{kind}: none leaves the name or the logo out")
    out = {}
    for k, most in (("title", 60), ("sub", 70), ("button", 24), ("name", 40)):
        x = v.get(k, channel.get(k))
        out[k] = None if x in (None, "none", False) else one_line(x, f"{kind}.{k}", most)  # fmt: skip
    logo = v.get("logo", channel.get("logo"))
    out["logo"] = None if logo in (None, "none", False) else picture_file(logo, f"{kind}.logo", src)  # fmt: skip
    if not any(out[k] for k in ("title", "name", "logo")):
        fail(f"{kind}: title: the words on it, or channel: with a name or a logo")
    out["color"] = ps.colour(v.get("color", channel.get("color", "#1f2a44")), f"{kind}.color")  # fmt: skip
    out["voice"] = pushed(v["voice"], f"{kind}.voice", src) if "voice" in v else None
    long = length_of(src / out["voice"]) + 0.4 if out["voice"] else 0
    out["seconds"] = ps.number(v.get("seconds", round(max(cards.USUAL[kind], long), 2)), f"{kind}.seconds", 0.8, 15)  # fmt: skip
    if long > out["seconds"] + 0.2501:  # it begins 0.15 s into the card
        fail(f"{kind}: {out['voice']} is longer than {out['seconds']:g} s; leave seconds out")  # fmt: skip
    return out


def read_drawn(v, where, usual=None):
    """How it is drawn: 3d (None, as it always was), 2.5d or 2d."""
    if v is None:
        return usual
    v = str(v).lower().replace(" ", "")
    v = one_of(v if v.endswith("d") else f"{v}d", where, LOOKS)
    return None if v == "3d" else v


def read_by_hand(v, where, src, seconds):
    """Drawings over the picture of a shot, or in its place (prod_drawn.py)."""
    if v is None:
        return None
    v = ps.table({"files": v} if isinstance(v, str) else v, where, KEYS["drawn"])
    name = v.get("files")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name) or name[-1].isdigit():  # fmt: skip
        fail(f"{where}.files: the name before the numbers: wave for wave_001.png, wave_002.png ..., not {name!r}")  # fmt: skip
    for k in ("loop", "over"):
        if not isinstance(v.get(k, True), bool):
            fail(f"{where}.{k}: true or false")
    out = {"files": name, "hold": int(ps.number(v.get("hold", 2), f"{where}.hold", 1, 24)), "at": ps.number(v.get("at", 0), f"{where}.at", 0, round(seconds - 0.1, 6)),
           "loop": v.get("loop", False), "over": v.get("over", True)}  # fmt: skip
    found = byhand.files_of(src, name)
    return {**out, "found": [str(f.resolve()) for f in found], "made_of": ps.key(*(f.read_bytes().hex() for f in found)) if found else None}  # fmt: skip


def read_change(v, where, usual=None):
    if v is None:
        return usual
    return one_of("none" if v is False else v, where, tuple(cards.CHANGES))


def read_touch(v, where, seconds, parts):
    """Two who hug, shake hands, clap hands or push: [{do, at, seconds, who, by}]. parts: {who: acts}."""
    if v is None:
        return []
    if len(parts) < 2:
        fail(f"{where}: it takes two: friend or talk")
    rows, out = v if isinstance(v, list) else [v], []
    for i, r in enumerate(rows):
        w = where if len(rows) == 1 else f"{where} {i + 1}"
        r = ps.table({"do": r} if isinstance(r, str) else r, w, KEYS["touch"])
        do = one_of(r.get("do"), f"{w}.do", tuple(bodies.TOUCHES))
        at = ps.number(r.get("at", 0.7 if seconds > 1.4 else 0), f"{w}.at", 0, round(seconds - 0.2, 3))  # fmt: skip
        pair = r.get("who", ["me", "friend"])
        if not isinstance(pair, list) or len(pair) != 2 or len({str(x) for x in pair}) != 2:  # fmt: skip
            fail(f"{w}.who: the two, like [me, friend]")
        for x in pair:
            one_of(x, f"{w}.who", tuple(parts))
        row = {"do": do, "at": at, "who": pair, "by": one_of(r.get("by", pair[0]), f"{w}.by", pair),
               "seconds": ps.number(r.get("seconds", bodies.TOUCHES[do]), f"{w}.seconds", 0.1, 60)}  # fmt: skip
        begin, end = at - bodies.IN, at + row["seconds"] + bodies.OUT
        if out and begin < out[-1]["at"] + out[-1]["seconds"] + bodies.OUT - 1e-6:
            fail(f"{w}.at: after the one before it, which ends at {out[-1]['at'] + out[-1]['seconds'] + bodies.OUT:g} s and {bodies.IN} s to come close")  # fmt: skip
        for x in pair:
            acts = parts[x]
            for k, a in enumerate(acts):
                until = acts[k + 1]["at"] + moves.FADE if k + 1 < len(acts) else math.inf  # fmt: skip
                if a["at"] >= end or until <= begin:
                    continue
                if a["move"] not in bodies.STILL:
                    fail(f"{w}: {x} does {a['move']} then: while they touch only {', '.join(bodies.STILL)}")  # fmt: skip
                if a["hold"] != "none":
                    fail(f"{w}: {x} holds a {a['hold']} then: hold: none leaves the hands free")  # fmt: skip
        out.append(row)
    return out


def read_pets(v, where, goes):
    if v is None:
        return []
    rows, out = v if isinstance(v, list) else [v], []
    if not 1 <= len(rows) <= pets.MOST:
        fail(f"{where}: one to {pets.MOST}, like [dog, {{kind: cat, do: sleep}}]")
    for i, r in enumerate(rows):
        w = where if len(rows) == 1 else f"{where} {i + 1}"
        r = ps.table({"kind": r} if isinstance(r, str) else r, w, KEYS["pet"])
        kind = one_of(r.get("kind"), f"{w}.kind", tuple(pets.KINDS))
        do = one_of(r.get("do", goes or "stand"), f"{w}.do", pets.DOES)
        if goes and do not in ("walk", "run"):
            fail(f"{w}.do: the character goes on, so it walks or runs along")
        if do == "sit" and kind not in pets.SITS:
            fail(f"{w}.do: a {kind} does not sit: stand or sleep")
        out.append({
            "kind": kind, "do": do,
            "at": ps.number(r["at"], f"{w}.at", -6, 6) if r.get("at") is not None else None,
            "color": ps.colour(r.get("color", pets.KINDS[kind]["color"]), f"{w}.color"),
        })  # fmt: skip
    return out


OWN = {}  # the moves that the story that is read now has of its own


def read_moves(v):
    out = {}
    for n, x in ps.table(v, "moves").items():
        if not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", n):
            fail(f"moves: a name in small letters, digits and _, not {n!r}")
        if n in moves.MOVES:
            fail(f"moves.{n}: there is a move of that name already: take another")
        out[n] = poses.check(x, lambda text, n=n: fail(f"moves.{n}: {text}"))
    return out


def read_hand(v, where):
    """The fingers: a shape by its name, or how many are up."""
    if isinstance(v, int) and not isinstance(v, bool) and v in poses.COUNTED:
        return poses.COUNTED[v]
    return one_of(v, where, tuple(poses.SHAPES))


def read_effects(v, where, seconds, place):
    """Fire, smoke, water, a blast or a thing that breaks, beside the characters."""
    if v is None:
        return []
    rows, out = v if isinstance(v, list) else [v], []
    if not 1 <= len(rows) <= 5:
        fail(f"{where}: one to five, like [fire, {{kind: break, at: 1.5}}]")
    if place["kind"] in ("city", "map"):
        fail(f"{where}: not in a city or on a map: they are too small for it")
    for i, r in enumerate(rows):
        w = where if len(rows) == 1 else f"{where} {i + 1}"
        r = ps.table({"kind": r} if isinstance(r, str) else r, w, KEYS["effect"])
        kind = one_of(r.get("kind"), f"{w}.kind", tuple(blasts.KINDS))
        lasts, _far, spot, colors = blasts.KINDS[kind]
        if "thing" in r and kind != "break":
            fail(f"{w}.thing: only for kind: break")
        if "seconds" in r and not lasts:
            fail(f"{w}.seconds: {kind} is over by itself")
        thing = one_of(r.get("thing", "vase"), f"{w}.thing", tuple(blasts.THINGS))
        usual = min(1.0, round(seconds / 2, 2)) if kind == "break" else 0
        at = ps.number(r.get("at", usual), f"{w}.at", 0, round(seconds - 0.1, 3))
        row = {"kind": kind, "at": at, "seconds": round(seconds - at, 3), "ends": "seconds" in r, "seed": 11 + i}  # fmt: skip
        if "seconds" in r:
            row["seconds"] = ps.number(r["seconds"], f"{w}.seconds", 0.2, round(seconds - at, 3))  # fmt: skip
        for k, low, high in (("x", -6, 6), ("up", 0, 4), ("back", -1.2, 6)):
            row[k] = ps.number(r.get(k, spot.get(k, 0)), f"{w}.{k}", low, high)
        row["size"] = ps.number(r.get("size", 1), f"{w}.size", 0.2, 4)
        base = [ps.colour(c, f"{w}.color") for c in colors]
        if kind == "break":
            base = [ps.colour(c, w) for c in blasts.THINGS[thing]]
        if "color" in r:
            c = ps.colour(r["color"], f"{w}.color")
            base = [c, *([round(x + (y - x) * k) for x, y in zip(c, (255, 255, 255))] for k in (0.3, 0.6))]  # fmt: skip
        out.append({**row, "colors": base, "mixed": "color" not in r, **({"thing": thing} if kind == "break" else {})})  # fmt: skip
    return out


def read_acts(shot, where, seconds):
    rows = shot.get("do", "stand")
    plain = isinstance(rows, str)
    rows = [{"move": rows}] if plain else rows
    if not isinstance(rows, list) or not rows:
        fail(f"{where}.do: a move, or a list of them")
    out = []
    for i, r in enumerate(rows):
        w = f"{where}.do" if plain else f"{where}.do {i + 1}"
        r = ps.table({"move": r} if isinstance(r, str) else r, w, KEYS["act"])
        move = one_of(r.get("move"), f"{w}.move", (*moves.MOVES, *OWN))
        if i and "at" not in r:
            fail(f"{w}: at: the second it begins")
        at = ps.number(r.get("at", 0), f"{w}.at", 0, seconds)
        if (i == 0 and at) or (i and at < out[-1]["at"] + 0.1):
            fail(f"{w}.at: the first move is at 0, each next one at least 0.1 s later")
        mood = r.get("mood", shot.get("mood", FITS.get(move, "calm")))
        hold = r.get("hold", shot.get("hold", moves.HOLD_OF.get(move, "none")))
        hold = one_of(hold, f"{w}.hold", moves.HOLDS)
        fx = r.get("fx", shot.get("fx", moves.FX_OF.get(move, "none")))
        if (
            move in moves.BUSY
            and hold in moves.BOTH
            and (move, hold) != ("eat", "burger")
        ):
            fail(f"{w}: {move} needs the hands: it cannot hold a {hold}")
        out.append({"at": at, "move": move, "mood": one_of(mood, f"{w}.mood", tuple(moves.MOODS)),
                    "hold": hold, "fx": one_of(fx, f"{w}.fx", moves.FX)})  # fmt: skip
        if (gaze := r.get("gaze", shot.get("gaze"))) is not None:
            out[-1]["gaze"] = one_of(gaze, f"{w}.gaze", (*feel.GAZES, *talk.WHO))
        if move in OWN:
            out[-1]["own"] = OWN[move]
        if (hand := r.get("hand", shot.get("hand"))) is not None:
            out[-1]["hand"] = read_hand(hand, f"{w}.hand")
    return out


def read_say(v, where, seconds):
    if v is None:
        return []
    rows = [{"text": v}] if isinstance(v, str) else v
    if not isinstance(rows, list):
        fail(f"{where}.say: a text, or a list of them")
    out = []
    for i, r in enumerate(rows):
        w = f"{where}.say {i + 1}"
        r = ps.table({"text": r} if isinstance(r, str) else r, w, KEYS["say"])
        if not isinstance(r.get("text"), str) or not r["text"].strip():
            fail(f"{w}: text: the words, in quotes")
        out.append({"at": ps.number(r.get("at", 0.15), f"{w}.at", 0, seconds), "to": r.get("to"),
                    "text": r["text"].strip(), "color": ps.colour(r.get("color", "#ffffff"), f"{w}.color"),
                    **({"where": "top"} if one_of(r.get("where", "low"), f"{w}.where", ("low", "top")) == "top" else {})})  # fmt: skip
    for i, r in enumerate(out):
        end = out[i + 1]["at"] if i + 1 < len(out) else seconds
        r["to"] = end if r["to"] is None else ps.number(r["to"], f"{where}.say {i + 1}.to", 0, seconds)  # fmt: skip
        if r["to"] - r["at"] < 0.2 or r["to"] > end:
            fail(f"{where}.say {i + 1}: shown from {r['at']:g} to {r['to']:g} s: at least 0.2 s, and not over the next one")  # fmt: skip
    return out


def read_sign(v, where, acts):
    held = any(a["hold"] == "sign" for a in acts)
    if v is None and not held:
        return None
    if not held:
        fail(f"{where}.sign: nobody holds it: add hold: sign")
    if not isinstance(v, str) or not v.strip() or len(v) > 60:
        fail(f"{where}.sign: the words on the sign, in quotes, at most 60 letters")
    return v.strip()


def read_sounds(v, where, src, seconds):
    rows = [] if v is None else [v] if isinstance(v, str | dict) else v
    if not isinstance(rows, list):
        fail(f"{where}.sound: a name, or a list like [{{at: 1.2, play: cash}}]")
    out = []
    for i, r in enumerate(rows):
        w = f"{where}.sound {i + 1}"
        r = ps.table({"play": r} if isinstance(r, str) else r, w, KEYS["sound"])
        play = r.get("play")
        if play not in effects.NAMES:
            if not isinstance(play, str) or "." not in play:
                fail(
                    f"{w}.play: {', '.join(effects.NAMES)}, or a pushed sound file, not {play!r}"
                )
            length_of(src / pushed(play, f"{w}.play", src))  # it can be read
        at = ps.number(r.get("at", 0), f"{w}.at", 0, seconds)
        level = ps.number(r.get("level", -3), f"{w}.level", -40, 6)
        out += [[t, play, level] for t in again(r, w, at, seconds)]
    return out


def again(r, where, at, seconds):
    """The seconds at which a sound is heard: every so many of them, or faster and faster (every: [1, 0.5])."""
    if "every" not in r:
        if "until" in r:
            fail(f"{where}.until: only with every:, the seconds from one to the next")
        return [at]
    gaps = r["every"] if isinstance(r["every"], list) else [r["every"]] * 2
    if len(gaps) != 2:
        fail(f"{where}.every: a number, or two: the first and the last gap, like [1, 0.5]")  # fmt: skip
    first, last = (ps.number(x, f"{where}.every", 0.25, 60) for x in gaps)
    end = ps.number(r.get("until", seconds), f"{where}.until", at, seconds)
    out, t = [], at
    while t < end - 0.05 or not out:
        out.append(round(t, 3))
        t += first + (last - first) * (t - at) / max(0.1, end - at)
    return out


def read_lines(rows, where, src):
    """talk: as [{who, at, end, ...}], each line after the one before it unless it has its own at."""
    if rows is None:
        return []
    if not isinstance(rows, list) or not rows:
        fail(f'{where}.talk: a list of lines like {{who: me, text: "..."}}')
    out = []
    for i, r in enumerate(rows):
        w = f"{where}.talk {i + 1}"
        r = ps.table(r, w, KEYS["line"])
        x = {
            "who": one_of(r.get("who"), f"{w}.who", talk.WHO),
            "voice": None,
            "text": None,
        }
        if "voice" in r:
            x["voice"] = pushed(r["voice"], f"{w}.voice", src)
        if "text" in r:
            if not isinstance(r["text"], str) or not r["text"].strip():
                fail(f"{w}: text: the words, in quotes")
            x["text"] = r["text"].strip()
        if not x["voice"] and not x["text"]:
            fail(f"{w}: text, voice or both")
        long = (
            length_of(src / x["voice"])
            if x["voice"]
            else talk.reading_time(writing.plain(x["text"]))
        )
        if "seconds" in r:
            asked = ps.number(r["seconds"], f"{w}.seconds", 0.3, 60)
            if x["voice"] and long > asked + 0.001:
                fail(f"{w}: {x['voice']} is longer than {asked:g} s; leave seconds out")
            long = asked
        after = out[-1]["end"] + talk.GAP if out else talk.FIRST
        x["at"] = ps.number(r.get("at", round(after, 3)), f"{w}.at", 0, 600)
        x["end"] = round(x["at"] + max(long, 0.3), 3)
        if out and x["at"] < out[-1]["at"] + 0.3 - 1e-6:
            fail(f"{w}.at: at least 0.3 s after the line before it")
        if any(o["who"] == x["who"] and o["end"] > x["at"] for o in out):
            fail(f"{w}.at: {x['who']} is still saying the line before")
        x |= {k: r[k] for k in ("do", "mood", "hold", "fx", "gaze", "hand") if k in r}
        x["color"] = ps.colour(r.get("color", LINE_COLOR[x["who"]]), f"{w}.color")
        if "camera" in r:
            x["camera"] = one_of(r["camera"], f"{w}.camera", ("both", *talk.WHO))
        out.append(x)
    return out


def line_captions(lines, seconds):
    ends = [x["at"] for x in lines[1:]] + [seconds]
    return [{"at": x["at"], "to": min(round(x["end"] + 0.2, 3), end), "text": x["text"], "color": x["color"]}
            for x, end in zip(lines, ends) if x["text"]]  # fmt: skip


def read_part(part, who, lines, where, seconds):
    """The moves of one of the two: its own do:, or talking and listening as the lines go."""
    own = [x for x in lines if x["who"] == who]
    if part.get("gaze") is not None:
        one_of(part["gaze"], f"{where}.gaze", (*feel.GAZES, *talk.WHO))
    if "do" not in part and lines:
        rows = read_acts({**part, "do": talk.acts(lines, who)}, where, seconds)
        for x in own:
            if x.get("gaze"):  # it ends with the line, whatever the body goes on doing
                row = [r for r in rows if r["at"] <= x["at"]][-1]
                row["then"] = [x["end"], part.get("gaze")]
        return rows
    if any(k in x for x in own for k in ("do", "mood", "hold", "fx", "gaze", "hand")):
        fail(
            f"{where}: do: is given, so the lines of {who} cannot have do, mood, hold, fx, gaze or hand too"
        )
    return read_acts(part, where, seconds)


def check_two(acts, friend, where, seconds):
    """acts of one and of another in the same shot."""
    times = [a["at"] for a in (*acts, *friend)] + [seconds]
    if any(
        abs(moves.travelled(acts, t) - moves.travelled(friend, t)) > 0.01 for t in times
    ):
        fail(
            f"{where}: two in a shot walk or run together: give both the same do, at the same time"
        )
    if all(any(a["move"] in moves.SEATS for a in x) for x in (acts, friend)):
        fail(
            f"{where}: there is room for one desk or bed: only one of the two can type or sleep"
        )


def read_group(v, where, seconds):
    v = ps.table(v, where, KEYS["group"])
    do = v.get("do")
    return {
        "count": int(ps.number(v.get("count"), f"{where}.count", 1, people.MOST)),
        "at": ps.number(v.get("at", 0), f"{where}.at", 0, seconds),
        "color": ps.colour(v.get("color", "#e23b3b"), f"{where}.color"),
        "do": do if do is None else one_of(do, f"{where}.do", people.MAY),
        "mood": one_of(v.get("mood", FITS.get(do, "calm")), f"{where}.mood", tuple(moves.MOODS)),
    }  # fmt: skip


def read_crowd(v, where, seconds, place, high, two):
    """{bodies, people, high} of all who are in the shot besides the characters."""
    v = ps.table({"count": v} if isinstance(v, int) else v, where, KEYS["crowd"])
    kind = one_of(v.get("as", "street"), f"{where}.as", people.KINDS)
    if kind == "grid" and place["kind"] != "studio":
        fail(f"{where}: a grid of people needs the room of place: {{kind: studio}}")
    do = v.get("do", list(people.DOES[kind]))
    do = do if isinstance(do, list) else [do]
    for m in do or [None]:
        one_of(m, f"{where}.do", people.MAY)
    if kind == "street" and (len(set(do)) > 1 or do[0] not in moves.SPEED):
        fail(
            f"{where}.do: people in a street all walk or all run: who stands is as: around, queue or grid"
        )
    if kind != "street" and any(m in moves.SPEED for m in do):
        fail(f"{where}.do: only as: street walks or runs")
    outfit = v.get("outfit", [k for k, n in people.USUAL.items() for _ in range(n)])
    outfit = outfit if isinstance(outfit, list) else [outfit]
    for name in outfit or [None]:
        one_of(name, f"{where}.outfit", tuple(wardrobe.OUTFITS))
    hold = v.get("hold")
    if hold is not None:
        one_of(hold, f"{where}.hold", [h for h in moves.HOLDS if h != "sign"])
    sizes = v.get("body", [])
    sizes = sizes if isinstance(sizes, list) else [sizes]
    for name in sizes:
        one_of(name, f"{where}.body", wardrobe.BODIES)
    rows = v.get("groups", [])
    if not isinstance(rows, list):
        fail(f"{where}.groups: a list like [{{count: 20, at: 1.5}}]")
    if len(rows) > 8:
        fail(f"{where}.groups: at most 8")
    groups = [read_group(g, f"{where}.groups {i + 1}", seconds) for i, g in enumerate(rows)]  # fmt: skip
    acts = [*do, *(g["do"] for g in groups if g["do"])]
    if hold in moves.BOTH and any(
        m in moves.BUSY and (m, hold) != ("eat", "burger") for m in acts
    ):
        fail(f"{where}: who eats or drinks cannot hold a {hold}")
    if any(m in moves.SPEED for m in acts) and kind != "street":
        fail(f"{where}.groups: only as: street walks or runs")
    if kind == "street" and any(g["do"] for g in groups):
        fail(f"{where}.groups: who walks past goes on walking: leave do out")
    rest = v.get("rest")
    if rest is not None and not groups:
        fail(f"{where}.rest: the colour of who is in none of the groups: add groups")
    crowd = {
        "count": int(ps.number(v.get("count"), f"{where}.count", 1, people.MOST)),
        "as": kind, "do": do, "hold": hold, "outfit": outfit, "groups": groups,
        "mood": one_of(v.get("mood", FITS.get(do[0], "calm")), f"{where}.mood", tuple(moves.MOODS)),
        "columns": int(ps.number(v.get("columns", 10), f"{where}.columns", 1, 30)),
        "seed": int(ps.number(v.get("seed", 5), f"{where}.seed", 0, 1e6)),
        "rest": None if rest is None else ps.colour(rest, f"{where}.rest"),
        "high": high,
        "body": sizes,
    }  # fmt: skip
    most = people.room_for(crowd, place["kind"], seconds, two)
    if crowd["count"] > most:
        fail(f"{where}.count: there is room for {most} here")
    if sum(g["count"] for g in groups) > crowd["count"]:
        fail(f"{where}.groups: more people than the crowd has")
    out = people.made(crowd, place["kind"], seconds, two)
    for b in out["bodies"]:
        b["look"] = read_look(b["look"], where, *USUAL["character"])
    return {**out, "as": kind}


def read_city(v, where, seconds, place):
    """Houses of the city that turn into one colour: {groups: [{share, at, color}], rest}."""
    if v is None:
        return None
    if place["kind"] != "city":
        fail(f"{where}: it needs place: {{kind: city}}")
    v = ps.table(v, where, KEYS["city"])
    rows = v.get("groups")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 8:
        fail(
            f'{where}.groups: a list of 1 to 8 like [{{share: 20, at: 1.5, color: "#e23b3b"}}]'
        )
    groups = []
    for i, g in enumerate(rows):
        w = f"{where}.groups {i + 1}"
        g = ps.table(g, w, KEYS["share"])
        groups.append({
            "share": ps.number(g.get("share"), f"{w}.share", 0.1, 100),
            "at": ps.number(g.get("at", 0), f"{w}.at", 0, max(0, round(seconds - 0.4, 3))),
            "color": ps.colour(g.get("color", "#e23b3b"), f"{w}.color"),
        })  # fmt: skip
    if sum(g["share"] for g in groups) > 100 + 1e-6:
        fail(f"{where}.groups: more than 100 of 100 houses")
    rest = v.get("rest")
    return {"groups": groups, "rest": None if rest is None else ps.colour(rest, f"{where}.rest")}  # fmt: skip


def read_map(v, where, seconds, place, two=False):
    """What happens on the map: {stand, areas: [{name, at, color, up, label, people}], rest, show}."""
    if place["kind"] != "map":
        if v is not None:
            fail(f"{where}: it needs place: {{kind: map}}")
        return None
    v, of = ps.table(v, where, KEYS["map"]), place["of"]

    def code_of(name, w):
        name = (
            "NO" if name is False and of == "world" else name
        )  # YAML reads the code of Norway as false
        code = atlas.find(of, name)
        if not code:
            fail(f"{w}: there is no {name!r} on the map of {of}: its name in Thai or English, or its ISO code")  # fmt: skip
        return code

    stand = code_of(v.get("stand", atlas.STAND[of]), f"{where}.stand")
    x, y = atlas.laid(of)[stand]["heart"]
    if two and not all(
        atlas.on_land(atlas.laid(of), (x + far, y)) for far in (-0.5, 0.5)
    ):
        fail(f"{where}.stand: two do not fit there, one is in the sea: let them stand in a wider area")  # fmt: skip
    rows, areas = v.get("areas", []), []
    if not isinstance(rows, list):
        fail(
            f'{where}.areas: a list like [{{name: Phuket, at: 1, color: "#e23b3b", up: 2}}]'
        )
    for i, a in enumerate(rows):
        w = f"{where}.areas {i + 1}"
        a = ps.table({"name": a} if isinstance(a, (str, bool)) else a, w, KEYS["area"])
        code = code_of(a.get("name"), f"{w}.name")
        if code in [x["code"] for x in areas]:
            fail(f"{w}: {a['name']} is in the list twice")
        color = a.get("color", "#e23b3b")
        words = a.get("label")
        words = None if words is None else " ".join(str(words).split())
        if words is not None and not 1 <= len(words) <= 24:
            fail(f"{w}.label: a few words, at most 24 letters")
        do = one_of(a.get("do", "stand"), f"{w}.do", [m for m in people.MAY if m not in moves.SPEED])  # fmt: skip
        areas.append({
            "code": code,
            "at": ps.number(a.get("at", 0), f"{w}.at", 0, max(0, round(seconds - (0.9 if a.get("up") or words else 0.4), 3))),
            "color": None if color in ("none", False) else ps.colour(color, f"{w}.color"),
            "up": ps.number(a.get("up", 0), f"{w}.up", 0, atlas.UP),
            "label": words,
            "people": int(ps.number(a.get("people", 0), f"{w}.people", 0, atlas.MOST)),
            "do": do,
            "mood": one_of(a.get("mood", FITS.get(do, "calm")), f"{w}.mood", tuple(moves.MOODS)),
        })  # fmt: skip
        if areas[-1]["up"] and code == stand:
            fail(f"{w}.up: the character stands there: let it stand in another area")
        if areas[-1]["up"] and areas[-1]["people"] and areas[-1]["at"]:
            fail(f"{w}: people stand on what is up from the start: leave at out")
        room = len(
            atlas.spots(atlas.laid(of)[code], code == stand, areas[-1]["people"])
        )
        if room < areas[-1]["people"]:
            fail(f"{w}.people: there is room for {room} there")
    if sum(a["people"] for a in areas) > people.MOST:
        fail(f"{where}: at most {people.MOST} people on a map")
    rest = v.get("rest")
    if rest is not None and not areas:
        fail(f"{where}.rest: the colour of all other areas: name some in areas")
    show = v.get("show", [])
    show = show if isinstance(show, list) else [show]
    return {"stand": stand, "areas": areas, "seed": place["seed"],
            "show": [code_of(n, f"{where}.show") for n in show],
            "rest": None if rest is None else ps.colour(rest, f"{where}.rest")}  # fmt: skip


def one_line(v, where, most):
    v = " ".join(str(v).split())
    if not v.strip("| ") or len(v) > most:
        fail(f"{where}: a few words, at most {most} letters")
    return v


def read_chart(v, where, seconds):
    """A chart: {kind, title, unit, decimals, at, most, least, color, data: [{label, value, color, at}]}."""
    v = ps.table(v, where, KEYS["chart"])
    kind = one_of(v.get("kind", "bars"), f"{where}.kind", charts.KINDS)
    rows, data = v.get("data"), []
    few = 2 if kind == "line" else 1
    if not isinstance(rows, list) or not few <= len(rows) <= charts.MOST[kind]:
        fail(f'{where}.data: a list of {few} to {charts.MOST[kind]} like [{{label: "2567", value: 12.5}}]')  # fmt: skip
    if kind == "line" and any(isinstance(r, dict) and {"at", "color"} & set(r) for r in rows):  # fmt: skip
        fail(f"{where}.data: a line has one color and one at, beside data")
    if kind != "line" and {"color", "least"} & set(v):
        fail(f"{where}: color and least are for kind: line; bars start at 0 and each has its own color")  # fmt: skip
    if kind == "pie" and {"most", "unit"} & set(v):
        fail(f"{where}: a pie shows shares in %: leave most and unit out")
    last = round(seconds - charts.GROW - charts.HOLD, 3)
    if last < 0:
        fail(
            f"{where}: a shot with a chart takes at least {charts.GROW + charts.HOLD:g} seconds"
        )
    for i, r in enumerate(rows):
        w = f"{where}.data {i + 1}"
        r = ps.table({"value": r} if isinstance(r, (int, float)) else r, w, KEYS["row"])
        data.append({
            "label": one_line(r["label"], f"{w}.label", 30) if r.get("label") is not None else "",
            "value": ps.number(r.get("value"), f"{w}.value", 0, 1e15),
            "color": ps.colour(r.get("color", charts.PALETTE[i % len(charts.PALETTE)]), f"{w}.color"),
            "at": ps.number(r["at"], f"{w}.at", 0, last) if "at" in r else None,
        })  # fmt: skip
    values = [r["value"] for r in data]
    least = ps.number(v.get("least", 0), f"{where}.least", 0, 1e15)
    most = ps.number(v["most"], f"{where}.most", 0, 1e15) if "most" in v else None
    if max(values) <= 0 or (kind == "pie" and min(values) <= 0):
        fail(f"{where}.data: values over 0")
    if least > min(values) or least >= max(values):
        fail(f"{where}.least: not above the lowest value")
    if most is not None and most < max(values):
        fail(f"{where}.most: not below the highest value")
    usual = 0 if kind == "pie" else max(charts.places_of(x) for x in values)
    unit = re.sub(r"\s+", " ", str(v.get("unit", "")))
    if len(unit) > 12:
        fail(f"{where}.unit: at most 12 letters; the title has room for more")
    out = {
        "kind": kind,
        "title": one_line(v["title"], f"{where}.title", 60) if v.get("title") is not None else "",
        "unit": unit,
        "decimals": int(ps.number(v.get("decimals", usual), f"{where}.decimals", 0, 2)),
        "at": ps.number(v.get("at", min(0.4, last)), f"{where}.at", 0, last),
        "most": most,
        "least": least,
        "color": ps.colour(v.get("color", charts.PALETTE[0]), f"{where}.color"),
        "data": data,
    }  # fmt: skip
    if charts.unseen(out):
        fail(f"{where}.data: a value would be written as 0: more decimals (to 2), or a smaller unit")  # fmt: skip
    if charts.crowded(out):
        fail(f"{where}.data: small slices beside each other: make them one, or put a big one between them")  # fmt: skip
    return out


def read_ride(v, where, seconds, kind, acts, friend, camera):
    """What the characters ride: a name or {kind, color, speed, start, stop, driver, helmet}."""
    v = ps.table({"kind": v} if isinstance(v, str) else v, where, KEYS["ride"])
    name = one_of(v.get("kind"), f"{where}.kind", tuple(rides.KINDS))
    what = rides.KINDS[name]
    if kind not in rides.PLACES:
        fail(f"{where}: in place: {', '.join(rides.PLACES)}, not {kind}")
    if camera not in rides.CAMERAS:
        fail(f"{where}: camera: {', '.join(rides.CAMERAS)}")
    for a in [*acts, *(friend or [])]:
        if a["move"] not in rides.MOVES:
            fail(f"{where}: who rides can {', '.join(rides.MOVES)}, not {a['move']}")
    if friend and len(what["seats"]) < 2:
        fail(f"{where}: a {name} has one seat: no friend and no talk")
    out = {
        "kind": name,
        "color": ps.colour(v.get("color", what["color"]), f"{where}.color"),
        "speed": ps.number(v.get("speed", what["speed"]), f"{where}.speed", 0, 20),
    }
    if "driver" in v:
        if not friend or not what["seats"][0]["drives"]:
            fail(f"{where}.driver: for two in or on what one of them drives")
        out["driver"] = one_of(v["driver"], f"{where}.driver", ("me", "friend"))
    if out["speed"]:
        who = friend if out.get("driver") == "friend" else acts
        both = [a for a in who if a["move"] == "eat" or a["hold"] in moves.BOTH]
        if both and what["seats"][0]["drives"]:
            fail(f"{where}: who drives has one hand free: not eat, box, sign or burger (or speed: 0)")  # fmt: skip
    if "helmet" in v:
        if not isinstance(v["helmet"], bool):
            fail(f"{where}.helmet: true or false")
        out["helmet"] = v["helmet"]
    for k in ("start", "stop"):
        if v.get(k) is not None:
            if not out["speed"]:
                fail(f"{where}.{k}: it has speed: 0")
            out[k] = ps.number(v[k], f"{where}.{k}", 0, seconds)
    if (
        out.get("stop", math.inf)
        < out.get("start", -rides.RAMP) + 2 * rides.RAMP - 1e-6
    ):
        fail(f"{where}.stop: it takes {rides.RAMP} s to brake, and as long to set off before that")  # fmt: skip
    return out


def read_traffic(v, where, seconds, kind):
    """Others behind the characters: [{kind, at, speed, color}]."""
    if v is None:
        return []
    if kind not in rides.PLACES:
        fail(f"{where}: in place: {', '.join(rides.PLACES)}, not {kind}")
    if not isinstance(v, list) or not 1 <= len(v) <= 8:
        fail(f"{where}: a list of 1 to 8 like [{{kind: taxi, at: -6, speed: 4}}]")
    out = []
    for i, x in enumerate(v):
        w = f"{where} {i + 1}"
        x = ps.table({"kind": x} if isinstance(x, str) else x, w, KEYS["vehicle"])
        name = one_of(x.get("kind"), f"{w}.kind", tuple(rides.KINDS))
        speed = ps.number(x.get("speed", 0), f"{w}.speed", -20, 20)
        if speed and not rides.KINDS[name].get("closed"):
            fail(f"{w}: nobody drives this {name}: speed: 0, or ride: it")
        out.append({
            "kind": name,
            "at": ps.number(x.get("at", 0), f"{w}.at", -120, 120),
            "speed": speed,
            "color": ps.colour(x.get("color", rides.KINDS[name]["color"]), f"{w}.color"),
        })  # fmt: skip
    if two := rides.meet(out, seconds):
        fail(f"{where}: {two[0] + 1} and {two[1] + 1} are in the same lane and would touch: at, speed")  # fmt: skip
    return out


def helmeted(look):
    """The look with a helmet in the place of a hat, unless there is one."""
    clothes = look.get("clothes", {})
    rows = clothes.get("wear", [])
    if any(x["kind"] == "helmet" for x in rows):
        return look
    rows = [x for x in rows if x["kind"] not in wardrobe.HATS]
    if look.get("wear") == "glasses":
        rows = [{"kind": "glasses", "color": look.get("scarf") or [0, 0, 0]}]  # fmt: skip
    helmet = {"kind": "helmet", "color": ps.colour(wardrobe.WEAR["helmet"], "helmet")}
    out = {k: x for k, x in look.items() if k != "wear"}
    return {**out, "clothes": {**clothes, "wear": [*rows, helmet]}}


def read_number(v, where, seconds, card=False):
    """A big number that runs from one value to another, over the picture."""
    if v is None:
        return None
    v = ps.table({"to": v} if isinstance(v, (int, float)) else v, where, KEYS["number"])
    end = ps.number(v.get("to"), f"{where}.to", -1e15, 1e15)
    start = ps.number(v.get("from", 0), f"{where}.from", -1e15, 1e15)
    at = ps.number(v.get("at", min(0.3, max(0, seconds - 0.5))), f"{where}.at", 0, max(0, seconds - 0.5))  # fmt: skip
    left = round(seconds - at - charts.HOLD, 3)
    title = (
        one_line(v["title"], f"{where}.title", 24) if v.get("title") is not None else ""
    )
    on_card = v.get("card", bool(title) or card)
    if not isinstance(on_card, bool):
        fail(f"{where}.card: true or false")
    if title and not on_card:
        fail(f"{where}.title: the title is on the card: leave card out")
    usual = max(charts.places_of(start), charts.places_of(end))
    return {
        "from": start, "to": end, "at": at,
        "seconds": ps.number(v.get("seconds", min(1.2, left)), f"{where}.seconds", 0.2, left),
        "before": re.sub(r"\s+", " ", str(v.get("before", "")))[:8],
        "after": one_line(v["after"], f"{where}.after", 40) if v.get("after") is not None else "",
        "decimals": int(ps.number(v.get("decimals", usual), f"{where}.decimals", 0, 2)),
        "color": ps.colour(v.get("color", "#168a5b" if on_card else "#ffe45c"), f"{where}.color"),
        **({"title": title, "card": True} if on_card else {}),
    }  # fmt: skip


TAGS = {"me": "#2f7de1", "friend": "#d9467a", "third": "#2f8f5b"}
LOOK_OF = {"me": "character", "friend": "friend", "third": "third"}


def read_tag(v, where, who):
    """The name over a head, on a plate of a colour."""
    if v in (None, False, "none"):
        return None
    v = ps.table({"text": v} if isinstance(v, str) else v, where, KEYS["tag"])
    return {"text": one_line(v.get("text"), f"{where}.text", 18), "color": ps.colour(v.get("color", TAGS[who]), f"{where}.color")}  # fmt: skip


def read_headline(v, where, usual=None):
    if v is None:
        return usual
    if v in (False, "none"):
        return None
    v = ps.table({"text": v} if isinstance(v, str) else v, where, KEYS["headline"])
    text = v.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 60:
        fail(f"{where}: the words at the top, in quotes, at most 60 letters")
    return {"text": text.strip(), "color": ps.colour(v.get("color", "#ffe45c"), f"{where}.color")}  # fmt: skip


BESIDE = {"seconds", "voice", "say", "sound", "place", "transition", "look", "split", "headline", "tags", "blur", "see", "hidden"}  # fmt: skip


def read_split(v, where, src, place):
    """Two pictures beside each other, each with one character in a place of its own."""
    if more := sorted(set(v) - BESIDE):
        fail(f"{where}: {', '.join(more)}: in a shot with split they belong to one of the two halves")  # fmt: skip
    rows = v["split"]
    if not isinstance(rows, list) or len(rows) != 2:
        fail(
            f"{where}.split: a list of two: what is on the left and what is on the right"
        )
    whole = {k: x for k, x in v.items() if k not in ("split", "headline", "tags")}
    if "voice" in whole:
        whole["lips"] = "off"  # it is told by nobody in the picture
    out = read_shot({**whole, "do": "stand"}, where, src, place)
    out["split"] = []
    base = ps.table(v.get("place"), f"{where}.place", KEYS["place"])
    for i, row in enumerate(rows):
        w = f"{where}.split {i + 1}"
        row = ps.table({"do": row} if isinstance(row, str) else row, w, KEYS["half"])
        who = one_of(row.get("who", ("me", "friend")[i]), f"{w}.who", talk.WHO)
        if row.get("camera") == "pov":
            fail(f"{w}.camera: pov is for a whole shot, not for a half")
        own = {k: x for k, x in row.items() if k not in ("who", "tag", "number")}
        own["place"] = {
            **base,
            **ps.table(row.get("place"), f"{w}.place", KEYS["place"]),
        }
        half = read_shot({**own, "seconds": out["seconds"]}, w, src, place)
        half["number"] = read_number(row.get("number"), f"{w}.number", out["seconds"], card=True)  # fmt: skip
        half |= {"who": who, "half": True, "tag": row.get("tag")}
        out["split"].append(half)
    return out


def half_of(spec, name, i):
    """The story of one half of a shot with split, as wide as that half is."""
    w, h = spec["size"]
    return {**spec, "size": [w // 4 * 2, h], "shots": {name: spec["shots"][name]["split"][i]}}  # fmt: skip


def map_of(spec, of):
    """What Blender builds of a map, its people dressed."""
    made = atlas.made(of, spec)
    for b in made["crowd"]["bodies"] if made["crowd"] else []:
        b["look"] = read_look(b["look"], "map", *USUAL["character"])
    return made


def read_shot(v, where, src, place):
    v = ps.table(v, where, KEYS["shot"])
    if v.get("split") is not None:
        return read_split(v, where, src, place)
    lines = read_lines(v.get("talk"), where, src)
    if lines and ("voice" in v or "say" in v):
        fail(
            f"{where}: the lines of talk have their own voice and text: leave voice and say out"
        )
    voice = pushed(v["voice"], f"{where}.voice", src) if "voice" in v else None
    lips = v.get("lips", "words" if voice or lines else "off")
    lips = one_of(
        "off" if lips is False else lips, f"{where}.lips", LIPS
    )  # YAML reads off as false
    if lips != "off" and not voice and not lines:
        fail(f"{where}.lips: the mouth follows a voice: push one and name it")
    lap = read_lap(v, where, voice, src)
    over = lap[1] if lap else 0.0  # so much of the voice is over another shot
    if "seconds" in v:
        seconds = ps.number(v["seconds"], f"{where}.seconds", 0.5, 60)
        if voice and length_of(src / voice) - over > seconds + 0.001:
            fail(f"{where}: {voice} is longer than {seconds:g} s; leave seconds out")
    elif voice:
        more = 0.0 if lap and lap[0] == "l" else 0.3
        seconds = max(1.0, round(length_of(src / voice) + more - over, 2))
    elif lines:
        seconds = round(max(x["end"] for x in lines) + talk.LAST, 2)
    else:
        fail(f"{where}: seconds: how long it is")
    if lines and max(x["end"] for x in lines) > seconds + 0.001:
        fail(f"{where}: the lines of talk end after {seconds:g} s: leave seconds out")
    if (
        lap
    ):  # when its voice begins: before the shot, or so late that it goes on after it
        late = max(0.0, seconds + over - length_of(src / voice))
        lap = (*lap, -over if lap[0] == "j" else round(late, 3))
    own = ps.table(v.get("place"), f"{where}.place", KEYS["place"])
    if (
        "weather" not in own
        and own.get("kind", place.get("kind", "street")) not in OPEN
    ):
        place = {k: x for k, x in place.items() if k != "weather"}  # it rains outside
    where_at = read_place({**place, **own}, f"{where}.place")
    present = {"me", *(k for k in ("friend", "third") if k in v), *(["friend"] if lines else []), *(x["who"] for x in lines or [])}  # fmt: skip
    filmed = film.read(v.get("film"), f"{where}.film", seconds, present, lines, fail)
    if filmed and where_at["kind"] != "curve" and any(x.get("frame") == "s_curve" for x in filmed["views"]):  # fmt: skip
        fail(f"{where}.film: the S-curve is a road that winds: place: {{kind: curve}}")
    whole, seconds = seconds, max(seconds, film.lasts(filmed, seconds))
    if filmed and film.warped(
        filmed, 1.0, 30, 30
    ):  # the mouth goes with the voice, not with the scene
        if lines:
            fail(
                f"{where}.film: time: {filmed['time']} is for a shot in which nobody talks"
            )
        if v.get("lips") in ("words", "loud"):
            fail(f"{where}.lips: not with time: {filmed['time']}: a voice over it is told by nobody in the picture")  # fmt: skip
        lips = "off"
    acts, friend = read_part(v, "me", lines, where, seconds), None
    if lines or "friend" in v or "third" in v:
        part = v.get("friend")
        part = ps.table({"do": part} if isinstance(part, str) else part, f"{where}.friend", KEYS["friend"])  # fmt: skip
        friend = read_part(part, "friend", lines, f"{where}.friend", seconds)
        if v.get("camera") != "pov" and "pov" not in v:
            check_two(acts, friend, where, seconds)
    third = None
    if "third" in v or any(x["who"] == "third" for x in lines):
        part = v.get("third")
        part = ps.table({"do": part} if isinstance(part, str) else part, f"{where}.third", KEYS["friend"])  # fmt: skip
        third = read_part(part, "third", lines, f"{where}.third", seconds)
        check_two(acts, third, where, seconds)
        check_two(friend, third, where, seconds)
        for k in ("ride", "chart"):
            if v.get(k) is not None:
                fail(f"{where}: no {k} in a shot with three")
        if where_at["kind"] == "map":
            fail(f"{where}: there is no room for three on a map")
    there = {"me": acts, "friend": friend, "third": third}
    for who, rows in there.items():
        for to in {a.get("gaze") for a in rows or []} & set(talk.WHO):
            if to == who or not there[to]:
                fail(f"{where}.gaze: {who} cannot look at {to}: " + ("that is itself" if to == who else "not in this shot"))  # fmt: skip
    outfits = {"character": v.get("outfit"), "friend": None, "third": None}
    for k in ("friend", "third"):
        if isinstance(v.get(k), dict):
            outfits[k] = v[k].get("outfit")
    touch = read_touch(v.get("touch"), f"{where}.touch", seconds, {"me": acts, **({"friend": friend} if friend else {}), **({"third": third} if third else {})})  # fmt: skip
    acting, seconds = seconds, whole  # what is played, what is shown
    alone = one_of(v.get("who", "me"), f"{where}.who", talk.WHO)
    if alone != "me" and friend:
        fail(
            f"{where}.who: it says who is there alone: leave it out where two are, or write what each does"
        )
    goes = next((a["move"] for a in acts if a["move"] in moves.SPEED), None)
    animals = read_pets(v.get("pet"), f"{where}.pet", goes)
    if where_at["kind"] == "studio" and any(abs(x["at"] or 0) > 2.5 for x in animals):
        fail(f"{where}.pet: a studio is small: at from -2.5 to 2.5")
    for k, there in (("touch", touch), ("pet", animals)):
        if there and (v.get("ride") is not None or v.get("chart") is not None):
            fail(f"{where}.{k}: not in a shot with a ride or a chart")
    if animals and where_at["kind"] == "map":
        fail(f"{where}.pet: there is no room for it on a map")
    chart = read_chart(v["chart"], f"{where}.chart", seconds) if "chart" in v else None
    usual = "chart" if chart else "talk" if lines else "front"
    camera = one_of(v.get("camera", "pov" if "pov" in v else usual), f"{where}.camera", CAMERAS)  # fmt: skip
    mine = None
    if camera == "pov":
        mine = pov.read(v.get("pov"), v, where, seconds, fail)
        if v.get("zoom") is not None and not friend and not third:
            fail(f"{where}.zoom: there is nobody in front of the eyes")
        if where_at["kind"] in ("city", "map"):
            fail(f"{where}.camera: pov is not for a {where_at['kind']}")
        if any(moves.travelled(x or [], seconds) for x in (friend, third)):
            fail(f"{where}.friend: who is in front of the eyes stands: not walk or run")
        if any(isinstance(x, dict) and x.get("who") == "me" and {"do", "hand", "hold"} & set(x) for x in v.get("talk") or ()):  # fmt: skip
            fail(f"{where}.talk: nobody sees me in camera: pov: no do, hand or hold on what I say, pov: {{hands: ..}} says what my hands do")  # fmt: skip
        for i, r in enumerate(mine["hands"]):
            if r["words"] and (part := pov.draw(r["words"], r["hold"])):
                fail(f"{where}.pov.hands {i + 1}.words.{part}: too long for the {r['hold']}: fewer words")  # fmt: skip
    elif "pov" in v:
        fail(f"{where}.pov: goes with camera: pov")
    if chart:
        if where_at["kind"] != "studio":
            fail(f"{where}.chart: it stands in place: {{kind: studio}}")
        for k in ("friend", "talk", "crowd", "at", "number", "zoom"):
            if v.get(k) is not None or (k == "friend" and k in v):
                fail(f"{where}: no {k} in a shot with a chart")
        if any(a["move"] in ("sleep", "fall", "type", *moves.SPEED) for a in acts):
            fail(f"{where}.do: there is a chart beside it: not walk, run, sleep, fall or type")  # fmt: skip
    if (camera == "chart") != bool(chart):
        fail(f"{where}.camera: chart goes with chart: and a shot with a chart has no other")  # fmt: skip
    if camera == "talk" and not lines:
        fail(
            f"{where}.camera: talk goes from one who speaks to the other: it needs talk: lines"
        )
    if camera in HIGH and where_at["kind"] not in ("city", "map"):
        fail(
            f"{where}.camera: {camera} looks down on place: {{kind: city}} or {{kind: map}}"
        )
    hot = read_effects(v.get("effect"), f"{where}.effect", acting, where_at)
    if hot and chart:
        fail(f"{where}.effect: not in a shot with a chart")
    if not isinstance(v.get("blur", False), bool):
        fail(f"{where}.blur: true or false")
    ride = None
    if v.get("ride") is not None:
        ride = read_ride(v["ride"], f"{where}.ride", seconds, where_at["kind"], acts, friend, camera)  # fmt: skip
        if v.get("crowd") is not None or chart:
            fail(f"{where}.ride: no crowd and no chart in the same shot")
    traffic = read_traffic(v.get("traffic"), f"{where}.traffic", seconds, where_at["kind"])  # fmt: skip
    if traffic and (v.get("crowd") is not None or chart):
        fail(f"{where}.traffic: no crowd and no chart in the same shot")
    if where_at["kind"] != "road":
        middle = ps.number(v.get("at", 0), f"{where}.at", -12, 12)
        for i, x in enumerate(traffic):
            ends = [middle + x["at"] + x["speed"] * t for t in (0, seconds)]
            if max(map(abs, ends)) > 41:
                fail(f"{where}.traffic {i + 1}: it goes past the end of the {where_at['kind']} (41 m): at, speed, or place: {{kind: road}}")  # fmt: skip
    if traffic and friend and moves.travelled(acts, seconds):
        fail(f"{where}.traffic: two who walk side by side take the lane of the others")
    crowd = None
    if "crowd" in v:
        if where_at["kind"] == "city":
            fail(f"{where}.crowd: there is no room for others in a small city")
        if where_at["kind"] == "map":
            fail(f"{where}.crowd: on a map the others are people: of an area")
        # nobody walks in front of a face that the camera goes to
        high = camera == "crowd" and all(
            x.get("camera", "both") == "both" for x in lines
        )
        crowd = read_crowd(v["crowd"], f"{where}.crowd", seconds, where_at, high, bool(friend))  # fmt: skip
        if crowd["as"] in ("queue", "around") and moves.travelled(acts, seconds):
            fail(
                f"{where}: the character would walk through the others: only as: street or grid leaves it room"
            )
        if crowd["as"] in ("queue", "around") and animals:
            fail(f"{where}.pet: the others stand there: only as: street or grid leaves it room")  # fmt: skip
    if not third and any(x.get("camera") == "third" for x in lines):
        fail(f"{where}: a line has camera: third, but there is no third in the shot")
    if camera == "crowd" and not crowd:
        fail(f"{where}.camera: crowd sees a crowd from above: it needs crowd:")
    if filmed:
        if camera not in ("side", "front", "close", "wide", "talk") or "camera" in v:
            fail(
                f"{where}: film: is the camera of the shot: leave camera: {camera} out"
            )
        for k in ("zoom", "drawn", "chart"):
            if v.get(k) is not None:
                fail(f"{where}: no {k}: in a shot with film:" + (" move: crash_zoom does it" if k == "zoom" else ""))  # fmt: skip
        if where_at["kind"] in ("map", "city"):
            fail(f"{where}.film: a {where_at['kind']} is seen by camera: above or fly")
        camera = "front"
    zoom = None if v.get("zoom") is None else ps.number(v["zoom"], f"{where}.zoom", 0, round(seconds - 0.2, 6))  # fmt: skip
    at = ps.number(v.get("at", 0), f"{where}.at", -12, 12)
    if where_at.get("feet") and not mine:
        fail(f"{where}.place.feet: the feet of who looks: only with camera: pov")
    if at and where_at["kind"] == "map":
        fail(f"{where}.at: on a map the character stands where map: {{stand: ..}} says")
    there = [k for k, x in (("me", not mine), ("friend", friend), ("third", third)) if x]  # fmt: skip
    played = film.lasts(filmed, seconds) if filmed else seconds
    turns = morph.read(v.get("morph"), f"{where}.morph", played, there, ps.number, lambda r, w: ps.table(r, w, KEYS["morph"]), fail, (filmed or {}).get("time"))  # fmt: skip
    if turns and ride:
        fail(f"{where}.morph: not in a shot with ride")
    way = rides.moved(ride, acting) if ride else moves.travelled(acts, acting)
    far, reach = abs(at) + way / 2, REACH[where_at["kind"]]
    walked = abs(at) + moves.travelled(acts, played) / 2
    if (
        filmed
        and walked > 7
        and any(x.get("frame") == "s_curve" for x in filmed["views"])
    ):
        fail(f"{where}.film: the bends are behind the middle of the place, and it goes {walked:.0f} m from there: a shorter shot, or at: nearer to 0")  # fmt: skip
    if far > reach:
        fail(
            f"{where}: it goes {far:.0f} m from the middle and the {where_at['kind']} ends at {reach}: make the shot shorter, or at nearer to 0"
        )
    return {
        "seconds": seconds,
        "who": alone,
        "do": acts,
        "friend": friend,
        "third": third,
        "touch": touch,
        "pets": animals,
        "morph": turns,
        "effects": hot,
        "drawn": read_by_hand(v.get("drawn"), f"{where}.drawn", src, seconds),
        "transition": read_change(v.get("transition"), f"{where}.transition"),
        "crowd": crowd,
        "city": read_city(v.get("city"), f"{where}.city", seconds, where_at),
        "map": read_map(v.get("map"), f"{where}.map", seconds, where_at, bool(friend)),
        "chart": chart,
        "ride": ride,
        "traffic": traffic,
        "number": read_number(v.get("number"), f"{where}.number", seconds),
        "outfits": outfits,
        "lines": lines,
        "camera": camera,
        "film": filmed,
        "acting": acting,
        "lap": lap,
        "cuts": ([[0, "both"]] if filmed else talk.cuts(lines, camera)) if friend else None,
        "pov": mine,
        "at": at,
        "place": where_at,
        "say": line_captions(lines, seconds) if lines else read_say(v.get("say"), where, seconds),
        "voice": voice,
        "lips": lips,
        "sign": read_sign(v.get("sign"), where, [*acts, *(friend or []), *(third or [])]),
        "zoom": zoom,
        "sound": read_sounds(v.get("sound"), where, src, seconds),
    }  # fmt: skip


def read_lap(v, where, voice, src):
    """cut: j (its voice begins over the shot before) or l (it goes on over the next one): (which, seconds)."""
    if v.get("cut") is None:
        if "lap" in v:
            fail(f"{where}.lap: it goes with cut: j or cut: l")
        return None
    kind = one_of(str(v["cut"]).lower()[:1], f"{where}.cut", ("j", "l"))
    if not voice:
        fail(f"{where}.cut: {kind}: it is about the voice: of the shot: name one")
    lap = ps.number(v.get("lap", 0.5), f"{where}.lap", 0.1, 2)
    if length_of(src / voice) < lap + 0.5:
        fail(f"{where}.lap: {voice} is too short for that")
    return kind, lap


def check_laps(shots, src, fps):
    """Two voices over each other are not understood."""
    rows = list(shots.items())
    for i, (n, s) in enumerate(rows):
        if not s["lap"]:
            continue
        kind, lap, _begin = s["lap"]
        if kind == "j" and not i:
            fail(f"shots.{n}.cut: j: there is no shot before it")
        if kind == "l" and i + 1 == len(rows):
            fail(f"shots.{n}.cut: l: there is no shot after it")
        m, other = rows[i - 1 if kind == "j" else i + 1]
        if other["seconds"] < lap + 0.1:
            fail(f"shots.{n}.lap: {lap:g} s is longer than {m}")
    if not any(s["lap"] for s in shots.values()):
        return
    begin, heard = 0.0, []
    for n, s in rows:
        for at, f, _who in voices_of(s):
            heard.append((begin + at, begin + at + length_of(src / f), f, n, s["lap"]))
        begin += frames_of(s, fps) / fps
    heard.sort(key=lambda x: x[0])
    for a, b in itertools.combinations(heard, 2):
        if b[0] < a[1] - 0.05 and (a[4] or b[4]):
            fail(f"shots.{b[3]}: {b[2]} would be heard at the same time as {a[2]} of {a[3]}: a longer shot, or a smaller lap:")  # fmt: skip


def read_look(v, where, skin, scarf, wear):
    v = ps.table(v, where, KEYS["character"])
    out = {"skin": ps.colour(v.get("skin", skin), f"{where}.skin")}
    if v.get("being") is not None:
        out["being"] = beings.read(v["being"], f"{where}.being", fail, ps.colour)
        out["skin"] = out["being"]["color"]
        v = {"hair": "none", **v}
    body = one_of(v.get("body", "adult"), f"{where}.body", wardrobe.BODIES)
    if body != "adult":
        out["body"] = body
    if body == "elder":  # grey, unless its colour is asked for
        kind = v.get("hair", "short")
        if isinstance(kind, dict):
            v = {**v, "hair": {"color": bodies.GREY, **kind}}
        elif kind not in ("none", None, False):
            v = {**v, "hair": {"kind": kind, "color": bodies.GREY}}
    dressed = bool(set(v) & (CLOTHES - {"wear"}))
    if not dressed and v.get("scarf") in ("none", False):
        v = {
            "wear": wear,
            **v,
        }  # a cap has the color of the scarf: without one, its own
        dressed = True
    if dressed or v.get("wear", wear) not in ("none", "cap", "bow", "glasses"):
        out["clothes"] = wardrobe.dressed(v, fail, where)
        for part in out["clothes"].values():
            for x in part if isinstance(part, list) else [part]:
                x["color"] = ps.colour(x["color"], f"{where}: the color of {x['kind']}")
        if "top" in out["clothes"]:
            scarf = (
                "none"  # a top has a collar; a scarf goes with it when it is asked for
            )
    scarf = v.get("scarf", scarf)
    out["scarf"] = (
        None if scarf in ("none", False) else ps.colour(scarf, f"{where}.scarf")
    )
    if "clothes" not in out and v.get("wear", wear) != "none":
        out["wear"] = v.get("wear", wear)
    return out


def change_clothes(given, name, where, *usual):
    """The look of one of the two in a shot with an outfit of its own: the hair and the skin stay."""
    v = ps.table(given, where, KEYS["character"])
    keep = {
        k: x for k, x in v.items() if k in ("skin", "hair", "scarf", "body", "being")
    }
    own = (
        {"outfit": name}
        if isinstance(name, str)
        else ps.table(name, f"{where}.outfit", CLOTHES)
    )
    return read_look({**keep, **own}, f"{where}.outfit", *usual)


def looks_after(s, data, out, usual, alone, written, where, kept):
    """[{character, friend, third: look}] after each change of morph:, only of those who changed.
    kept: who changed for good, in this shot or before it."""
    raw, rows, now, base, grey = {}, [], {}, {}, {}
    for i, x in enumerate(s["morph"]):
        w = f"{where} {i + 1}" if len(s["morph"]) > 1 else where
        k = LOOK_OF[x["who"]]
        own = alone if k == "character" else k
        if k not in raw:
            written_, _l, base[k], grey[k] = kept.get(own, (data.get(own), None, usual[own], False))  # fmt: skip
            raw[k] = dict(written_ or {})
            part = written if k == "character" else written.get(k)
            dress = part.get("outfit") if isinstance(part, dict) else None
            if dress is not None:
                raw[k] = morph.turned(raw[k], {"outfit": dress} if isinstance(dress, str) else {"outfit": None, **dress}, CLOTHES, fail, w)  # fmt: skip
                grey[k] = grey[k] and not (isinstance(dress, dict) and "hair" in dress)
            now[k] = s["looks"].get(k, out[k])
        into = x["into"]
        if (
            isinstance(into, str) and into in LOOK_OF
        ):  # that person, as the story knows them
            one = LOOK_OF[into]
            raw[k], look, base[k], grey[k] = kept.get(one, (data.get(one) or {}, out[one], usual[one], False))  # fmt: skip
        else:
            raw[k] = morph.turned(raw[k], into, CLOTHES, fail, w)
            grey[k] = morph.is_grey(grey[k], into)
            worn = morph.aged(raw[k]) if grey[k] else raw[k]
            worn = {a: b for a, b in worn.items() if a not in ("pitch", "tag")}  # fmt: skip
            look = read_look(worn, f"{w}.into", *base[k])
        if look == now[k]:
            fail(f"{w}.into: that is what they look like already")
        if x["by"] == "sweep" and {**look, "body": 0} == {**now[k], "body": 0}:
            fail(f"{w}.by: sweep: the light goes over new clothes, hair or skin; here only the body changes: by: melt")  # fmt: skip
        now[k] = look
        rows.append(dict(now))
        if x["stays"]:
            kept[own] = (dict(raw[k]), look, base[k], grey[k])
    return rows


def voices_of(shot):
    """[(second of the shot, sound file, who)] of all that is said in it."""
    if shot.get("lines"):
        return [(x["at"], x["voice"], x["who"]) for x in shot["lines"] if x["voice"]]
    # over a split nobody in the picture speaks: a voice as it is
    who = "teller" if shot.get("split") else shot.get("who") or "me"
    begin = shot["lap"][2] if shot.get("lap") else 0
    return [(begin, shot["voice"], who)] if shot["voice"] else []


def length_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=False)  # fmt: skip
    try:
        return float(r.stdout)
    except ValueError:
        fail(f"{path.name} is not a sound ffmpeg can read")


def read_switch(v):
    """auto or off; YAML reads off as false and on as true."""
    return one_of({False: "off", True: "auto"}.get(v, v) if isinstance(v, bool) else v, "sounds", ("auto", "off"))  # fmt: skip


WHITE = {"color": "#ffffff", "time": "day"}


def on_white(shot):
    """The shot with a white studio, if it names a studio of its own."""
    place = shot.get("place") if isinstance(shot, dict) else None
    if not isinstance(place, dict) or place.get("kind") != "studio":
        return shot
    return {**shot, "place": {**WHITE, **place}}


def styled(data, style):
    """What is usual in a story of that style, where it does not say so: (data, {who: usual look})."""
    if style == "line":  # a black and white drawing on white
        data = {"face": "dots", "look": "2d", **data}
        place = data.get("place")
        if place is None or (isinstance(place, dict) and place.get("kind", "studio") == "studio"):  # fmt: skip
            data["place"] = {"kind": "studio", **WHITE, **(place or {})}
        shots = data.get("shots")
        if isinstance(shots, dict):  # a studio that only one shot has is white too
            data["shots"] = {k: on_white(v) for k, v in shots.items()}
        return data, {k: (v[0], "none", "none" if k == "character" else v[2]) for k, v in USUAL.items()}  # fmt: skip
    if style == "chibi":
        data = {"face": "simple", "look": "2.5d", "backdrop": "soft", **data}
    if style in ("block", "chibi"):
        data = dict(data)
        for k, wears in IN_BOXES.items():
            v = data.get(k)
            if isinstance(v, dict) and v.get("being") is not None:
                data[k] = {**({} if set(v) & CLOTHES else {"hair": "none"}), **v}
                continue
            if data.get("series"):  # who is who, not the place in cast, makes the look
                wears = IN_BOXES["character"]
            if v is None or (isinstance(v, dict) and not set(v) & CLOTHES):
                first = "character" if data.get("series") else k
                pale = {"skin": PALE[first]} if style == "chibi" else {}
                data[k] = {**wears, **pale, **(v or {})}
    if style == "chibi":
        return data, {k: (v, "none", "none") for k, v in PALE.items()}
    return data, USUAL


def read_story(text, src):
    """text: stickman.yaml, or what was read from it."""
    data = text if isinstance(text, dict) else ps.load_yaml(text, "stickman.yaml")
    data = ps.table(data, "stickman.yaml", KEYS["top"])
    style = one_of(data.get("style", STYLES[0]), "style", STYLES)
    OWN.clear()
    OWN.update(read_moves(data.get("moves")))
    for k in ("fingers", "blur"):
        if not isinstance(data.get(k, False), bool):
            fail(f"{k}: true or false")
    data, usual_looks = styled(data, style)
    if data.get("series"):  # the same person, whether first or second in cast
        usual_looks = dict.fromkeys(usual_looks, usual_looks["character"])
    place = ps.table(data.get("place"), "place", KEYS["place"])
    read_place(place, "place")
    shots = ps.table(data.get("shots"), "shots")
    if not shots:
        fail("shots: at least one, like s01: {seconds: 3, do: wave}")
    channel = data.get("channel")
    channel = ps.table({"name": channel} if isinstance(channel, str) else channel, "channel", KEYS["channel"])  # fmt: skip
    if not isinstance(data.get("recorded", False), bool):
        fail("recorded: true or false")
    out = {
        "size": ps.read_size({"size": data.get("size", "1080x1920")}),
        "fps": ps.read_fps({"fps": 30, **data}),
        "face": one_of(data.get("face", FACES[0]), "face", FACES),
        "style": style,
        "backdrop": one_of(data.get("backdrop", BACKDROPS[0]), "backdrop", BACKDROPS),
        "samples": int(ps.number(data.get("samples", 40), "samples", 1, 1024)),
        "quality": ps.number(data.get("quality", 0.67), "quality", 0.1, 1),
        "character": read_look(
            data.get("character"), "character", *usual_looks["character"]
        ),
        "friend": read_look(data.get("friend"), "friend", *usual_looks["friend"]),
        "third": read_look(data.get("third"), "third", *usual_looks["third"]),
        "intro": read_card(data.get("intro"), "intro", channel, src),
        "outro": read_card(data.get("outro"), "outro", channel, src),
        "pitch": {
            who: ps.number((data.get(k) or {}).get("pitch", 0), f"{k}.pitch", -12, 12)
            for who, k in (
                ("me", "character"),
                ("friend", "friend"),
                ("third", "third"),
            )
        },
        "music": read_music(data.get("music"), src),
        "language": one_of(data.get("language", "th"), "language", LANGUAGES),
        "sounds": read_switch(data.get("sounds", "auto")),
        "shots": {n: read_shot(s, f"shots.{n}", src, place) for n, s in shots.items()},
    }

    halves = [h for x in out["shots"].values() for h in x.get("split") or [x]]
    if out["face"] == "dots" and any((h.get("film") or {}).get("light") == "eyes" for h in halves):  # fmt: skip
        fail("film: light: eyes: a face of dots has no white in its eyes: face: simple or cartoon")  # fmt: skip

    def can_be_drawn(look, where):
        """What frightens is only on the simple face of the big head."""
        if (style != "chibi" or out["face"] != "simple") and (odd := beings.scary(look.get("being"))):  # fmt: skip
            fail(f"{where}.being: {', '.join(odd)}: only with style: chibi and its own face")  # fmt: skip

    for k in ("character", "friend", "third"):
        can_be_drawn(out[k], k)
    kept = {}  # {character, friend or third: (what is written, the look, what is usual, is it grey)} after a morph that stays  # fmt: skip

    def given(own):
        """What is written about somebody, as they are by now."""
        if own not in kept:
            return data.get(own)
        raw, _look, _usual, grey = kept[own]
        return morph.aged(raw) if grey else raw

    def usual_of(own):
        return kept[own][2] if own in kept else usual_looks[own]

    for n, s in out["shots"].items():
        for one in s.get("split") or [s]:
            one["blur"] = shots[n].get("blur", data.get("blur", False))
            if (
                data.get("fingers") and style != "block"
            ):  # as each move asks for, where the story does not say it
                for a in [*one["do"], *(one["friend"] or []), *(one["third"] or [])]:
                    if (shape := poses.OF_MOVE.get(a["move"])) and "hand" not in a:
                        a["hand"] = shape
        alone = LOOK_OF[s["who"]]  # who is seen in the place of character
        s["looks"] = {k: change_clothes(given(own), name, f"shots.{n}: {own}", *usual_of(own))
                      for k, name in s.pop("outfits").items() if name is not None
                      for own in [alone if k == "character" else k]}  # fmt: skip
        if alone != "character":
            s["looks"].setdefault("character", out[alone])
            if alone in kept and shots[n].get("outfit") is None:
                s["looks"]["character"] = kept[alone][1]
        for own, (_raw, look, *_) in kept.items():
            if own != "character" or alone == "character":
                s["looks"].setdefault(own, look)
        # each half as they are before a later shot changes them
        for half in s.get("split") or []:
            half["given"] = {k: (given(k), kept[k][1] if k in kept else out[k], usual_of(k)) for k in LOOK_OF.values()}  # fmt: skip
        if s["morph"]:
            shows, last = s["seconds"], s["morph"][-1]
            if s["film"] and film.warped(
                s["film"], 1.0, 30, 30
            ):  # up to the last picture
                shows = film.lasts(s["film"], shows, out["fps"]) - 1 / out["fps"]

            if last["at"] + last["seconds"] > shows + 1e-6:
                fail(f"shots.{n}.morph: it ends after what the shot shows ({shows:.2f} s of the scene)")  # fmt: skip
            s["turns"] = looks_after(s, data, out, usual_looks, alone, shots[n], f"shots.{n}.morph", kept)  # fmt: skip
            for row in s["turns"]:
                for look in row.values():
                    can_be_drawn(look, f"shots.{n}.morph")
        ride = s["ride"]
        if ride and ride["speed"] and rides.KINDS[ride["kind"]]["seats"][0]["drives"]:
            who = "friend" if ride.get("driver") == "friend" else alone
            look = s["looks"].get("character" if who == alone else who, out[who])
            if look.get("body") in bodies.SMALL:
                fail(f"shots.{n}.ride: {who} is a {look['body']} and cannot drive: driver: the other one")  # fmt: skip
    check_laps(out["shots"], src, out["fps"])
    names = {who: read_tag((data.get(k) or {}).get("tag"), f"{k}.tag", who) for who, k in LOOK_OF.items()}  # fmt: skip
    head = read_headline(data.get("headline"), "headline")
    for n, s in out["shots"].items():
        s["headline"] = read_headline(shots[n].get("headline"), f"shots.{n}.headline", head)  # fmt: skip
        on = shots[n].get("tags", True)
        if not isinstance(on, bool):
            fail(f"shots.{n}.tags: true or false")
        there = [w for w in talk.WHO if (not s.get("pov") if w == "me" else s[w])]
        tags = {w: names[s["who"] if w == "me" else w] for w in there}
        s["tags"] = {w: x for w, x in tags.items() if x} if on and not s.get("split") else {}  # fmt: skip
        for i, half in enumerate(s.get("split") or []):
            who, w = half["who"], f"shots.{n}.split {i + 1}"
            k, name = LOOK_OF[who], half.pop("outfits")["character"]
            written, look, usual = half.pop("given")[k]
            half["looks"] = {"character": look if name is None else change_clothes(written, name, w, *usual)}  # fmt: skip
            tag = names[who] if half["tag"] is None else read_tag(half["tag"], f"{w}.tag", who)  # fmt: skip
            half["tags"] = {"me": tag} if tag and on else {}
            half["headline"] = s["headline"]
    usual, first = read_change(data.get("transition"), "transition"), True
    for n, s in out["shots"].items():
        if first and not out["intro"]:
            if s["transition"] not in (None, "none"):
                fail(f"shots.{n}.transition: nothing comes before the first shot")
            s["transition"] = "none"
        elif s["transition"] is None:
            s["transition"] = usual or ("fade" if first else "none")
        first = False
    drawn = read_drawn(data.get("look"), "look")
    for n, s in out["shots"].items():
        s["look"] = read_drawn(shots[n].get("look"), f"shots.{n}.look", drawn)
        for half in s.get("split") or []:
            half["look"] = s["look"]
    out["ends"] = usual or "fade"  # the change into the outro
    if sum(s["seconds"] for s in out["shots"].values()) > 180:
        fail("the story is longer than 3 minutes: split it into two projects")
    return out


# ---------- making it ----------


def frames_of(shot, fps):
    """Rounded up, so that a voice or a caption never runs into the next shot."""
    return max(2, math.ceil(shot["seconds"] * fps - 1e-6))


def starts(spec):
    """{shot: the second it begins}, and the length of it all, counted in whole frames."""
    out, at = {}, card_frames(spec, "intro")
    for n, s in spec["shots"].items():
        out[n] = at / spec["fps"]
        at += frames_of(s, spec["fps"])
    return out, (at + card_frames(spec, "outro")) / spec["fps"]


def card_frames(spec, kind):
    card = spec.get(kind)
    return max(2, math.ceil(card["seconds"] * spec["fps"] - 1e-6)) if card else 0


def card_begins(spec):
    """{intro: the second it begins, outro: ..} of the cards there are."""
    total = starts(spec)[1]
    return {k: 0.0 if k == "intro" else total - card_frames(spec, k) / spec["fps"]
            for k in ("intro", "outro") if spec.get(k)}  # fmt: skip


def pieces(spec):
    """[(name, second it begins, change into it)] of all that is shown, cards too."""
    begin, _total = starts(spec)
    cards_at, out = card_begins(spec), []
    if "intro" in cards_at:
        out.append(("intro", 0.0, "none"))
    out += [(f"shots/{n}", begin[n], s.get("transition") or "none") for n, s in spec["shots"].items()]  # fmt: skip
    if "outro" in cards_at:
        out.append(("outro", cards_at["outro"], spec["ends"]))
    return out


def words_in(spec, src, out):
    """{voice: [(start, end, shape)]} of the shots with lips: words. A pushed subtitle file has the
    last word; what was heard goes to words/, to correct."""
    import prod_lips as lips

    lang = spec["language"]
    files = sorted(
        {
            f
            for s in spec["shots"].values()
            if s["lips"] == "words"
            for _at, f, _who in voices_of(s)
        }
    )
    owner, words, ask, kept = {}, {}, [], {}
    for f in files:
        names = lips.files_for(f, lang)
        for n in names:
            if owner.setdefault(n, f) != f:
                fail(f"{owner[n]} and {f}: {n} would be the words of both: rename one")
        fixed = next((src / n for n in names if (src / n).is_file()), None)
        kept[f] = fixed.name if fixed else names[1]
        if fixed:
            try:
                words[f] = lips.subtitle_words(fixed)
            except ValueError as e:
                fail(str(e))
        else:
            ask.append(f)
    try:
        heard = lips.listen([src / f for f in ask], lang) if ask else {}
    except RuntimeError as e:
        # no room on the GPU: a clip with a simpler mouth is better than none
        print(f"could not listen to every voice: {e}", flush=True)
        heard = {}
        for (
            f
        ) in ask:  # what was heard before is kept, and its shot is not rendered again
            with contextlib.suppress(RuntimeError):
                heard |= lips.listen([src / f], lang)
    words |= {f: heard.get(src / f, ([],))[0] for f in ask}
    for f, ws in words.items():
        if not ws:
            print(f"{f}: no words heard: the mouth goes by the loudness", flush=True)
            continue
        (out / "words").mkdir(exist_ok=True)
        lips.write_words(out / "words" / kept[f], sorted(ws))
    return {f: lips.words_to_spans(ws, lang) for f, ws in words.items() if ws}


def hear(spec, src, out):
    """The mouth of every frame of the shots that speak: shot["mouth"], a part of the shot's key."""
    if all(s["lips"] == "off" for s in spec["shots"].values()):
        return
    from prod_act import VOWELS
    from prod_anime import drawing, loudness, talk_sheet
    from prod_lips import lip_sheet

    said, fps = words_in(spec, src, out), spec["fps"]
    hold = max(
        1, math.ceil(fps / 12)
    )  # at most twelve shapes a second, as drawn mouths have

    def shapes_of(voice, lips, frames):
        loud = loudness(src / voice, fps, frames)
        if lips == "words" and voice in said:
            # frame by frame: held longer, the lips of a short word (ผม) would never part
            sheet = lip_sheet(said[voice], loud, fps, 1)
            return [VOWELS[drawing(sheet, f) - 1] for f in range(frames)]
        sheet = talk_sheet(loud, 6, hold)
        return [((drawing(sheet, f) - 1) / 5, 0) for f in range(frames)]

    for s in spec["shots"].values():
        if s["lips"] == "off":
            continue
        frames = frames_of(s, fps)
        if not s["lines"]:
            late = round(s["lap"][2] * fps) if s["lap"] else 0
            shapes = shapes_of(s["voice"], s["lips"], max(1, frames - late))
            s["mouth"] = moves.lip_track([(0, 0)] * late + shapes if late > 0 else shapes[-late:], fps)  # fmt: skip
            continue
        for who, key in (("me", "mouth"), ("friend", "friend_mouth"), ("third", "third_mouth")):  # fmt: skip
            track = [(0, 0)] * frames
            for x in s["lines"]:
                if x["who"] != who:
                    continue
                first = min(frames - 1, round(x["at"] * fps))
                count = min(
                    frames - first, max(1, math.ceil((x["end"] - x["at"]) * fps))
                )
                track[first : first + count] = shapes_of(x["voice"], s["lips"], count) if x["voice"] else talk.chatter(count, fps)  # fmt: skip
            if any(x["who"] == who for x in s["lines"]):
                s[key] = moves.lip_track(track, fps)


def render_size(spec):
    return [max(16, round(x * spec["quality"] / 2) * 2) for x in spec["size"]]


def picture_of(spec, name):
    """What the picture of a shot is made from: not its words nor its sound."""
    s = spec["shots"][name]
    if s.get("split"):
        return {"split": [picture_of(half_of(spec, name, i), name) for i in (0, 1)], "full": spec["size"]}  # fmt: skip
    hand = {k: x for k, x in (s.get("drawn") or {}).items() if k != "found"}
    if hand and not hand["over"] and hand["made_of"]:  # nothing else is seen in it
        return {"drawn": hand, "shot": {"seconds": s["seconds"]}, "fps": spec["fps"], "size": render_size(spec), "full": spec["size"]}  # fmt: skip
    place = dict(s["place"])
    if place["kind"] != "studio":
        place.pop("color")
    shot = {k: s[k] for k in ("seconds", "do", "camera", "at")}
    if s.get("mouth"):  # without a voice the key is as it was before mouths could speak
        shot["lips"] = s["mouth"]
    shot |= {k: s[k] for k in ("zoom", "sign") if s[k] is not None}
    tall = spec["size"][1] > spec["size"][0]
    over = bool(s["number"]) + bool(s.get("headline"))
    if over and tall and (s["lines"] or s["camera"] not in ("above", "crowd")):
        # the camera leaves room for it over the head
        shot["lift"] = True if over == 1 else 2
    if s.get("film"):
        shot["film"] = s["film"]
        if (n := bool(s["number"]) + bool(s.get("headline"))) and tall:
            shot["lift"] = n
    if s.get("half"):
        shot["half"] = 1  # raise it when a half is seen in another way
    if s.get("tags"):
        shot["tags"] = s["tags"]
        if shot.get("lift") == 2:
            shot["under"] = (
                1  # raise it when a tag stands elsewhere under a number card
            )
    out = {"shot": shot, "place": place, "character": s["looks"].get("character", spec["character"]), "fps": spec["fps"],
           "samples": spec["samples"], "size": render_size(spec), "full": spec["size"]}  # fmt: skip
    if s.get("film"):
        out["film"] = film.VERSION
    if pov.lens(s.get("pov")):
        out["lens"] = film.VERSION
    out["motion"] = 2  # raise it when the body moves in another way
    for acts in (s["do"], s["friend"] or [], s["third"] or []):
        if any(moves.springs(a, b) for a, b in pairwise(acts)):
            out["motion"] = 3  # the same for how one move goes over into the next
    if s["effects"]:
        out |= {"effects": s["effects"], "blasts": 1}  # raise it when they are drawn in another way  # fmt: skip
    if s.get("blur"):
        out["blur"] = 1
    if s["friend"]:  # one alone keeps the key it had before there were two
        shot |= {"cuts": s["cuts"], "friend": {"do": s["friend"]}}
        if s.get("friend_mouth"):
            shot["friend"]["lips"] = s["friend_mouth"]
        if s["zoom"] is not None:
            on = next(w for t, w in reversed(s["cuts"]) if t <= s["zoom"] + 1e-9)
            shot["zoom_on"] = (
                talk.speaker_at(s["lines"], s["zoom"]) if on == "both" else on
            )
            if s.get("pov") and shot["zoom_on"] == "me":
                shot["zoom_on"] = "friend" if s["friend"] else "third"  # nobody sees me
        out["friend"] = s["looks"].get("friend", spec["friend"])
    if s.get("look"):
        # raise it when a drawn look changes
        out |= {"look": s["look"], "drawing": 2 if s["look"] == "2d" else 1}
    if spec["style"] != "round":
        out["style"] = [
            spec["style"],
            3 if spec["style"] == "chibi" else 1,
        ]  # raise it when that body changes
    if spec["backdrop"] == "soft" and s.get("look") and place["kind"] not in ("studio", "city", "map"):  # fmt: skip
        out["soft"] = 1  # raise it when the paler sets change
    if spec["face"] != "dots":  # they keep the key they had
        # raise it when that face changes
        out["face"] = 1 if spec["face"] == "cartoon" else ["simple", 2]
        if s["lines"]:  # the eyes go to who speaks
            shot["said"] = {w: [[x["at"], x["end"]] for x in s["lines"] if x["who"] == w] for w in talk.WHO}  # fmt: skip
    if s["third"]:
        shot["third"] = {"do": s["third"]}
        if s.get("third_mouth"):
            shot["third"]["lips"] = s["third_mouth"]
        out["third"] = s["looks"].get("third", spec["third"])
    if s.get("pov"):
        shot["pov"] = s["pov"]
    if s.get("turns"):  # raise version when it is drawn in another way
        out["morph"] = {"version": 1, "steps": [{k: x[k] for k in ("who", "at", "seconds", "by")} for x in s["morph"]], "looks": s["turns"]}  # fmt: skip
    if s["touch"]:
        shot["touch"] = s["touch"]
    if s["pets"]:
        shot["pets"] = s["pets"]
    if s["ride"]:
        out["ride"] = s["ride"]
        if s["ride"].get("helmet", rides.KINDS[s["ride"]["kind"]].get("helmet")):
            out |= {k: helmeted(out[k]) for k in ("character", "friend") if k in out}
    if s["traffic"]:
        out["traffic"] = s["traffic"]
    if s["crowd"]:
        out["crowd"] = s["crowd"]
    if s["city"]:
        out["city"] = s["city"]
    if s["chart"]:
        out["chart"] = s["chart"]
    if s["map"]:
        out["map"] = {
            **s["map"],
            "borders": ps.key(atlas.FILE.read_text(encoding="utf-8")),
        }
    if re.search(
        "[^\u0000-\u024f\u0e00-\u0e7f\u2000-\u20bf]",
        json.dumps(out, ensure_ascii=False),
    ):
        out["letters"] = 2  # once these were empty boxes
    if hand and hand["made_of"]:
        out["drawn"] = hand
    if any((out.get(k) or {}).get("being") for k in LOOK_OF.values()):
        out["beings"] = beings.VERSION
    if '"kind": "coat"' in json.dumps(out):
        out["coat"] = 2  # raise it when that coat changes
    return out


def bright_keys(spec):
    """Those of the shots of the HDR clip; raise the number when they are drawn in another way."""
    return {f"hdr/shots/{n}": ps.key(VERSION, "hdr 1", picture_of(spec, n)) for n in spec["shots"]}  # fmt: skip


def keys_of(spec):
    keys = {f"shots/{n}": ps.key(VERSION, picture_of(spec, n)) for n in spec["shots"]}
    m = spec["music"]
    if m and "make" in m:
        keys["music"] = ps.key(MUSIC, m["make"], m["bpm"], m["seed"], music_seconds(spec))  # fmt: skip
    return keys


def music_seconds(spec):
    """Rounded up to 5 s, so that a small change of length keeps the music."""
    return max(10, int(-(-(starts(spec)[1] + 2) // 5) * 5))


def set_sign(text, where="sign"):
    """(size, face, rows) of the words on a sign, as large as they fit."""
    import prod_layout as pl

    for size in range(300, 50, -10):
        face = cards.letters(size)
        rows = [
            x for row in text.splitlines() for x in pl.wrap(row, face, SIGN[0] - 150)
        ]
        if not rows:
            fail(f"{where}: no words that can be written on the sign")
        wide = max(face.width(x) for x in rows)
        if len(rows) * size * 1.32 <= SIGN[1] - 90 and wide <= SIGN[0] - 130:
            return size, face, rows
    fail(f"{where}: too long for the sign: use fewer or shorter words")


def draw_sign(text, dest):
    """The words of a sign as a picture: Blender cannot set Thai, Pillow can."""
    from PIL import Image, ImageDraw

    w, h = SIGN
    size, face, rows = set_sign(text)
    im = Image.new("RGB", (w, h), (250, 247, 238))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((22, 22, w - 22, h - 22), 36, outline=(214, 60, 44), width=14)
    y = (h - len(rows) * size * 1.32) / 2
    for x in rows:
        face.draw(d, (w - face.width(x)) / 2, y + size * 1.02, x, (32, 30, 34))
        y += size * 1.32
    im.save(dest)


def set_words(w, where="chart"):
    """(size in metres, rows) of the words of a chart, as large as they fit."""
    import prod_layout as pl

    face, em = cards.letters(200), w["em"]
    while em >= 0.085:
        wide = w["wide"] / em * 200
        rows = [w["text"]] if w["rows"] == 1 else pl.wrap(w["text"], face, wide)
        if len(rows) <= w["rows"] and max(face.width(x) for x in rows) <= wide:
            return em, rows
        em *= 0.94
    fail(f"{where}: {w['text']!r} does not fit: fewer letters, or fewer parts")


def is_dark(color):
    return sum(c * k for c, k in zip(color, (0.3, 0.59, 0.11))) < 150


def draw_words(w, back, dest):
    """Words of a chart as a picture without a ground; returns its height in metres."""
    from PIL import Image, ImageDraw

    em, rows = set_words(w)
    face = cards.letters(200)
    behind = {"back": back, "foot": (30, 34, 44)}.get(w["on"]) if isinstance(w["on"], str) else w["on"]  # fmt: skip
    ink = (255, 255, 255) if is_dark(behind) else (24, 26, 32)
    wide = round(max(face.width(x) for x in rows)) + 40
    im = Image.new("RGBA", (wide, 280 * len(rows)), (*ink, 0))
    d = ImageDraw.Draw(im)
    for i, x in enumerate(rows):
        face.draw(d, (wide - face.width(x)) / 2, 280 * i + 205, x, ink)
    im.save(dest)
    return em * 1.4 * len(rows)


def draw_label(text, color, dest, rim=(255, 255, 255)):
    """The words of an area on a round plate, light or dark as its colour asks."""
    from PIL import Image, ImageDraw

    face = cards.letters(150)
    w, h = round(face.width(text)) + 130, 256
    im = Image.new("RGBA", (w, h), (*color, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((4, 4, w - 4, h - 4), 80, fill=(*color, 255), outline=(*rim, 255), width=10)  # fmt: skip
    light = sum(c * k for c, k in zip(color, (0.3, 0.59, 0.11))) < 150
    face.draw(d, 65, 178, text, (255, 255, 255) if light else (28, 28, 32))
    im.save(dest)


def filtered(shots):
    """Does any shot, or a half of one, go through prod_stickman_optics.py after it is drawn?"""
    each = [h for s in shots for h in (s, *(s.get("split") or []))]
    return any(h.get("film") or pov.lens(h.get("pov")) for h in each)


def blender(job, name):
    """Makes the pictures; returns where the heads are in some of them (prod_stickman_check.py)."""
    cmd = [str(BLENDER), "-b", "--factory-startup", "-P", str(HERE / "prod_stickman_blend.py")]  # fmt: skip
    with (
        tempfile.TemporaryDirectory() as tmp
    ):  # a file: a long shot's mouth does not fit in a command
        if job["shot"].get("sign"):
            job = {**job, "sign_picture": str(pathlib.Path(tmp, "sign.png"))}
            draw_sign(job["shot"]["sign"], job["sign_picture"])
        if job["shot"].get("pov"):
            job = {**job, "pov_pictures": {}}
            for i, x in enumerate(job["shot"]["pov"]["hands"]):
                if x["hold"] in pov.PRINTED:
                    picture = str(pathlib.Path(tmp, f"pov{i}.png"))
                    job["pov_pictures"][str(i)] = picture
                    pov.draw(x["words"], x["hold"], picture)
        if job["place"].get("sign"):
            picture = str(pathlib.Path(tmp, "timetable.png"))
            pov.draw(job["place"]["sign"], "paper", picture)
            job = {**job, "place": {**job["place"], "sign_picture": picture}}
        if job["shot"].get("tags"):
            job = {**job, "tag_pictures": {}}
            for who, x in job["shot"]["tags"].items():
                job["tag_pictures"][who] = str(pathlib.Path(tmp, f"tag_{who}.png"))
                draw_label(x["text"], x["color"], job["tag_pictures"][who], writing.INK)
        if job.get("made"):
            job = {**job, "label_pictures": []}
            for i, x in enumerate(job["made"]["labels"]):
                job["label_pictures"].append(str(pathlib.Path(tmp, f"label{i}.png")))
                draw_label(x["text"], x["color"], job["label_pictures"][-1])
        if job.get("graph"):
            words = []
            for i, x in enumerate(job["graph"]["words"]):
                picture = str(pathlib.Path(tmp, f"word{i}.png"))
                high = draw_words(x, job["place"]["color"], picture)
                words.append({**x, "high": high, "file": picture})
            job = {**job, "graph": {**job["graph"], "words": words}}
        file = pathlib.Path(tmp, "job.json")
        file.write_text(json.dumps(job), encoding="utf-8")
        r = subprocess.run([*cmd, "--", str(file)], capture_output=True, text=True, timeout=12 * 3600, check=False)  # fmt: skip
    done = next((x for x in r.stdout.splitlines() if x.startswith("RESULT ")), None)
    if r.returncode or done is None:
        tail = "\n".join((r.stdout + r.stderr).splitlines()[-25:])
        fail(f"Blender could not make {name}:\n{tail}")
    after = job["shot"].get("film") or pov.lens(job["shot"].get("pov"))
    if after:
        import prod_stickman_optics as optics

        long = job.get("shown", job["frames"])
        shown = job.get("only") or range(1, long + 1)
        optics.finish(job["out"], after, long / job["fps"], job["fps"], shown)
    return json.loads(done[7:]).get("seen", [])


def graph_of(spec, name):
    s, (w, h) = spec["shots"][name], spec["size"]
    made = charts.made(s["chart"], s["seconds"], h > w)
    # the names under a chart are all of one size
    under = [x for x in made["words"] if x["on"] == "foot"]
    size = min((set_words(x, f"shots.{name}.chart")[0] for x in under), default=0)
    for x in under:
        x["em"] = size
    return made


def order(spec, name, folder, **more):
    p = picture_of(spec, name)
    p["place"].setdefault("color", [0, 0, 0])
    if p.get("chart"):
        p["graph"] = graph_of(spec, name)
    if p.get("map"):
        p["made"] = map_of(p["map"], p["place"]["of"])
    s, frames = spec["shots"][name], frames_of(spec["shots"][name], spec["fps"])
    if s.get("film"):  # as many pictures as are shown, and as many as the scene has
        p["shown"] = frames
        if film.warped(s["film"], s["seconds"], spec["fps"], frames):
            frames = max(2, math.ceil(film.lasts(s["film"], s["seconds"], spec["fps"]) * spec["fps"]) + 1)  # fmt: skip
    return {**p, "frames": frames, "out": str(folder), **more}


def drawn(spec, name, folder, title, blend=None, **more):
    """The pictures of a shot in a folder, with what was drawn by hand over them. Returns where the heads are."""
    hand = spec["shots"][name].get("drawn")
    if not hand or not hand["found"]:
        return rendered(spec, name, folder, title, blend, **more)
    got = {name: []}
    if hand["over"]:
        got = rendered(spec, name, folder, title, blend, **more)
    frames = more.get("only") or range(1, frames_of(spec["shots"][name], spec["fps"]) + 1)  # fmt: skip
    byhand.lay(hand["found"], hand, frames, spec["fps"], render_size(spec), folder, cinema.brights if more.get("hdr") else None)  # fmt: skip
    return got


def rendered(spec, name, folder, title, blend=None, **more):
    """The pictures of a shot in a folder; the two halves of one with split are made at the same time.
    Returns {the shot, or shot.left and shot.right: where the heads are}."""
    if not spec["shots"][name].get("split"):
        if spec["shots"][name].get("turns"):
            return {name: changing(spec, name, folder, title, blend, **more)}
        if blend:
            more["blend"] = str(blend.resolve())
        return {name: blender(order(spec, name, folder, **more), title)}
    from concurrent.futures import ThreadPoolExecutor

    from PIL import Image, ImageDraw

    parts = [pathlib.Path(folder, side) for side in ("left", "right")]

    def half(i):
        parts[i].mkdir()
        own = {"blend": str(blend.with_stem(f"{blend.stem}.{parts[i].name}").resolve())} if blend else {}  # fmt: skip
        return blender(order(half_of(spec, name, i), name, parts[i], **more, **own), f"{title}, {parts[i].name}")  # fmt: skip

    with ThreadPoolExecutor(2) as pool:
        seen = list(pool.map(half, (0, 1)))
    w, h = render_size(spec)
    line = max(2, round(w * 0.004))
    if more.get("hdr"):
        cinema.halves(parts, (w, h), line, pathlib.Path(folder))
        return {f"{name}.{p.name}": x for p, x in zip(parts, seen)}
    for f in sorted(parts[0].glob("*.png")):
        whole = Image.new("RGBA", (w, h), (255, 255, 255, 255))
        for i, part in enumerate(parts):
            with Image.open(part / f.name) as im:
                whole.paste(im.convert("RGB").resize((w // 2, h)), (i * (w // 2), 0))
        ImageDraw.Draw(whole).rectangle((w // 2 - line, 0, w // 2 + line - 1, h), fill=(255, 255, 255))  # fmt: skip
        whole.save(pathlib.Path(folder, f.name))
    return {f"{name}.{p.name}": x for p, x in zip(parts, seen)}


def changing(spec, name, folder, title, blend=None, **more):
    """A shot with morph: once with each look, then one picture out of two. Returns where the heads are."""
    from concurrent.futures import ThreadPoolExecutor

    s, folder = spec["shots"][name], pathlib.Path(folder)
    job = order(spec, name, folder, **more)
    steps, looks = job["morph"]["steps"], [{}, *job["morph"]["looks"]]
    frames = frames_of(s, spec["fps"])  # Blender goes by whole pictures too
    rows = morph.plan(steps, s.get("film"), frames / spec["fps"], spec["fps"], frames)
    pictures = morph.wanted(rows, more.get("only"))
    grows, now = {}, {}
    for x, after in zip(steps, looks[1:]):
        k = LOOK_OF[x["who"]]
        old, new = (y.get("body", "adult") for y in (now.get(k, job[k]), after[k]))
        now[k] = after[k]
        grows.setdefault(x["who"], []).append([x["at"], x["seconds"], old, new])

    def one(i):
        own = folder / f"look{i}"
        own.mkdir()
        part = {**job, **looks[i], "grows": grows, "out": str(own), "only": pictures[i]}
        if blend:
            part["blend"] = str(state_of(blend, i).resolve())
        return blender(part, f"{title}, look {i + 1}")

    with ThreadPoolExecutor(2) as pool:
        seen = list(pool.map(one, pictures))
    shown = sorted(more.get("only") or range(1, len(rows) + 1))
    morph.lay({i: folder / f"look{i}" for i in pictures}, folder, rows, steps, shown, bool(more.get("hdr")))  # fmt: skip
    for i in pictures:
        shutil.rmtree(folder / f"look{i}")
    return sorted({n: [n, x] for part in seen for n, x in part}.values(), key=lambda x: x[0])  # fmt: skip


def state_of(blend, i):
    """The Blender file of a shot with its look before (0) or after a change of morph."""
    return blend.with_stem(f"{blend.stem}.look{i + 1}") if i else blend


def make_shot(spec, name, out):
    folder = out / "shots"
    folder.mkdir(exist_ok=True)
    w, h = spec["size"]
    looks = [f"{name}.look{i + 2}" for i in range(morph.MOST)]
    for x in looks:  # of an earlier picture of it
        (folder / f"{x}.blend").unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        seen = drawn(spec, name, tmp, f"shots/{name}", folder / f"{name}.blend")
        ps.ffmpeg("-framerate", spec["fps"], "-i", f"{tmp}/%04d.png", "-vf", f"scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p",
                  "-c:v", "libx264", "-crf", 14, "-movflags", "+faststart", folder / f"{name}.mp4")  # fmt: skip
    hand = spec["shots"][name].get("drawn")
    files = [f"{name}.left", f"{name}.right"] if spec["shots"][name].get("split") else [name]  # fmt: skip
    files += [x for x in looks if (folder / f"{x}.blend").is_file()]
    if hand and hand["found"] and not hand["over"]:
        files = []
    for end in {name, f"{name}.left", f"{name}.right", *looks} - set(files):
        (folder / f"{end}.blend").unlink(missing_ok=True)  # of an earlier picture of it
    return [f"shots/{name}.mp4", *(f"shots/{x}.blend" for x in files)], {"seen": seen}


def make_bright(spec, name, out):
    """A shot once more, for the HDR clip."""
    folder = out / "hdr/shots"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        drawn(spec, name, tmp, f"hdr/shots/{name}", hdr=1)
        cinema.shot(pathlib.Path(tmp), spec["fps"], spec["size"], folder / f"{name}.mp4")  # fmt: skip
    return [f"hdr/shots/{name}.mp4"], {}


def make_music(spec, src, out):
    m = spec["music"]
    env = {**os.environ, "PROMPT": m["make"], "SECONDS": str(music_seconds(spec)), "COUNT": "1", "SEED": str(m["seed"]), "ADD": "0", "LUFS": "-14"}  # fmt: skip
    for k in ("LYRICS", "KEY", "BPM"):
        env.pop(k, None)
    if m["bpm"]:
        env["BPM"] = str(m["bpm"])
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        subprocess.run([sys.executable, str(HERE / "prod_ai.py"), "compose", str(src), tmp], check=True, env=env)  # fmt: skip
        made = next(pathlib.Path(tmp).glob("*.wav"))
        made.replace(out / "music.wav")
        pathlib.Path(tmp, "compose.txt").replace(out / "music.txt")
    return ["music.wav", "music.txt"], {}


def stamp(t):
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


TOP = 0.13  # where: top: how far down such words begin


def captions(spec, wrap, measure=writing.wide):
    """The words as an .ass file: they pop up low in the picture, over no face; where: top puts them high."""
    w, h = spec["size"]
    big = round(min(w * 0.115, h * 0.075))
    head = (f"[Script Info]\nPlayResX: {w}\nPlayResY: {h}\nWrapStyle: 2\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            f"Style: Big,Kanit,{big},&H00FFFFFF,&H00101010,&H80000000,1,1,{big * 0.073:.1f},{big * 0.025:.1f},2,{w // 14},{w // 14},{round(h * 0.156)}\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n")  # fmt: skip
    pop = r"\fad(60,100)\fscx60\fscy60\t(0,130,\fscx108\fscy108)\t(130,210,\fscx100\fscy100)"
    lines, (begin, _all) = [], starts(spec)
    before, heads = (
        None,
        [s.get("headline") for s in spec["shots"].values()][1:] + [None],
    )
    for (n, s), after in zip(spec["shots"].items(), heads):
        until = begin[n] + (frames_of(s, spec["fps"]) - 0.5) / spec["fps"]
        top, below = s.get("headline"), 0
        if top:  # one that stays over two shots does not come again
            line, below = writing.headline(top, begin[n], begin[n] + frames_of(s, spec["fps"]) / spec["fps"] if after == top else until, w, h, big, wrap, stamp, top != before, measure)  # fmt: skip
            lines.append(line)
        before = top
        for c in s["say"]:
            r, g, b = c["color"]
            clean = writing.safe(c["text"])
            rows = [x for row in writing.plain(clean).splitlines() for x in wrap(row, big, w * 0.86)]  # fmt: skip
            text = r"\N".join(writing.coloured(clean, rows, c["color"]))
            high = rf"\an8\pos({w // 2},{max(round(h * TOP), below)})" if c.get("where") == "top" else ""  # fmt: skip
            lines.append(f"Dialogue: 0,{stamp(begin[n] + c['at'])},{stamp(begin[n] + c['to'])},Big,{{{high}\\1c&H{b:02X}{g:02X}{r:02X}&{pop}}}{text}")  # fmt: skip
        if s["number"]:
            lines += running(s["number"], begin[n], until, w, h, big, below, measure=measure)  # fmt: skip
        cards_on = [x["number"] for x in s.get("split") or [] if x["number"] and x["number"].get("card")]  # fmt: skip
        most = min((writing.card_size(writing.words_on(x, counted(x)), w * 0.44, big, measure) for x in cards_on), default=None)  # fmt: skip
        for i, half in enumerate(s.get("split") or []):
            if half["number"]:
                lines += running(half["number"], begin[n], until, w, h, big, below, i, measure, most)  # fmt: skip
    return head + "\n".join(lines) + "\n"


def counted(n):
    """The steps of a number that runs."""
    return charts.count(n["from"], n["to"], n["at"], n["seconds"], n["decimals"], steps=max(4, round(n["seconds"] * 16)))  # fmt: skip


def running(
    n, begin, end, w, h, big, below=0, side=None, measure=writing.wide, most=None
):
    """The lines of a number that runs: high in the picture, what comes after it below in small.
    end: between the last frame of the shot and the first of the next; below: how far down a headline
    comes; side: the half of a shot with split, 0 or 1."""
    r, g, b = n["color"]
    plain = str.maketrans({"\\": "/", "{": "(", "}": ")"})
    steps = counted(n)
    if side is not None or n.get("card"):
        middle, room = (w * (0.25 + 0.5 * side), w * 0.44) if side is not None else (w / 2, w * 0.8)  # fmt: skip
        top = max(round(h * 0.07), below + round(h * 0.012))
        if n.get("card"):
            return writing.card(n, steps, begin, end, middle, top, room, big, stamp, measure, most)  # fmt: skip
    longest = max(len(n["before"] + x[3]) for x in steps)
    # over the head in a tall picture, beside the character in a wide one
    x, y, wide = (w // 2, round(h * 0.07), 0.86) if h > w else (round(w * 0.2), round(h * 0.2), 0.34)  # fmt: skip
    y = max(y, below)
    if side is not None:
        x, wide = round(middle), 0.42
    size = round(min(big * 2.2, w * wide / (0.43 * longest)))
    small = round(min(big * 0.8, w * wide / (0.48 * max(1, len(n["after"])))))
    out = []
    for a, to, _k, text in steps:
        pop = (
            r"\t(0,90,\fscx112\fscy112)\t(90,200,\fscx100\fscy100)"
            if to is None
            else ""
        )
        look = rf"\an8\pos({x},{y})\fs{size}\1c&H{b:02X}{g:02X}{r:02X}&"
        words = (n["before"] + text).translate(plain)
        if n["after"]:
            words += rf"\N{{\fs{small}\1c&HFFFFFF&}}" + n["after"].translate(plain)  # fmt: skip
        until = end if to is None else begin + to
        out.append(f"Dialogue: 1,{stamp(begin + a)},{stamp(until)},Big,{{{look}{pop}}}{words}")  # fmt: skip
    return out


def thai_wrap(text, size, width):
    import prod_layout as pl

    # libass sizes a font by its whole line height, Pillow by the em: Kanit's is 1.495 em
    face = cards.letters(size / 1.495)
    return pl.wrap(text, face, width)


def thai_wide(text, size):

    return cards.letters(size / 1.495).width(text)


def burning(shot, fps):
    """The sounds of the effects of a shot, as long as they are seen: [(second, sound, dB, its end or None)]."""
    rows, plan, long = shot["effects"], shot["film"], shot["seconds"]
    clock = film.clock(plan, long, fps)
    if not clock:
        return blasts.cues(rows, shot["acting"])
    out, rest = [], []
    for r in rows:
        if r["kind"] in (
            "fire",
            "fountain",
            "magic",
        ):  # they go on: not faster or slower
            at = clock(r["at"])
            out.append({**r, "at": at, "seconds": clock(r["at"] + r["seconds"]) - at})
        else:
            rest.append(r)
    return blasts.cues(out, long) + film.heard(blasts.cues(rest, shot["acting"]), plan, long, True, fps)  # fmt: skip


def driving(shot, fps):
    """The sounds of a ride, as it is seen: [((second, sound, dB), its end)]."""
    ride, long = shot["ride"], shot["seconds"]
    clock = film.clock(shot["film"], long, fps)
    once = [c for c in rides.cues(ride, shot["acting"]) if c[1] in ("brake", "bell")]
    out = [(c, long) for c in film.heard(once, shot["film"], long, fps=fps)]
    if clock:  # the motor runs as long as it is seen to: not faster or slower
        begin = clock(ride.get("start") or 0.0)
        ride = {**ride, "start": begin, "stop": clock(ride.get("stop") or shot["acting"])}  # fmt: skip
        if begin >= long or shot["film"]["time"] in ("reverse", "loop", "lapse"):
            return out
    motor = [c for c in rides.cues(ride, long) if c[1] not in ("brake", "bell")]
    return out + [(c, ride.get("stop") or long) for c in motor]


def make_effects(spec, src, out):
    """effects.wav: the sounds of the moves and the ones asked for, or None when there are none."""
    begin, total = starts(spec)
    rows = []
    for n, s in spec["shots"].items():
        # what is played is not always as long as what is shown (film: time)
        played = {**s, "seconds": s["acting"]}
        own = effects.cues(played) if spec["sounds"] == "auto" else []
        if s["friend"] and spec["sounds"] == "auto":
            own = own + effects.cues({**played, "do": s["friend"], "zoom": None})
        if s["third"] and spec["sounds"] == "auto":
            own = own + effects.cues({**played, "do": s["third"], "zoom": None})
        own = film.heard(own, s["film"], s["seconds"], fps=spec["fps"])
        if spec["sounds"] == "auto":
            for half in s.get("split") or []:
                long = half["acting"]
                scene = effects.cues({**half, "seconds": long}) + pets.cues(half["pets"], long)  # fmt: skip
                own = own + film.heard(
                    scene, half["film"], half["seconds"], fps=spec["fps"]
                )
                own += charts.number_cues(half["number"]) if half["number"] else []
            own = own + (charts.cues(s["chart"], s["seconds"]) if s["chart"] else [])
            own = own + (charts.number_cues(s["number"]) if s["number"] else [])
            scene = [c for c in bodies.cues(s["touch"]) if 0 <= c[0] < s["acting"]]
            scene += pets.cues(s["pets"], s["acting"]) + morph.cues(s["morph"])
            own = own + film.heard(scene, s["film"], s["seconds"], fps=spec["fps"])
            own = own + (pov.cues(s["pov"], s["seconds"]) if s.get("pov") else [])
            seen = spec["fps"] * cards.LONG >= 2  # else it is a cut
            noise = cards.CHANGES[s.get("transition") or "none"][1]
            if noise and (seen or isinstance(noise, str)):
                own = [(0.0, noise, -2) if isinstance(noise, str) else (0.0, "whoosh", -9), *own]  # fmt: skip
            # a motor ends with the ride, and what a place sounds like with the shot
            places = {(x["place"]["kind"], x["place"].get("weather"), x["place"].get("door") == "shut") for x in s.get("split") or [s]}  # fmt: skip
            on = [(c, s["seconds"]) for c in sorted({c for kind, sort, shut in places for c in effects.around(kind, s["seconds"], sort, shut)})]  # fmt: skip
            for one in s.get("split") or [
                s
            ]:  # a fire that is out is not heard any more
                for *cue, end in burning(one, spec["fps"]):  # fmt: skip
                    if end is None:
                        own = [*own, tuple(cue)]
                    else:
                        on.append((tuple(cue), end))
            if s["ride"]:
                on += driving(s, spec["fps"])
            rows += [(begin[n] + at, play, db, begin[n] + end) for (at, play, db), end in on]  # fmt: skip
        rows += [(begin[n] + at, play, db) for at, play, db in [*own, *s["sound"]]]
    if spec["sounds"] == "auto":
        for kind, at in card_begins(spec).items():
            rows += [(at + t, play, db) for t, play, db in cards.cues(kind, spec[kind])]
    if not rows:
        return None
    effects.mix(sorted(rows, key=lambda r: r[0]), total, src, out / "effects.wav")
    return (out / "effects.wav").resolve()


def sound_graph(spec, music, lufs, extra=None, videos=1, stems=False):
    """(ffmpeg inputs after the videos, filter) for the music, down under the voices, and an extra
    file of effects over both. stems: (inputs, filter, {voice, music, effects: its end}) instead."""
    begin, total = starts(spec)
    inputs, parts = [], []
    pitch = spec.get("pitch", {})
    voices = [
        (begin[n] + at, f, pitch.get(who, 0))
        for n, s in spec["shots"].items()
        for at, f, who in voices_of(s)
    ]
    voices += [(at + 0.15, spec[k]["voice"], 0) for k, at in card_begins(spec).items() if spec[k]["voice"]]  # fmt: skip
    if not music and not voices and not extra:
        return ([], "", {}) if stems else ([], "")
    same = "aresample=48000,aformat=channel_layouts=stereo"
    for i, (at, f, up) in enumerate(voices):
        inputs.append(f)
        k = 2 ** (up / 12)  # played faster, then stretched to its length again
        tone = (
            f",asetrate={round(48000 * k)},aresample=48000,atempo={1 / k:.6f}"
            if up
            else ""
        )
        parts.append(
            f"[{len(inputs) + videos - 1}:a]{same}{tone},adelay={round(at * 1000)}:all=1[v{i}]"
        )
    if voices:
        names = "".join(f"[v{i}]" for i in range(len(voices)))
        parts.append(f"{names}amix={len(voices)}:normalize=0,apad,atrim=0:{total:.3f}[voice]")  # fmt: skip
    if music:
        inputs.append(music)
        level = spec["music"]["level"]
        parts.append(f"[{len(inputs) + videos - 1}:a]{same},volume={level}dB,apad,atrim=0:{total:.3f},afade=out:st={max(0, total - 0.9):.3f}:d=0.9[music]")  # fmt: skip
    if music and voices:
        parts += ["[voice]asplit[say][side]", "[music]volume=-6dB[soft]",
                  "[soft][side]sidechaincompress=threshold=0.03:ratio=6:attack=60:release=400[under]",
                  *([] if stems else ["[under][say]amix=2:normalize=0[all]"])]  # fmt: skip
    elif (music or voices) and not stems:
        parts.append(f"[{'music' if music else 'voice'}]anull[all]")
    last = "all"
    if extra:
        inputs.append(extra)
        parts.append(
            f"[{len(inputs) + videos - 1}:a]{same},apad,atrim=0:{total:.3f}[fx]"
        )
        last = "fx"
        if (music or voices) and not stems:
            parts.append("[all][fx]amix=2:normalize=0,alimiter=limit=0.95:level=disabled:latency=1[both]")  # fmt: skip
            last = "both"
    if stems:
        ends = {"voice": "say" if music else "voice"} if voices else {}
        ends |= {"music": "under" if voices else "music"} if music else {}
        return inputs, ";".join(parts), ends | ({"effects": "fx"} if extra else {})
    end = f"loudnorm=I={lufs}:TP=-1.5," if lufs is not None else ""
    parts.append(f"[{last}]{end}aresample=48000[a]")
    return inputs, ";".join(parts)


BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]  # fmt: skip


def music_file(spec, out):
    m = spec["music"]
    return ((out / "music.wav").resolve() if "make" in m else m["file"]) if m else None


def finish(spec, src, out, dest, lufs=-14, clips=None, kind=None):
    """The clip, dest, from the shots in clips (as usual those in shots/). kind: master (ProRes), textless
    (the same without words) or hdr."""
    import prod_layout as pl

    fonts = pl.kanit("Kanit-Bold.ttf").parent
    music = music_file(spec, out)
    parts = pieces(spec)
    plain = all(change == "none" for _n, _at, change in parts) and len(parts) == len(spec["shots"])  # fmt: skip
    videos = 1 if plain else len(parts)
    inputs, sound = sound_graph(spec, music, lufs, make_effects(spec, src, out), videos)
    clips = clips or out / "shots"
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        lst = pathlib.Path(tmp, "list.txt")
        for n in spec["shots"]:
            os.symlink((clips / f"{n}.mp4").resolve(), pathlib.Path(tmp, f"{n}.mp4"))
        lst.write_text("".join(f"file '{n}.mp4'\n" for n in spec["shots"]), encoding="utf-8")  # fmt: skip
        if kind == "hdr":
            ass = (out / "captions.ass").read_text(encoding="utf-8")
            pathlib.Path(tmp, "c.ass").write_text(cinema.words(ass), encoding="utf-8")
        else:
            os.symlink((out / "captions.ass").resolve(), pathlib.Path(tmp, "c.ass"))
        os.symlink(fonts.resolve(), pathlib.Path(tmp, "fonts"))
        args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
        if plain:
            args += ["-f", "concat", "-safe", "0", "-i", "list.txt"]
            clip = "[0:v]"
        else:
            for n, _at, _change in parts:
                if n.startswith("shots/"):
                    args += ["-i", f"{n.removeprefix('shots/')}.mp4"]
                    continue
                cards.make(spec[n], spec["size"], spec["fps"], card_frames(spec, n), src, pathlib.Path(tmp, f"_{n}.mp4"))  # fmt: skip
                if kind == "hdr":
                    cinema.card(pathlib.Path(tmp, f"_{n}.mp4"), pathlib.Path(tmp, f"_{n}_hdr.mp4"))  # fmt: skip
                args += ["-i", f"_{n}_hdr.mp4" if kind == "hdr" else f"_{n}.mp4"]
            clip = cards.joined([(at, change) for _n, at, change in parts], spec["fps"], "yuv420p10le" if kind == "hdr" else "yuv420p") + ";[clip]"  # fmt: skip
        for f in inputs:
            args += ["-i", str((src / f).resolve())]
        # the shots have the colours of old television; every player takes a tall or HD clip for Rec.709
        words = "" if kind == "textless" else "ass=c.ass:fontsdir=fonts,"
        deep = "yuv422p10le" if kind else "yuv420p"
        graph = f"{clip}{words}scale=in_color_matrix=bt601:out_color_matrix=bt709,format={deep},setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv[v]" + (f";{sound}" if sound else "")  # fmt: skip
        if kind == "hdr":
            graph = f"{clip}{words}format=yuv420p10le,{cinema.TAGS}[v]" + (f";{sound}" if sound else "")  # fmt: skip
        args += ["-filter_complex", graph, "-map", "[v]"]
        if sound:
            args += ["-map", "[a]", *(masters.SOUND if kind in ("master", "textless") else ["-c:a", "aac", "-b:a", "192k"])]  # fmt: skip
        args += ["-t", f"{starts(spec)[1]:.3f}", *(cinema.last() if kind == "hdr" else [*(masters.PRORES if kind else ["-c:v", "libx264", "-crf", "18"]), *BT709]), "-movflags", "+faststart", str(dest.resolve())]  # fmt: skip
        subprocess.run(args, check=True, cwd=tmp)
    if not kind:
        pick_frames(dest, out / "check.jpg", spec)


def looks(count):
    """Frames (from 0) near the start, the middle and the end of count frames."""
    return sorted({round((count - 1) * k) for k in (0.15, 0.5, 0.85)})


def pick_frames(video, dest, spec):
    """check.jpg: near the start, the middle and the end of each shot, words and all."""
    want, begin = [], starts(spec)[0]
    for name, s in spec["shots"].items():
        at = round(begin[name] * spec["fps"])
        want += [at + f for f in looks(frames_of(s, spec["fps"]))]
    for kind, at in card_begins(spec).items():
        want.append(round(at * spec["fps"]) + int((card_frames(spec, kind) - 1) * 0.8))  # fmt: skip
    want.sort()
    pick = "+".join(f"eq(n\\,{f})" for f in want)
    cols = min(6, len(want))
    ps.ffmpeg("-i", video, "-vf", f"select='{pick}',scale=-2:480,tile={cols}x{-(-len(want) // cols)}:padding=6,{masters.JPEG}", "-fps_mode", "vfr",
              "-frames:v", 1, dest)  # fmt: skip


def card_picture(spec, kind, src):
    """The intro or the outro when all of it is there."""
    parts = cards.parts_of(spec[kind], spec["size"], src)
    return cards.frame(cards.ground(spec["size"], spec[kind]["color"]), parts, spec[kind]["seconds"] * 0.8, spec["size"])  # fmt: skip


def preview(spec, src, out):
    """preview.jpg; returns where the heads are in its pictures."""
    seen = {}
    small = {**spec, "samples": min(spec["samples"], 12), "quality": min(spec["quality"], 0.33)}  # fmt: skip
    count = 0
    with tempfile.TemporaryDirectory(dir=out) as tmp:

        def look(kind):
            w, h = render_size(small)
            im = card_picture(spec, kind, src)
            im.resize((w, h)).convert("RGBA").save(pathlib.Path(tmp, f"{count:03d}.png"))  # fmt: skip

        if spec["intro"]:
            count += 1
            look("intro")
        for n, s in spec["shots"].items():
            folder = pathlib.Path(tmp, n)
            folder.mkdir()
            last = frames_of(s, spec["fps"])
            only = [f + 1 for f in looks(last)]
            seen |= drawn(small, n, folder, f"the preview of {n}", only=only)
            for f in sorted(folder.glob("*.png")):
                count += 1
                f.replace(pathlib.Path(tmp, f"{count:03d}.png"))
            print(f"{n}: looked at", flush=True)
        if spec["outro"]:
            count += 1
            look("outro")
        cols = min(6, count)
        ps.ffmpeg("-i", f"{tmp}/%03d.png", "-vf", f"scale=-2:480,tile={cols}x{-(-count // cols)}:padding=6",
                  "-frames:v", 1, out / "preview.jpg")  # fmt: skip
    return seen


def guides(spec, name, out):
    """The sheets to draw a shot on (prod_drawn.py): a picture of it for every drawing."""
    s = spec["shots"][name]
    hand = s.get("drawn") or {"files": name, "hold": int(env_num("HOLD", 2, 1, 24, int)), "at": 0}  # fmt: skip
    if hand["files"][-1].isdigit():  # s1_001.png is the first drawing of s1, not of s
        hand = {**hand, "files": f"{hand['files']}_drawn"}
    first = 1 + round(hand["at"] * spec["fps"])
    only = list(range(first, frames_of(s, spec["fps"]) + 1, hand["hold"]))
    small = {**spec, "samples": min(spec["samples"], 12), "quality": min(spec["quality"], 0.67)}  # fmt: skip
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        plain = {
            **small,
            "shots": {**small["shots"], name: {**s, "drawn": None}},
        }  # not what was drawn before
        rendered(plain, name, tmp, f"the guides of {name}", only=only)
        byhand.sheets([(f, pathlib.Path(tmp, f"{f:04d}.png")) for f in only], hand, spec["fps"], spec["size"], hand["files"], out)  # fmt: skip


def timing(spec):
    """timing.txt: when each shot comes, how long it is and what is said in it."""
    begin, total = starts(spec)
    out = [f"{total:.1f} s, {len(spec['shots'])} shots", ""]
    for n, s in spec["shots"].items():
        long = frames_of(s, spec["fps"]) / spec["fps"]
        said = " / ".join(" ".join(writing.plain(c["text"]).split()) for c in s["say"])
        if s["film"]:
            said += f"   <{film.describe(s['film'])}>"
        out.append(f"{n:<10} {begin[n]:6.1f} - {begin[n] + long:5.1f}  {long:4.1f} s  {said}")  # fmt: skip
    return "\n".join(out) + "\n"


def slate(spec):
    """The name and the seconds of each shot, small at the foot of a draft (lines of an .ass file)."""
    w, h = spec["size"]
    begin, _total = starts(spec)
    out = []
    for n, s in spec["shots"].items():
        end = begin[n] + frames_of(s, spec["fps"]) / spec["fps"]
        look = rf"{{\an2\pos({w // 2},{round(h * 0.985)})\fs{round(min(w, h) * 0.07)}\1c&HFFFFFF&}}"  # fmt: skip
        out.append(f"Dialogue: 9,{stamp(begin[n])},{stamp(end)},Big,{look}{n}   {begin[n]:.1f} - {end:.1f}   ({end - begin[n]:.1f} s)")  # fmt: skip
    return "\n".join(out) + "\n"


def animatic(spec, src, out, project, lufs, step):
    """The whole clip as a draft: few and small pictures, each held, with all of the sound and words.
    Returns where the heads are in its pictures."""
    from concurrent.futures import ThreadPoolExecutor

    t0, seen = time.time(), {}
    small = {**spec, "samples": min(spec["samples"], 10), "quality": min(spec["quality"], 0.4)}  # fmt: skip
    (out / "captions.ass").write_text(
        captions(spec, thai_wrap, thai_wide) + slate(spec), encoding="utf-8"
    )
    (out / "timing.txt").write_text(timing(spec), encoding="utf-8")
    # the music is a part of the job: the full clip takes it from here
    job = ps.Register(out, "stickman", project, spec, keys_of(spec), lambda _s: ())
    if "music" in job.keys:
        job.part("music", lambda: make_music(spec, src, out))
    w, h = spec["size"]
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        clips = pathlib.Path(tmp, "clips")
        clips.mkdir()

        def shot(n):
            made, held = pathlib.Path(tmp, "drawn", n), pathlib.Path(tmp, "held", n)
            made.mkdir(parents=True)
            held.mkdir(parents=True)
            last = frames_of(spec["shots"][n], spec["fps"])
            only = list(range(1, last + 1, max(1, round(step * spec["fps"]))))
            got = drawn(small, n, made, f"the draft of {n}", only=only)
            for f in range(1, last + 1):
                on = max(x for x in only if x <= f)
                os.symlink((made / f"{on:04d}.png").resolve(), held / f"{f:04d}.png")
            ps.ffmpeg("-framerate", spec["fps"], "-i", held / "%04d.png", "-vf", f"scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p",
                      "-c:v", "libx264", "-crf", 20, "-preset", "veryfast", clips / f"{n}.mp4")  # fmt: skip
            print(f"{n}: drawn, {len(only)} pictures", flush=True)
            return got

        # two at a time: the halves of a split are two already
        halves = [n for n, s in spec["shots"].items() if s.get("split")]
        with ThreadPoolExecutor(2) as pool:
            for got in pool.map(shot, [n for n in spec["shots"] if n not in halves]):
                seen |= got
        for n in halves:
            seen |= shot(n)
        finish(spec, src, out, out / f"{project}_animatic.mp4", lufs, clips)
    print(f"{starts(spec)[1]:.1f} s of draft in {time.time() - t0:.0f} s", flush=True)
    return seen


def heard_in(spec, src, everything=False):
    """({voice: the words heard in it}, [what could not be read]) of the voices whose words are shown, or of
    all of them; a corrected file goes first."""
    import prod_lips as lips

    out, ask, wrong = {}, [], []
    for f in dict.fromkeys(f for _n, f, _who, text in checking.said_by(spec) if text or everything):  # fmt: skip
        names = [src / x for x in lips.files_for(f, spec["language"])]
        fixed = next((x for x in names if x.is_file()), None)
        if fixed:
            try:
                out[f] = "".join(w[2] for w in lips.subtitle_words(fixed))
            except (
                RuntimeError,
                ValueError,
                OSError,
                SystemExit,
            ) as e:  # the lips of this shot are off, so nobody read it before
                wrong.append(f"{fixed.name}: {e}")
        else:
            ask.append(f)
    try:
        heard = lips.listen([src / f for f in ask], spec["language"]) if ask else {}
    except (
        RuntimeError,
        ValueError,
        OSError,
        SystemExit,
    ) as e:  # no room on the GPU, a sound that cannot be read
        wrong.append(f"{', '.join(ask)}: {e}")
        heard = {}
    return out | {f: "".join(w[2] for w in heard[src / f][0]) for f in ask if src / f in heard}, wrong  # fmt: skip


def check(spec, data, series, src, out, project, seen, read=True):
    """continuity.txt, and what it says on the job's log. It never stops the job.
    read: the words on the screen are in the language of the voices."""
    try:
        before = library.episodes(series["name"]) if series else {}
        heard, wrong = heard_in(spec, src, bool(series and series["avoid"])) if read else ({}, [])  # fmt: skip
        rows = checking.found(spec, data, series, before, project, heard, seen, thai_wrap, thai_wide)  # fmt: skip
        text = checking.report(rows, seen, wrong)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - a check must not cost a finished clip
        text = f"the check did not work: {type(e).__name__}: {e}\n"
    try:
        (out / "continuity.txt").write_text(text, encoding="utf-8")
    except OSError as e:
        print(f"continuity.txt was not written: {e}", flush=True)
    print(text, flush=True)


def stickman(src, out):
    src, out = pathlib.Path(src), pathlib.Path(out)
    given = [src / n for n in NAMES if (src / n).is_file()] if src.is_dir() else []
    if len(given) != 1:
        fail("push one stickman.yaml: the shots of the story (prod howto stickman)")
    text = given[0].read_text(encoding="utf-8-sig")
    data = ps.table(ps.load_yaml(text, "stickman.yaml"), "stickman.yaml", KEYS["top"])
    out.mkdir(parents=True, exist_ok=True)
    if (
        os.environ.get("CINEMA", "0") == "1"
        and data.get("fps", 30) not in cinema.FRAMES
    ):
        fail(f"CINEMA=1: fps: one of {', '.join(map(str, cinema.FRAMES))}; 24 is what every cinema can show")  # fmt: skip
    looking, draft, colors, sheet, watch, see = (os.environ.get(k, "0") == "1" for k in ("PREVIEW", "ANIMATIC", "COLORS", "SHEET", "WATCH", "SEEN"))  # fmt: skip
    if looking + draft + colors + sheet + watch + see > 1:
        fail("one of PREVIEW=1, ANIMATIC=1, COLORS=1, SHEET=1, WATCH=1 and SEEN=1 at a time")  # fmt: skip
    if sheet:
        import prod_stickman_sheet

        prod_stickman_sheet.make(data.get("series"), out)
        return
    data, series = library.expand(data)
    if which := os.environ.get("FILM", "").strip():
        import prod_stickman_film_book

        prod_stickman_film_book.make(data, src, out, which)
        return
    if series:  # with the job, so that it can be made again when the series has changed
        (out / "series.yaml").write_text(series["text"], encoding="utf-8")
    mark = seeing.mark(data, series, src)  # of the story as it was written
    into, read, speech = os.environ.get("INTO", "").strip(), True, ""
    if see and into:
        fail("SEEN=1: without INTO: the pictures are the same in every language")
    if into:
        data, left, sheet, spoken = other.ready(data, src, into, ps.load_yaml, fail)
        read, speech = spoken and into in other.SPOKEN, into if spoken else ""
        if left:
            (out / f"words.{into}.yaml").write_text(sheet, encoding="utf-8")
            print(f"{len(left)} texts to translate: fill in words.{into}.yaml, push it and run the same again")  # fmt: skip
            return
    project, gone = src.resolve().name, recordings.missing(data, src)
    asked = os.environ.get("RECORD", "0") == "1"
    if gone or asked:
        called = checking.names(None, data)
        takes.pages(data, out / "record.pdf", lambda w: called(w) if w in talk.WHO else w)  # fmt: skip
    if gone and takes.files(src):  # one long recording: its lines are cut out of it
        made, words = takes.cut(data, src, out / "takes", data.get("language", "th"))
        (out / "takes" / "takes.txt").write_text(words, encoding="utf-8")
        print(words, flush=True)
        # src is the project with the cut voices in it, for as long as this runs
        linked = tempfile.TemporaryDirectory()
        for f in [*src.iterdir(), *made.values()]:
            pathlib.Path(linked.name, f.name).symlink_to(f.resolve())
        src = pathlib.Path(linked.name)
        gone = recordings.missing(data, src)
    if asked:
        (out / "record.txt").write_text(takes.HOW + recordings.to_read(data, src), encoding="utf-8")  # fmt: skip
        print("record.pdf and record.txt say what to read; push the recording as take.m4a", flush=True)  # fmt: skip
        return
    if gone or data.get("recorded"):
        (out / "record.txt").write_text(recordings.to_read(data, src), encoding="utf-8")
    if gone:
        names = ", ".join(dict.fromkeys(r["voice"] for _w, r in gone))
        if not (looking or draft or colors or watch or see):
            fail(f"not in the project: {names}: record.txt says what to read into each; push them, or look at it first with COLORS=1, PREVIEW=1, SEEN=1, WATCH=1 or ANIMATIC=1")  # fmt: skip
        print(f"still to be recorded (record.txt): {names}", flush=True)
        data = recordings.without(data, src)
    if not (looking or draft or colors or watch or see or os.environ.get("DRAW", "").strip()):  # fmt: skip
        seeing.gate(project, mark, os.environ, fail)
    with tempfile.TemporaryDirectory() as tmp:
        if data.get("recorded") is True:
            try:
                src = recordings.tidy(data, src, tmp, out / "voices")
            except ValueError as e:
                if not colors:  # nothing is heard in those: as it was recorded will do
                    fail(str(e))
        tell(
            data,
            series,
            text,
            src,
            out,
            project,
            looking,
            draft,
            colors,
            into,
            read,
            speech,
            mark,
        )


def tell(data, series, text, src, out, project, looking, draft, colors=False, into="", read=True, speech="", mark=""):  # fmt: skip
    from prod_ai import env_lufs

    spec = read_story(data, src)
    if os.environ.get("SAMPLES", "").strip():
        spec["samples"] = int(env_num("SAMPLES", 40, 1, 1024, int))
    spec["quality"] = env_num("QUALITY", spec["quality"], 0.1, 1)
    lufs, to_draw = env_lufs(), os.environ.get("DRAW", "").strip()
    if to_draw and (to_draw not in spec["shots"] or spec["shots"][to_draw].get("split")):  # fmt: skip
        fail(f"DRAW: one of the shots without split: {', '.join(n for n, s in spec['shots'].items() if not s.get('split'))}")  # fmt: skip
    if not BLENDER.exists():
        fail(f"Blender is not at {BLENDER} (ai-setup)")
    (out / "stickman.yaml").write_text(text, encoding="utf-8")
    for n, s in spec["shots"].items():
        for one in s.get("split") or [s]:
            if one["sign"]:  # before anything slow
                set_sign(one["sign"], f"shots.{n}.sign")
        for w in graph_of(spec, n)["words"] if s["chart"] else []:
            set_words(w, f"shots.{n}.chart")
    for kind in card_begins(spec):
        if wrong := cards.misfit(spec[kind], spec["size"], src):
            fail(f"{kind}.{wrong}: it does not fit: fewer or shorter words")
    if colors:  # nothing is heard in it
        import prod_stickman_colors

        prod_stickman_colors.make(spec, data, series, src, out, project)
        print("look at colors.jpg and places.jpg, then run it again without COLORS=1")
        return
    empty = [n for n, s in spec["shots"].items() if s.get("drawn") and not s["drawn"]["found"]]  # fmt: skip
    watch = os.environ.get("WATCH", "0") == "1"
    see = os.environ.get("SEEN", "0") == "1"
    if empty and not (to_draw or looking or draft or watch or see):
        first = spec["shots"][empty[0]]["drawn"]["files"]
        fail(f"shots.{empty[0]}.drawn: no {first}_001.png, {first}_002.png ... in the project: DRAW={empty[0]} makes the sheets to draw on (prod howto drawn)")  # fmt: skip
    if os.environ.get("HDR", "0") == "1" and filtered(spec["shots"].values()):
        fail(
            "HDR=1: not with film: or pov: {through: ...} in the story yet: MASTER=1 makes the best file of it"
        )
    hear(spec, src, out)
    if to_draw:
        guides(spec, to_draw, out)
        return
    if watch:
        import prod_stickman_watch

        prod_stickman_watch.make(spec, data, src, out)
        return
    if see:
        seeing.make(spec, data, mark, out, project)
        return
    if looking:
        check(spec, data, series, src, out, project, preview(spec, src, out), read)
        print("look at preview.jpg, then run it with SEEN=1")
        return
    if draft:
        step = env_num("STEP", 0.5, 0.1, 5)
        seen = animatic(spec, src, out, project, lufs, step)
        check(spec, data, series, src, out, project, seen, read)
        print(f"judge the pace with {project}_animatic.mp4 and show it to the owner; after SEEN=1 has passed and their yes run it with OK=1")  # fmt: skip
        return
    seeing.same_length(project, spec, os.environ, fail)
    t0, hdr = time.time(), os.environ.get("HDR", "0") == "1"
    # the words first: a mistake in them must not cost a long render
    (out / "captions.ass").write_text(
        captions(spec, thai_wrap, thai_wide), encoding="utf-8"
    )
    keys = {**keys_of(spec), **(bright_keys(spec) if hdr else {})}
    job = ps.Register(out, "stickman", project, spec, keys, lambda _s: ())
    if "music" in job.keys:
        job.part("music", lambda: make_music(spec, src, out))
    for n in spec["shots"]:
        job.part(f"shots/{n}", lambda n=n: make_shot(spec, n, out))
    name = f"{project}_{into}" if into else project
    finish(spec, src, out, out / f"{name}_stickman.mp4", lufs)
    if hdr:
        for n in spec["shots"]:
            job.part(f"hdr/shots/{n}", lambda n=n: make_bright(spec, n, out))
        finish(spec, src, out, out / f"{name}_hdr.mp4", lufs, out / "hdr/shots", "hdr")
        print(f"{name}_hdr.mp4 is made", flush=True)
    if os.environ.get("MASTER", "0") == "1" or os.environ.get("CINEMA", "0") == "1":

        def sound(spec, src, out):
            return sound_graph(spec, music_file(spec, out), None, make_effects(spec, src, out), 0, True)  # fmt: skip

        masters.make(spec, data, src, out, name, lufs, speech or spec["language"], {
            "finish": finish, "sound": sound, "starts": starts, "frames_of": frames_of, "plain": writing.plain})  # fmt: skip
        if os.environ.get("CINEMA", "0") == "1":
            begin, total = starts(spec)
            cinema.cinema(spec, out / "master" / f"{name}_textless.mov", out / "master/sound",
                          masters.srt(spec, begin, writing.plain), out, name, total)  # fmt: skip
    job.finish(f"{len(spec['shots'])} shots, {starts(spec)[1]:.1f} s", t0, [
        "To change it: edit stickman.yaml, push it and run prod ai stickman again; only the shots",
        "whose picture changed are rendered. shots/<shot>.blend opens in Blender, every frame keyed."])  # fmt: skip
    seen = {k: x for p in job.parts.values() for k, x in (p.get("seen") or {}).items()}
    check(spec, data, series, src, out, project, seen, read)
    if not into:
        roster.remember(project or pathlib.Path(src).resolve().name, out.resolve().name)
    if series and not into:  # the same episode in another language is no new one
        library.remember(series, data, spec, project, out.resolve().name, starts(spec)[1])  # fmt: skip


if __name__ == "__main__":
    if len(sys.argv) != 3 or re.match("-", sys.argv[1]):
        sys.exit(__doc__)
    stickman(sys.argv[1], sys.argv[2])
