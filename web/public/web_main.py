"""웹에서 app.py 를 그대로 쓰기 위한 연결부. 글자 인식 결과는 자바스크립트가 주고, 번역 요청은 브라우저로 보낸다."""
import io
import json
import os
import re
import time
from types import SimpleNamespace

os.environ["APPDATA"] = "/data"  # app 을 불러오기 전에 정해야 용어집 위치가 된다

import app
from PIL import Image
results = []


def tidy(found):
    """브라우저 글자 인식의 버릇을 다듬는다. 상자 좌표는 왼위, 오른위, 오른아래, 왼아래 순서다."""
    lines = []
    for text, box in found:
        # 소제목 앞 장식 막대를 닫는 낫표로 읽는다. 상자도 그만큼 줄여야 번역문이 막대를 덮지 않는다
        if not re.search("[「『]", text) and text.startswith(("」", "』")):
            cut = (box[1][0] - box[0][0]) / len(text)
            text = text[1:]
            box = [[box[0][0] + cut, box[0][1]], box[1], box[2], [box[3][0] + cut, box[3][1]]]
        if not re.search("[「『]", text):
            text = text.rstrip("」』")
        if text:
            lines.append([text, box])
    for tail in [line for line in lines if len(line[0]) == 1 and re.match(r"[぀-ヿ一-鿿]", line[0])]:
        for head in lines:  # 끝 글자 하나만 떨어진 줄은 바로 왼쪽 줄에 붙인다
            (a, b, c, d), (e, f, g, h) = head[1], tail[1]
            height = d[1] - a[1]
            if (head is not tail and -0.3 * height < e[0] - b[0] < 0.4 * height
                    and abs((a[1] + d[1]) - (e[1] + h[1])) < 0.5 * height
                    and 0.6 * height < h[1] - e[1] < 1.3 * height):
                head[0] += tail[0]
                head[1] = [a, f, g, d]
                lines.remove(tail)
                break
    return lines


width = [1]  # 원본 그림의 너비


def engine(source):
    def read(image):  # app.ocr 이 부르는 순서대로 미리 읽어 둔 결과를 준다 (휴대폰은 한 번만 읽는다)
        scale = image.width / width[0]
        found = tidy(results.pop(0)) if results else []
        found = [[text, [[x * scale, y * scale] for x, y in box]] for text, box in found]
        if not found:
            return SimpleNamespace(txts=None, boxes=None)
        return SimpleNamespace(txts=[f[0] for f in found], boxes=[f[1] for f in found])

    return read


class TooMany(Exception):
    code = 429


def translate(text, source, target):
    from js import URLSearchParams, XMLHttpRequest  # 브라우저에만 있다

    for wait in (2, 5, None):
        request = XMLHttpRequest.new()
        request.open("POST", "https://translate.googleapis.com/translate_a/single", False)  # 워커 안이라 기다려도 된다
        body = URLSearchParams.new()
        for key, value in {"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text}.items():
            body.append(key, value)
        request.send(body)
        if request.status == 200:
            return "".join(part[0] for part in json.loads(request.responseText)[0] if part[0])
        if request.status != 429:
            raise OSError(f"번역 서버 오류 {request.status}")
        if wait is None:
            raise TooMany()
        time.sleep(wait)


def report(percent=0, stage="", upto=None):
    from js import postMessage  # 브라우저에만 있다

    postMessage(json.dumps([percent, stage, upto or percent], ensure_ascii=False))


app.report = report
app.engine = engine
app.translate = translate


def restore(glossary):
    app.GLOSSARY.parent.mkdir(parents=True, exist_ok=True)
    app.GLOSSARY.write_text(glossary, "utf-8")


def translate_image(png, source, target, found, glossary):
    restore(glossary)
    results[:] = json.loads(found)
    width[0] = Image.open(io.BytesIO(bytes(png.to_py()))).width
    return json.dumps(app.process(bytes(png.to_py()), source, target), ensure_ascii=False)


def save_term(item, glossary):
    restore(glossary)
    item = json.loads(item)
    app.remember(item["target"], item["text"], item["translated"])
    return app.GLOSSARY.read_text("utf-8")


if __name__ == "__main__":
    def box(x, w):
        return [[x, 0], [x + w, 0], [x + w, 40], [x, 40]]

    assert [t for t, _ in tidy([["ガイ", box(0, 80)], ["ド", box(82, 40)]])] == ["ガイド"]
    assert len(tidy([["ガイ", box(0, 80)], ["ド", box(200, 40)]])) == 2
    assert tidy([["」畑", box(0, 80)]]) == [["畑", box(40, 40)]]
    assert tidy([["』畑", box(0, 80)]])[0][0] == "畑"
    print("OK")
