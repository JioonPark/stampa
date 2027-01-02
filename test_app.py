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
                 {"shape": "hexagon", "a": "22", "fmt": "obj"},
                 {"shape": "square", "a": "20", "count": "3"},       # 정사각형은 2 또는 4칸만
                 {"shape": "rectangle", "a": "10", "b": "30", "count": "5"},
                 {"shape": "hexagon", "a": "22", "count": "2"}):
        assert c.post("/make", data=data).status_code == 400, data


def test_square_80_ribs_reach_seam():
    import cadquery as cq
    from stamp_gen import build

    def ridge_area(s):  # z=1 단면 = 선 돌출부(높이 0~2)만
        return cq.Workplane().add(s).section(1.0).val().Area()

    # 80 이상: 변당 보조선 3개가 완성선~시접선 7mm 틈을 채움 (첨부 square80 기준)
    # 79: 중앙 2.5mm 눈금 1개뿐 → 차이는 대략 12개*6.3*0.7 - 4개*2.15*0.7
    d = ridge_area(build("square", 80)) - ridge_area(build("square", 79))
    lines = 4 * 0.7 * 2  # 변 1mm 증가 → 둘레 4mm, 완성선+시접선
    assert abs(d - lines - (12 * 6.3 - 4 * 2.15) * 0.7) < 0.5, d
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


def test_multiple():
    import cadquery as cq
    from stamp_gen import build

    def holes(s, z):  # 단면의 구멍(안쪽 와이어) 수
        return sum(len(f.innerWires()) for f in cq.Workplane().add(s).section(z).val().Faces())

    # 10X30 3칸: 짧은 변(가로) 방향으로 시접선 공유 -> 가로 3*10+2*14 + 시접 14 + 선 0.7 (첨부 3dm과 동일)
    s = build("rectangle", 10, 30, count=3)
    bb = s.BoundingBox()
    assert s.isValid() and abs(bb.ylen - 44.7) < 0.01 and 72.7 <= bb.xlen < 73.5, (bb.xlen, bb.ylen)
    assert holes(s, -12) == 3 and holes(s, -24.9) == 3
    # 칸막이 벽 하단 두께 3: 공유 시접선(x=±12)에서 구멍까지 1.5
    assert s.isInside(cq.Vector(12 + 1.4, 0, -24.9)) and not s.isInside(cq.Vector(12 + 1.6, 0, -24.9))
    # 정사각 4칸은 2x2, 2칸은 1x2
    bb = build("square", 20, count=4).BoundingBox()
    assert abs(bb.xlen - bb.ylen) < 1.0 and 68.7 <= bb.ylen < 69.5
    assert holes(build("square", 20, count=2), -12) == 2
    r = c.post("/make", data={"shape": "rectangle", "a": "10", "b": "40", "count": "2", "fmt": "stl"})
    assert r.status_code == 200 and 'filename="40X10_rectangle_x2.stl"' in r.headers["content-disposition"]


def test_twisted_hexagon():
    import math
    import cadquery as cq
    from stamp_gen import base_polygon, build, normals

    P = base_polygon("twisted_hexagon", 18)
    n = len(P)
    sides = [math.dist(P[i], P[(i + 1) % n]) for i in range(n)]
    assert all(abs(L - 18) < 1e-9 for L in sides)   # for_변형헥사곤.3dm: 6변 모두 18
    s = build("twisted_hexagon", 18)
    bb = s.BoundingBox()
    k = 18 / math.sqrt(2)
    # 시접 7 날카로운 오프셋 + 선 반폭 0.35: 위아래 변은 수평, 좌우 끝 90° 모서리는 7√2
    assert s.isValid() and abs(bb.ylen - 2 * (k + 7.35)) < 0.01, bb.ylen
    assert abs(bb.xlen - 2 * (9 + k + 7.35 * math.sqrt(2))) < 0.01, bb.xlen
    # 6변 모두 중앙 눈금(완성선 바깥 2.5mm), 1/4 지점엔 없음
    for i, (nx, ny) in enumerate(normals(P)):
        (x1, y1), (x2, y2) = P[i], P[(i + 1) % n]
        for f, d, want in ((0.5, 2.4, True), (0.5, 2.6, False), (0.25, 1.5, False)):
            p = cq.Vector(x1 + (x2 - x1) * f + nx * d, y1 + (y2 - y1) * f + ny * d, 1)
            assert s.isInside(p) == want, (i, f, d)
    # 80 이상: 사각형과 같이 변마다 1/4·1/2·3/4 보조선이 시접선까지
    P = base_polygon("twisted_hexagon", 80)
    s = build("twisted_hexagon", 80)
    for i, (nx, ny) in enumerate(normals(P)):
        (x1, y1), (x2, y2) = P[i], P[(i + 1) % n]
        for f in (0.25, 0.5, 0.75):
            p = cq.Vector(x1 + (x2 - x1) * f + nx * 6.5, y1 + (y2 - y1) * f + ny * 6.5, 1)
            assert s.isInside(p), (i, f)
    r = c.post("/make", data={"shape": "twisted_hexagon", "a": "18", "fmt": "stl"})
    assert r.status_code == 200 and 'filename="18_twisted_hexagon.stl"' in r.headers["content-disposition"]


def test_apple_core():
    import cadquery as cq
    from stamp_gen import build

    R = 25
    s = build("apple_core", 50)
    bb = s.BoundingBox()
    # 스풀/50.stl 과 같은 외곽: 긴 쪽 50+14+0.7, 짧은 쪽 56.144
    assert s.isValid() and abs(bb.xlen - 64.7) < 0.01 and abs(bb.ylen - 56.144) < 0.01, (bb.xlen, bb.ylen)
    # 4개 원호 중앙 눈금 (볼록 ±X, 오목 ±Y)
    k = 50 / 2 ** 0.5   # 오목 원 중심 거리
    for (mx, my), (nx, ny) in (((R, 0), (1, 0)), ((-R, 0), (-1, 0)), ((0, k - R), (0, 1)), ((0, R - k), (0, -1))):
        assert s.isInside(cq.Vector(mx + nx * 2.4, my + ny * 2.4, 1))
        assert not s.isInside(cq.Vector(mx + nx * 2.6, my + ny * 2.6, 1))
    # 로고 홈: 오른쪽 볼록면 중앙에서 안쪽 1.5 는 비고, 2.5 는 차 있음
    x = R + (7.35 + 5) / 2   # 몸체 면 중간 높이(z=-12.5)의 바깥 위치
    s2 = build("apple_core", 50, logo=True)
    assert s.isInside(cq.Vector(x - 1.5, 0, -12.5)) and not s2.isInside(cq.Vector(x - 1.5, 0, -12.5))
    assert s2.isInside(cq.Vector(x - 2.5, 0, -12.5))
    assert c.post("/make", data={"shape": "apple_core", "a": "20"}).status_code == 400   # 너무 작으면 오목 원호가 사라짐
    r = c.post("/make", data={"shape": "apple_core", "a": "50", "fmt": "stl"})
    assert r.status_code == 200 and 'filename="50_apple_core.stl"' in r.headers["content-disposition"]


def test_triangle_hole_bottom_cut():
    import cadquery as cq
    from stamp_gen import build

    def bottom_hole(s):   # z=-25 단면의 구멍 꼭짓점
        sec = cq.Workplane().add(s).section(-24.999).val()
        return [(round(v.X, 3), round(v.Y, 3)) for f in sec.Faces() for w in f.innerWires() for v in w.Vertices()]

    # 직각이등변 40 (tri_90degree.3dm): 구멍 바닥 = 완성선+2, 예각은 꼭짓점 R2 원 접선으로 절단 -> 5각형, 대칭
    h = bottom_hole(build("right_isosceles", 40))
    assert sorted(h) == sorted([(28.667, -12.505), (28.667, -15.333), (-15.333, -15.333),
                                (-15.333, 28.667), (-12.505, 28.667)]), h
    # 정삼각형 35 (비교.3dm 정답을 180° 돌린 좌표): 모서리를 꼭짓점 1.5 안쪽에서 절단 -> 6각형, 모서리 벽 두께 3
    s = build("triangle", 35)
    want = [(17.789, -6.604), (14.613, -12.104), (3.175, 18.707), (-3.175, 18.707), (-14.613, -12.104), (-17.789, -6.604)]
    h = bottom_hole(s)
    assert s.isValid() and len(h) == 6 and all(any(abs(x - p) < 0.01 and abs(y - q) < 0.01 for p, q in h) for x, y in want), h
    # 구멍 바닥 = 몸체 바닥 외곽선(시접선-2)을 안쪽으로 3 오프셋 = 시접선-5 (날카로운 모서리)
    from stamp_gen import base_polygon, offset, seam_outline
    T5 = offset(seam_outline("triangle", base_polygon("triangle", 35)), -5)
    assert all(any(abs(x - p) < 0.01 and abs(y - q) < 0.01 for p, q in h) for x, y in T5), (T5, h)
    # 눈금은 표준 2.5mm (완성선 중심에서 바깥쪽)
    r = 35 / (2 * 3 ** 0.5)
    assert s.isInside(cq.Vector(0, -r - 2.4, 1)) and not s.isInside(cq.Vector(0, -r - 2.6, 1))


def test_side_has_no_text():
    from stamp_gen import build
    # 기본: 측면에 숫자 돌출이 없음: 가장 바깥은 시접선 바깥 가장자리(7.35)
    bb = build("square", 22).BoundingBox()
    assert all(abs(v - (22 + 14.7)) < 0.02 for v in (bb.xlen, bb.ylen)), (bb.xlen, bb.ylen)


def test_side_number_option():
    """side=1: 예전처럼 옆면에 0.7 돌출 숫자, 찍는 면에는 로고만"""
    from stamp_gen import add_mark, build
    s = build("square", 22, label="22")
    assert s.isValid() and abs(s.BoundingBox().xlen - (22 + 14.7)) > 0.05   # 왼쪽 면에서 튀어나옴
    body, mark, logo, size = add_mark(s, "square", 22, number=False)
    assert body.isValid() and len(body.Solids()) == 1 and len(mark.Solids()) == 7 and logo == 1 and size is None
    data = {"shape": "hexagon", "a": "22", "fmt": "stp"}
    r = c.post("/make", data={**data, "side": "1"})
    assert r.status_code == 200 and 'filename="22_hexagon_side.stp"' in r.headers["content-disposition"]
    assert r.text.count("MANIFOLD_SOLID_BREP(") == 1 + 7 and r.headers["x-size-scale"] == "1.00"
    r = c.post("/make", data={**data, "side": "1", "logo": "1"})
    assert r.status_code == 200 and 'filename="22_hexagon_side_logo.stp"' in r.headers["content-disposition"]


def test_stampa_mark():
    import cadquery as cq
    from stamp_gen import MARK_GAP, add_mark, build, size_label

    # (형태, a, b, 칸 수, 로고 배율): 1 = 4.2mm 로고, 0.81 = 3.4mm 로고
    for shape, a, b, n, k in (("square", 10, None, 1, 0.81), ("rectangle", 10, 30, 3, 1), ("hexagon", 10, None, 1, 0.81),
                              ("right_isosceles", 10, None, 1, 0.81), ("square", 80, None, 1, 1),
                              ("triangle", 20, None, 1, 0.81), ("apple_core", 50, None, 1, 1)):
        s = build(shape, a, b, count=n)
        body, mark, scale, size = add_mark(s, shape, a, b, n)
        bb = mark.BoundingBox()
        assert scale == k and size == 1, (shape, scale, size)
        assert len(mark.Solids()) == 7 + len(size_label(a, b)), shape
        assert body.isValid() and mark.isValid() and len(body.Solids()) == 1
        assert abs(bb.zmin + 0.4) < 1e-3 and abs(bb.zmax) < 1e-3   # 바닥(z=0)과 같은 높이, 깊이 0.4
        assert abs(s.Volume() - body.Volume() - mark.Volume()) < 0.01 and body.intersect(mark).Volume() < 1e-3
        # 돌출선과의 간격: 실제 형상끼리 측정
        ridge = cq.Workplane().add(s).section(1.0).val()
        label = size_label(a, b)
        apart = [g for i, g in enumerate(mark.Solids()) if "X" not in label or i != 7 + label.index("X")]   # X 는 눈금과 겹쳐도 됨
        assert cq.Compound.makeCompound(apart).moved(cq.Location(cq.Vector(0, 0, 1))).distance(ridge) > MARK_GAP - 0.03, shape
        # 로고(앞 7개)와 숫자는 서로 맞은편
        logo, digits = (cq.Compound.makeCompound(v).Center() for v in (mark.Solids()[:7], mark.Solids()[7:]))
        assert logo.x * digits.x + logo.y * digits.y < 0, shape
    # 작은 로고도 안 들어가면 로고만 생략하고 숫자는 남김
    _, mark, scale, size = add_mark(build("triangle", 10), "triangle", 10)
    assert scale == 0 and size == 1 and len(mark.Solids()) == 2
    # 소수점이 있는 긴 표기는 작은 숫자
    assert add_mark(build("rectangle", 10.25, 12.75), "rectangle", 10.25, 12.75)[3] == 0.71


def test_logo_size_by_side_room():
    """로고 양끝과 시접선 사이가 3mm 이상이면 4.2mm, 아니면 3.4mm (사용자 확정). a 가 큰 로고를 쓰는 가장 작은 정수 크기"""
    from stamp_gen import add_mark, build
    for shape, a in (("square", 16), ("pentagon", 18), ("hexagon", 19), ("octagon", 20), ("twisted_hexagon", 20),
                     ("triangle", 27), ("right_isosceles", 14)):
        assert [add_mark(build(shape, v), shape, v, number=False)[2] for v in (a - 1, a)] == [0.81, 1], shape


def test_glyph_files_match_generator():
    """stampa_logo.json, stampa_digits.json 은 make_glyphs.py 의 출력 그대로"""
    from make_glyphs import digits, logo, outline
    from stamp_gen import DIGITS, MARK
    near = lambda a, b: [[len(c) for c in g] for g in a] == [[len(c) for c in g] for g in b]
    for H, glyphs in MARK.items():
        assert near(glyphs, [outline(g) for g in logo(H)]), H
    for H, glyphs in DIGITS.items():
        assert near(glyphs.values(), [outline(g) for g in digits(H).values()]), H


def test_mark_centered_with_tick_through():
    """로고와 숫자는 완성선~시접선 상하 중앙이고, 변 중앙 눈금이 m 다리 사이와 숫자 사이를 지나감"""
    import cadquery as cq
    from stamp_gen import SEAM, add_mark, build
    group = lambda v: cq.Compound.makeCompound(v).BoundingBox()
    for a in (12, 22, 31.11):
        _, mark, *k = add_mark(build("square", a), "square", a)
        g = mark.Solids()
        S, m, digits = g[0].BoundingBox(), g[3].BoundingBox(), group(g[7:])
        mid = a / 2 + SEAM / 2
        assert k == [0.81 if a < 16 else 1, 1] and abs(S.center.y - mid) < 0.02 and abs(digits.center.y + mid) < 0.02, a
        assert m.xmin < -0.35 and m.xmax > 0.35 and abs(group(g[:7]).center.x) < 0.3   # m 이 눈금 양쪽에 걸침
        x = sorted((b.xmin, b.xmax) for b in (d.BoundingBox() for d in g[7:]))
        assert any(p[1] <= -0.5 and q[0] >= 0.5 and q[0] - p[1] < 1.05 for p, q in zip(x, x[1:])), (a, x)
    # 직각이등변 31.11: 단면 좌표의 미세 오차로 숫자가 7mm 옆으로 밀리던 경우
    _, mark, *_ = add_mark(build("right_isosceles", 31.11), "right_isosceles", 31.11)
    assert abs(group(mark.Solids()[7:]).center.x - (31.11 / 2 - 31.11 / 3)) < 1.5
    # 치수에 X 가 있으면 X 모양은 그대로 두고 가운데를 눈금에 맞춤 (상하 중앙, 원래 크기)
    for shape, a, b, tick, bottom in (("rectangle", 30, 10, 0, 5), ("rectangle", 50, 25, 0, 12.5),
                                      ("right_triangle", 40, 30, 20 - 40 / 3, 10)):
        body, mark, _, k = add_mark(build(shape, a, b), shape, a, b)
        X = mark.Solids()[9].BoundingBox()
        assert body.isValid() and len(body.Solids()) == 1 and k == 1, shape
        assert abs(X.center.x - tick) < 0.05 and abs(X.xlen - 3.8) < 0.01, (shape, X.center.x, X.xlen)
        assert abs(X.center.y + bottom + SEAM / 2) < 0.02, shape
    # 80 이상은 보조선이 시접선까지 이어지므로 X 를 피해 글자 사이로
    _, mark, _, k = add_mark(build("rectangle", 80, 30), "rectangle", 80, 30)
    assert k == 1 and abs(mark.Solids()[9].BoundingBox().center.x) > 0.5
    # 긴 소수 표기도 생략되지 않음
    assert add_mark(build("rectangle", 10.25, 10.25), "rectangle", 10.25, 10.25)[3] == 0.71


def test_size_top_faces_outward():
    """정육각형: 로고는 위(+Y), 숫자는 아래(-Y)이고 둘 다 글자 위쪽이 바깥 -> 7 의 가로획이 -Y 쪽"""
    import cadquery as cq
    from stamp_gen import add_mark, build
    _, mark, _, _ = add_mark(build("hexagon", 17), "hexagon", 17)
    seven, one = sorted(mark.Solids()[7:], key=lambda g: g.Center().x)   # 바깥에서 보면 왼쪽부터 1, 7
    bb = seven.BoundingBox()
    inner = seven.intersect(cq.Solid.makeBox(40, 20, 2, cq.Vector(-20, bb.center.y, -1)))
    assert bb.ymax < 0 and mark.Solids()[0].Center().y > 0
    assert inner.Volume() < 0.45 * seven.Volume() and one.BoundingBox().xlen < bb.xlen


def test_twisted_hexagon_mark_on_top_and_bottom():
    """작은 크기에서도 로고는 윗변, 숫자는 아랫변 (자리가 더 넓은 사선 변으로 가지 않음)"""
    import math
    import cadquery as cq
    from stamp_gen import add_mark, build
    _, mark, scale, size = add_mark(build("twisted_hexagon", 10), "twisted_hexagon", 10)
    k = 10 / math.sqrt(2)   # 윗변 y=k, 아랫변 y=-k
    logo, digits = (cq.Compound.makeCompound(v).BoundingBox() for v in (mark.Solids()[:7], mark.Solids()[7:]))
    assert logo.ymin > k and digits.ymax < -k and scale > 0.8 and size == 1


def test_multi_mark_same_as_single():
    """여러 칸: 1칸짜리와 같은 자리·크기. 정사각형은 로고와 숫자가 맨 위 칸 하나에,
    직사각형은 로고는 맨 위 칸, 숫자는 맨 아래 칸 (양쪽 끝의 바깥 긴 변)"""
    from stamp_gen import add_mark, build
    for shape, a, b, n, dx, dy in (("square", 10, None, 2, -12, 0), ("square", 22, None, 4, -18, 18),
                                   ("square", 5, None, 2, -9.5, 0), ("rectangle", 10, 30, 3, 24, 0),
                                   ("rectangle", 30, 10, 2, 0, 12)):
        _, one, *k1 = add_mark(build(shape, a, b), shape, a, b)
        _, many, *k2 = add_mark(build(shape, a, b, count=n), shape, a, b, n)
        assert k1 == k2 and len(one.Solids()) == len(many.Solids()), (shape, n)
        for i, (g, h) in enumerate(zip(one.Solids(), many.Solids())):
            p, q = g.Center(), h.Center()
            k = -1 if shape == "rectangle" and i >= 7 else 1   # 직사각형 숫자는 반대쪽 끝 칸
            assert abs(q.x - p.x - k * dx) < 0.01 and abs(q.y - p.y - k * dy) < 0.01, (shape, n)


def test_rectangle_input_order_does_not_matter():
    """10,30 과 30,10 은 파일 이름과 형상이 완전히 같음 (긴 변이 앞)"""
    for n in (1, 3):
        r1, r2 = (c.post("/make", data={"shape": "rectangle", "a": a, "b": b, "count": n, "fmt": "stl"})
                  for a, b in ((10, 30), (30, 10)))
        assert r1.status_code == 200 and "30X10_rectangle" in r1.headers["content-disposition"]
        assert r1.headers["content-disposition"] == r2.headers["content-disposition"] and r1.content == r2.content
    # 직각삼각형은 바꾸면 거울상이라 입력 순서 유지
    r = c.post("/make", data={"shape": "right_triangle", "a": 10, "b": 15, "fmt": "stl"})
    assert "10X15_right_triangle" in r.headers["content-disposition"]


def test_mark_export():
    import struct
    import numpy as np
    r = c.post("/make", data={"shape": "hexagon", "a": "22", "fmt": "stp"})
    assert r.headers["x-mark-scale"] == r.headers["x-size-scale"] == "1.00"
    assert r.text.count("MANIFOLD_SOLID_BREP(") == 1 + 7 + 2 and "'logo'" in r.text and "COLOUR_RGB" in r.text
    # STL: 끝쪽 삼각형 n개만으로 글자 부피가 나와야 함 (개수가 하나라도 어긋나면 닫힌 형상이 아님)
    from stamp_gen import add_mark, build
    r = c.post("/make", data={"shape": "hexagon", "a": "22", "fmt": "stl"})
    n, d = int(r.headers["x-mark-triangles"]), r.content
    if d.startswith(b"solid"):
        v = [[float(k) for k in line.split()[1:]] for line in d.decode().splitlines() if "vertex" in line]
    else:
        v = [struct.unpack_from("<3f", d, 84 + 50 * i + 12 * j)
             for i in range(struct.unpack_from("<I", d, 80)[0]) for j in (1, 2, 3)]
    v = np.array(v).reshape(-1, 3, 3)
    volume = lambda t: np.einsum("ij,ij->", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    body, mark, _, _ = add_mark(build("hexagon", 22), "hexagon", 22)
    assert abs(volume(v[-n:]) - mark.Volume()) < 0.02 and abs(volume(v[:-n]) - body.Volume()) < 5
