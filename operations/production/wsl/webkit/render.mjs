// node render.mjs <kit> <entry> <job.json>: renders each clip of the job with Remotion.
// job: { publicDir, browser, shell, clips: [{ data, video, poster }] }
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';

const [kit, entry, jobFile] = process.argv.slice(2);
const need = createRequire(path.join(kit, 'package.json'));
const { bundle } = need('@remotion/bundler');
const { renderMedia, renderStill, selectComposition } = need('@remotion/renderer');
const job = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
const modules = path.join(kit, 'node_modules');

const serveUrl = await bundle({
  entryPoint: entry,
  publicDir: job.publicDir,
  outDir: path.join(path.dirname(jobFile), 'site'),
  enableCaching: false,
  webpackOverride: (c) => ({ ...c, resolve: { ...c.resolve, modules: [modules, 'node_modules'] } }),
});
const browser = { browserExecutable: job.browser, chromeMode: job.shell ? 'headless-shell' : 'chrome-for-testing', logLevel: 'error' };
for (const clip of job.clips) {
  const inputProps = { data: clip.data };
  const composition = await selectComposition({ ...browser, serveUrl, id: 'clip', inputProps });
  const began = Date.now();
  await renderMedia({ ...browser, serveUrl, composition, inputProps, codec: 'h264', crf: 18, colorSpace: 'bt709', muted: true, concurrency: 4, imageFormat: 'png', outputLocation: clip.video });
  await renderStill({ ...browser, serveUrl, composition, inputProps, frame: composition.durationInFrames - 1, output: clip.poster, imageFormat: 'jpeg', jpegQuality: 92 });
  console.log(`${path.basename(clip.video)}: ${clip.data.kind}, ${composition.width}x${composition.height}, ${composition.durationInFrames} frames in ${Math.round((Date.now() - began) / 1000)} s`);
}
