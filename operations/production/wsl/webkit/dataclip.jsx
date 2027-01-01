// prod ai dataclip: a table as a moving chart, with Remotion. Every picture is worked out from
// its frame number alone, so the clip is the same each time it is rendered.
import { useEffect, useMemo, useState } from 'react';
import { AbsoluteFill, Composition, Easing, Img, continueRender, delayRender, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

const HOLD = 1.6; // seconds the finished chart stays
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' };

// the decimals a value is written with in the table: at most 4, more only for a very small one
const placesOf = (v) => {
  if (!v || Number.isInteger(v)) return 0;
  const most = Math.min(12, Math.max(4, 2 - Math.floor(Math.log10(Math.abs(v)))));
  return (v.toFixed(most).replace(/0+$/, '').split('.')[1] ?? '').length;
};
const say = (v, unit, places = placesOf(v)) => {
  const n = v.toLocaleString('en-US', { minimumFractionDigits: places, maximumFractionDigits: places });
  return '฿$€£¥'.includes(unit) && unit ? unit + n : unit ? `${n}${unit === '%' ? '' : ' '}${unit}` : n;
};
// all numbers of a series have the same decimals, so they do not jump about while they grow
const placesIn = (values) => Math.max(0, ...values.map((v) => placesOf(v ?? 0)));
// the decimals of every series and the letters of the longest number, worked out once per clip
const useNumbers = (series, unit) => useMemo(() => {
  const places = series.map((s) => placesIn(s.values));
  return { places, letters: Math.max(...series.map((s, k) => s.values.reduce((most, v) => Math.max(most, [...say(v ?? 0, unit, places[k])].length), 0))) };
}, [series, unit]);

// steps of 1, 2 or 5 that cover the values, 0 included
function scale(values, count = 4) {
  const lo = Math.min(0, ...values), hi = Math.max(0, ...values) || (lo ? 0 : 1); // all 0: a flat line on an axis to 1
  const raw = (hi - lo || 1) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((m) => m >= raw * 0.999);
  const first = Math.floor(lo / step), last = Math.ceil(hi / step - 1e-9);
  return { lo: first * step, hi: last * step, ticks: Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12))) };
}

const named = (data) => data.series.length > 1 && (data.kind === 'bar' || (data.kind === 'line' && data.series.some((s) => [...s.name].length > 12)));

function useTypeface() {
  const [wait] = useState(() => delayRender('typeface'));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    Promise.all([['400', 'regular.ttf'], ['600', 'bold.ttf']].map(async ([weight, file]) => {
      const face = new FontFace('Clip', `url(${staticFile(file)})`, { weight });
      document.fonts.add(await face.load());
    })).then(() => { setReady(true); continueRender(wait); });
  }, [wait]);
  return ready;
}

function Bars({ data, w, h, u, at }) {
  const { labels, series, colours, unit, ink } = data;
  const { letters } = useNumbers(series, unit);
  const top = Math.max(...series.flatMap((s) => s.values.map((v) => v ?? 0))) || 1;
  const room = h / labels.length, many = series.length, longest = Math.max(...labels.map((l) => [...l].length));
  const narrow = w < 1100 * u || longest > 18; // the name goes above its bar
  const side = narrow ? 0 : w * 0.26;
  const size = Math.min((h > w ? 42 : 34) * u, Math.max(26 * u, room * (narrow ? 0.3 : 0.42)));
  const thick = Math.min((narrow ? room * 0.88 - size * 1.5 : room * 0.66) / many, 74 * u); // fits() in prod_dataclip.py keeps it over 22 units
  const number = Math.min(w * 0.45, Math.max((h > w ? 250 : 190) * u, letters * Math.min(size, thick * 0.8) * 0.62 + 24 * u));
  return labels.map((label, i) => {
    const go = interpolate(at, [(i / labels.length) * 0.5, (i / labels.length) * 0.5 + 0.5], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
    const block = thick * many + (narrow ? size * 1.5 : 0), y = i * room + (room - block) / 2;
    return (
      <div key={i} style={{ position: 'absolute', top: y, left: 0, width: w, height: block }}>
        <div style={{ position: 'absolute', left: 0, width: narrow ? w : side - 24 * u, top: narrow ? 0 : 0, height: narrow ? size * 1.5 : '100%', display: 'flex', alignItems: 'center', justifyContent: narrow ? 'flex-start' : 'flex-end', textAlign: narrow ? 'left' : 'right', fontSize: size, lineHeight: 1.3, whiteSpace: narrow ? 'nowrap' : 'normal', overflow: 'hidden' }}>{label}</div>
        {series.map((s, k) => {
          const v = s.values[i], y2 = (narrow ? size * 1.5 : 0) + k * thick;
          const long = (w - side - number) * ((v ?? 0) / top) * go;
          return (
            <div key={k}>
              <div style={{ position: 'absolute', left: side, top: y2 + 2 * u, width: Math.max(long, 2 * u), height: thick - 4 * u, background: colours[k], borderRadius: `0 ${6 * u}px ${6 * u}px 0` }} />
              <div style={{ position: 'absolute', left: side + long + 12 * u, top: y2, height: thick, display: 'flex', alignItems: 'center', fontSize: Math.min(size, thick * 0.8), fontWeight: 600, color: ink, whiteSpace: 'nowrap', opacity: interpolate(go, [0, 0.15], [0, 1], clamp) }}>{v === null ? '–' : say(v * go, unit, placesOf(v))}</div>
            </div>
          );
        })}
      </div>
    );
  });
}

function Lines({ data, w, h, u, at }) {
  const { labels, series, colours, unit, ink } = data;
  const { places, letters } = useNumbers(series, unit);
  const { lo, hi, ticks } = scale(series.flatMap((s) => s.values.filter((v) => v !== null)));
  const size = (h > w ? 34 : 26) * u, left = Math.max(...ticks.map((t) => say(t, '').length)) * size * 0.62 + 16 * u, beside = series.length > 1 && !named(data), right = Math.min(w * 0.45, Math.max((beside ? 9.5 : 6.5) * size, letters * size * 0.72 + 30 * u)), foot = 56 * u;
  const x = (i) => left + ((w - left - right) * i) / Math.max(1, labels.length - 1), y = (v) => 10 * u + (h - foot - 10 * u) * (1 - (v - lo) / (hi - lo));
  const spot = at * (labels.length - 1), i = Math.floor(spot);
  const every = Math.ceil((labels.length * Math.max(...labels.map((l) => [...l].length), 4) * size * 0.66) / (w - left - right));
  const ends = series.map((s, k) => {
    let last = i;
    while (last >= 0 && s.values[last] === null) last--;
    if (last < 0) return null;
    const a = s.values[last], b = last === i ? s.values[i + 1] ?? null : null;
    return b === null ? { k, v: a, x: x(last) } : { k, v: a + (b - a) * (spot - i), x: x(spot) }; // before a gap it waits at its last value
  }).filter(Boolean).map((e) => ({ ...e, y: y(e.v), put: y(e.v) })).sort((a, b) => a.put - b.put);
  const gap = size * (beside ? 2.5 : 1.3);
  for (let n = 1; n < ends.length; n++) ends[n].put = Math.max(ends[n].put, ends[n - 1].put + gap); // names do not cover each other
  const over = ends.length ? ends.at(-1).put - (h - foot) : 0;
  if (over > 0) ends.forEach((e) => { e.put -= over; });
  return (
    <svg width={w} height={h} style={{ overflow: 'visible' }}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={left} x2={w - right} y1={y(t)} y2={y(t)} stroke={ink} strokeOpacity={t === 0 ? 0.5 : 0.15} strokeWidth={2 * u} />
          <text x={left - 14 * u} y={y(t) + size * 0.35} textAnchor="end" fontSize={size} fill={ink} fillOpacity={0.75}>{say(t, '')}</text>
        </g>
      ))}
      {labels.map((l, n) => n % every === 0 && <text key={n} x={x(n)} y={h - 8 * u} textAnchor="middle" fontSize={size} fill={ink} fillOpacity={0.75}>{l}</text>)}
      {series.map((s, k) => {
        let pen = false;
        const d = s.values.map((v, n) => {
          if (v === null || n > i) { if (v === null) pen = false; return ''; }
          const go = pen ? 'L' : 'M';
          pen = true;
          return `${go}${x(n)},${y(v)}`;
        }).join('');
        const tip = ends.find((e) => e.k === k);
        return <path key={k} d={tip && spot > i && s.values[i] !== null && s.values[i + 1] !== null ? `${d}L${tip.x},${tip.y}` : d} fill="none" stroke={colours[k]} strokeWidth={6 * u} strokeLinejoin="round" strokeLinecap="round" />;
      })}
      {series.map((s, k) => s.values.map((v, n) => n <= i && v !== null && (s.values[n - 1] ?? null) === null && (s.values[n + 1] ?? null) === null && (
        <circle key={`${k}-${n}`} cx={x(n)} cy={y(v)} r={7 * u} fill={colours[k]} />
      )))}
      {ends.map((e) => (
        <g key={e.k}>
          <circle cx={e.x} cy={e.y} r={11 * u} fill={colours[e.k]} stroke={data.bg} strokeWidth={4 * u} />
          <text x={e.x + 24 * u} y={e.put + size * 0.35} fontSize={size * 1.15} fontWeight={600} fill={ink}>
            {say(e.v, unit, places[e.k])}
            {beside && <tspan x={e.x + 24 * u} dy={size * 1.15} fontSize={size * 0.9} fontWeight={400}>{series[e.k].name}</tspan>}
          </text>
        </g>
      ))}
    </svg>
  );
}

function Race({ data, w, h, u, at }) {
  const { labels, series, colours, unit, ink } = data;
  const numbers = useNumbers(series, unit);
  const spot = at * (labels.length - 1);
  const value = (s, t) => { // null: no number for this period; before a gap it stays as it was
    const i = Math.min(Math.floor(t), labels.length - 1), a = s.values[i], b = s.values[Math.min(i + 1, labels.length - 1)];
    return a === null || b === null ? a : a + (b - a) * (t - i);
  };
  // a bar changes place while the numbers cross: its place is the mean of a short time around now
  // (the time gets shorter towards both ends, where the order is the exact one)
  const places = series.map(() => 0), seen = series.map(() => 0), looks = 9, near = 2 * Math.min(0.15, spot, labels.length - 1 - spot);
  for (let n = 0; n < looks; n++) {
    const t = spot + (n / (looks - 1) - 0.5) * near;
    series.map((s, k) => [value(s, t), k]).filter(([v]) => v !== null).sort((a, b) => b[0] - a[0] || a[1] - b[1]).forEach(([, k], r) => { places[k] += r; seen[k]++; });
  }
  const show = Math.min(series.length, 10), room = Math.min((h - 120 * u) / show, 230 * u), size = Math.min((h > w ? 42 : 34) * u, room * 0.4);
  const now = series.map((s, k) => ({ k, name: s.name, v: value(s, spot), rank: places[k] / (seen[k] || 1), there: seen[k] / looks, places: numbers.places[k] })).filter((b) => b.v !== null);
  const top = Math.max(0, ...now.map((b) => b.v)) || 1, number = Math.min(w * 0.45, Math.max((h > w ? 290 : 210) * u, numbers.letters * size * 0.62 + 24 * u));
  return (
    <>
      {now.filter((b) => b.rank < show - 0.02).map((b) => {
        const long = (w - number) * (b.v / top);
        return (
          <div key={b.k} style={{ position: 'absolute', top: b.rank * room, left: 0, width: w, height: room, opacity: b.there * interpolate(b.rank, [show - 1, show - 0.02], [1, series.length > show ? 0 : 1], clamp) }}>
            <div style={{ fontSize: size, lineHeight: 1.45, whiteSpace: 'nowrap' }}>{b.name}</div>
            <div style={{ position: 'absolute', top: size * 1.5, left: 0, width: Math.max(long, 2 * u), height: Math.max(8 * u, room - size * 1.5 - 22 * u), background: colours[b.k % colours.length], borderRadius: `0 ${6 * u}px ${6 * u}px 0` }} />
            <div style={{ position: 'absolute', top: size * 1.5, left: long + 12 * u, height: Math.max(8 * u, room - size * 1.5 - 22 * u), display: 'flex', alignItems: 'center', fontSize: size, fontWeight: 600, whiteSpace: 'nowrap', color: ink }}>{say(b.v, unit, b.places)}</div>
          </div>
        );
      })}
      <div style={{ position: 'absolute', right: 0, bottom: -10 * u, fontSize: 92 * u, lineHeight: 1.2, fontWeight: 600, opacity: 0.85 }}>{labels[Math.floor(spot)]}</div>
    </>
  );
}

const KINDS = { bar: Bars, line: Lines, race: Race };

function Clip({ data }) {
  const frame = useCurrentFrame(), { width, height, fps, durationInFrames } = useVideoConfig();
  const ready = useTypeface();
  if (!ready || !data) return null;
  const u = Math.min(width, height) / 1080, pad = 72 * u, Chart = KINDS[data.kind];
  // the lines a text takes, a little too many rather than too few (the same in fits() of prod_dataclip.py)
  const lines = (text, letter, wide = width - 2 * pad) => (text ? Math.ceil(([...text].length * letter * u) / wide) : 0);
  const head = lines(data.title, 36) * 76 * u, sub = lines(data.sub, 19) * 52 * u;
  let rows = 1, used = 0; // of the legend (the same in fits() of prod_dataclip.py)
  for (const s of data.series) {
    const wide = Math.min(width - 2 * pad, ([...s.name].length * 17 + 66) * u);
    if (used && used + wide > width - 2 * pad) { rows++; used = 0; }
    used += wide;
  }
  const legend = named(data) ? (rows * 44 + 12) * u : 0;
  const note = [data.source && `ที่มา: ${data.source}`, data.note].filter(Boolean).join('  ');
  const foot = note || data.logo ? Math.max(1, lines(note, 15, (width - 2 * pad) * (data.logo ? 0.78 : 1))) * 36 * u + 24 * u : 0;
  const top = pad + head + sub + legend + 36 * u, room = height - top - pad - foot;
  const at = interpolate(frame, [0.5 * fps, durationInFrames - HOLD * fps], [0, 1], { ...clamp, easing: data.kind === 'bar' ? undefined : Easing.bezier(0.3, 0, 0.5, 1) });
  const show = interpolate(frame, [0, 0.4 * fps], [0, 1], clamp);
  return (
    <AbsoluteFill style={{ background: data.bg, color: data.ink, fontFamily: "Clip, 'Noto Sans Thai', sans-serif" }}>
      <div style={{ position: 'absolute', top: pad, left: pad, right: pad, opacity: show }}>
        <div style={{ fontSize: 56 * u, fontWeight: 600, lineHeight: `${76 * u}px` }}>{data.title}</div>
        {data.sub && <div style={{ fontSize: 30 * u, lineHeight: `${52 * u}px`, opacity: 0.8 }}>{data.sub}</div>}
        {legend > 0 && <div style={{ display: 'flex', flexWrap: 'wrap', columnGap: 32 * u, paddingTop: 6 * u, fontSize: 28 * u, lineHeight: `${44 * u}px` }}>{data.series.map((s, k) => <span key={k} style={{ display: 'flex', alignItems: 'center', gap: 10 * u }}><i style={{ flex: 'none', width: 24 * u, height: 24 * u, borderRadius: 5 * u, background: data.colours[k] }} />{s.name}</span>)}</div>}
      </div>
      <div style={{ position: 'absolute', top, left: pad, width: width - 2 * pad, height: room }}>
        <Chart data={data} w={width - 2 * pad} h={room} u={u} at={at} />
      </div>
      <div style={{ position: 'absolute', bottom: pad * 0.7, left: pad, right: pad, display: 'flex', justifyContent: 'space-between', alignItems: 'end', fontSize: 24 * u, lineHeight: 1.5 }}>
        <span style={{ opacity: 0.75, maxWidth: data.logo ? '78%' : '100%' }}>{note}</span>
        {data.logo && <Img src={staticFile(data.logo)} style={{ maxHeight: 48 * u, maxWidth: width * 0.18 }} />}
      </div>
    </AbsoluteFill>
  );
}

registerRoot(() => (
  <Composition id="clip" component={Clip} defaultProps={{ data: null }} fps={30} width={1080} height={1080} durationInFrames={30}
    calculateMetadata={({ props }) => (props.data ? { width: props.data.width, height: props.data.height, durationInFrames: Math.round(props.data.seconds * 30) } : {})} />
));
