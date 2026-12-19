"""이미지 속 글자를 같은 위치에 번역해 넣는 로컬 웹 프로그램 (윈도우용)."""
import base64
import difflib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = "kimmj1234/image-translator"  # 업데이트를 받아오는 GitHub 저장소
EXE_NAME = "ImageTranslator.exe"
FROZEN = getattr(sys, "frozen", False)
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))  # exe 안에 함께 묶인 파일 위치
# 사용자가 고친 용어는 업데이트해도 남도록 프로그램 밖에 저장한다
USER_DIR = Path(os.environ.get("APPDATA", Path.home())) / "ImageTranslator"
GLOSSARY = USER_DIR / "glossary.json"
PORT = 8765
URL = f"http://127.0.0.1:{PORT}"
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
SOURCES = {"ja", "en", "zh-CN", "zh-TW", "ko"}
TARGETS = {"ko", "en", "ja", "zh-CN", "zh-TW", "es", "fr", "de", "vi", "th"}
MAX_BYTES = 30 * 1024 * 1024
lock = threading.Lock()
ocr_lock = threading.Lock()
engines = {}
progress = {"percent": 0, "next": 0, "stage": ""}  # 화면의 진행 막대가 읽어 간다
idle = 0  # 화면에서 소식이 없던 10초의 횟수


def version():
    file = HERE / "version.txt"  # 빌드할 때 만들어진다. 없으면 개발 중
    return file.read_text("utf-8-sig").strip() if file.exists() else "0.0.0"


def newer(latest, current):
    parts = lambda v: [int(x) for x in v.lstrip("v").split(".")]
    return parts(latest) > parts(current)


def report(percent=0, stage="", upto=None):
    """지금 몇 %이고, 이 단계가 끝나면 몇 %인지 남긴다."""
    progress.update(percent=percent, next=upto or percent, stage=stage)


def alert(text):
    print(text)
    if FROZEN and sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "이미지 번역기", 0x40)


def quit_when_closed(server):
    """화면(브라우저 탭)이 3분 동안 조용하면 끈다. 잠자기 시간은 세지 않도록 횟수로 잰다."""
    global idle
    while idle < 18:
        time.sleep(10)
        idle += 1
    server.shutdown()


def update(release_port):
    """새 버전이 있으면 받아서 exe 를 바꾸고 다시 실행한다. 실패하면 지금 버전으로 계속한다."""
    if not FROZEN:
        return
    exe = Path(sys.executable)
    old, new = exe.with_suffix(".old"), exe.with_suffix(".new")
    try:
        old.unlink(missing_ok=True)
    except OSError:
        pass  # 이전 실행이 아직 끝나는 중. 다음 실행 때 지운다
    try:
        request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                         headers={"User-Agent": "ImageTranslator"})
        with urllib.request.urlopen(request, timeout=5) as res:
            release = json.load(res)
        if not newer(release["tag_name"], version()):
            return
        asset = next(a for a in release["assets"] if a["name"] == EXE_NAME)
        # 창이 없는 프로그램이라, 받는 동안 아무 일도 없는 것처럼 보이지 않게 알린다
        threading.Thread(target=alert, args=(f"새 버전 {release['tag_name']} 을(를) 받는 중입니다.\n"
                                             "끝나면 자동으로 열립니다.",), daemon=True).start()
        with urllib.request.urlopen(asset["browser_download_url"], timeout=60) as res:
            data = res.read()
        if asset["digest"] != "sha256:" + hashlib.sha256(data).hexdigest():
            raise ValueError("받은 파일이 손상되었습니다")
        new.write_bytes(data)
        exe.replace(old)  # 윈도우는 실행 중인 exe 를 덮어쓸 수 없지만 이름은 바꿀 수 있다
        try:
            new.rename(exe)
        except OSError:
            old.rename(exe)
            raise
    except Exception as e:
        print(f"업데이트하지 못해 현재 버전으로 실행합니다: {e}")
        return
    release_port()
    subprocess.Popen([str(exe), *sys.argv[1:]], env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    sys.exit()


def engine(source):
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

    korean = source == "ko"
    if korean not in engines:
        # max_side_len: 기본값(2000)은 키운 그림을 다시 줄여서 작은 글씨를 놓친다
        params = {"Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE,
                  "Global.max_side_len": 4000,
                  # 뒤집힌 글자 판별은 끈다. 'トマト' 를 거꾸로 된 글자로 착각해 통째로 버린다
                  "Global.use_cls": False}
        if korean:
            params["Rec.lang_type"] = LangRec.KOREAN
        engines[korean] = RapidOCR(params=params)  # 기본 모델은 일본어·중국어·영어를 함께 읽는다
    return engines[korean]


def fix_misreads(text):
    """인식 도구가 일본어에서 자주 헷갈리는 모양이 같은 글자를 바로잡는다."""
    text = re.sub(r"(?<=[ァ-ヺ])0(?=[ァ-ヺー])", "ロ", text)
    text = re.sub(r"(?<=[ァ-ヺ])一|一(?=ム)", "ー", text)  # 한자 '일'로 읽은 장음
    text = re.sub(r"(?<=[ァ-ヺー])べ|べ(?=ル)", "ベ", text)
    text = re.sub(r"(?<=\d)ス(?![ァ-ヺー])", "マス", text)  # 작은 'マ'를 놓친 것
    text = re.sub(r"(?<=\d)ニ(?=まで)", "こ", text)
    return text.replace("值", "値").replace("ー覧", "一覧")


def overlaps(a, b):
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return w > 0 and h > 0 and w * h > 0.15 * min(a["w"] * a["h"], b["w"] * b["h"])


# '赤×4 225', '夢幻 150' 처럼 이름표와 가격이 한 줄로 읽힌 것
PRICE = re.compile(r"^(.*(?:[×✕xX]\s*\d|夢幻))\s*([1-9]\d{2})$")


def split_price(pixels, line):
    """이름표와 가격 사이의 빈틈에서 줄을 나눈다. 가격은 원본 그대로 남고, 이름표만 번역된다."""
    import numpy as np

    match = PRICE.match(line["text"])
    if not match:
        return [line]
    left, top = max(0, int(line["x"])), max(0, int(line["y"]))
    width, height = line["w"], line["h"]
    crop = pixels[top:top + int(height) + 1, left:left + int(width) + 1].astype(int)
    edge = np.median(np.concatenate([crop[0], crop[-1]]), axis=0)
    empty = (np.abs(crop - edge).sum(axis=2) > 90).sum(axis=0) == 0
    gaps, start = [], None
    for i, blank in enumerate(empty):
        if blank and start is None:
            start = i
        elif not blank and start is not None:
            # 가격 세 자리 바로 앞. 왼쪽 가장자리 여백은 빈틈이 아니다
            if start >= height / 2 and width - 3 * height < (start + i) / 2 < width - height:
                gaps.append((i - start, start, i))
            start = None
    if not gaps:
        return [line]
    _, start, end = max(gaps)
    return [{**line, "text": match[1], "w": left + start - line["x"]},
            {**line, "text": match[2], "x": left + end, "w": line["x"] + width - left - end}]


def ocr(data, source):
    """줄 단위 글자와 위치(원본 픽셀, 왼쪽 위 기준)를 읽고 회전을 바로잡은 이미지와 함께 돌려준다."""
    from PIL import Image, ImageDraw, ImageOps

    # 브라우저처럼 회전 정보를 적용하고, 투명한 부분은 흰색으로 채운다
    opened = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    image = Image.alpha_composite(Image.new("RGBA", opened.size, "white"), opened).convert("RGB")
    width, height = image.size
    scale = 1.5 if max(width, height) < 2500 else 1  # 작은 글씨는 키워서 읽는 편이 정확하다
    lines = []
    # 한 크기에서 통째로 놓치는 줄이 있어, 원본 크기로 한 번 더 읽어 빠진 줄만 더한다
    scales = list(dict.fromkeys((scale, 1)))
    for i, scale in enumerate(scales):
        report(5 + i * 30, f"글자를 읽는 중… ({i + 1}/{len(scales)})", 35 + i * 30)
        large = image.resize((round(width * scale), round(height * scale)), Image.LANCZOS) if scale != 1 else image
        if lines:  # 이미 읽은 줄은 바탕색으로 가려서, 다시 읽는 시간을 없앤다
            large = large.copy()
            cover = ImageDraw.Draw(large)
            for l in lines:
                left, top = l["x"] * scale, l["y"] * scale
                corner = large.getpixel((max(0, int(left) - 1), max(0, int(top) - 1)))
                cover.rectangle((left, top, left + l["w"] * scale, top + l["h"] * scale), fill=corner)
        with ocr_lock:
            result = engine(source)(large)
        if result.txts is None:
            continue
        known = list(lines)
        for box, text in zip(result.boxes, result.txts):
            xs, ys = [float(p[0]) / scale for p in box], [float(p[1]) / scale for p in box]
            # 색 점이나 제목 앞 막대를 글자로 읽은 것은 뺀다 (그림은 그대로 남는다)
            text = re.sub(r"^[Ⅰ」』|｜●•◐]\s*", "", fix_misreads(text.strip()))
            line = {"text": text, "x": min(xs), "y": min(ys), "w": max(xs) - min(xs), "h": max(ys) - min(ys)}
            if not any(overlaps(line, other) for other in known):
                lines.append(line)
    import numpy as np

    pixels = np.array(image)
    lines = [part for line in lines for part in split_price(pixels, line)]
    lines.sort(key=lambda l: (l["y"], l["x"]))
    return lines, image


def is_marker(x, w, h, area, color, others, line_height):
    """글자 앞의 색 점(●)이나 세로 막대인지. 이런 장식은 지우지 않는다."""
    import numpy as np

    if x > line_height * 0.8 or max(color) - min(color) < 60 or np.abs(color - others).sum() < 90:
        return False
    fill = area / (w * h)
    dot = line_height * 0.25 < w < line_height * 0.75 and abs(int(w) - int(h)) <= max(2, w * 0.25) and 0.65 < fill < 0.93
    bar = w < line_height * 0.45 and h > line_height * 0.55 and h > w * 2 and fill > 0.75
    return dot or bar


def has_holes(shape):
    import cv2
    import numpy as np

    contours, _ = cv2.findContours(shape.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    filled = cv2.drawContours(np.zeros(shape.shape, np.uint8), contours, -1, 1, cv2.FILLED)
    return filled.sum() - shape.sum() > shape.sum() * 0.04


def background_of(view):
    """글자를 뺀 바탕색을 가로·세로로 서서히 변하는 면으로 맞춘다 (그라데이션 배지 대응)."""
    import numpy as np

    height, width = view.shape[:2]
    ys, xs = np.mgrid[0:height, 0:width]
    terms = np.stack([np.ones(height * width), xs.ravel(), ys.ravel()], axis=1)
    colors = view.reshape(-1, 3).astype(float)
    # 가장 많은 픽셀이 들어맞는 면이 바탕이다. 점 3개로 만든 후보 중에서 고른다 (시드 고정)
    # 후보 비교는 일부 픽셀로 한꺼번에 한다 (전부 비교하면 글자 지우기가 몇 초씩 걸린다)
    step = max(1, len(colors) // 1200) | 1
    some, seen = terms[::step], colors[::step]
    picks = np.random.default_rng(0).integers(0, len(colors), (120, 3))
    slopes = np.linalg.pinv(terms[picks]) @ colors[picks]
    counts = (np.abs(some @ slopes - seen).sum(axis=2) < 30).sum(axis=1)
    middle = np.median(colors, axis=0)
    plane = np.broadcast_to(middle, colors.shape)
    if counts.max() > (np.abs(seen - middle).sum(axis=1) < 30).sum():
        plane = terms @ slopes[counts.argmax()]
    for _ in range(2):
        inliers = np.abs(colors - plane).sum(axis=1) < 45
        if inliers.sum() >= 10:
            plane = terms @ np.linalg.lstsq(terms[inliers], colors[inliers], rcond=None)[0]
    return plane.reshape(view.shape)


def erase(canvas, part):
    """상자 안의 글자 픽셀만 골라 주변 색으로 메운다. 배지 테두리처럼 상자 밖으로 이어진 것은 남긴다."""
    import cv2
    import numpy as np

    pad = max(3, round(part["h"] * 0.12))
    left, top = max(0, int(part["x"]) - pad), max(0, int(part["y"]) - pad)
    right = min(canvas.shape[1], int(part["x"] + part["w"]) + pad + 1)
    bottom = min(canvas.shape[0], int(part["y"] + part["h"]) + pad + 1)
    crop = canvas[top:bottom, left:right].copy()
    dx = dy = 0
    view = crop
    # 상자가 색 배지보다 위아래로 크면 바깥 띠가 섞인다. 모서리 색과 가운데 색이 다를 때만 띠를 잘라낸다
    middle = np.median(view.reshape(-1, 3), axis=0)
    corners = np.median(view[[0, 0, -1, -1], [0, -1, 0, -1]], axis=0)
    if np.abs(middle - corners).sum() > 60:
        outer = (np.abs(view.astype(int) - corners).sum(axis=2) <= 45).mean(axis=1)  # 줄마다 바깥색 비율
        limit = int(view.shape[0] * 0.35)
        trim = lambda r: next((i for i in range(limit) if r[i] <= 0.85), limit)
        dy = trim(outer)
        view = view[dy:view.shape[0] - trim(outer[::-1])]
        across = (np.abs(view.astype(int) - corners).sum(axis=2) <= 45).mean(axis=0)  # 칸마다 바깥색 비율
        limit = int(view.shape[1] * 0.2)
        dx = trim(across)
        view = view[:, dx:view.shape[1] - trim(across[::-1])]
    for step in range(3):  # 배지는 두 번까지 안으로 좁힌다
        height, width = view.shape[:2]
        distance = np.abs(view - background_of(view)).sum(axis=2)
        contrast = (distance > max(45, distance.max() * 0.3)).astype(np.uint8)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(contrast, 8)
        inside = [i for i in range(1, count)
                  if stats[i][0] > 0 and stats[i][1] > 0
                  and stats[i][0] + stats[i][2] < width and stats[i][1] + stats[i][3] < height]
        # 상자 안에 통째로 든 색 배지는 글자가 아니다. 배지 안으로 좁혀 다시 찾는다
        badge = next((i for i in inside if stats[i][2] > width * 0.6 and stats[i][3] > height * 0.5
                      and stats[i][4] > stats[i][2] * stats[i][3] * 0.5), None)
        # 배지는 안에 글자 구멍이 있다. 구멍 없는 덩어리는 글자 획이다
        # 마지막에는 좁히지 않는다. 좁히고 끝내면 그림과 계산 결과의 크기가 어긋난다
        if step == 2 or badge is None or not has_holes(labels == badge):
            break
        x, y, w, h = map(int, stats[badge][:4])
        dx, dy = dx + x + 2, dy + y + 2
        view = view[y + 2:y + h - 2, x + 2:x + w - 2]
    keep = np.zeros_like(contrast)
    if inside:
        first = min(inside, key=lambda i: stats[i][0])
        rest = np.isin(labels, [i for i in inside if i != first])
        if rest.any():
            x, _, w, h, area = stats[first]
            if is_marker(x + dx - pad, w, h, area, np.median(view[labels == first], axis=0),
                         np.median(view[rest], axis=0), part["h"]):
                inside.remove(first)
        keep[np.isin(labels, inside)] = 1
    if not keep.any():  # 글자를 가려내지 못하면 상자 가운데의 대비 픽셀을 지운다
        keep[pad:height - pad, pad:width - pad] = contrast[pad:height - pad, pad:width - pad]
    if not keep.any():
        return None
    ys, xs = np.nonzero(keep)
    ink = (keep == 1) & (distance > distance[keep == 1].max() * 0.6)
    grow = max(2, round(part["h"] / 14))
    mask = cv2.dilate(keep, np.ones((3, 3), np.uint8), iterations=grow)
    # 글자 가장자리의 옅은 번짐도 지운다. 테두리 같은 진한 그림(contrast)은 건드리지 않는다
    near = cv2.dilate(keep, np.ones((3, 3), np.uint8), iterations=grow + 3)
    if not (dx or dy or (near & contrast & (1 - keep)).any()):  # 배지·테두리가 가까우면 바깥색이 번진다
        mask |= near & (distance > 8).astype(np.uint8)
    pixels = view.copy()
    rest = view[mask == 0].astype(int)
    color = np.median(rest, axis=0) if len(rest) else None
    if color is not None and (np.abs(rest - color).sum(axis=1) < 12).mean() > 0.9:
        # 평평한 바탕은 바탕색으로 칠한다. 주변에서 끌어와 채우면 압축 번짐 색이 섞여 얼룩이 된다
        filled = pixels.copy()
        filled[mask == 1] = color
    else:
        filled = cv2.inpaint(pixels, mask, 3, cv2.INPAINT_TELEA)
    canvas[top + dy:top + dy + height, left + dx:left + dx + width] = filled
    return {"crop": (left, top, right, bottom), "origin": left + dx, "pixels": pixels, "ink": ink,
            "x0": left + dx + int(xs.min()), "x1": left + dx + int(xs.max()) + 1,
            "y0": top + dy + int(ys.min()), "y1": top + dy + int(ys.max()) + 1}


def accents(text, found):
    """한 줄 안에서 색이 다른 부분(제목의 강조어, 초록색 숫자 등)을 찾는다."""
    import numpy as np

    left = found["origin"]
    weights = [1 if ord(c) > 0x2E7F else 0.55 for c in text]
    step = (found["x1"] - found["x0"]) / (sum(weights) or 1)
    colors, x = [], found["x0"] - left
    for weight in weights:
        a, b = int(x + weight * step * 0.15), int(x + weight * step * 0.85) + 1
        ink = found["ink"][:, a:b]
        colors.append(np.median(found["pixels"][:, a:b][ink], axis=0) if ink.any() else None)
        x += weight * step
    known = [c for c in colors if c is not None]
    if not known:
        return None, []
    # 가장 많은 글자와 비슷한 색을 기본색으로 본다
    base = max(known, key=lambda c: sum(w for o, w in zip(colors, weights) if o is not None and np.abs(o - c).sum() < 90))
    runs, run, color = [], "", None
    for char, c in zip(text + "\0", colors + [None]):
        different = c is not None and np.abs(c - base).sum() >= 110
        if run and (not different or np.abs(c - color).sum() >= 110):
            runs.append((run, color))
            run = ""
        if different:
            color = c if not run else color
            run += char
    return base, runs


def rgb(color):
    return "rgb({}, {}, {})".format(*(int(v) for v in color))


def render_info(image, lines, source, target, terms):
    """번역할 줄의 글자를 지운 조각 그림과, 번역문을 놓을 위치·색을 만든다."""
    import numpy as np
    from PIL import Image

    canvas = np.array(image)
    erased = []
    for i, line in enumerate(lines):
        report(80 + 19 * i // len(lines), "글자를 지우고 다시 쓰는 중…")
        if line["translated"] == line["text"]:
            continue
        line["found"] = [erase(canvas, part) for part in line["parts"]]
        erased.append(line)
    height, width = canvas.shape[:2]
    for line in erased:
        boxes = []
        for part, found in zip(line["parts"], line.pop("found")):
            if found is None:
                continue
            left, top, right, bottom = found["crop"]
            png = io.BytesIO()
            Image.fromarray(canvas[top:bottom, left:right]).save(png, "PNG")
            ink = found["pixels"][found["ink"]]
            boxes.append({
                "patch": "data:image/png;base64," + base64.b64encode(png.getvalue()).decode(),
                "px": left, "py": top,
                "x": found["x0"], "y": (found["y0"] + found["y1"]) / 2,
                "w": max(found["x1"], part["x"] + part["w"] - part["h"] * 0.1) - found["x0"],
                "size": min(part["h"] * 0.85, (found["y1"] - found["y0"]) * 1.1),
                "mid": (found["x0"] + found["x1"]) / 2,
                "fg": rgb(np.median(ink if len(ink) else found["pixels"].reshape(-1, 3), axis=0)),
            })
            if len(line["parts"]) == 1:
                base, runs = accents(line["text"], found)
                marks = []
                for word, color in runs:
                    shown = lookup(word, terms) or (word if not needs_translation(word, source) else None)
                    if shown is None and len(word) > 1:
                        try:
                            shown = translate(word, source, target)
                        except Exception:  # 강조색만 빠지고 번역은 그대로 보인다
                            shown = None
                    if shown and shown != line["translated"] and shown in line["translated"]:
                        marks.append([shown, rgb(color)])
                if marks:
                    line["marks"] = marks
                    boxes[-1]["fg"] = rgb(base)
        line["boxes"] = boxes


def continues(a, b):
    """b 가 a 에서 줄바꿈된 같은 문장인지 본다 (일본어·중국어)."""
    h = max(a["h"], b["h"])
    gap = b["y"] - a["y"] - a["h"]
    aligned = abs(a["x"] - b["x"]) < h * 0.8 or abs(a["x"] + a["w"] / 2 - b["x"] - b["w"] / 2) < h * 0.8
    return (abs(a["h"] - b["h"]) < h * 0.13 and -0.4 * h < gap < 0.45 * h and aligned
            and len(a["text"]) >= 9 and a["w"] >= b["w"] * 0.85 and not a["text"].endswith(("。", "！", "？"))
            and not re.match(r".{0,2}[：:]|[※・]", b["text"])
            and not any(re.search(r"[×✕]\s*\d", t) for t in (a["text"], b["text"]))  # 색·개수 표는 문장이 아니다
            and all(re.search(r"[぀-ヿ一-鿿]", t) for t in (a["text"], b["text"])))


def paragraphs(lines, source):
    """줄바꿈된 문장은 하나로 합쳐 번역해야 뜻이 맞는다. parts 는 원래 줄의 위치."""
    groups = []
    for line in sorted(lines, key=lambda l: l["y"]):
        for group in groups:
            if source in ("ja", "zh-CN", "zh-TW") and continues(group[-1], line):
                group.append(line)
                break
        else:
            groups.append([line])
    return [{"text": "".join(l["text"] for l in g), "parts": g} for g in groups]


def needs_translation(text, source):
    """숫자, 주소, 기호뿐인 줄은 원본 그대로 둔다."""
    if source in ("ja", "zh-CN", "zh-TW", "ko"):
        return any(c.isalpha() and ord(c) >= 0x1100 for c in text)
    return any(c.isalpha() for c in text) and "://" not in text


def apply_terms(text, terms):
    """문장 속 용어를 용어집의 번역으로 먼저 바꾼다. 긴 용어가 우선."""
    for term in sorted(terms, key=len, reverse=True):
        if len(term) < 2 or term not in text:  # 한 글자 용어는 줄 전체가 같을 때만 쓴다
            continue
        pattern = re.escape(term)
        if re.fullmatch(r"[ァ-ヺー]+", term):  # 'マス'가 'マスター' 속에서 바뀌지 않게
            pattern = rf"(?<![ァ-ヺー]){pattern}(?![ァ-ヺー])"
        if re.match(r"[A-Za-z]", term):
            pattern = "(?<![A-Za-z])" + pattern
        if re.search(r"[A-Za-z]$", term):
            pattern += "(?![A-Za-z])"
        text = re.sub(pattern, lambda _: terms[term], text)
    return text


# 게임 화면의 히라가나 말투는 번역기가 자주 틀려서, 뜻이 같은 한자 표기로 바꿔 보낸다
JA_PLAIN = {"たがいちがい": "交互", "ならべる": "並べる", "ちがう": "違う", "まわり": "周り", "のこり": "残り",
            "かわりに": "代わりに", "実る": "結実する"}


def lookup(text, terms):
    """용어집에서 찾는다. 긴 가타카나 이름은 한두 글자 잘못 읽어도 찾아 준다."""
    if text in terms:
        return terms[text]
    if re.fullmatch(r"[ァ-ヺー]{5,}", text):
        close = difflib.get_close_matches(text, terms, 1, 0.7)
        if close:
            return terms[close[0]]
    # 검수해 둔 긴 문장은 글자를 몇 개 잘못 읽어도 찾는다. 숫자가 다르면 다른 뜻이라 쓰지 않는다
    if len(text) >= 10:
        for close in difflib.get_close_matches(text, [t for t in terms if len(t) >= 10], 3, 0.85):
            # 길이가 많이 다르면 제목의 일부처럼 다른 글이다
            if abs(len(close) - len(text)) <= max(1, len(text) * 0.08) and re.findall(r"\d+", close) == re.findall(r"\d+", text):
                return terms[close]
    return None


def translate(text, source, target):
    # shortcut: 키 없는 비공식 구글 번역. 막히거나 제한되면 정식 번역 API 로 교체.
    body = urllib.parse.urlencode({"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text}).encode()
    for wait in (2, 5, None):
        try:
            with urllib.request.urlopen("https://translate.googleapis.com/translate_a/single", body, timeout=15) as res:
                return "".join(part[0] for part in json.load(res)[0] if part[0])
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)


def chunks(pairs, limit=1500):
    """요청 수를 줄이려고 여러 줄을 한 번에 보낼 묶음으로 나눈다."""
    group, size = [], 0
    for pair in pairs:
        if group and size + len(pair[1]) > limit:
            yield group
            group, size = [], 0
        group.append(pair)
        size += len(pair[1]) + 1
    if group:
        yield group


def translate_lines(texts, source, target):
    out = translate("\n".join(texts), source, target).split("\n")
    if len(out) != len(texts):  # 줄 수가 달라지면 짝이 어긋나므로 한 줄씩 보낸다
        return [translate(t, source, target) for t in texts]
    # 묶어서 보내면 몇 줄은 일본어 그대로 돌아올 때가 있다. 그런 줄만 따로 다시 보낸다
    if target != "ja":
        out = [translate(t, source, target) if re.search("[ぁ-ゖァ-ヺ]", o) else o for t, o in zip(texts, out)]
    return [line.strip() for line in out]


def read_json(path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text("utf-8-sig"))
    except ValueError:  # 손상되었거나 다른 인코딩. 원본을 남겨 두고 새로 시작한다
        backup = path.with_suffix(".broken")
        path.replace(backup)
        print(f"용어 파일을 읽을 수 없어 {backup} 로 옮겼습니다.")
        return {}


def load_terms(target):
    """함께 배포한 게임 용어에 사용자가 고친 것을 덮어쓴다."""
    return {**read_json(HERE / "terms.json").get(target, {}), **read_json(GLOSSARY).get(target, {})}


def process(data, source, target):
    found, image = ocr(data, source)
    lines = paragraphs(found, source)
    saved = load_terms(target)
    found_terms = {l["text"]: lookup(l["text"], saved) for l in lines}
    todo = {t for t, known in found_terms.items() if known is None and needs_translation(t, source)}
    done, waiting, errors, failed = {}, [], [], 0
    for text in todo:
        prepared = text.replace("\n", " ")
        if source == "ja":
            for spoken, plain in JA_PLAIN.items():
                prepared = prepared.replace(spoken, plain)
        prepared = apply_terms(prepared, saved)
        if source in ("ja", "zh-CN", "zh-TW") and not re.search(r"[぀-ヿ一-鿿]", prepared):
            done[text] = prepared  # 용어집만으로 다 번역됨
        else:
            waiting.append((text, prepared))
    groups = list(chunks(waiting))
    for i, chunk in enumerate(groups):
        report(65 + 15 * i // len(groups), "번역하는 중…", 65 + 15 * (i + 1) // len(groups))
        try:
            done.update(zip([t for t, _ in chunk], translate_lines([p for _, p in chunk], source, target)))
        except Exception as e:  # 한 묶음이 실패해도 나머지는 보여주고, 화면에 실패 수를 알린다
            failed += len(chunk)
            errors.append("번역 요청이 잠시 제한되었습니다. 1분 뒤 번역을 다시 눌러 주세요"
                          if getattr(e, "code", None) == 429 else f"{type(e).__name__}: {e}")

    for line in lines:
        known = found_terms[line["text"]]
        line["translated"] = known if known is not None else done.get(line["text"], line["text"])
    render_info(image, lines, source, target, saved)
    for line in lines:
        del line["parts"]
    return {"lines": lines, "failed": failed, "error": errors[0] if errors else ""}


def remember(target, source_text, translated):
    with lock:
        glossary = read_json(GLOSSARY)
        glossary.setdefault(target, {})[source_text] = translated
        GLOSSARY.parent.mkdir(parents=True, exist_ok=True)
        tmp = GLOSSARY.with_suffix(".tmp")
        tmp.write_text(json.dumps(glossary, ensure_ascii=False, indent=2), "utf-8")
        tmp.replace(GLOSSARY)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        global idle
        if self.headers.get("Host") in HOSTS and self.path in ("/", "/ping"):
            idle = 0
            if self.path == "/ping":
                return self.reply(200, progress)
        if self.headers.get("Host") in HOSTS and self.path == "/":
            return self.reply(200, (HERE / "index.html").read_bytes(), "text/html")
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        kind = self.headers.get("Content-Type", "")
        # 다른 웹사이트가 이 로컬 서버를 호출하지 못하게 Host 와 Content-Type 을 확인한다
        expected = {"/translate": "application/octet-stream", "/glossary": "application/json"}
        if self.headers.get("Host") not in HOSTS or expected.get(url.path) != kind:
            return self.reply(403, {"error": "forbidden"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_BYTES:
                raise ValueError("이미지는 30MB 이하만 가능합니다")
            data = self.rfile.read(size)
            global idle
            idle = 0
            if url.path == "/glossary":
                item = json.loads(data)
                if item["target"] not in TARGETS:
                    raise ValueError("지원하지 않는 언어")
                remember(item["target"], str(item["text"]), str(item["translated"]))
                return self.reply(200, {})
            q = dict(urllib.parse.parse_qsl(url.query))
            if q.get("source") not in SOURCES or q.get("target") not in TARGETS:
                raise ValueError("지원하지 않는 언어")
            try:
                result = process(data, q["source"], q["target"])
            finally:
                report()  # 다음 번역이 이전의 99%에서 시작하지 않게
            self.reply(200, result)
        except Exception as e:
            self.reply(400, {"error": str(e)})


class Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"  # 윈도우에서 두 번 실행해도 포트가 겹치지 않게


def check():
    global GLOSSARY
    import tempfile

    from PIL import Image, ImageDraw, ImageFont

    assert [len(g) for g in chunks([("", "a" * 700)] * 5)] == [2, 2, 1]
    assert needs_translation("夢幻", "ja") and needs_translation("2コイン", "ja")
    assert not needs_translation("Lv.3", "ja") and not needs_translation("450〜540", "ja")
    assert needs_translation("Hello", "en") and not needs_translation("12", "en")
    assert newer("v1.0.10", "1.0.9") and not newer("v1.0.9", "1.0.9")
    assert apply_terms("夢幻の王様作物", {"夢幻": "몽환", "王様作物": "왕 작물"}) == "몽환の왕 작물"
    assert apply_terms("マスター 4マス", {"マス": "칸"}) == "マスター 4칸"
    assert apply_terms("人形", {"形": "형태"}) == "人形"
    assert apply_terms("Water or ice", {"or": "또는", "at": "에"}) == "Water 또는 ice"
    row = lambda text, y, h=20: {"text": text, "x": 10, "y": y, "w": 200, "h": h}
    merged = paragraphs([row("同じ作物をならべると大きな", 0), row("作物、ちがう作物をたがいち", 24)], "ja")
    assert len(merged) == 1 and len(merged[0]["parts"]) == 2
    assert len(paragraphs([row("大きな・変わった作物の見本", 0, 28), row("作物、ちがう作物をたがいち", 30)], "ja")) == 2
    assert fix_misreads("ゲ一ムのレべル フ0スト") == "ゲームのレベル フロスト" and fix_misreads("一度に") == "一度に"
    names = {"ネビュラパープル": "네뷸라 퍼플", "フロスト": "프로스트"}
    assert lookup("ネビラパーブル", names) == "네뷸라 퍼플" and lookup("ブルーベリー", names) is None
    sentence = {"グレンマートで1日20こまで": "하루 20개"}
    assert lookup("グレンマートで1日20ニまで", sentence) == "하루 20개"
    assert lookup("グレンマートで1日30こまで", sentence) is None
    import numpy as np
    label = np.full((30, 140, 3), 250, np.uint8)
    label[8:22, 10:60] = label[8:22, 80:130] = 0  # 이름표, 빈틈, 가격
    left, price = split_price(label, {"text": "赤×4 225", "x": 0, "y": 0, "w": 139, "h": 29})
    assert left["text"] == "赤×4" and price["text"] == "225" and left["w"] == 60 and price["x"] == 80
    narrow = np.full((30, 90, 3), 250, np.uint8)
    narrow[8:22, 6:42] = narrow[8:22, 50:84] = 0  # 상자가 좁아 왼쪽 여백도 가격 앞 범위에 든다
    assert split_price(narrow, {"text": "夢幻150", "x": 0, "y": 0, "w": 89, "h": 29})[0]["w"] == 42
    assert lookup("キンディーク", {"キャンディーピンク": "캔디 핑크"}) == "캔디 핑크"
    global translate
    real, translate = translate, lambda text, *_: "가\nトマト" if "\n" in text else "토마토"
    assert translate_lines(["a", "トマト"], "ja", "ko") == ["가", "토마토"]
    translate = real
    assert lookup("レインボーの王様作物", {"レインボーの王様作物一覧": "목록"}) is None
    with tempfile.TemporaryDirectory() as d:
        GLOSSARY = Path(d) / "sub" / "g.json"
        remember("ko", "夢幻", "내 번역")
        assert load_terms("ko")["夢幻"] == "내 번역"
    # 글자 인식 모델이 실제로 동작하는지 확인 (빌드할 때 모델도 이때 받아진다)
    image = Image.new("RGB", (640, 160), "white")
    ImageDraw.Draw(image).text((40, 40), "HELLO 123", fill="black", font=ImageFont.load_default(size=72))
    png = io.BytesIO()
    image.save(png, "PNG")
    assert "HELLO" in " ".join(l["text"] for l in ocr(png.getvalue(), "en")[0])
    # 글자만 지워지고 테두리는 남는지 확인
    badge = Image.new("RGB", (200, 80), "white")
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle((20, 15, 180, 65), 25, fill=(150, 90, 220))
    draw.rectangle((70, 30, 130, 50), fill="white")
    import numpy as np
    pixels = np.array(badge)
    erase(pixels, {"x": 60, "y": 25, "w": 80, "h": 30})
    assert abs(int(pixels[40, 100][0]) - 150) < 20 and tuple(pixels[5, 5]) == (255, 255, 255)
    pixels = np.array(badge)
    erase(pixels, {"x": 20, "y": 14, "w": 160, "h": 52})  # 상자가 배지보다 커도 배지는 남는다
    assert abs(int(pixels[40, 100][0]) - 150) < 20 and abs(int(pixels[20, 100][0]) - 150) < 20
    # 그라데이션 배지가 상자보다 낮아도 흰 글자만 지운다
    ramp = np.tile(np.linspace(150, 250, 60)[None, :, None], (26, 1, 3)).astype(np.uint8)
    ramp[..., 1] = 110
    pixels = np.full((60, 100, 3), 250, np.uint8)
    pixels[17:43, 20:80] = ramp
    pixels[24:36, 35:45] = 255
    erase(pixels, {"x": 24, "y": 15, "w": 52, "h": 29})
    assert pixels[30, 40][1] < 150 and tuple(pixels[30, 10]) == (250, 250, 250) and pixels[30, 75][1] < 150
    pixels = np.full((60, 200, 3), (250, 246, 230), np.uint8)  # 배지 안에 배지가 겹쳐도 오류 없이 지운다
    pixels[6:54, 8:192], pixels[11:49, 22:178] = (60, 90, 200), (240, 200, 60)
    pixels[13:47, 28:63], pixels[13:47, 69:156] = (60, 90, 200), (250, 246, 230)  # 안팎 배지의 구멍
    erase(pixels, {"x": 8, "y": 6, "w": 184, "h": 48})
    assert "HELLO" in " ".join(l["text"] for l in ocr(png.getvalue(), "ko")[0])  # 한국어 모델도 받아지게
    print("OK")


def running():
    try:
        with urllib.request.urlopen(URL, timeout=2) as res:
            return "<title>이미지 번역기</title>".encode() in res.read()
    except OSError:
        return False


def main():
    if sys.stdout is None:  # 창 없이 실행하면 출력할 곳이 없다. 문제를 찾을 수 있게 파일에 남긴다
        GLOSSARY.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(GLOSSARY.parent / "log.txt", "w", encoding="utf-8", buffering=1)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    if "--check" in sys.argv:
        try:
            return check()
        except Exception:  # 그냥 두면 창 없는 exe 는 오류 창을 띄우고 멈춰 있는다
            traceback.print_exc()
            sys.exit(1)
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError as e:
        if running():  # 이미 실행 중이면 그 화면만 연다
            webbrowser.open(URL)
        else:
            alert(f"{PORT}번 포트를 사용할 수 없어 시작하지 못했습니다: {e}")
        return
    update(server.server_close)  # 실행 중인 다른 창이 없을 때만 exe 를 바꾼다
    print(f"이미지 번역기 {version()}  {URL}")
    if "--no-open" not in sys.argv:
        webbrowser.open(URL)
    if "--no-open" not in sys.argv:
        threading.Thread(target=quit_when_closed, args=(server,), daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
