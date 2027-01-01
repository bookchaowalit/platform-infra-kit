// prod ai webmotion: the motion of a landing page with GSAP and ScrollTrigger.
// The page is complete without this file; it only adds movement. Nothing moves when the reader
// asked for less motion. ?still shows the page as it is at the end of every movement.
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

gsap.registerPlugin(ScrollTrigger);

// Thai has no spaces between words, so the browser's own word list cuts the line.
function words(el) {
  const cut = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter(document.documentElement.lang || 'th', { granularity: 'word' }) : null;
  const text = el.textContent;
  const parts = cut ? [...cut.segment(text)].map((s) => s.segment) : text.split(/(\s+)/);
  const spans = [];
  let after = false; // the part before this one was no space
  el.replaceChildren(...parts.flatMap((part) => {
    const close = after;
    after = Boolean(part.trim());
    if (!after) return part;
    // a full stop or a closing mark never starts a line
    if (close && /^[\p{P}\u0E2F\u0E46]+$/u.test(part) && !/^[\p{Ps}\p{Pi}"']/u.test(part)) {
      spans.at(-1).append(part);
      return [];
    }
    const span = document.createElement('span');
    span.className = 'w';
    span.textContent = part;
    spans.push(span);
    return span;
  }));
  return spans;
}

function start() {
  const all = (s, root = document) => gsap.utils.toArray(root.querySelectorAll(s));

  const head = document.querySelector('.hero h1');
  if (head) {
    gsap.timeline({ defaults: { ease: 'power3.out' } })
      .from(words(head), { yPercent: 60, opacity: 0, duration: 0.7, stagger: 0.06 })
      .from('.hero p, .hero .buy', { y: 16, opacity: 0, duration: 0.5, stagger: 0.08 }, '-=0.4')
      .from('.hero img', { scale: 1.08, opacity: 0, duration: 1.1 }, 0.1);
  }

  // words light up one by one as the reader goes down
  for (const el of all('.words p')) {
    gsap.from(words(el), {
      opacity: 0.18, stagger: 0.1, ease: 'none',
      scrollTrigger: {
        trigger: el, start: 'clamp(top 80%)', end: 'clamp(bottom 45%)', scrub: 0.4,
        // too little page left to scroll through it: the words are simply there
        onRefresh: (self) => { if (self.end - self.start < 80) gsap.delayedCall(0, () => { self.kill(false, true); self.animation.progress(1); }); },
      },
    });
  }

  // the picture opens while it moves a little slower than the page
  for (const box of all('.split .pic')) {
    gsap.fromTo(box, { clipPath: 'inset(14% 8% 14% 8% round 24px)' }, {
      clipPath: 'inset(0% 0% 0% 0% round 24px)', ease: 'none',
      scrollTrigger: { trigger: box, start: 'top 95%', end: 'clamp(top 35%)', scrub: 0.4 },
    });
    gsap.fromTo(box.querySelector('img'), { yPercent: -5, scale: 1.12 }, {
      yPercent: 5, scale: 1.12, ease: 'none',
      scrollTrigger: { trigger: box, start: 'top bottom', end: 'bottom top', scrub: true },
    });
  }

  // the numbers count up to what the page already says
  for (const el of all('dd b')) {
    const m = el.textContent.match(/^(\D*)([\d,]+(?:\.\d+)?)(.*)$/s);
    if (!m) continue;
    const end = Number(m[2].replaceAll(',', '')), places = (m[2].split('.')[1] || '').length;
    const show = (v) => m[1] + v.toLocaleString('en-US', { minimumFractionDigits: places, maximumFractionDigits: places, useGrouping: m[2].includes(',') }) + m[3];
    const now = { v: 0 }, whole = el.textContent;
    el.style.minWidth = el.offsetWidth + 'px';
    gsap.to(now, {
      v: end, duration: 1.4, ease: 'power2.out', onUpdate: () => { el.textContent = show(now.v); }, onComplete: () => { el.textContent = whole; },
      scrollTrigger: { trigger: el, start: 'top 88%', once: true },
    });
  }

  // on a wide screen the pictures pass sideways; on a phone the reader swipes them
  const fits = (box) => innerWidth > 800 && box.querySelector('.text').offsetHeight + box.querySelector('.row').offsetHeight + 80 <= innerHeight;
  const over = (box) => Math.max(0, box.querySelector('.row').scrollWidth - innerWidth);
  const slides = (box) => fits(box) && over(box) >= 40;
  const settled = () => all('.gallery').every((box) => box.classList.contains('pinned') === slides(box));
  const seat = (el) => el.closest('.pin-spacer') ?? el; // where it stands in the page, also while it is pinned
  let wait = 0;
  const wide = gsap.matchMedia();
  const pin = () => {
    for (const box of all('.gallery')) {
      const row = box.querySelector('.row');
      const far = () => over(box);
      if (!slides(box)) continue;
      box.classList.add('pinned');
      row.removeAttribute('tabindex'); // the page's own scroll moves it, also from the keyboard
      gsap.to(row, {
        x: () => -far(), ease: 'none',
        scrollTrigger: { trigger: box, start: 'top top', end: () => '+=' + far(), pin: true, scrub: 0.5, invalidateOnRefresh: true },
      });
    }
    return () => all('.gallery').forEach((box) => { box.classList.remove('pinned'); box.querySelector('.row').tabIndex = 0; });
  };
  wide.add('(min-width: 801px)', pin);
  ScrollTrigger.sort(); // from the top down, so a pinned row moves everything under it
  ScrollTrigger.refresh();
  // The reader stays at the part in front of them when the width changes: lines break anew
  // and pins come and go above it. Kept while scrolling, as a resize moves the page first.
  let place = null, resizing = false, width = innerWidth;
  // how far the page scrolls through a part: for a pinned one, while it stands still
  const way = (el) => seat(el).offsetHeight - (seat(el) === el ? 0 : el.offsetHeight) || 1;
  const keep = () => {
    if (resizing) return;
    place = null;
    if (scrollY < 5) return; // the top stays the top
    const at = all('main > *, main > .pin-spacer > *').filter((el) => !el.matches('.pin-spacer')).findLast((el) => seat(el).getBoundingClientRect().top <= innerHeight / 2);
    if (!at) return;
    const { top } = seat(at).getBoundingClientRect();
    const gone = Math.max(0, -top), row = at.querySelector('.row');
    place = {
      at, top: Math.max(0, top), part: Math.min(1, gone / way(at)), past: Math.max(0, gone - way(at)),
      pinned: at.matches('.pinned'), swiped: row ? row.scrollLeft / (row.scrollWidth - row.clientWidth || 1) : 0,
    };
  };
  const back = () => {
    if (!place) return;
    const { at, past } = place, { top } = seat(at).getBoundingClientRect(), pinned = at.matches('.pinned');
    let { part } = place;
    if (pinned !== place.pinned) { // the same picture, now by the page's scroll or by a swipe
      const row = at.querySelector('.row');
      if (!pinned) row.scrollLeft = part * (row.scrollWidth - row.clientWidth);
      part = past ? 1 : pinned ? place.swiped : 0;
    }
    scrollTo({ top: scrollY + top - place.top + part * way(at) + past, behavior: 'instant' });
  };
  addEventListener('scroll', keep, { passive: true, capture: true }); // also the rows that are swiped
  // somebody who scrolls while the window settles goes where they want
  for (const by of ['wheel', 'touchmove', 'keydown', 'mousedown']) addEventListener(by, () => { if (resizing) place = null; }, { passive: true });
  addEventListener('resize', () => {
    resizing = true;
    clearTimeout(wait);
    wait = setTimeout(() => {
      const same = settled();
      if (!same) {
        wide.revert();
        wide.add('(min-width: 801px)', pin);
        ScrollTrigger.sort();
      }
      // a phone that hides its address bar changes the height only
      if (!same || width !== innerWidth) {
        ScrollTrigger.refresh();
        back();
      }
      width = innerWidth;
      resizing = false;
      keep();
    }, 250);
  });
}

const picture = new URLSearchParams(location.search).has('still');
if (picture) document.documentElement.classList.add('still'); // a picture of the whole page
const still = picture || matchMedia('(prefers-reduced-motion: reduce)').matches;
if (!still) {
  // Thai fonts change the line breaks, and pictures the heights: measure after both
  document.fonts.ready.then(start);
  addEventListener('load', () => ScrollTrigger.refresh());
}
