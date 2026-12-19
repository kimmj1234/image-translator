// 서버가 하던 일(/translate, /glossary)을 브라우저 안에서 대신한다. 화면 코드는 PC 버전과 같다.
import { PaddleOCR } from '@paddleocr/paddleocr-js';

const python = new Worker('./py-worker.js');
const calls = new Map();
let next = 0;
python.onmessage = ({ data }) => {
  const [done, fail] = calls.get(data.id);
  calls.delete(data.id);
  data.error ? fail(new Error(data.error)) : done(data.result);
};
const ask = (message, transfer) => new Promise((done, fail) => {
  calls.set(++next, [done, fail]);
  python.postMessage({ ...message, id: next, glossary: localStorage.getItem('glossary') || '{}' }, transfer);
});

const say = text => document.getElementById('status').textContent = text;
const engines = {};
function engine(source) {
  const korean = source === 'ko';
  return engines[korean] ??= PaddleOCR.create({
    textDetectionModelName: 'PP-OCRv5_mobile_det',
    textRecognitionModelName: korean ? 'korean_PP-OCRv5_mobile_rec' : 'PP-OCRv5_mobile_rec',
    worker: true,
    ortOptions: { backend: 'wasm', wasmPaths: `https://cdn.jsdelivr.net/npm/onnxruntime-web@${__ORT__}/dist/`, numThreads: 1 },
  }).catch(error => { delete engines[korean]; throw error; });
}

function scaled(image, scale) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const g = canvas.getContext('2d');
  g.fillStyle = '#fff';
  g.fillRect(0, 0, canvas.width, canvas.height);
  g.imageSmoothingQuality = 'high';
  g.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}

async function translate(file, source, target) {
  say('준비하는 중… 처음 한 번은 글자 인식 파일(수십 MB)을 받아서 오래 걸립니다.');
  const [ocr] = await Promise.all([engine(source), ask({ type: 'load' })]);
  const image = await createImageBitmap(file);
  // app.py 의 ocr() 과 같은 크기, 같은 순서로 두 번 읽는다
  const scales = Math.max(image.width, image.height) < 2500 ? [1.5, 1] : [1];
  const found = [];
  for (const [i, scale] of scales.entries()) {
    say(`글자를 읽는 중… (${i + 1}/${scales.length})`);
    const [result] = await ocr.predict(scaled(image, scale), {
      textDetLimitType: 'min', textDetLimitSideLen: 736, textDetMaxSideLimit: 4000,
      textDetThresh: 0.3, textDetBoxThresh: 0.5, textDetUnclipRatio: 1.6, textRecScoreThresh: 0.5,
    });
    found.push(result.items.map(item => [item.text, item.poly]));
  }
  say('번역하는 중…');
  // 화면에 그리는 픽셀과 지우는 픽셀이 같도록 브라우저가 푼 그림을 PNG 로 넘긴다
  const blob = await new Promise(done => scaled(image, 1).toBlob(done, 'image/png'));
  const png = await blob.arrayBuffer();
  return ask({ type: 'translate', png, source, target, found: JSON.stringify(found) }, [png]);
}

const real = window.fetch.bind(window);
const reply = (status, body) => new Response(body, { status, headers: { 'Content-Type': 'application/json' } });
window.fetch = async (input, options) => {
  const url = new URL(input, location.href);
  try {
    if (input.startsWith?.('/translate'))
      return reply(200, await translate(options.body, url.searchParams.get('source'), url.searchParams.get('target')));
    if (input === '/glossary') {
      localStorage.setItem('glossary', await ask({ type: 'glossary', item: options.body }));
      return reply(200, '{}');
    }
  } catch (error) {
    console.error(error);
    return reply(400, JSON.stringify({ error: error.message }));
  }
  return real(input, options);
};
