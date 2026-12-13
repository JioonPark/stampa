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
