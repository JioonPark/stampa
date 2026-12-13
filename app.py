"""
퀼트 스탬프 생성기 - 로컬 웹 화면
실행: python app.py  ->  브라우저에서 http://localhost:8765 자동으로 열림
"""
import os
import tempfile
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import cadquery as cq

import stamp_gen as g

PORT = int(os.environ.get("PORT", 8765))
HOST = os.environ.get("HOST", "127.0.0.1")
OPEN_BROWSER = "PORT" not in os.environ   # 로컬 실행 시에만 브라우저 자동 실행
LOCK = threading.Lock()

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><title>퀼트 스탬프 생성기</title>
<style>
body{font-family:Pretendard,"Malgun Gothic",sans-serif;max-width:420px;margin:60px auto;color:#222}
h1{font-size:22px;margin-bottom:24px}
label{display:block;font-size:14px;margin:16px 0 6px}
select,input{width:100%;box-sizing:border-box;padding:10px;font-size:16px;border:1px solid #bbb;border-radius:6px}
button{margin-top:24px;width:100%;padding:12px;font-size:16px;background:#2457c5;color:#fff;border:0;border-radius:6px;cursor:pointer}
button:disabled{background:#8aa3d8}
.chk{display:flex;align-items:center;gap:8px;margin-top:16px}.chk input{width:auto}
#msg{margin-top:16px;font-size:14px;color:#b3261e;white-space:pre-wrap}
</style></head><body>
<h1>퀼트 스탬프 생성기</h1>
<form id="f">
<label>형태</label>
<select name="shape" id="shape">
<option value="triangle">정삼각형</option>
<option value="square">정사각형</option>
<option value="pentagon">정오각형</option>
<option value="hexagon" selected>정육각형</option>
<option value="heptagon">정칠각형</option>
<option value="octagon">정팔각형</option>
<option value="rectangle">직사각형</option>
<option value="right_triangle">직각삼각형</option>
<option value="right_isosceles">직각이등변삼각형</option>
</select>
<label id="la">한 변 길이 (mm)</label>
<input name="a" type="number" step="0.1" min="1" required value="22">
<div id="bwrap" style="display:none">
<label id="lb">세로 (mm)</label>
<input name="b" type="number" step="0.1" min="1">
</div>
<label>파일 형식</label>
<select name="fmt"><option value="stp">STP</option><option value="stl">STL</option></select>
<label class="chk"><input type="checkbox" name="logo" value="1"> 로고 홈 넣기 (숫자 맞은편 면)</label>
<button id="btn" type="submit">생성 후 다운로드</button>
<div id="msg"></div>
</form>
<script>
const sh=document.getElementById('shape'),bw=document.getElementById('bwrap'),
la=document.getElementById('la'),lb=document.getElementById('lb'),b=document.querySelector('[name=b]');
function upd(){const v=sh.value;
 if(v==='rectangle'){la.textContent='가로 (mm)';lb.textContent='세로 (mm)';bw.style.display='';b.required=true}
 else if(v==='right_triangle'){la.textContent='밑변 (mm)';lb.textContent='높이 (mm)';bw.style.display='';b.required=true}
 else if(v==='right_isosceles'){la.textContent='빗변이 아닌 변의 길이 (mm)';bw.style.display='none';b.required=false}
 else{la.textContent='한 변 길이 (mm)';bw.style.display='none';b.required=false}}
sh.onchange=upd;upd();
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
 const btn=document.getElementById('btn'),msg=document.getElementById('msg');
 btn.disabled=true;btn.textContent='생성 중...';msg.textContent='';
 try{const r=await fetch('/make',{method:'POST',body:new URLSearchParams(new FormData(e.target))});
  if(!r.ok){msg.textContent=await r.text();return}
  const cd=r.headers.get('Content-Disposition')||'';const name=(cd.match(/filename="(.+)"/)||[])[1]||'stamp';
  const u=URL.createObjectURL(await r.blob());const a=document.createElement('a');
  a.href=u;a.download=name;a.click();URL.revokeObjectURL(u);
 }catch(err){msg.textContent=String(err)}
 finally{btn.disabled=false;btn.textContent='생성 후 다운로드'}};
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype, extra=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/healthz":
            return self._send(200, "ok", "text/plain; charset=utf-8")
        self._send(200, PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/make":
            return self._send(404, "not found", "text/plain; charset=utf-8")
        q = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        try:
            shape = q["shape"][0]
            a = float(q["a"][0])
            b = float(q["b"][0]) if shape in ("rectangle", "right_triangle") else None
            fmt = q.get("fmt", ["stp"])[0]
            label = g.fmt(a) if b is None else f"{g.fmt(a)}X{g.fmt(b)}"
            logo = q.get("logo", [""])[0] == "1"
            name = f"{label}_{shape}{'_logo' if logo else ''}.{fmt}"
            with LOCK:
                solid = g.build(shape, a, b, label, logo)
                fd, path = tempfile.mkstemp(suffix="." + fmt)
                os.close(fd)
                wp = cq.Workplane().add(solid)
                if fmt == "stl":
                    cq.exporters.export(wp, path, exportType="STL",
                                        tolerance=0.01, angularTolerance=0.1)
                else:
                    cq.exporters.export(wp, path, exportType="STEP")
                with open(path, "rb") as f:
                    data = f.read()
                os.remove(path)
            print("생성:", name)
            self._send(200, data, "application/octet-stream",
                       {"Content-Disposition": f'attachment; filename="{name}"'})
        except Exception as e:
            traceback.print_exc()
            self._send(400, f"생성 실패: {e}", "text/plain; charset=utf-8")


if __name__ == "__main__":
    url = f"http://localhost:{PORT}"
    srv = ThreadingHTTPServer((HOST, PORT), H)
    print(f"실행 중: {HOST}:{PORT}  (종료: Ctrl+C)", flush=True)
    if OPEN_BROWSER:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
