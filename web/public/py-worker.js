// app.py 를 브라우저 안의 파이썬(Pyodide)으로 돌린다
const BASE = 'https://cdn.jsdelivr.net/pyodide/v0.28.3/full/';
importScripts(BASE + 'pyodide.js');

let ready;
async function load() {
  const py = await loadPyodide({ indexURL: BASE });
  await py.loadPackage(['numpy', 'opencv-python', 'pillow']);
  for (const name of ['app.py', 'terms.json', 'web_main.py']) {
    const res = await fetch(name);
    if (!res.ok) throw new Error(`${name} 을(를) 받지 못했습니다`);
    py.FS.writeFile(name, await res.text());
  }
  return py.pyimport('web_main');
}

onmessage = async ({ data }) => {
  try {
    ready ??= load().catch(error => { ready = null; throw error; });
    const main = await ready;
    let result = '';
    if (data.type === 'translate') result = main.translate_image(new Uint8Array(data.png), data.source, data.target, data.found, data.glossary);
    if (data.type === 'glossary') result = main.save_term(data.item, data.glossary);
    postMessage({ id: data.id, result });
  } catch (error) {
    postMessage({ id: data.id, error: String(error.message || error).trim().split('\n').pop() });
  }
};
