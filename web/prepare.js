// PC 버전의 화면과 파이썬 코드를 그대로 가져온다. 화면에는 web.js 한 줄만 더한다
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';

// 홈 화면에 추가하면 앱처럼 열리게 한다 (아이폰은 apple- 로 시작하는 것을 본다)
const head = `<link rel="manifest" href="./manifest.webmanifest">
<link rel="apple-touch-icon" href="./icon-180.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="이미지 번역기">
`;
const page = readFileSync('../index.html', 'utf8').replace('<title>', head + '<title>');
writeFileSync('index.html', page.replace('</html>', '<script type="module" src="./main.js"></script>\n</html>'));
for (const name of ['app.py', 'terms.json']) copyFileSync(`../${name}`, `public/${name}`);
