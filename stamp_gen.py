"""
퀼트 패턴 스탬프 자동 생성기 (STEP / STL)

사용법
  1) 대화형:   python stamp_gen.py
  2) 한 개:    python stamp_gen.py hexagon 22
               python stamp_gen.py rectangle 40 25
               python stamp_gen.py right_triangle 30 20
  3) 일괄:     python stamp_gen.py --csv list.csv
               (CSV 열: shape,a,b[,logo]   b는 직사각형/직각삼각형만 입력, logo=1 이면 로고 홈)
  측면 숫자:   어느 방식이든 --side 를 붙이면 숫자를 찍는 면 대신 옆면에 돌출로 넣음 (CSV 열 side=1)
  로고 홈:     어느 방식이든 --logo 를 붙이면 옆면에 로고 홈을 팜

형상 이름
  triangle(정삼각형) square(정사각형) pentagon(정오각형) hexagon(정육각형)
  octagon(정팔각형) polygon:N(정N각형)  rectangle(직사각형 a=가로 b=세로)
  right_triangle(직각삼각형 a=밑변 b=높이)
  right_isosceles(직각이등변삼각형 a=빗변이 아닌 변의 길이)
  twisted_hexagon(변형헥사곤: 6변 모두 a, 좌우 끝 90°, 나머지 135°)
  apple_core(애플코어/스풀: 볼록 원호 2 + 오목 원호 2, 모두 반지름 a/2, a=긴 쪽 길이)

기준 22mm 정육각형 STP(라이노 제작본)에서 측정한 치수를 그대로 사용합니다.
"""
import csv
import json
import math
import os
import sys
from pathlib import Path

import cadquery as cq
import numpy as np

# ---------------- 고정 치수 (mm) ----------------
SEAM = 7.0            # 시접
LINE_W = 0.7          # 선 두께
LINE_H = 2.0          # 선 돌출 높이
BODY_H = 25.0         # 몸체 높이
OUT_BOTTOM = 5.0      # 몸체 바깥면 하단 오프셋 (완성선 기준)
OUT_FILLET = 2.0      # 몸체 바깥면 하단 모서리 R
IN_BOTTOM = 2.0       # 관통 구멍 하단 오프셋 (완성선 기준)
TICK_LEN = 3.0        # 변 중앙 눈금 길이 (완성선에서 바깥쪽)
RIB_MIN_SIDE = 80.0   # 사각형·변형헥사곤 긴 변이 이 이상이면 보조선 3개를 시접선까지 연결
TEXT_H = 12.0         # 측면 숫자(선택) 실제 글자 높이 (글자 외곽 기준. 자간을 최소로 줄여도 넘칠 때만 축소)
TEXT_GAP_MIN = 0.4    # 면이 좁을 때 줄일 수 있는 최소 자간 (글자 외곽 사이)
TEXT_D = 0.7          # 숫자 돌출 두께
LOGO_W = 6.8          # 로고 홈 폭 (양끝 R = 폭/2)
LOGO_H = 20.72        # 로고 홈 높이 (수직 투영, 몸체 높이 중앙 기준)
LOGO_D = 2.0          # 로고 홈 깊이 (경사면에 수직)
MARK_D = 0.4          # "Stampa." 로고 인레이 깊이 (0.2 레이어 2층, 윗면은 z=0 바닥과 같은 높이)
MARK_H = 4.2          # 로고 대문자·사이즈 숫자 높이 (완성선과 시접선 한가운데에 놓음)
MARK_GAP = 0.15       # 로고와 돌출선(시접선·완성선·눈금·보조선) 사이 최소 여유
MARK_MIN = 0.6        # 자리가 좁을 때 줄일 수 있는 최소 배율. 이보다 작아야 하면 생략
SIZE_GAP = 0.6        # 사이즈 숫자 글자 사이 간격
FONT = None           # 측면 숫자 폰트. 예: "Pretendard" 또는 폰트 파일 경로. None이면 기본 폰트
EPS = 0.01            # 로프트용 미세 라운드 (출력 해상도 이하)


# ---------------- 2D 형상 ----------------
def base_polygon(shape, a, b=None):
    """완성선 꼭짓점 (반시계 방향, 원점 중심)"""
    s = shape.lower()
    named = {"triangle": 3, "square": 4, "pentagon": 5, "hexagon": 6,
             "heptagon": 7, "octagon": 8}
    if s in named or s.startswith("polygon:"):
        n = named.get(s) or int(s.split(":")[1])
        R = a / (2 * math.sin(math.pi / n))
        start = -math.pi / 2 - math.pi / n   # 아랫변이 수평
        return [(R * math.cos(start + 2 * math.pi * i / n),
                 R * math.sin(start + 2 * math.pi * i / n)) for i in range(n)]
    if s == "twisted_hexagon":
        # 변형헥사곤: 6변 모두 a, 좌우 끝 내각 90°, 나머지 135°. 위아래 변 수평 (기준: for_변형헥사곤.3dm)
        k = a / math.sqrt(2)
        return [(-a / 2 - k, 0), (-a / 2, -k), (a / 2, -k), (a / 2 + k, 0), (a / 2, k), (-a / 2, k)]
    if s == "rectangle":
        return [(-a / 2, -b / 2), (a / 2, -b / 2), (a / 2, b / 2), (-a / 2, b / 2)]
    if s in ("right_triangle", "right_isosceles"):
        if s == "right_isosceles":
            b = a
        cx, cy = a / 3, b / 3
        return [(-cx, -cy), (a - cx, -cy), (-cx, b - cy)]
    raise ValueError(f"지원하지 않는 형상: {shape}")


def normals(P):
    n = len(P)
    out = []
    for i in range(n):
        (x1, y1), (x2, y2) = P[i], P[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        out.append((dy / L, -dx / L))
    return out


def offset(P, d):
    """볼록 다각형의 날카로운(miter) 오프셋. d>0 바깥쪽. d를 리스트로 주면 변마다 다른 거리"""
    n = len(P)
    N = normals(P)
    D = d if isinstance(d, (list, tuple)) else [d] * n
    lines = [(N[i], N[i][0] * P[i][0] + N[i][1] * P[i][1] + D[i]) for i in range(n)]
    Q = []
    for j in range(n):
        (a1, b1), c1 = lines[j - 1]
        (a2, b2), c2 = lines[j]
        det = a1 * b2 - a2 * b1
        Q.append(((c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det))
    return Q


def clip(Q, nrm, c):
    """볼록 다각형 Q를 반평면 nrm·p <= c 로 자름"""
    out = []
    m = len(Q)
    for i in range(m):
        p, q = Q[i], Q[(i + 1) % m]
        fp = nrm[0] * p[0] + nrm[1] * p[1] - c
        fq = nrm[0] * q[0] + nrm[1] * q[1] - c
        if fp <= 1e-9:
            out.append(p)
        if (fp < -1e-9 and fq > 1e-9) or (fp > 1e-9 and fq < -1e-9):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def corner_cuts(shape, P):
    """삼각형 모서리 절단선 목록 (u, c0, k): 오프셋 d 인 선은 u·p <= c0 + k*d 로 자름
    시접선(d=7)과 관통 구멍(높이마다 d, 바닥 d=2)에 같은 규칙 적용"""
    s = shape.lower()
    N = normals(P)
    cuts = []
    if s in ("triangle", "polygon:3"):
        # 정삼각형: 모서리 양쪽 오프셋 점(꼭짓점+d 법선)을 잇는 직선
        for j in range(len(P)):
            V, n0, n1 = P[j], N[j - 1], N[j]
            bx, by = n0[0] + n1[0], n0[1] + n1[1]
            L = math.hypot(bx, by)
            bx, by = bx / L, by / L
            cuts.append(((bx, by), bx * V[0] + by * V[1], bx * n0[0] + by * n0[1]))
    elif s in ("right_triangle", "right_isosceles"):
        # 직각삼각형: 예각 꼭짓점에서 인접한 직각변 방향으로 d 지난 위치에서 수직 (꼭짓점 중심 R=d 원의 접선)
        R = P[0]  # 직각 꼭짓점
        for j in (1, 2):
            V = P[j]
            ux, uy = V[0] - R[0], V[1] - R[1]
            L = math.hypot(ux, uy)
            ux, uy = ux / L, uy / L
            cuts.append(((ux, uy), ux * V[0] + uy * V[1], 1.0))
    return cuts


def seam_outline(shape, P):
    """시접선(선 중심) 다각형. 기본은 7mm 날카로운 오프셋, 삼각형은 모서리 정리"""
    T = offset(P, SEAM)
    for u, c0, k in corner_cuts(shape, P):
        T = clip(T, u, c0 + k * SEAM)
    return T


def poly_wire(P, z):
    pts = [cq.Vector(x, y, z) for x, y in P]
    return cq.Wire.makePolygon(pts, close=True)


def rounded_wire(P, d, r, z):
    """d 만큼 오프셋 + 모서리 R. 변/원호가 번갈아 2n개 엣지"""
    C = offset(P, d - r)
    N = normals(P)
    n = len(P)
    edges = []
    for j in range(n):
        c, n0, n1 = C[j], N[j - 1], N[j]
        p0 = cq.Vector(c[0] + r * n0[0], c[1] + r * n0[1], z)
        p1 = cq.Vector(c[0] + r * n1[0], c[1] + r * n1[1], z)
        mx, my = n0[0] + n1[0], n0[1] + n1[1]
        m = math.hypot(mx, my)
        pm = cq.Vector(c[0] + r * mx / m, c[1] + r * my / m, z)
        edges.append(cq.Edge.makeThreePointArc(p0, pm, p1))
        cn = C[(j + 1) % n]
        q = cq.Vector(cn[0] + r * n1[0], cn[1] + r * n1[1], z)
        edges.append(cq.Edge.makeLine(p1, q))
    return cq.Wire.assembleEdges(edges)


def prism(wire_outer, h, wire_inner=None):
    """wire_inner: 안쪽 와이어 하나 또는 목록"""
    inner = wire_inner if isinstance(wire_inner, list) else [wire_inner] if wire_inner else []
    f = cq.Face.makeFromWires(wire_outer, inner)
    return cq.Solid.extrudeLinear(f, cq.Vector(0, 0, h))


# ---------------- 3D 생성 ----------------
MULTI = {"rectangle": (2, 3, 4), "square": (2, 4)}   # 여러 칸 붙인 스탬프로 가능한 칸 수


def cells(shape, a, b, count):
    """칸 중심 목록과 전체 완성선 외곽 가로/세로. 이웃 칸은 시접선을 공유(칸 간격 = 변 + 2*시접)
    직사각형은 짧은 변 방향으로 이어 붙여 긴 변끼리 맞닿게, 정사각형 4칸은 2x2"""
    b = b or a
    if count == 1:
        return [(0.0, 0.0)], a, b
    if count not in MULTI.get(shape, ()):
        raise ValueError(f"{shape} 는 {count}칸 붙이기를 지원하지 않습니다 (가능: {MULTI.get(shape, ())})")
    nx, ny = (2, 2) if count == 4 and shape == "square" else (count, 1) if a <= b else (1, count)
    px, py = a + 2 * SEAM, b + 2 * SEAM
    C = [((ix - (nx - 1) / 2) * px, (iy - (ny - 1) / 2) * py) for ix in range(nx) for iy in range(ny)]
    return C, nx * px - 2 * SEAM, ny * py - 2 * SEAM


def apple_core_wire(a, d, z, r=0.0):
    """애플코어 완성선을 d 만큼 오프셋(모서리 날카롭게)한 와이어, r>0 이면 모서리 R
    완성선: 반지름 a/2 원(볼록 좌우)에서 중심 (0, ±a/√2) 반지름 a/2 원(오목 위아래)을 뺀 모양 (기준: silpae.3dm)"""
    R, c = a / 2, a / math.sqrt(2)
    Rv, Rc = R + d - r, R - d + r          # 볼록 원호는 커지고 오목 원호는 작아짐
    y = (Rv * Rv - Rc * Rc + c * c) / (2 * c)   # 두 원의 교점 = 모서리
    x = math.sqrt(Rv * Rv - y * y)
    V = cq.Vector
    pts = [(x, -y), (x, y), (-x, y), (-x, -y)]   # 오른쪽 아래부터 반시계
    mids = [(Rv, 0), (0, c - Rc), (-Rv, 0), (0, -(c - Rc))]
    W = cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(V(*pts[k], z), V(*mids[k], z), V(*pts[(k + 1) % 4], z))
                               for k in range(4)])
    return W.offset2D(r, "arc")[0] if r > 0 else W


def build_apple_core(a, logo=False, label=None):
    """애플코어: 곡선 4변. 시접·선·눈금·몸체·구멍·로고 홈 규칙은 다각형과 같음"""
    R, c = a / 2, a / math.sqrt(2)
    # 가장 바깥 오프셋(측면 숫자 두께까지)에서도 오목 원호가 남아야 함: 2*d < a/√2
    a_min = 2 * math.sqrt(2) * (SEAM + LINE_W / 2 + TEXT_D)
    if a <= a_min:
        raise ValueError(f"애플코어는 긴 쪽 길이가 {a_min:.1f}mm 보다 커야 합니다")
    w = lambda d, z=0.0, r=0.0: apple_core_wire(a, d, z, r)

    def band(d):   # 오프셋 d 선을 중심으로 폭 0.7, 높이 2
        return prism(w(d + LINE_W / 2), LINE_H, w(d - LINE_W / 2))

    def loft(d0, d1, r0=0.0, r1=0.0):   # z=0 에서 d0, z=-25 에서 d1 인 몸체 바깥 형태
        return cq.Solid.makeLoft([w(d1, -BODY_H, r1), w(d0, 0, r0)], True)

    body = loft(SEAM + LINE_W / 2, OUT_BOTTOM, EPS, OUT_FILLET)
    solid = body.fuse(band(SEAM)).fuse(band(0))
    # 변 중앙 눈금: 원호 중앙에서 바깥 법선 방향 2mm
    for (mx, my), (nx, ny) in (((R, 0), (1, 0)), ((0, c - R), (0, 1)),
                               ((-R, 0), (-1, 0)), ((0, R - c), (0, -1))):
        h = LINE_W / 2
        pts = [(mx - ny * s * h + nx * t, my + nx * s * h + ny * t) for s, t in ((-1, 0), (1, 0), (1, TICK_LEN), (-1, TICK_LEN))]
        solid = solid.fuse(prism(poly_wire(pts, 0), LINE_H))
    # 관통 구멍: z=0 완성선-0.35 -> z=-25 완성선+2, 위로 수직
    zb = -BODY_H - 1
    d_bot = -LINE_W / 2 + (IN_BOTTOM + LINE_W / 2) * (-zb / BODY_H)
    hole = cq.Solid.makeLoft([w(d_bot, zb), w(-LINE_W / 2)], True)
    hole = hole.fuse(prism(w(-LINE_W / 2, -0.01), LINE_H + 1))
    solid = solid.cut(hole)

    def frame(sx):   # 볼록 면(sx=-1 왼쪽, +1 오른쪽) 좌표계. 하단 폭은 몸체 하단 모서리 사이 거리
        bot = w(OUT_BOTTOM - SEAM)
        ys = [v.Y for v in bot.Vertices()]
        return face_frame(cq.Vector(sx * (R + SEAM + LINE_W / 2), 0, 0), cq.Vector(sx * (R + OUT_BOTTOM), 0, -BODY_H),
                          cq.Vector(sx, 0, 0), max(ys) - min(ys))
    # 숫자: 왼쪽 볼록 면, 로고: 오른쪽 볼록 면 (기준 50.stl)
    if label:
        solid = add_label(solid, None, None, label, None, frame(-1), loft(SEAM + LINE_W / 2 + TEXT_D, OUT_BOTTOM + TEXT_D))
    if logo:
        solid = add_logo(solid, None, None, None, frame(1), loft(SEAM + LINE_W / 2 - LOGO_D, OUT_BOTTOM - LOGO_D))
    return solid.clean()


def has_ribs(shape, a, b=None):
    """변 중앙 눈금 대신 시접선까지 잇는 보조선을 넣는 크기인지"""
    return shape.lower() in ("square", "rectangle", "twisted_hexagon") and max(a, b or a) >= RIB_MIN_SIDE


def build(shape, a, b=None, logo=False, count=1, label=None):
    """찍는 면 글자를 뺀 스탬프 솔리드. label 을 주면 옆면에 숫자를 돌출 (찍는 면 글자는 add_mark)"""
    if shape.lower() == "apple_core":
        return build_apple_core(a, logo, label)
    P = base_polygon(shape, a, b)
    n = len(P)
    N = normals(P)

    C, W, H = cells(shape.lower(), a, b, count)
    # 여러 칸이면 몸체 외곽 = 전체 칸을 감싸는 직사각형의 시접선
    T = seam_outline(shape, P) if count == 1 else offset(base_polygon("rectangle", W, H), SEAM)

    # 몸체 바깥: z=0 (시접선+0.35) -> z=-25 (시접선-2, 모서리 R2)
    w_top = rounded_wire(T, LINE_W / 2, EPS, 0)
    w_bot = rounded_wire(T, OUT_BOTTOM - SEAM, OUT_FILLET, -BODY_H)
    body = cq.Solid.makeLoft([w_bot, w_top], True)

    # 시접선: 폭 0.7, 높이 2
    solid = body.fuse(prism(w_top, LINE_H, poly_wire(offset(T, -LINE_W / 2), 0)))
    big = has_ribs(shape, a, b)
    for cx, cy in C:
        Pk = [(x + cx, y + cy) for x, y in P]
        if count > 1:   # 칸마다 시접선: 이웃 칸과 겹치는 선이 칸 사이 공유 시접선이 됨
            solid = solid.fuse(prism(poly_wire(offset(Pk, SEAM + LINE_W / 2), 0), LINE_H,
                                     poly_wire(offset(Pk, SEAM - LINE_W / 2), 0)))
        # 완성선: 폭 0.7, 높이 2
        solid = solid.fuse(prism(poly_wire(offset(Pk, LINE_W / 2), 0), LINE_H,
                                 poly_wire(offset(Pk, -LINE_W / 2), 0)))

        # 변 중앙 눈금: 폭 0.7, 완성선에서 바깥쪽 2mm
        # 사각형·변형헥사곤 긴 변 80mm 이상: 강성 보강으로 변의 1/4·1/2·3/4 지점에 시접선까지 잇는 보조선
        fracs, tick = ((0.25, 0.5, 0.75), SEAM) if big else ((0.5,), TICK_LEN)
        for i in range(n):
            (x1, y1), (x2, y2) = Pk[i], Pk[(i + 1) % n]
            nx, ny = N[i]
            tx, ty = -ny, nx
            h = LINE_W / 2
            for f in fracs:
                mx, my = x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
                pts = [(mx + tx * s * h + nx * t, my + ty * s * h + ny * t)
                       for s, t in ((-1, 0), (1, 0), (1, tick), (-1, tick))]
                solid = solid.fuse(prism(poly_wire(pts, 0), LINE_H))

        # 관통 구멍: z=0 (완성선-0.35) -> z=-25 (완성선+2), 위로 z=2 까지 수직
        # 이웃 칸과 맞닿은 변은 하단에서 칸막이 벽 두께가 바깥벽 하단 두께(3)와 같도록 공유 시접선-1.5
        def shared(i):
            q = (cx + N[i][0] * (a + 2 * SEAM), cy + N[i][1] * ((b or a) + 2 * SEAM))
            return any(abs(q[0] - x) < 1e-6 and abs(q[1] - y) < 1e-6 for x, y in C)
        bottom = [SEAM - (OUT_BOTTOM - IN_BOTTOM) / 2 if shared(i) else IN_BOTTOM for i in range(n)]

        def in_d(z):
            return [-LINE_W / 2 + (d + LINE_W / 2) * (-z / BODY_H) for d in bottom]
        zb = -BODY_H - 1
        hole = cq.Solid.makeLoft([poly_wire(offset(Pk, in_d(zb)), zb),
                                  poly_wire(offset(Pk, in_d(0)), 0)], True)
        # 삼각형 예각: 구멍 바닥 외곽선 = 몸체 바닥 외곽선(시접선-2)을 안쪽으로 3 오프셋 -> 바닥 절단선도 시접선 절단선-5
        # (직각삼각형: 꼭짓점 R2 원 접선, 정삼각형: 꼭짓점 1.5 안쪽. 기준: 비교.3dm 35 정삼각형)
        # 위(z=0)는 구멍 윗선의 기존 규칙 위치, 그 사이는 높이에 비례 -> 절단면은 평면
        for (ux, uy), c0, k in corner_cuts(shape, Pk):
            c_top = c0 + k * in_d(0)[0]
            c_bot = c0 + k * SEAM - (SEAM - OUT_BOTTOM) - (OUT_BOTTOM - IN_BOTTOM)

            def quad(z):
                c = c_top + (c_bot - c_top) * (-z / BODY_H)
                x0, y0, B = ux * c, uy * c, 500.0
                return poly_wire([(x0 - uy * B, y0 + ux * B), (x0 + uy * B, y0 - ux * B),
                                  (x0 + uy * B + ux * B, y0 - ux * B + uy * B),
                                  (x0 - uy * B + ux * B, y0 + ux * B + uy * B)], z)
            hole = hole.cut(cq.Solid.makeLoft([quad(zb), quad(0)], True))
        hole = hole.fuse(prism(poly_wire(offset(Pk, in_d(0)), -0.01), LINE_H + 1))
        solid = solid.cut(hole)

    # 옆면 숫자 (선택): 왼쪽 경사면, 로고 홈 (선택): 그 맞은편 경사면
    i = left_side(P, N, shape.lower())
    if label:
        solid = add_label(solid, N, T, label, i)
    if logo:
        solid = add_logo(solid, N, T, opposite_side(N, i))
    return solid.clean()


def left_side(P, N, shape=""):
    """바깥 법선이 -X 에 가장 가까운 변 번호 (사각형/직각삼각형은 긴 변 중에서). 측면 숫자는 이 변, 로고 홈은 맞은편"""
    n = len(P)
    L = [math.hypot(P[(k + 1) % n][0] - P[k][0], P[(k + 1) % n][1] - P[k][1]) for k in range(n)]
    # 사각형은 긴 변, 직각삼각형은 긴 직각변(0: 밑변, 2: 세로변) 중에서만 고름
    pool = [0, 2] if shape in ("right_triangle", "right_isosceles") else list(range(n))
    m = max(L[k] for k in pool)
    cand = [k for k in pool if L[k] > m - 1e-6] if n == 4 or len(pool) == 2 else pool
    return min(cand, key=lambda k: (round(N[k][0], 6), -N[k][1]))


def opposite_side(N, i):
    """변 i 의 맞은편 변. 홀수각형처럼 두 변이 같으면 위(+Z)에서 볼 때 변 i 기준 시계 방향 쪽"""
    def key(k):
        dot = N[k][0] * N[i][0] + N[k][1] * N[i][1]
        cross = N[i][0] * N[k][1] - N[i][1] * N[k][0]   # <0 이면 시계 방향
        return (round(dot, 6), cross > 0)
    return min((k for k in range(len(N)) if k != i), key=key)


def side_frame(N, T, i):
    """완성선 변 i 에 해당하는 몸체 경사면의 중심, 바깥 법선, 위쪽 방향, 가로 방향, 하단 폭"""
    NT = normals(T)
    k = min(range(len(T)), key=lambda m: (NT[m][0] - N[i][0]) ** 2 + (NT[m][1] - N[i][1]) ** 2)
    top = offset(T, LINE_W / 2)
    bot = offset(T, OUT_BOTTOM - SEAM)
    k2 = (k + 1) % len(T)
    t0 = cq.Vector((top[k][0] + top[k2][0]) / 2, (top[k][1] + top[k2][1]) / 2, 0)
    b0 = cq.Vector((bot[k][0] + bot[k2][0]) / 2, (bot[k][1] + bot[k2][1]) / 2, -BODY_H)
    bot_len = math.hypot(bot[k2][0] - bot[k][0], bot[k2][1] - bot[k][1])
    return face_frame(t0, b0, cq.Vector(N[i][0], N[i][1], 0), bot_len)


def face_frame(t0, b0, nrm, bot_len):
    """몸체 면의 위(z=0)·아래(z=-25) 중앙점과 수평 바깥 법선으로 면 좌표계 계산"""
    center = t0.add(b0).multiply(0.5)
    up = t0.sub(b0).normalized()             # 몸체 하단 -> 찍는 면(선 쪽) 방향
    edge = up.cross(nrm).normalized()
    normal = edge.cross(up).normalized()
    if normal.dot(nrm) < 0:
        normal = normal.multiply(-1)
    xdir = up.cross(normal).normalized()
    return center, normal, up, xdir, bot_len


def add_logo(solid, N, T, i, frame=None, core=None):
    """로고 홈: 면 중앙에 스타디움형(폭 6.8, 높이 20.72, 양끝 R3.4)을 수평으로 투영, 경사면 수직 깊이 2
    곡면은 frame(면 좌표계)과 core(몸체를 2mm 안쪽으로 줄인 솔리드)를 주면 바닥이 곡면을 따라감"""
    center, normal, up, xdir, _ = frame or side_frame(N, T, i)
    nrm = cq.Vector(normal.x, normal.y, 0).normalized()
    # 수직 평면 스케치를 수평 방향으로 밀어냄 (기준 파일과 같이 z 범위 유지)
    vplane = cq.Plane(origin=center.add(nrm.multiply(5)), xDir=xdir, normal=nrm.multiply(-1))
    slot = cq.Workplane(vplane).slot2D(LOGO_H, LOGO_W, angle=90).extrude(10).val()
    if core is not None:
        return solid.cut(slot.cut(core))
    # 바닥: 경사면을 안쪽으로 2mm 평행 이동한 면
    fplane = cq.Plane(origin=center.sub(normal.multiply(LOGO_D)), xDir=xdir, normal=normal)
    slab = cq.Workplane(fplane).rect(100, 100).extrude(10).val()
    return solid.cut(slot.intersect(slab))


def fit_width(txt, W):
    """자간을 줄여 폭 W에 맞춤. 최소 자간으로도 넘치면 글자를 가로세로 같은 비율로 축소"""
    gl = sorted(txt.Solids(), key=lambda g: g.BoundingBox().xmin)
    ws = [g.BoundingBox().xlen for g in gl]
    gap = max((W - sum(ws)) / max(len(gl) - 1, 1), TEXT_GAP_MIN)
    sx = min(1.0, (W - gap * (len(gl) - 1)) / sum(ws))
    x, parts = 0.0, []
    for g, w in zip(gl, ws):
        g = g.translate(cq.Vector(-g.BoundingBox().xmin, 0, 0))
        if sx < 1:
            g = g.transformGeometry(cq.Matrix([[sx, 0, 0, 0], [0, sx, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]))
        parts.append(g.translate(cq.Vector(x, 0, 0)))
        x += w * sx + gap
    return cq.Compound.makeCompound(parts)


def add_label(solid, N, T, label, i, frame=None, shell=None):
    """곡면은 frame(면 좌표계)과 shell(몸체를 0.7 키운 솔리드)을 주면 글자 윗면이 곡면을 따라감"""
    center, normal, up, _, bot_len = frame or side_frame(N, T, i)
    sink = 0.05 if shell is None else 2.0    # 곡면이 접평면에서 멀어지는 만큼 안쪽에서 시작
    depth = TEXT_D + 0.05 if shell is None else sink + TEXT_D + 1
    # 찍는 면을 아래로 잡은 사용자 시점에서 바로 읽히도록 글자 위쪽 = 몸체 하단 쪽
    xdir = normal.cross(up).normalized()
    plane = cq.Plane(origin=center.sub(normal.multiply(sink)), xDir=xdir, normal=normal)
    kw = dict(halign="center", valign="center", combine=False)
    if FONT and os.path.isfile(FONT):
        kw["fontPath"] = FONT
    elif FONT:
        kw["font"] = FONT
    probe = cq.Workplane("XY").text(label, 10, TEXT_D + 0.05, **kw).val()
    fs = 10 * TEXT_H / probe.BoundingBox().ylen   # 폰트 크기(em) -> 실제 글자 높이 TEXT_H
    txt = cq.Workplane("XY").text(label, fs, depth, **kw).val()
    if txt.BoundingBox().xlen > bot_len - 4:
        txt = fit_width(txt, bot_len - 4)
    bb = txt.BoundingBox()
    txt = txt.translate(cq.Vector(-bb.center.x, -bb.center.y, 0)).moved(cq.Location(plane))
    return solid.fuse(txt if shell is None else txt.intersect(shell))


# ---------------- 브랜드 로고 "Stampa." 와 사이즈 숫자 (찍는 면 바닥의 2색 인레이) ----------------
# 글자별 윤곽 목록(첫 윤곽=바깥, 나머지=속구멍). 구간마다 시작점(+베지에 제어점), 끝점은 다음 구간의 시작점
# 폭 22.5, 높이 4.2(p 꼬리 제외). 원점 = 가로 중앙, 글자 바닥. 0.4 노즐용으로 다듬은 Montserrat Bold (OFL)
MARK = json.loads(Path(__file__).with_name("stampa_logo.json").read_text())
# 0~9, X, 점 윤곽 (같은 형식, Montserrat Bold). 원점 = 글자 왼쪽 아래, 높이 4.2
DIGITS = json.loads(Path(__file__).with_name("stampa_digits.json").read_text())


def ordered(shape, a, b=None):
    """직사각형은 입력 순서와 관계없이 (긴 변, 짧은 변). 10,30 과 30,10 이 완전히 같은 스탬프가 됨
    직각삼각형은 두 변을 바꾸면 좌우가 뒤집힌 다른 모양이므로 그대로 둠"""
    return (max(a, b), min(a, b)) if shape.lower() == "rectangle" and b is not None else (a, b)


def size_label(a, b=None):
    """사이즈 표기: 22, 30X10"""
    return fmt(a) if b is None else f"{fmt(a)}X{fmt(b)}"


def size_outline(label):
    """사이즈 숫자 윤곽 (MARK 와 같은 형식, 가로 중앙 원점). 로고처럼 글자 위쪽이 바깥"""
    x, out = 0.0, []
    for ch in label:
        g = DIGITS[ch]
        out.append((x, g))
        x += max(p[0] for seg in g[0] for p in seg) + SIZE_GAP
    W = x - SIZE_GAP
    return [[[[(x0 + px - W / 2, py) for px, py in seg] for seg in c] for c in g] for x0, g in out]


def make_room(G, s, arc=False, at=None):
    """눈금이 글자를 지나갈 틈을 원점에 낸 윤곽. 배율 s 로 줄여도 틈의 실제 폭은 같음
    로고는 m 의 왼쪽 다리 사이(자간 유지, 두 다리 틈을 똑같이 넓힘), 숫자는 가운데에 가장 가까운 글자 사이
    at=k 면 k 번째 글자 X 의 아래쪽 빈틈 (X 를 좌우로 벌리고 빈틈을 눈금 끝까지 평평하게 파냄)"""
    need = (LINE_W + 2 * MARK_GAP + 0.02 + (0.15 if arc else 0)) / s   # 원호 변은 글자가 기울어 여유 추가
    if G is MARK:
        l0, l1, r0, r1 = -0.6125, 0.2654, 1.1659, 2.0438   # m 의 왼쪽 틈, 오른쪽 틈 (stampa_logo.json)
        w = max(0.0, need - (l1 - l0))
        c = (l0 + l1 + w) / 2
        # 틈 가운데를 경계로 오른쪽 점들을 w 씩 밀면 다리 굵기는 그대로이고 틈만 넓어짐
        move = lambda i, x: x - c + w * ((x > (l0 + l1) / 2 + 0.01) + (x > (r0 + r1) / 2))
    elif at is not None:
        x = G[at][0]                                  # 점 4 = 위쪽 V 끝, 점 10 = 아래쪽 V 끝 (stampa_digits.json)
        c, top = x[10][0][0], (TICK_LEN + MARK_GAP + 0.01 - mark_base(s)) / s
        w = max(0.0, need - 0.22)                     # 다리 굵기가 남도록 벌리는 폭 (원래 크기에서 0.8)
        new = [[(px + math.copysign(w / 2, px - c), py)] for ((px, py),) in x]
        new[4] = [(c, x[4][0][1])]
        new[10:11] = [[(c + need / 2, top)], [(c - need / 2, top)]]
        G = [*G[:at], [new], *G[at + 1:]]
        move = lambda i, x: x - c + (0 if i == at else math.copysign(w / 2, i - at))
    else:
        E = [(min(X), max(X)) for X in ([p[0] for seg in g[0] for p in seg] for g in G)]
        if len(G) < 2:
            return G   # 한 자리는 가를 수 없어 눈금 옆에 놓임
        k = min(range(1, len(G)), key=lambda i: abs(E[i - 1][1] + E[i][0]))
        move = lambda i, x: x + (-need / 2 - E[k - 1][1] if i < k else need / 2 - E[k][0])
    return [[[[(move(i, x), y) for x, y in seg] for seg in c] for c in g] for i, g in enumerate(G)]


def mark_base(s, above=False):
    """완성선에서 글자 바닥까지. 기본은 상하 중앙, above 면 눈금 끝 바로 바깥"""
    return TICK_LEN + 0.2 if above else (SEAM - s * MARK_H) / 2


def mark_glyphs(G, side, s, t, above=False, at=None):
    """글자 윤곽 G(MARK 형식)를 변 side=(기준점, 바깥 법선, 원호 반지름|None, 옮길 수 있는 거리)의 접선 위치 t 에 배율 s 로 놓은 좌표 (글자 위쪽 = 바깥)
    원호 변은 글자마다 회전시켜 곡선을 따라가게 함"""
    (mx, my), (nx, ny), R, _ = side
    y0 = mark_base(s, above)
    if not above:
        G = make_room(G, s, R is not None, at)
    out = []
    for g in G:
        xs = [p[0] for seg in g[0] for p in seg]
        xc = (min(xs) + max(xs)) / 2
        d = t + s * xc
        if R is None:
            ux, uy, vx, vy = ny, -nx, nx, ny
            ox, oy = mx + ux * d + vx * y0, my + uy * d + vy * y0
        else:
            r = R + y0
            f = math.atan2(ny, nx) - d / r
            vx, vy = math.cos(f), math.sin(f)
            ux, uy = vy, -vx
            ox, oy = mx + vx * r, my + vy * r
        out.append([[[(ox + s * ((x - xc) * ux + y * vx), oy + s * ((x - xc) * uy + y * vy)) for x, y in seg]
                     for seg in c] for c in g])
    return out


def outline_segments(solid, z):
    """높이 z 단면 윤곽을 선분 배열 (M, 2, 2) 로"""
    out = []
    for e in cq.Workplane().add(solid).section(z).val().Edges():
        n = 1 if e.geomType() == "LINE" or e.Length() < 0.1 else 48
        p = [e.positionAt(k / n) for k in range(n + 1)]
        out += [((p[k].x, p[k].y), (p[k + 1].x, p[k + 1].y)) for k in range(n)]
    return np.round(out, 9)   # 이어지는 선분의 끝점이 1e-14 씩 어긋나면 inside 판정이 뒤집힘


def inside(pts, seg):
    """짝홀 규칙: 각 점이 윤곽 안에 있는지"""
    (x, y), (x1, y1), (x2, y2) = pts.T[:, :, None], seg[:, 0].T, seg[:, 1].T
    with np.errstate(divide="ignore", invalid="ignore"):
        hit = ((y1 > y) != (y2 > y)) & (x < x1 + (y - y1) / (y2 - y1) * (x2 - x1))
    return hit.sum(axis=1) % 2 == 1


def distance(pts, seg):
    a, v = seg[:, 0], seg[:, 1] - seg[:, 0]
    w = pts[:, None] - a
    k = np.clip((w * v).sum(2) / (v * v).sum(1), 0, 1)
    return np.hypot(*(w - k[..., None] * v).transpose(2, 0, 1)).min()


def mark_place(solid, G, sides, above=False, at=None):
    """글자 윤곽 G 를 가장 크게 넣을 수 있는 (변, 배율, 위치). 같은 배율이면 sides 앞쪽 변, 변 중앙에 가까운 자리 우선"""
    ridge, floor = outline_segments(solid, LINE_H / 2), outline_segments(solid, -0.01)
    walls = np.concatenate([ridge, floor])   # floor 에는 먼저 넣은 로고 자리도 포함

    def points(side, s, t):   # 윤곽 표본점 (직선 구간은 0.2 이하 간격)
        out = []
        for g in mark_glyphs(G, side, s, t, above, at):
            for c in g:
                for k, seg in enumerate(c):
                    q = c[(k + 1) % len(c)][0]
                    n = max(2, math.ceil(math.dist(seg[0], q) / 0.2))
                    for u in np.arange(n) / n:
                        w = ((1 - u, u) if len(seg) == 1 else ((1 - u) ** 2, 2 * u * (1 - u), u * u))
                        out.append([sum(k * p[i] for k, p in zip(w, [*seg, q])) for i in (0, 1)])
        return np.array(out)

    def ok(p):
        return (inside(p, floor).all() and not inside(p, ridge).any() and distance(p, walls) >= MARK_GAP - 1e-6)

    for s in np.arange(1, MARK_MIN - 1e-9, -0.02):
        for side in sides:
            base = points(side, s, 0.0)
            n = int(side[3] / 0.1)
            for t in sorted(np.arange(-n, n + 1) * 0.1, key=abs):   # 변 정중앙(0)부터 바깥으로
                if side[2] is None:   # 직선 변은 평행 이동
                    p = base + t * np.array([side[1][1], -side[1][0]])
                else:
                    f = -t / (side[2] + mark_base(s, above))
                    p = base @ np.array([[math.cos(f), math.sin(f)], [-math.sin(f), math.cos(f)]])
                if ok(p[::15]) and ok(p):
                    return side, float(s), float(t)
    return None


def add_mark(solid, shape, a, b=None, count=1, number=True):
    """찍는 면 바닥에 "Stampa." 로고와, 그 맞은편에 사이즈 숫자를 인레이로 넣음 (여러 칸이어도 1개씩)
    (글자 자리를 판 몸체, 글자 Compound 또는 None, 로고 배율, 숫자 배율) 반환. 배율 0 = 자리가 좁아 생략
    number=False 면 숫자 없이 로고만 (측면 숫자를 쓸 때), 숫자 배율은 None"""
    if shape.lower() == "apple_core":
        # 볼록 원호 좌우 (오목 원호는 글자 위쪽이 서로 닿음)
        sides, first = [((0, 0), (1, 0), a / 2, a / 2), ((0, 0), (-1, 0), a / 2, a / 2)], [0]
        opposite = lambda i: 1 - i
    else:
        # 여러 칸이면 한 칸에 1칸짜리 스탬프와 똑같이 배치. 칸은 로고가 바로 읽히게 놓았을 때 맨 위(같으면 왼쪽) 칸
        # 세로로 긴 직사각형은 로고 위쪽이 +X 이므로 오른쪽 끝 칸이 맨 위
        right = -1 if (b or a) > a else 1
        cx, cy = min(cells(shape.lower(), a, b, count)[0], key=lambda c: (-c[1], right * c[0]))
        P = [(x + cx, y + cy) for x, y in base_polygon(shape, a, b)]
        N, n = normals(P), len(P)
        L = [math.dist(P[i], P[(i + 1) % n]) for i in range(n)]
        sides = [(((P[i][0] + P[(i + 1) % n][0]) / 2, (P[i][1] + P[(i + 1) % n][1]) / 2), N[i], None, L[i] / 2 + SEAM)
                 for i in range(n)]
        # 긴 변, 그다음 +Y 쪽 변 우선
        first = sorted(range(n), key=lambda i: (-round(L[i], 6), -round(N[i][1], 6), -N[i][0]))
        if shape.lower() == "twisted_hexagon":
            first = [4]   # 항상 윗변(숫자는 아랫변). 작은 크기에서 자리가 더 넓은 사선 변으로 가지 않게 고정
        opposite = lambda i: opposite_side(N, i)
    glyphs = []

    def put(G, order, above=False, at=None):
        """G 를 order 의 변 중 한 곳에 새기고 (변 번호, 배율) 반환"""
        nonlocal solid
        found = mark_place(solid, G, [sides[i] for i in order], above, at)
        if found is None:
            return None, 0.0
        new = []
        for g in mark_glyphs(G, *found, above, at):
            wires = []
            for c in g:
                V = [[cq.Vector(x, y, -MARK_D) for x, y in seg] for seg in c]
                wires.append(cq.Wire.assembleEdges(
                    [cq.Edge.makeLine(v[0], w[0]) if len(v) == 1 else cq.Edge.makeBezier([*v, w[0]])
                     for v, w in zip(V, V[1:] + V[:1])]))
            new.append(prism(wires[0], MARK_D, None if len(wires) == 1 else wires[1:]))
        solid = solid.cut(*new)
        glyphs.extend(new)
        return sides.index(found[0]), found[1]

    i, logo_scale = put(MARK, first)
    opp = opposite(first[0] if i is None else i)
    if count > 1 and b and a != b:   # 여러 칸 직사각형: 숫자는 반대쪽 끝 칸의 바깥 긴 변 (정사각형은 로고와 같은 칸)
        (mx, my), *rest = sides[opp]
        sides[opp] = ((mx - 2 * cx, my - 2 * cy), *rest)
    size_scale = None
    if number:   # 긴 표기는 눈금 양쪽으로 가르면 자리가 모자랄 수 있음 -> 그때만 눈금 바깥에 얹음
        label = size_label(a, b)
        G = size_outline(label)
        size_scale = 0.0
        if "X" in label and not has_ribs(shape, a, b):   # 보조선은 시접선까지 이어져 X 를 관통하므로 글자 사이로
            size_scale = put(G, [opp], at=label.index("X"))[1]
        size_scale = size_scale or put(G, [opp])[1] or put(G, [opp], above=True)[1]
    return solid, cq.Compound.makeCompound(glyphs) if glyphs else None, logo_scale, size_scale


def export(body, mark, path, kind):
    """몸체(반투명 흰색)와 글자(로고+사이즈 숫자, 검정)를 별도 파트로 저장. STL 이면 맨 뒤에 놓인 글자 삼각형 수를 반환"""
    if kind == "STEP":
        asm = cq.Assembly(name="stamp").add(body, name="body", color=cq.Color(0.9, 0.9, 0.9, 0.6))
        if mark:
            asm.add(mark, name="logo", color=cq.Color(0.02, 0.02, 0.02))
        asm.export(path, exportType="STEP")
        return 0
    s = cq.Compound.makeCompound([body, *mark.Solids()]) if mark else body
    cq.exporters.export(cq.Workplane().add(s), path, exportType="STL", tolerance=0.01, angularTolerance=0.1)
    return len(mark.tessellate(0.01, 0.1)[1]) if mark else 0


def fmt(v):
    return str(int(v)) if float(v).is_integer() else str(v)


def make(shape, a, b=None, outdir="output", stl=True, logo=False, side=False):
    a, b = ordered(shape, a, b)
    name = f"{size_label(a, b)}_{shape.replace(':', '')}" + ("_side" if side else "") + ("_logo" if logo else "")
    s, mark, k_logo, k_size = add_mark(build(shape, a, b, logo, label=size_label(a, b) if side else None), shape, a, b,
                                       number=not side)
    os.makedirs(outdir, exist_ok=True)
    step = os.path.join(outdir, name + ".stp")
    export(s, mark, step, "STEP")
    if stl:
        export(s, mark, os.path.join(outdir, name + ".stl"), "STL")
    print(f"생성: {step}  (체적 {s.Volume():.1f} mm3, 유효 {s.isValid()}, "
          + ", ".join(f"{t} {k:.0%}" if k else f"{t} 생략(자리가 좁음)" for t, k in (("로고", k_logo), ("숫자", k_size)) if k is not None) + ")")
    return s


def main(argv):
    logo = "--logo" in argv
    side = "--side" in argv
    argv = [v for v in argv if v not in ("--logo", "--side")]
    if len(argv) >= 2 and argv[0] == "--csv":
        with open(argv[1], encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                b = float(row["b"]) if row.get("b") else None
                on = lambda col: (row.get(col) or "").strip().lower() in ("1", "y", "true")
                try:
                    make(row["shape"].strip(), float(row["a"]), b, logo=logo or on("logo"), side=side or on("side"))
                except Exception as e:
                    print("실패:", row, e)
        return
    if argv:
        make(argv[0], float(argv[1]), float(argv[2]) if len(argv) > 2 else None, logo=logo, side=side)
        return
    print("형상: triangle / square / pentagon / hexagon / octagon / polygon:N / rectangle / right_triangle")
    shape = input("형상 > ").strip()
    if shape in ("rectangle", "right_triangle"):
        a = float(input("가로(밑변) mm > "))
        b = float(input("세로(높이) mm > "))
    else:
        a, b = float(input("한 변 길이 mm > ")), None
    make(shape, a, b, logo=logo or input("로고 홈 (y/N) > ").strip().lower() == "y",
         side=side or input("숫자를 옆면에 (y/N) > ").strip().lower() == "y")


if __name__ == "__main__":
    main(sys.argv[1:])
