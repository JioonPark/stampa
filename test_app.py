from fastapi.testclient import TestClient

from app import app

c = TestClient(app)


def test_healthz():
    assert c.get("/healthz").text == "ok"


def test_index():
    r = c.get("/")
    assert r.status_code == 200 and "퀼트 스탬프" in r.text


def test_make_stl_and_stp():
    r = c.post("/make", data={"shape": "hexagon", "a": "22", "fmt": "stl"})
    assert r.status_code == 200 and len(r.content) > 1000
    assert 'filename="22_hexagon.stl"' in r.headers["content-disposition"]
    r = c.post("/make", data={"shape": "rectangle", "a": "10", "b": "30", "fmt": "stp"})
    assert r.status_code == 200 and r.content.startswith(b"ISO-10303-21")
    r = c.post("/make", data={"shape": "hexagon", "a": "22", "fmt": "stl", "logo": "1"})
    assert r.status_code == 200 and 'filename="22_hexagon_logo.stl"' in r.headers["content-disposition"]


def test_rejects_bad_input():
    for data in ({"shape": "circle", "a": "22"},
                 {"shape": "hexagon", "a": "0"},
                 {"shape": "hexagon", "a": "9999"},
                 {"shape": "rectangle", "a": "10"},
                 {"shape": "hexagon", "a": "22", "fmt": "obj"}):
        assert c.post("/make", data=data).status_code == 400, data


def test_square_80_ribs_reach_seam():
    import cadquery as cq
    from stamp_gen import build

    def ridge_area(s):  # z=1 단면 = 선 돌출부(높이 0~2)만
        return cq.Workplane().add(s).section(1.0).val().Area()

    # 80 이상: 변당 보조선 3개가 완성선~시접선 7mm 틈을 채움 (첨부 square80 기준)
    # 79: 중앙 2mm 눈금 1개뿐 → 차이는 대략 12개*6.3*0.7 - 4개*1.65*0.7
    d = ridge_area(build("square", 80)) - ridge_area(build("square", 79))
    lines = 4 * 0.7 * 2  # 변 1mm 증가 → 둘레 4mm, 완성선+시접선
    assert abs(d - lines - (12 * 6.3 - 4 * 1.65) * 0.7) < 0.5, d
    assert ridge_area(build("rectangle", 80, 30)) > ridge_area(build("rectangle", 79, 30)) + 40


def test_basic_auth(monkeypatch):
    import base64
    import app as m
    monkeypatch.setattr(m, "PASSWORD", "pw!@")
    assert c.get("/").status_code == 401
    bad = base64.b64encode(b"x:nope").decode()
    assert c.get("/", headers={"Authorization": f"Basic {bad}"}).status_code == 401
    ok = base64.b64encode("아무나:pw!@".encode()).decode()
    assert c.get("/", headers={"Authorization": f"Basic {ok}"}).status_code == 200
