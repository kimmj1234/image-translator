// 미리 묶여 나오는 글자 인식 워커 앞에 메모리 상한 코드를 붙인다. 화면에서 만드는 것은 main.js 가 가져다 쓴다
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';

const shim = readFileSync('wasm-memory.js', 'utf8');
const workers = readdirSync('dist/assets').filter(name => name.startsWith('worker-entry'));
if (!workers.length) throw new Error('글자 인식 워커를 찾지 못했습니다');
for (const name of workers) writeFileSync(`dist/assets/${name}`, shim + readFileSync(`dist/assets/${name}`, 'utf8'));
