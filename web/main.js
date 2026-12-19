// 서버가 하던 일(/translate, /glossary)을 브라우저 안에서 대신한다. 화면 코드는 PC 버전과 같다.
import './wasm-memory.js';
import { PaddleOCR } from '@paddleocr/paddleocr-js';

// 휴대폰은 메모리가 작다. 한 번만, 작게 읽고, 인식 엔진과 번역 프로그램을 동시에 올리지 않는다
const phone = matchMedia('(pointer: coarse)').matches;

const python = new Worker('./py-worker.js');
const calls = new Map();
let next = 0;
let progress = {};
const step = (percent, stage, next = percent) => progress = { percent, stage, next };
python.onmessage = ({ data }) => {
  if (typeof data === 'string') { // 파이썬이 보내는 진행 상태. 앞 단계(읽기)는 여기서 이미 표시했다
    const [percent, stage, next] = JSON.parse(data);
    if (percent >= 65) step(percent, stage, next);
    return;
  }
  const [done, fail] = calls.get(data.id);
  calls.delete(data.id);
  data.error ? fail(new Error(data.error)) : done(data.result);
};
const ask = (message, transfer) => new Promise((done, fail) => {
  calls.set(++next, [done, fail]);
  python.postMessage({ ...message, id: next, glossary: localStorage.getItem('glossary') || '{}' }, transfer);
});

const engines = {};
function engine(source) {
  const korean = source === 'ko';
  return engines[korean] ??= PaddleOCR.create({
    textDetectionModelName: 'PP-OCRv5_mobile_det',
    textRecognitionModelName: korean ? 'korean_PP-OCRv5_mobile_rec' : 'PP-OCRv5_mobile_rec',
    worker: true,
    ...(phone && { textRecognitionBatchSize: 1 }),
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

function cover(page, boxes, scale) {
  const g = page.getContext('2d');
  for (const box of boxes) {
    const xs = box.map(p => p[0] * scale), ys = box.map(p => p[1] * scale);
    const left = Math.min(...xs), top = Math.min(...ys);
    const [r, gr, b] = g.getImageData(Math.max(0, left - 1), Math.max(0, top - 1), 1, 1).data;
    g.fillStyle = `rgb(${r},${gr},${b})`;
    g.fillRect(left, top, Math.max(...xs) - left, Math.max(...ys) - top);
  }
}

async function translate(file, source, target) {
  const label = '필요한 파일을 받아 준비하는 중… (처음 한 번은 수십 MB라 오래 걸립니다)';
  step(1, label, 12);
  let ready = 0;
  const tick = promise => promise.then(value => { step(++ready * 12, label, 25); return value; });
  const reader = tick(engine(source));
  if (!phone) await Promise.all([reader, tick(ask({ type: 'load' }))]);
  const ocr = await reader;
  const image = await createImageBitmap(file);
  // app.py 의 ocr() 과 같은 크기, 같은 순서로 두 번 읽는다
  const long = Math.max(image.width, image.height);
  const scales = phone ? [Math.min(1, 2000 / long)] : long < 2500 ? [1.5, 1] : [1];
  const found = [], known = [];
  for (const [i, scale] of scales.entries()) {
    step(25 + i * 20, `글자를 읽는 중… (${i + 1}/${scales.length})`, 45 + i * 20);
    const page = scaled(image, scale);
    cover(page, known, scale); // 이미 읽은 줄을 가려 두 번째 읽기를 빠르게 한다 (app.py 와 같다)
    const [result] = await ocr.predict(page, {
      textDetLimitType: 'min', textDetLimitSideLen: 736, textDetMaxSideLimit: phone ? 2000 : 4000,
      textDetThresh: 0.3, textDetBoxThresh: 0.5, textDetUnclipRatio: 1.6, textRecScoreThresh: 0.5,
    });
    // 원본 픽셀 좌표로 넘긴다. 읽은 크기에 맞추는 일은 web_main.py 가 한다
    found.push(result.items.map(item => [item.text, item.poly.map(([x, y]) => [x / scale, y / scale])]));
    known.push(...found[i].map(([, box]) => box));
    page.width = 0; // 다 쓴 그림의 메모리를 바로 돌려준다
  }
  if (phone) {
    await ocr.dispose();
    delete engines[source === 'ko'];
  }
  step(65, '번역하는 중…', 80);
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
    if (input === '/ping') return reply(200, JSON.stringify(progress));
    if (input.startsWith?.('/translate')) {
      const result = await translate(options.body, url.searchParams.get('source'), url.searchParams.get('target'));
      progress = {};
      return reply(200, result);
    }
    if (input === '/glossary') {
      localStorage.setItem('glossary', await ask({ type: 'glossary', item: options.body }));
      return reply(200, '{}');
    }
  } catch (error) {
    progress = {};
    console.error(error);
    const advice = /memory/i.test(error.message) ? ' 다른 앱을 닫고, 사파리나 크롬에서 다시 열어 주세요.' : '';
    return reply(400, JSON.stringify({ error: error.message + advice }));
  }
  return real(input, options);
};

// 휴대폰(아이폰 포함)에서는 키보드 대신 버튼과 공유 창을 쓴다. file, target, run 은 화면(index.html)의 것이다
if (matchMedia('(pointer: coarse)').matches) {
  const $ = id => document.getElementById(id);
  const installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  document.querySelector('.drop b').textContent = '눌러서 사진을 고르세요';
  document.querySelector('.drop span:not(.icon)').textContent = installed ? '복사한 이미지는 위의 붙여넣기를 누르세요'
    : /iPhone|iPad/.test(navigator.userAgent) ? '앱처럼 쓰려면: 공유 버튼 → 홈 화면에 추가' : '앱처럼 쓰려면: 메뉴 → 홈 화면에 추가';

  if (navigator.clipboard?.read) {
    $('paste').hidden = false;
    $('paste').onclick = async () => {
      if ($('go').disabled) return;
      try {
        for (const item of await navigator.clipboard.read()) {
          const type = item.types.find(t => t.startsWith('image/'));
          if (!type) continue;
          file = new File([await item.getType(type)], 'clipboard.png', { type });
          return run();
        }
      } catch { /* 붙여넣기를 허용하지 않은 경우 */ }
      $('status').textContent = '복사된 이미지가 없습니다.';
    };
  }

  const download = $('save').onclick;
  $('save').onclick = () => {
    // 공유 창은 누른 직후에만 열리므로, 기다리지 않는 toDataURL 로 파일을 만든다
    const bytes = Uint8Array.from(atob($('canvas').toDataURL('image/png').split(',')[1]), c => c.charCodeAt(0));
    const picture = new File([bytes], file.name.replace(/\.\w+$/, '') + `_${target}.png`, { type: 'image/png' });
    if (!navigator.canShare?.({ files: [picture] })) return download();
    navigator.share({ files: [picture] }).catch(error => { if (error.name !== 'AbortError') download(); });
  };
}
