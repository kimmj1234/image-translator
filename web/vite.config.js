import { createRequire } from 'node:module';
const ort = '1.24.3'; // @paddleocr/paddleocr-js 0.4.2 의 워커에 묶인 onnxruntime-web 판
export default { base: './', define: { __ORT__: JSON.stringify(ort) }, worker: { format: 'es' }, build: { target: 'es2022', chunkSizeWarningLimit: 20000 } };
