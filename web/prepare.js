// PC 버전의 화면과 파이썬 코드를 그대로 가져온다. 화면에는 web.js 한 줄만 더한다
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';

const page = readFileSync('../index.html', 'utf8');
writeFileSync('index.html', page.replace('</html>', '<script type="module" src="./main.js"></script>\n</html>'));
for (const name of ['app.py', 'terms.json']) copyFileSync(`../${name}`, `public/${name}`);
