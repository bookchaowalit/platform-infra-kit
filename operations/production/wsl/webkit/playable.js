// prod ai playable: a small game made of product pictures, drawn with PixiJS.
// catch: move the basket and catch the products. match: find the pairs.
// Everything is in the one HTML file: ad networks do not let a playable load anything.
import 'pixi.js/unsafe-eval'; // works under the networks' content policy too
import { Application, Assets, Container, Graphics, Sprite } from 'pixi.js';

const { kind, pictures, time, goal, accent, bg, link } = window.GAME;
const $ = (id) => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const record = new URLSearchParams(location.search).get('record');

// a fixed order of chance for the recording, a new one for every game
function chance(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// The way out differs per network; each one gives its own function.
function leave() {
  if (window.ExitApi?.exit) window.ExitApi.exit();
  else if (window.FbPlayableAd?.onCTAClick) window.FbPlayableAd.onCTAClick();
  else if (link && window.mraid?.open) window.mraid.open(link);
  else if (link) window.open(window.clickTag || link, '_blank', 'noopener');
}

async function begin() {
  const app = new Application();
  const size = record ? record.split(',').map(Number) : null;
  await app.init({
    background: bg, antialias: true, preference: 'webgl', autoStart: false, preserveDrawingBuffer: Boolean(record),
    resolution: record ? 1 : Math.min(devicePixelRatio, 2), autoDensity: true,
    ...(size ? { width: size[2], height: size[3] } : { resizeTo: $('stage') }),
  });
  $('stage').append(app.canvas);
  app.canvas.setAttribute('aria-hidden', 'true');
  Assets.setPreferences({ preferWorkers: false });
  const textures = await Promise.all(pictures.map((src) => Assets.load({ src, parser: 'loadTextures' })));

  let rnd = chance(record ? 7 : Date.now());
  let game = null, left = time, score = 0, running = false;
  const width = () => app.screen.width, height = () => app.screen.height;

  const fit = (sprite, box) => { sprite.anchor.set(0.5); sprite.scale.set(Math.min(box / sprite.texture.width, box / sprite.texture.height)); return sprite; };
  const need = kind === 'match' ? pictures.length : goal;
  const tell = () => { $('score').textContent = `${score}/${need}`; $('time').textContent = Math.ceil(left); };
  const gain = () => { score++; tell(); if (score >= need) end(true); };

  // a few sparks where something was won
  const sparks = new Container();
  const burst = (x, y) => {
    if (calm) return;
    for (let i = 0; i < 8; i++) {
      const dot = new Graphics().circle(0, 0, 4).fill(accent);
      const way = (i / 8) * Math.PI * 2;
      Object.assign(dot, { x, y, vx: Math.cos(way) * 160, vy: Math.sin(way) * 160, life: 0.45 });
      sparks.addChild(dot);
    }
  };

  function catching() {
    const layer = new Container(), basket = new Graphics();
    const unit = () => Math.min(width(), height() * 0.7);
    const edge = () => Math.max(0, (width() - height() * 0.9) / 2); // a wide screen is played in its middle
    let want = width() / 2, wait = 0, held = 0, was = [width(), height()];
    const shape = () => {
      const w = unit() * 0.3, h = w * 0.5;
      basket.clear().roundRect(-w / 2, 0, w, h, h * 0.3).fill(accent).roundRect(-w / 2 - 6, -8, w + 12, 16, 8).fill(accent).stroke({ width: 2, color: bg });
      basket.half = w / 2;
      basket.y = height() - h - Math.max(24, height() * 0.05);
    };
    shape();
    basket.x = want;
    layer.addChild(basket);
    return {
      layer,
      point: (x) => { want = x; },
      keys: (way) => { held = way; },
      resize() {
        const [w, h] = was;
        was = [width(), height()];
        for (const it of layer.children) if (it !== basket) { it.x *= width() / w; it.y *= height() / h; }
        basket.x *= width() / w;
        want = basket.x;
        shape();
      },
      step(dt) {
        if (record) { // the recording plays by itself: to the lowest product
          const next = layer.children.filter((c) => c !== basket).sort((a, b) => b.y - a.y)[0];
          if (next) want = next.x;
        }
        want += held * width() * 0.9 * dt;
        want = Math.max(edge() + basket.half, Math.min(width() - edge() - basket.half, want));
        basket.x += (want - basket.x) * Math.min(1, dt * 14);
        const gone = 1 - left / time;
        wait -= dt;
        if (wait <= 0) {
          wait = 0.95 - gone * 0.4;
          const it = fit(new Sprite(textures[Math.floor(rnd() * textures.length)]), unit() * 0.2);
          it.x = edge() + unit() * 0.1 + rnd() * (width() - 2 * edge() - unit() * 0.2);
          it.y = -unit() * 0.1;
          it.turn = calm ? 0 : rnd() - 0.5;
          layer.addChildAt(it, 0);
        }
        for (const it of [...layer.children]) {
          if (it === basket) continue;
          const before = it.y;
          it.y += height() * (0.32 + gone * 0.3) * dt;
          it.rotation += it.turn * dt;
          const rim = basket.y - unit() * 0.04;
          if (before < rim && it.y >= rim && Math.abs(it.x - basket.x) < basket.half + unit() * 0.03) {
            burst(it.x, rim);
            it.destroy();
            gain();
            if (!running) return;
          } else if (it.y > height() + unit() * 0.12) it.destroy();
        }
      },
    };
  }

  function matching() {
    const layer = new Container();
    const order = [...textures.keys(), ...textures.keys()];
    for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
    let open = [], wait = 0, focus = -1, next = 0.6;
    const ring = new Graphics();
    const cards = order.map((id, n) => {
      const card = new Container();
      card.face = new Container();
      card.back = new Graphics();
      card.addChild(card.face, card.back);
      Object.assign(card, { id, n, turn: 0, up: false, done: false, eventMode: 'static', cursor: 'pointer' });
      card.on('pointertap', () => pick(card));
      layer.addChild(card);
      return card;
    });
    layer.addChild(ring);
    function pick(card) {
      if (!running || card.up || open.length === 2) return;
      card.up = true;
      open.push(card);
      if (open.length === 2) wait = 0.8;
    }
    function resize() {
      const room = [width() - 32, height() - 120], n = cards.length;
      let best = { side: 0 };
      for (let cols = 2; cols <= n; cols++) {
        const rows = Math.ceil(n / cols), side = Math.min(room[0] / cols, room[1] / rows, 180);
        const off = Math.abs(Math.log((cols / rows) / (room[0] / room[1]))); // the same size: the shape of the screen decides
        if (side > best.side + 1 || (side > best.side - 1 && off < best.off)) best = { side, cols, rows, off };
      }
      const { side, cols, rows } = best, box = side - 10;
      cards.forEach((card, i) => {
        card.position.set(width() / 2 + ((i % cols) - (cols - 1) / 2) * side, 88 + room[1] / 2 - 32 + (Math.floor(i / cols) - (rows - 1) / 2) * side);
        card.face.removeChildren().forEach((c) => c.destroy());
        card.face.addChild(new Graphics().roundRect(-box / 2, -box / 2, box, box, 12).fill('#ffffff').stroke({ width: 2, color: accent }), fit(new Sprite(textures[card.id]), box - 16));
        card.back.clear().roundRect(-box / 2, -box / 2, box, box, 12).fill(accent).circle(0, 0, box * 0.14).fill({ color: bg, alpha: 0.85 });
        card.box = box;
      });
      mark();
    }
    const mark = () => {
      ring.clear();
      const c = cards[focus];
      if (c) ring.roundRect(c.x - c.box / 2 - 5, c.y - c.box / 2 - 5, c.box + 10, c.box + 10, 15).stroke({ width: 3, color: getComputedStyle(document.body).color });
    };
    resize();
    return {
      layer, resize, point() {}, keys() {},
      move: (way) => { focus = (focus + way + cards.length) % cards.length; mark(); },
      press: () => cards[focus] && pick(cards[focus]),
      step(dt) {
        if (record) {
          next -= dt;
          if (next <= 0 && open.length < 2) { const free = cards.filter((c) => !c.up); const c = open[0] ? free.find((x) => x.id === open[0].id) : free[0]; if (c) pick(c); next = 0.55; }
        }
        for (const card of cards) {
          card.turn += ((card.up ? 1 : 0) - card.turn) * Math.min(1, dt * (calm ? 60 : 12));
          card.scale.x = Math.max(0.02, Math.abs(1 - 2 * card.turn));
          card.face.visible = card.turn > 0.5;
          card.back.visible = !card.face.visible;
        }
        if (open.length === 2 && (wait -= dt) <= 0) {
          const [a, b] = open;
          open = [];
          if (a.id === b.id) { a.done = b.done = true; burst(a.x, a.y); burst(b.x, b.y); gain(); } else a.up = b.up = false;
        }
      },
    };
  }

  function play() {
    game?.layer.destroy({ children: true });
    sparks.removeChildren().forEach((c) => c.destroy());
    left = time;
    score = 0;
    game = kind === 'match' ? matching() : catching();
    app.stage.addChild(game.layer, sparks);
    running = true;
    document.body.dataset.at = 'play';
    tell();
    app.canvas.focus?.();
  }
  function end(won) {
    running = false;
    document.body.dataset.at = 'end';
    $('result').textContent = won ? $('end').dataset.won : $('end').dataset.lost;
    $('points').textContent = `${score}/${need}`;
    if (!record) ($('buy').hidden ? $('again') : $('buy')).focus();
  }
  function step(dt) {
    for (const dot of [...sparks.children]) {
      dot.life -= dt;
      dot.x += dot.vx * dt;
      dot.y += dot.vy * dt;
      dot.alpha = Math.max(0, dot.life / 0.45);
      if (dot.life <= 0) dot.destroy();
    }
    if (!running) return;
    left -= dt;
    game.step(dt);
    if (running && left <= 0) { left = 0; end(false); }
    $('time').textContent = Math.ceil(left);
  }

  if (record) {
    const [fps, frames] = size;
    play();
    for (let n = 0; n < frames; n++) {
      if (!running) play();
      step(1 / fps);
      app.render();
      const png = await new Promise((done) => app.canvas.toBlob(done, 'image/png'));
      const sent = await fetch('/frame/' + n, { method: 'POST', body: png });
      if (!sent.ok) throw new Error('frame ' + n + ' was not taken');
    }
    await fetch('/done', { method: 'POST' });
    return;
  }

  $('start').onclick = play;
  $('again').onclick = play;
  $('buy').onclick = leave;
  $('buy').hidden = !(link || window.ExitApi?.exit || window.FbPlayableAd?.onCTAClick); // no way out was given
  $('start').disabled = false;
  const stage = $('stage');
  stage.addEventListener('pointermove', (e) => game?.point(e.clientX - stage.getBoundingClientRect().left));
  stage.addEventListener('pointerdown', (e) => game?.point(e.clientX - stage.getBoundingClientRect().left));
  addEventListener('keydown', (e) => {
    if (!running) return;
    const way = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (way) { game.keys(way); game.move?.(way); e.preventDefault(); }
    if ((e.key === 'Enter' || e.key === ' ') && game.press) { game.press(); e.preventDefault(); }
  });
  addEventListener('keyup', (e) => { if (e.key.startsWith('Arrow')) game?.keys(0); });
  app.renderer.on('resize', () => game?.resize());
  app.ticker.add((t) => step(Math.min(t.deltaMS / 1000, 0.05))); // a hidden tab stops the clock by itself
  app.start();
}

begin().catch((e) => {
  console.error(e);
  if (record) fetch('/fail', { method: 'POST', body: String((e && e.stack) || e) });
  document.body.dataset.at = 'end'; // no WebGL: the words and the button stay
  $('again').hidden = true;
  $('buy').onclick = leave;
});
