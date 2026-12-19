# 이미지 번역기 (윈도우)

게임 이미지 속 글자를 같은 자리에 번역해 넣는 프로그램입니다.

## 받기 / 쓰기

- 웹 (설치 없음): https://kimmj1234.github.io/image-translator/
- 아이폰: 사파리로 웹 주소를 열고, 공유 버튼 → 홈 화면에 추가
- 안드로이드: https://github.com/kimmj1234/image-translator/releases/latest/download/ImageTranslator.apk
  (설치할 때 "출처를 알 수 없는 앱"을 한 번 허용)
- 윈도우 exe: https://github.com/kimmj1234/image-translator/releases/latest/download/ImageTranslator.exe
  (서명이 없어 스마트 앱 컨트롤이 켜진 PC 에서는 차단됩니다. 그런 PC 는 웹 버전을 쓰세요)

## 사용하기

1. [최신 버전](https://github.com/kimmj1234/image-translator/releases/latest)에서 `ImageTranslator.exe`를 받습니다.
2. 더블클릭하면 브라우저에 화면이 열립니다. 검은 명령창은 뜨지 않고, 브라우저 탭을 닫으면 3분쯤 뒤 자동으로 꺼집니다.
3. 파일 선택, Ctrl+V 붙여넣기, 끌어다 놓기로 이미지를 넣습니다.

- 처음 실행할 때 윈도우가 "알 수 없는 게시자" 경고를 띄울 수 있습니다. `추가 정보` → `실행`을 누르세요.
- 새 버전은 실행할 때 자동으로 받아 바꿉니다.
- 고친 번역은 `%APPDATA%\ImageTranslator\glossary.json`에 저장되어 업데이트해도 남습니다.
- 글자 인식은 PC 안에서 하고, 인식한 글자는 번역을 위해 구글로 전송됩니다.

## 패치하기

코드를 고쳐 `main`에 올리면 GitHub가 exe를 만들어 새 버전(`1.0.N`)으로 배포합니다. 검사에 실패하면 배포되지 않습니다.
게임 용어는 `terms.json`에서 고칩니다.
