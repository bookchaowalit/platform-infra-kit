// prod ai config3d: a product in 3D whose colours and parts the visitor picks.
// React Three Fiber draws it, Drei gives the controls, lights and shadow.
// In a React or Next app: <Configurator config={config} model="/model.glb" draco="/draco/" />
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, Environment, Html, Lightformer, OrbitControls, useGLTF } from '@react-three/drei';
import { Component, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import * as THREE from 'three';
import { clone } from 'three/examples/jsm/utils/SkeletonUtils.js';

const query = typeof location === 'undefined' ? '' : location.search;
const record = new URLSearchParams(query).get('record');
const calm = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;

// A picture on the model hides a flat colour, so a chosen colour goes over the grey of the picture.
function greyOf(map) {
  const { width, height } = map.image;
  const scale = Math.min(1, 1024 / Math.max(width, height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(map.image, 0, 0, canvas.width, canvas.height);
  const px = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const light = new Uint32Array(256);
  for (let i = 0; i < px.data.length; i += 4) {
    const v = Math.round(0.2126 * px.data[i] + 0.7152 * px.data[i + 1] + 0.0722 * px.data[i + 2]);
    px.data[i] = v;
    light[v]++;
  }
  let left = canvas.width * canvas.height * 0.1, top = 255;
  while (top > 1 && (left -= light[top]) > 0) top--; // the brightest tenth becomes white
  for (let i = 0; i < px.data.length; i += 4) {
    const v = Math.min(255, (px.data[i] * 255) / top);
    px.data[i] = px.data[i + 1] = px.data[i + 2] = v;
  }
  ctx.putImageData(px, 0, 0);
  const grey = map.clone();
  grey.source = new THREE.TextureSource(canvas);
  grey.needsUpdate = true;
  return grey;
}

function Model({ url, draco, groups, choice, notes }) {
  const gltf = useGLTF(url, draco);
  const { object, scale, offset, low } = useMemo(() => {
    const object = clone(gltf.scene); // with its bones, unlike scene.clone()
    const box = new THREE.Box3().setFromObject(object);
    const scale = 2 / (box.getSize(new THREE.Vector3()).length() || 1); // it fits a ball of radius 1
    const offset = box.getCenter(new THREE.Vector3()).multiplyScalar(-scale);
    return { object, scale, offset, low: box.min.y * scale + offset.y };
  }, [gltf]);
  const materials = useMemo(() => {
    const mine = new Map();
    object.traverse((mesh) => {
      if (!mesh.isMesh) return;
      const own = (m) => {
        if (!mine.has(m.uuid)) mine.set(m.uuid, { mat: m.clone(), map: m.map, color: m.color?.clone(), grey: null });
        return mine.get(m.uuid).mat;
      };
      mesh.material = Array.isArray(mesh.material) ? mesh.material.map(own) : own(mesh.material);
    });
    return [...mine.values()];
  }, [object]);

  useLayoutEffect(() => {
    groups.forEach((group, g) => {
      const picked = group.options[choice[g]];
      if (group.parts) {
        group.options.forEach((o) => object.traverse((n) => { if (n.userData.name === o.part) n.visible = o === picked; }));
        const why = record && hidden(object, group, picked);
        if (why) fetch('/fail', { method: 'POST', body: why });
        return;
      }
      for (const m of materials) {
        if (!m.color || (group.material && m.mat.name !== group.material)) continue;
        if (picked.color) {
          if (m.map?.image && !m.grey) m.grey = greyOf(m.map);
          m.mat.map = m.grey ?? m.map;
          m.mat.color.set(picked.color);
        } else {
          m.mat.map = m.map;
          m.mat.color.copy(m.color);
        }
        m.mat.needsUpdate = true;
      }
    });
  }, [choice, groups, materials, object]);

  return (
    <>
      <group scale={scale} position={offset}><primitive object={object} /></group>
      <ContactShadows position={[0, low - 0.002, 0]} opacity={0.45} scale={4} blur={2.4} far={1.6} resolution={512} frames={1} />
      {!record && notes.map((note, i) => <Note key={i} n={i + 1} note={note} />)}
    </>
  );
}

// Why the picked part cannot be seen; '' when another choice of its group does not hide it.
function hidden(object, group, picked) {
  const names = group.options.map((o) => o.part);
  let found = false, shown = false;
  object.traverse((n) => {
    if (n.userData.name !== picked.part) return;
    found = true;
    let up = n.parent;
    while (up && (up.visible || !names.includes(up.userData.name))) up = up.parent;
    shown ||= !up;
  });
  if (!found) return `${picked.part} is not in the scene that the model shows`;
  return shown ? '' : `${picked.part} sits inside another choice of ${group.label || 'its group'}, so it cannot be shown alone; offer parts that stand side by side in the model`;
}

// A numbered point; it goes away while it is on the far side of the model.
function Note({ n, note }) {
  const box = useRef(null);
  const at = useMemo(() => new THREE.Vector3(...note.at), [note]);
  useFrame(({ camera }) => {
    if (box.current) box.current.style.visibility = at.x * camera.position.x + at.z * camera.position.z < -0.05 ? 'hidden' : '';
  });
  return (
    <Html position={note.at} center zIndexRange={[5, 1]}>
      <details className="note" ref={box}><summary aria-label={note.text}>{n}</summary><p>{note.text}</p></details>
    </Html>
  );
}

// The camera keeps the whole model in the picture, whatever the shape of the screen.
function Fit({ view }) {
  const camera = useThree((s) => s.camera), size = useThree((s) => s.size), controls = useThree((s) => s.controls);
  useLayoutEffect(() => {
    const half = Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * Math.min(1, size.width / size.height));
    const far = 1.1 / Math.sin(half);
    const [yaw, pitch] = view.map(THREE.MathUtils.degToRad);
    camera.position.set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(far);
    camera.lookAt(0, 0, 0);
    if (controls) { controls.minDistance = far * 0.45; controls.maxDistance = far * 1.3; controls.update(); }
  }, [camera, size, controls, view]);
  return null;
}

function Ready({ onReady }) {
  const shown = useRef(0);
  useFrame(() => { if (++shown.current === 2) onReady(); });
  return null;
}

export function Stage({ config, model, draco, choice, onReady, still = false }) {
  const [touched, setTouched] = useState(false);
  const soft = new THREE.Color(config.bg);
  return (
    <Canvas camera={{ fov: 30, near: 0.05, far: 50 }} dpr={still ? 1 : [1, 2]} gl={{ antialias: true, preserveDrawingBuffer: still }}
      role="img" aria-label={config.title} onPointerDown={() => setTouched(true)}>
      <color attach="background" args={[soft]} />
      <Suspense fallback={null}>
        <Model url={model} draco={draco} groups={config.groups} choice={choice} notes={config.notes} />
        {/* soft boxes instead of a photo from a CDN: nothing is loaded from outside */}
        <Environment resolution={256} frames={1}>
          <color attach="background" args={['#8a8d93']} />
          <Lightformer intensity={3} position={[0, 4, 0]} rotation-x={Math.PI / 2} scale={[6, 6, 1]} />
          <Lightformer intensity={2.4} position={[-4, 1.5, 2]} rotation-y={Math.PI / 2} scale={[4, 3, 1]} />
          <Lightformer intensity={1.6} position={[4, 1, 1]} rotation-y={-Math.PI / 2} scale={[3, 4, 1]} />
          <Lightformer intensity={1.2} position={[0, 1, 5]} rotation-y={Math.PI} scale={[5, 2, 1]} />
        </Environment>
        <Ready onReady={onReady} />
      </Suspense>
      <directionalLight position={[3, 5, 4]} intensity={1.1} />
      {!still && <OrbitControls makeDefault enablePan={false} maxPolarAngle={Math.PI * 0.55} autoRotate={!calm && !touched} autoRotateSpeed={1.2} />}
      <Fit view={config.view} />
    </Canvas>
  );
}

function start(config) {
  const picked = new URLSearchParams(typeof location === 'undefined' ? '' : location.hash.slice(1));
  return config.groups.map((g, i) => {
    const n = Number(picked.get(`g${i + 1}`)) - 1;
    return Number.isInteger(n) && g.options[n] ? n : 0;
  });
}

export function Configurator({ config, model, draco }) {
  const [choice, setChoice] = useState(() => start(config));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (choice.length) history.replaceState(null, '', '#' + choice.map((n, i) => `g${i + 1}=${n + 1}`).join('&'));
  }, [choice]);
  const words = config.groups.map((g, i) => `${g.label}: ${g.options[choice[i]].label}`).join(', ');
  let href = config.link;
  if (href && words) {
    const url = new URL(href);
    url.searchParams.set('choice', words);
    href = url.href;
  }
  return (
    <div className="config">
      <div className="stage">
        {!ready && <img className="wait" onError={(e) => { e.target.hidden = true; }} src="poster.jpg" alt="" />}
        <Stage config={config} model={model} draco={draco} choice={choice} onReady={() => setReady(true)} />
      </div>
      <div className="panel">
        <h1>{config.title}</h1>
        {config.text.map((t, i) => <p key={i}>{t}</p>)}
        {config.groups.map((g, i) => (
          <fieldset key={i}>
            <legend>{g.label}<span>{g.options[choice[i]].label}</span></legend>
            <div className={g.parts ? 'pills' : 'dots'}>
              {g.options.map((o, n) => (
                <label key={n} title={o.label}>
                  <input type="radio" name={`g${i}`} checked={choice[i] === n} onChange={() => setChoice(choice.map((c, k) => (k === i ? n : c)))} />
                  {g.parts ? <b>{o.label}</b> : <><i style={o.color ? { background: o.color } : undefined} className={o.color ? '' : 'asis'} /><em>{o.label}</em></>}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
        {href && <a className="buy" href={href}>{config.button}</a>}
        <p className="sr" role="status">{words}</p>
      </div>
    </div>
  );
}

// The still pictures: the first look, then every option on its own.
function Recorder({ config }) {
  const shots = useMemo(() => {
    const first = config.groups.map(() => 0);
    return [first, ...config.groups.flatMap((g, i) => g.options.map((_, n) => first.map((c, k) => (k === i ? n : c))))];
  }, [config]);
  const [ready, setReady] = useState(false);
  const [n, setN] = useState(0);
  const [, , w, h] = record.split(',').map(Number);
  useEffect(() => {
    if (!ready) return undefined;
    let stop = false;
    const frame = () => new Promise((done) => requestAnimationFrame(done));
    (async () => {
      for (let i = 0; i < 4; i++) await frame();
      if (stop) return;
      const png = await new Promise((done) => document.querySelector('canvas').toBlob(done, 'image/png'));
      const sent = await fetch('/frame/' + n, { method: 'POST', body: png });
      if (!sent.ok) throw new Error('picture ' + n + ' was not taken');
      if (n + 1 < shots.length) setN(n + 1);
      else await fetch('/done', { method: 'POST' });
    })().catch(tell);
    return () => { stop = true; };
  }, [ready, n, shots]);
  return <div style={{ width: w, height: h }}><Stage still config={config} model="model.glb" draco="draco/" choice={shots[n]} onReady={() => setReady(true)} /></div>;
}

function tell(e) {
  console.error(e);
  if (record) fetch('/fail', { method: 'POST', body: String((e && e.stack) || e) });
}

// Without WebGL, or when the model does not load: the still picture and the words stay.
class Safe extends Component {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  componentDidCatch(e) { tell(e); }
  render() {
    if (!this.state.broken) return this.props.children;
    const { config } = this.props;
    return (
      <div className="config">
        <div className="stage"><img className="wait" onError={(e) => { e.target.hidden = true; }} src="poster.jpg" alt={config.title} /></div>
        <div className="panel"><h1>{config.title}</h1>{config.text.map((t, i) => <p key={i}>{t}</p>)}
          {config.link && <a className="buy" href={config.link}>{config.button}</a>}</div>
      </div>
    );
  }
}

const root = typeof document !== 'undefined' && document.getElementById('config3d');
if (root) {
  const config = window.CONFIG;
  addEventListener('unhandledrejection', (e) => tell(e.reason));
  createRoot(root).render(
    <Safe config={config}>{record ? <Recorder config={config} /> : <Configurator config={config} model="model.glb" draco="draco/" />}</Safe>,
  );
}
