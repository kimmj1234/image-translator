"""에뮬레이터에 설치된 앱의 WebView 를 조종해 번역·저장을 시험한다. 결과는 out/ 에 남긴다."""
import base64
import io
import json
import subprocess
import time
import urllib.request
from pathlib import Path

import websocket
from PIL import Image, ImageDraw, ImageFont

PACKAGE = "io.github.kimmj1234.imagetranslator"
OUT = Path("out")
OUT.mkdir(exist_ok=True)


def adb(*args):
    return subprocess.run(["adb", *args], check=True, capture_output=True).stdout


def sample():
    font = lambda size: ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", size)
    image = Image.new("RGB", (1000, 800), (251, 246, 230))
    d = ImageDraw.Draw(image)
    d.rectangle((0, 0, 1000, 150), fill=(18, 26, 68))
    d.text((60, 35), "作物完全ガイド", font=font(64), fill="white")
    d.text((60, 190), "畑のきほん", font=font(40), fill=(30, 30, 30))
    for i, (name, x) in enumerate([("トマト", 60), ("ニンジン", 370), ("ブルーベリー", 680)]):
        d.rounded_rectangle((x, 260, x + 270, 600), 20, fill="white", outline=(225, 220, 200), width=3)
        d.rounded_rectangle((x + 15, 275, x + 145, 315), 20, fill=(34, 80, 170))
        d.text((x + 80, 295), "最初から", font=font(22), fill="white", anchor="mm")
        d.text((x + 135, 380), name, font=font(34), fill=(30, 30, 30), anchor="mm")
        d.rounded_rectangle((x + 65, 420, x + 205, 462), 21, outline=(90, 130, 60), width=3)
        d.text((x + 135, 441), "3回とれる", font=font(22), fill=(90, 130, 60), anchor="mm")
        d.rounded_rectangle((x + 40, 490, x + 115, 530), 10, fill=(160, 100, 230))
        d.text((x + 77, 510), "夢幻", font=font(24), fill="white", anchor="mm")
        d.text((x + 170, 510), "300", font=font(32), fill=(160, 130, 40), anchor="mm")
    d.text((60, 650), "同じ作物をならべると大きな作物、ちがう作物を", font=font(28), fill=(80, 80, 80))
    d.text((60, 690), "たがいちがいだと変わった作物", font=font(28), fill=(80, 80, 80))
    data = io.BytesIO()
    image.save(data, "WEBP")
    image.save(OUT / "original.png")
    return data.getvalue()


def evaluate(socket, expression):
    socket.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                            "params": {"expression": expression, "awaitPromise": True, "returnByValue": True}}))
    while True:
        message = json.loads(socket.recv())
        if message.get("id") == 1:
            result = message["result"]
            assert "exceptionDetails" not in result, result["exceptionDetails"]
            return result["result"].get("value")


def page():
    for _ in range(60):
        time.sleep(2)
        try:
            pid = adb("shell", "pidof", PACKAGE).decode().strip()
            adb("forward", "tcp:9222", f"localabstract:webview_devtools_remote_{pid}")
            with urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=5) as res:
                target = next(t for t in json.load(res) if t["url"].startswith("http://127.0.0.1:8765"))
            socket = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=240, suppress_origin=True)
            if evaluate(socket, "!!(window.Android && document.getElementById('go'))"):
                return socket
        except Exception as e:
            last = e
    raise RuntimeError(f"앱 화면에 연결하지 못했습니다: {last}")


adb("shell", "am", "start", "-n", f"{PACKAGE}/.MainActivity")
socket = page()
encoded = base64.b64encode(sample()).decode()
started = time.time()
result = evaluate(socket, f"""(async () => {{
  const blob = await (await fetch('data:image/webp;base64,{encoded}')).blob();
  file = new File([blob], 'sample.webp');
  await run();
  return {{ status: document.getElementById('status').textContent,
           lines: lines.map(l => [l.text, l.translated]),
           png: document.getElementById('canvas').toDataURL('image/png') }};
}})()""")
(OUT / "translated.png").write_bytes(base64.b64decode(result.pop("png").split(",")[1]))
result["seconds"] = round(time.time() - started, 1)
print(json.dumps(result, ensure_ascii=False, indent=1))
assert "줄 인식" in result["status"], result["status"]
assert "번역 실패" not in result["status"], result["status"]
texts = [text for text, _ in result["lines"]]
assert texts.count("夢幻") == 3, f"배지와 숫자가 나뉘지 않았습니다: {texts}"
evaluate(socket, "document.getElementById('save').click()")
status = evaluate(socket, "document.getElementById('status').textContent")
print(status)
assert b"sample_ko" in adb("shell", "ls", "/sdcard/Pictures/ImageTranslator")
time.sleep(2)
(OUT / "screen.png").write_bytes(adb("exec-out", "screencap", "-p"))
print("OK")
