// 큰 상한을 거절하는 브라우저를 흉내 내어, 낮춰서 만드는지 확인한다: node memory.test.js
import assert from 'node:assert';
import { readFileSync } from 'node:fs';

function run(userAgent, allowed) {
  const tried = [];
  const wasm = { Memory: function (d) { tried.push(d.maximum); if (d.maximum > allowed) throw new RangeError('Out of memory'); } };
  new Function('WebAssembly', 'navigator', readFileSync('wasm-memory.js', 'utf8'))(wasm, { userAgent });
  new wasm.Memory({ initial: 256, maximum: 65536, shared: true });
  return tried;
}
assert.deepStrictEqual(run('iPhone', 16384), [16384]); // 휴대폰은 처음부터 낮춘다
assert.deepStrictEqual(run('iPhone', 5000), [16384, 8192, 4096]);
assert.deepStrictEqual(run('Windows', 65536), [65536]); // PC 는 그대로
assert.throws(() => run('iPhone', 100), RangeError);
console.log('OK');
