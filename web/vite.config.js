import { createRequire } from 'node:module';
const ort = createRequire(import.meta.url)('./node_modules/onnxruntime-web/package.json').version;
export default { base: './', define: { __ORT__: JSON.stringify(ort) }, worker: { format: 'es' }, build: { target: 'es2022', chunkSizeWarningLimit: 20000 } };
