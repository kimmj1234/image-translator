"""안드로이드에서 app.py 를 그대로 쓰기 위한 연결부. 글자 인식만 ML Kit 으로 바꾼다."""
import io
import json
import os
import threading
import urllib.request
from types import SimpleNamespace

server = None


def engine(source):
    from java import jclass

    def read(image):
        png = io.BytesIO()
        image.save(png, "PNG", compress_level=1)
        found = json.loads(str(jclass("io.github.kimmj1234.imagetranslator.Ocr").read(png.getvalue(), source)))
        if not found:
            return SimpleNamespace(txts=None, boxes=None)
        # 알약 모양 테두리를 닫는 낫표로 읽는 일이 있다
        texts = [f[0].rstrip("」") if "「" not in f[0] else f[0] for f in found]
        return SimpleNamespace(txts=texts,
                               boxes=[[(l, t), (r, t), (r, b), (l, b)] for _, l, t, r, b in found])

    return read


def start(files_dir):
    global server
    if server:
        return
    os.environ["APPDATA"] = files_dir  # app 을 불러오기 전에 정해야 용어집 위치가 된다
    import app

    app.engine = engine
    server = app.Server(("127.0.0.1", app.PORT), app.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


def update_url(current):
    import app

    try:
        request = urllib.request.Request(f"https://api.github.com/repos/{app.REPO}/releases/latest",
                                         headers={"User-Agent": "ImageTranslator"})
        with urllib.request.urlopen(request, timeout=5) as res:
            release = json.load(res)
        if app.newer(release["tag_name"], current):
            return next(a["browser_download_url"] for a in release["assets"] if a["name"] == "ImageTranslator.apk")
    except Exception:
        pass  # 확인에 실패하면 지금 버전으로 계속 쓴다
    return ""
