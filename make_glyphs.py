"""찍는 면 글자(stampa_logo.json, stampa_digits.json) 생성기. 실행: python make_glyphs.py

0.4mm 노즐이 한 줄로 뽑는 폭 0.5mm 획을 중심선으로 그린 글씨체. 슬라이서의 Wall generator 는 Arachne 여야 함.
획이 만나는 곳은 재료가 두 번 쌓여 뭉치므로 그 근처만 가늘게 함. 숫자(폭 등)는 슬라이스와 실제 출력으로 맞춘 값.
높이 4.2 와 3.4 두 벌(숫자는 3.0 도)이며, 작은 쪽도 획 굵기는 같음 (배율로 줄이면 획이 끊김).
"""
import json
import math
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

W = 0.5
h = W / 2
TEE = (0.37, 0.55, 0.18), (0.35, 0.55, 0.3)     # 3거리: 지나가는 획, 와서 닿는 획의 (가장 가는 폭, 회복 거리, 가는 구간)
CROSS = (0.35, 0.6, 0.3), (0.32, 0.6, 0.3)      # 십자


def arc(cx, cy, rx, ry, a, b, n=30):
    return [(cx + rx * math.cos(t), cy + ry * math.sin(t)) for t in np.radians(np.linspace(a, b, n))]


def bez(a, b, c, n=20):
    return [tuple((1 - u) ** 2 * p + 2 * u * (1 - u) * q + u * u * r for p, q, r in zip(a, b, c)) for u in np.linspace(0, 1, n)]


def cubic(a, b, c, d, n=24):
    return [tuple((1 - u) ** 3 * p + 3 * u * (1 - u) ** 2 * q + 3 * u * u * (1 - u) * r + u ** 3 * s
                  for p, q, r, s in zip(a, b, c, d)) for u in np.linspace(0, 1, n)]


def stroke(line, joints=(), taper=(W, 1, 0)):
    """중심선을 폭 W 로 부풀림. 접합점에서 full 이내는 폭 narrow, reach 까지 서서히 W 로 회복"""
    narrow, reach, full = taper
    s = LineString(line)
    P = [s.interpolate(min(d, s.length)) for d in np.arange(0, s.length + .02, .02)]

    def radius(p):
        d = min((math.dist(p.coords[0], j) for j in joints), default=9)
        k = min(1, max(0, (d - full) / (reach - full)))
        return (narrow + (W - narrow) * k * k * (3 - 2 * k)) / 2
    D = [p.buffer(radius(p), quad_segs=12) for p in P]
    return unary_union([a.union(b).convex_hull for a, b in zip(D, D[1:])])


def logo(H):
    """'Stampa.' 글자 목록. 원점은 m 의 왼쪽 다리 사이 한가운데 (변 중앙 눈금이 지나가는 자리)"""
    big = H == 4.2
    k = H / 4.2
    X, T, c, w, R, f = 3.2 * k - h, H - h, .45 * k, 2.35 * k, 1.25 * k, .6 * k
    q, sr, r, mid = (T - h) / 4, 1.2 * k, (X - h) / 2, (X + h) / 2
    S = stroke(arc(sr, T - q, sr, q, 35, 270) + arc(sr, h + q, sr, q, 90, -145))
    bar = X if big else T - 1                     # 작은 쪽은 가로획을 내려 위 팔 길이를 4.2 때와 같게 함 (뭉침 방지)
    j = (.75, bar)
    t = stroke([(.75, T), (.75, h + f)] + arc(.75 + f, h + f, f, f, 180, 270) + [(.75 + f + .3 * k, h)], [j], CROSS[0]).union(
        stroke([(0, bar), (1.5, bar)], [j], CROSS[1]))
    a = stroke(arc(R, mid, R, r, 90, 270) + arc(w - c, h + c, c, c, -90, 0) + arc(w - c, X - c, c, c, 0, 90) + [(R, X)])
    s, g = max(1.55, 1.7 * k), .8 * k             # 다리 간격 1.55: 눈금 0.7 + 양쪽 여유 0.15 가 지나가는 최소
    j = (s, X)
    top = arc(c, X - c, c, c, 180, 90) + [(2 * s - g, X)] + arc(2 * s - g, X - g, g, g, 90, 0)
    m = stroke([(0, h)] + top + [(2 * s, h)], [j], (.37, .6, .3)).union(stroke([j, (s, h)], [j], (.35, .6, .3)))
    i = (0, h)
    p = stroke([(0, -.6), (0, X - c)] + arc(c, X - c, c, c, 180, 90) + arc(w - R, mid, R, r, 90, -90), [i], TEE[0]).union(
        stroke([(w - R, h), i], [i], TEE[1]))
    dot = Point(0, .4).buffer(.4)                 # 지름 0.6 이면 거의 안 찍힘
    G, gap = [S, t, a, m, p, a, dot], .75 if big else .5
    out = [affinity.translate(m, -s / 2)]
    for o in G[2::-1]:
        out.insert(0, affinity.translate(o, out[0].bounds[0] - gap - o.bounds[2]))
    for o in G[4:]:
        out.append(affinity.translate(o, out[-1].bounds[2] + gap - o.bounds[0]))
    return out


def digits(H):
    """숫자, X, 소수점. 중심선은 높이 3.7 기준 좌표로 적고 H 에 맞춰 줄임 (획 굵기는 그대로)"""
    k = (H - W) / 3.7
    Y = 3.7
    at = lambda l: [(h + x * k, h + y * k) for x, y in l]

    def join(a, b, joints, taper):
        return stroke(at(a), at(joints), taper[0]).union(stroke(at(b), at(joints), taper[1]))
    flag = [(0, Y - .62)] + bez((.45, Y - .27), (.8, Y), (.8, Y - .55), 14)
    lift = Y - max(y for _, y in flag)
    six = bez((2.05, Y), (0, Y), (0, 2.1)) + [(0, 1.1)] + arc(1.25, 1.1, 1.25, 1.1, 180, 450), [(1.25, 2.2), (0, 2.2)], [(0, 2.2)]
    nine = [[(2.5 - x, Y - y) for x, y in l] for l in six]
    # 8 은 S 획과 좌우로 뒤집은 S 획이 허리 한 점에서 교차 (허리에 가로획을 두면 0 처럼 보임)
    ess = (arc(1.25, 2.93, 1.05, Y - 2.93, 90, 180) + cubic((.2, 2.93), (.2, 2.48), (.84, 2.37), (1.25, 2))[1:]
           + cubic((1.25, 2), (1.66, 1.63), (2.5, 1.45), (2.5, .95))[1:] + arc(1.25, .95, 1.25, .95, 0, -90)[1:])
    out = {
        "0": stroke(at(arc(1.25, Y - 1.25, 1.25, 1.25, 180, 0) + arc(1.25, 1.25, 1.25, 1.25, 0, -180) + [(0, Y - 1.25)])),
        "1": stroke(at([(x, y + lift) for x, y in flag] + [(.8, 0)])),
        "2": stroke(at(arc(1.25, Y - 1.25, 1.25, 1.25, 165, -40) + bez((.65, 1.37), (0, .8), (0, .3), 16)
                       + arc(.3, .3, .3, .3, 180, 270) + [(2.5, 0)])),
        "3": join(arc(1.15, 2.75, 1.1, .95, 150, -90) + [(.75, 1.8)],
                  [(1.15, 1.8)] + arc(1.15, .9, 1.25, .9, 90, -150), [(1.25, 1.8)], TEE),
        "4": join([(1.45, Y), (0, 1.2), (2.65, 1.2)], [(1.75, 2.6), (1.75, 0)], [(1.75, 1.2)], CROSS),
        "5": stroke(at([(2.2, Y), (.3, Y), (.3, 2.2), (1.15, 2.2)] + arc(1.15, 1.1, 1.25, 1.1, 90, -150))),
        "6": join(*six, TEE),
        "7": stroke(at([(0, Y), (2.1, Y)] + bez((2.1, Y), (2.45, Y), (2.3, Y - .35), 8) + [(.8, 0)])),
        "8": join(ess, [(2.5 - x, y) for x, y in ess], [(1.25, 2)], CROSS),
        "9": join(*nine, TEE),
        "X": join([(0, 0), (3.3, Y)], [(0, Y), (3.3, 0)], [(1.65, Y / 2)], ((.4, .6, .3), (.35, .6, .3))),
        ".": Point(.4, .4).buffer(.4),
    }
    return {c: affinity.translate(g, -g.bounds[0]) for c, g in out.items()}


def outline(g):
    """stamp_gen 의 윤곽 형식: [윤곽][점]. 첫 윤곽이 바깥, 나머지는 구멍"""
    g = g.simplify(.005)
    return [[[round(x, 4), round(y, 4)] for x, y in r.coords[:-1]] for r in (g.exterior, *g.interiors)]


if __name__ == "__main__":
    here = Path(__file__).parent
    save = lambda name, d: (here / name).write_text(json.dumps(d, separators=(",", ":")) + "\n")
    save("stampa_logo.json", {H: [outline(g) for g in logo(H)] for H in (4.2, 3.4)})
    save("stampa_digits.json", {H: {c: outline(g) for c, g in digits(H).items()} for H in (4.2, 3.4, 3.0)})
