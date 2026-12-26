"""
퀼트 스탬프 생성기 - 웹 화면 + 생성 API (FastAPI)
실행: python app.py  ->  브라우저에서 http://localhost:8765 자동으로 열림
"""
import base64
import os
import secrets
import tempfile
import threading
import traceback
import webbrowser
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response

import stamp_gen as g

PORT = int(os.environ.get("PORT", 8765))
HOST = os.environ.get("HOST", "127.0.0.1")
OPEN_BROWSER = "PORT" not in os.environ   # 로컬 실행 시에만 브라우저 자동 실행
LOCK = threading.Lock()                   # CadQuery(OCCT)는 동시 실행에 안전하지 않음
INDEX = Path(__file__).with_name("static") / "index.html"
SHAPES = {"triangle", "square", "pentagon", "hexagon", "heptagon", "octagon",
          "rectangle", "right_triangle", "right_isosceles", "twisted_hexagon",
          "apple_core"}
TWO_DIM = {"rectangle", "right_triangle"}
MAX_MM = 500.0   # 과도한 입력으로 연산이 폭주하지 않도록 상한
PASSWORD = os.environ.get("APP_PASSWORD", "")   # 비어 있으면(로컬 실행) 인증 생략
if "PORT" in os.environ and not PASSWORD:        # 운영(Cloud Run)에서 비밀번호 누락 시 공개 노출 대신 기동 실패
    raise SystemExit("APP_PASSWORD 환경변수가 필요합니다")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def basic_auth(request: Request, call_next):
    """HTTP Basic Auth: 아이디는 아무거나, 비밀번호만 APP_PASSWORD 와 비교"""
    if PASSWORD:
        pw = ""
        scheme, _, cred = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() == "basic":
            try:
                pw = base64.b64decode(cred).decode().partition(":")[2]
            except ValueError:
                pass
        if not secrets.compare_digest(pw.encode(), PASSWORD.encode()):
            return PlainTextResponse("비밀번호가 필요합니다", status_code=401,
                                     headers={"WWW-Authenticate": 'Basic realm="stampa", charset="UTF-8"'})
    return await call_next(request)


def bad(msg):
    return PlainTextResponse(f"생성 실패: {msg}", status_code=400)


@app.get("/")
def index():
    return FileResponse(INDEX)


@app.get("/healthz")
def healthz():
    return PlainTextResponse("ok")


# async 가 아닌 def: 무거운 CadQuery 연산을 스레드풀에서 실행
@app.post("/make")
def make(shape: str = Form(...), a: float = Form(...),
         b: float | None = Form(None), fmt: str = Form("stp"),
         logo: str = Form(""), side: str = Form(""), count: int = Form(1)):
    if shape not in SHAPES:
        return bad(f"지원하지 않는 형태: {shape}")
    if fmt not in ("stp", "stl"):
        return bad(f"지원하지 않는 형식: {fmt}")
    if shape not in TWO_DIM:
        b = None
    elif b is None:
        return bad("두 번째 치수(b)가 필요합니다")
    for v in (a, b):
        if v is not None and not 0 < v <= MAX_MM:
            return bad(f"치수는 0 초과 {MAX_MM:g}mm 이하여야 합니다: {v:g}")
    if count != 1 and count not in g.MULTI.get(shape, ()):
        return bad(f"{shape} 는 {count}칸 붙이기를 지원하지 않습니다")

    a, b = g.ordered(shape, a, b)
    logo, side = logo == "1", side == "1"   # side: 숫자를 찍는 면 대신 옆면에 돌출
    name = f"{g.size_label(a, b)}_{shape}{f'_x{count}' if count > 1 else ''}{'_side' if side else ''}{'_logo' if logo else ''}.{fmt}"
    try:
        with LOCK:
            solid = g.build(shape, a, b, logo, count, label=g.size_label(a, b) if side else None)
            solid, mark, k_logo, k_size = g.add_mark(solid, shape, a, b, count, number=not side)
            fd, path = tempfile.mkstemp(suffix="." + fmt)
            os.close(fd)
            try:
                tris = g.export(solid, mark, path, "STL" if fmt == "stl" else "STEP")
                data = Path(path).read_bytes()
            finally:
                os.remove(path)
    except Exception as e:
        traceback.print_exc()
        return bad(e)
    print("생성:", name, flush=True)
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "X-Mark-Scale": f"{k_logo:.2f}",      # "Stampa." 로고 배율 (0 = 자리가 좁아 생략)
                             "X-Size-Scale": f"{1 if side else k_size:.2f}",   # 사이즈 숫자 배율 (0 = 생략, 측면 숫자는 1)
                             "X-Mark-Triangles": str(tris)})       # STL 끝부분의 글자 삼각형 수 (미리보기 색 구분)


if __name__ == "__main__":
    import uvicorn
    if OPEN_BROWSER:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    uvicorn.run(app, host=HOST, port=PORT)
