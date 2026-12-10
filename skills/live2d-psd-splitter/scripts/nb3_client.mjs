import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';

/**
 * Dynamically load GOOGLEAPIKEY from workspace .env (never hardcoded or printed).
 * Supports both `GOOGLEAPIKEY: AIza...` and `GOOGLEAPIKEY=AIza...`.
 */
export function loadApiKey(envPath = path.resolve('.env')) {
  if (!fs.existsSync(envPath)) {
    throw new Error(`.env file not found at ${envPath}`);
  }
  const content = fs.readFileSync(envPath, 'utf8');
  const m = content.match(/GOOGLEAPIKEY\s*[:=]\s*["']?([^\s"']+)["']?/);
  if (!m) {
    throw new Error('GOOGLEAPIKEY not found in .env');
  }
  return m[1].trim();
}

/**
 * Composite a transparent RGBA PNG onto a flat pure white (#FFFFFF) background
 * at its NATIVE resolution (zero upscaling, zero color change) for Nano Banana 3 input.
 */
export function compositeOnWhite(srcPngPath, outPngPath) {
  const req = createRequire(path.resolve('package.json'));
  const { PNG } = req('pngjs');
  const orig = PNG.sync.read(fs.readFileSync(srcPngPath));
  const whiteBg = new PNG({ width: orig.width, height: orig.height });
  for (let i = 0; i < orig.data.length; i += 4) {
    const a = orig.data[i + 3] / 255;
    whiteBg.data[i] = Math.round(orig.data[i] * a + 255 * (1 - a));
    whiteBg.data[i + 1] = Math.round(orig.data[i + 1] * a + 255 * (1 - a));
    whiteBg.data[i + 2] = Math.round(orig.data[i + 2] * a + 255 * (1 - a));
    whiteBg.data[i + 3] = 255;
  }
  fs.mkdirSync(path.dirname(outPngPath), { recursive: true });
  fs.writeFileSync(outPngPath, PNG.sync.write(whiteBg));
  return { width: orig.width, height: orig.height, outPath: outPngPath };
}

/**
 * Call official Google Gemini Nano Banana 3 image generation API.
 */
export async function generateImageNB3({
  prompt,
  referenceImages = [],
  aspectRatio = '9:16',
  imageSize = '4K',
  outPath,
  retries = 3,
  model = 'gemini-nano-banana-3',
  envPath = path.resolve('.env'),
}) {
  const apiKey = loadApiKey(envPath);
  const parts = [];
  for (const ref of referenceImages) {
    const imgBuf = fs.readFileSync(ref.path);
    const ext = path.extname(ref.path).toLowerCase();
    const mimeType = ext === '.jpg' || ext === '.jpeg' ? 'image/jpeg' : 'image/png';
    if (ref.label) {
      parts.push({ text: ref.label });
    }
    parts.push({
      inlineData: {
        mimeType,
        data: imgBuf.toString('base64'),
      },
    });
  }
  parts.push({ text: prompt });

  const body = {
    contents: [{ role: 'user', parts }],
    generationConfig: {
      responseModalities: ['IMAGE', 'TEXT'],
      imageConfig: {
        aspectRatio,
        imageSize,
      },
    },
  };

  const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${apiKey}`;

  for (let attempt = 1; attempt <= retries; attempt++) {
    try {
      const t0 = Date.now();
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const json = await res.json();
      if (!res.ok) {
        const msg = json?.error?.message || JSON.stringify(json).slice(0, 400);
        throw new Error(`HTTP ${res.status}: ${msg}`);
      }
      const candidates = json.candidates || [];
      let saved = false;
      const textNotes = [];
      for (const cand of candidates) {
        for (const p of cand.content?.parts || []) {
          if (p.text) textNotes.push(p.text);
          if (p.inlineData?.data) {
            fs.mkdirSync(path.dirname(outPath), { recursive: true });
            fs.writeFileSync(outPath, Buffer.from(p.inlineData.data, 'base64'));
            saved = true;
          }
        }
      }
      if (!saved) {
        throw new Error(`No image returned. Text: ${textNotes.join(' | ')}`);
      }
      const dt = ((Date.now() - t0) / 1000).toFixed(1);
      console.log(`[OK] ${path.basename(outPath)} (${dt}s)`);
      return { outPath, text: textNotes.join('\n') };
    } catch (err) {
      console.error(`[Attempt ${attempt}/${retries}] ${path.basename(outPath)} failed:`, err.message);
      if (attempt === retries) throw err;
      await new Promise((r) => setTimeout(r, 3000 * attempt));
    }
  }
}

/**
 * Run a batch of NB3 layer generation jobs concurrently with resume support.
 * Each job: { name, prompt, refs, aspectRatio?, imageSize?, outPath }
 */
export async function runBatchNB3(jobs, { concurrency = 4, minExistingBytes = 100000 } = {}) {
  let idx = 0;
  async function worker() {
    while (idx < jobs.length) {
      const job = jobs[idx++];
      if (fs.existsSync(job.outPath) && fs.statSync(job.outPath).size >= minExistingBytes) {
        console.log(`[SKIP] ${path.basename(job.outPath)} already exists`);
        continue;
      }
      await generateImageNB3({
        prompt: job.prompt,
        referenceImages: job.refs || job.referenceImages || [],
        aspectRatio: job.aspectRatio || '9:16',
        imageSize: job.imageSize || '4K',
        outPath: job.outPath,
        retries: job.retries || 3,
      });
    }
  }
  await Promise.all(Array.from({ length: Math.min(concurrency, jobs.length) }, worker));
}
