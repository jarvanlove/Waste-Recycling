#!/usr/bin/env python3
"""生成小程序原生 tabBar 线性 PNG 图标（81x81，普通态墨灰 / 选中态松绿）。

原生 tabBar iconPath 不支持 SVG，故用纯标准库（zlib/struct）超采样绘制手写路径，
不依赖第三方图标库或 Pillow，生成结果直接提交 git。
用法：python miniprogram/scripts/gen_tabbar_icons.py
"""
import math
import pathlib
import struct
import zlib

SIZE = 81
SS = 4  # 4x 超采样
W = SIZE * SS
SCALE = W / 24.0

NORMAL_RGB = (0x6B, 0x69, 0x62)   # --ink-3
ACTIVE_RGB = (0x2F, 0x5D, 0x3A)   # --pine


def _disc(mask, cx, cy, r):
    x0 = max(0, int(math.floor(cx - r)))
    x1 = min(W - 1, int(math.ceil(cx + r)))
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(W - 1, int(math.ceil(cy + r)))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r:
                mask[y * W + x] = 1


def draw_polyline(mask, pts, sw):
    rad = sw * SCALE / 2.0
    scaled = [(x * SCALE, y * SCALE) for x, y in pts]
    for (x0, y0), (x1, y1) in zip(scaled, scaled[1:]):
        dx, dy = x1 - x0, y1 - y0
        steps = max(1, int(math.ceil(math.hypot(dx, dy) * 2)))
        for i in range(steps + 1):
            t = i / steps
            _disc(mask, x0 + dx * t, y0 + dy * t, rad)


def draw_circle_stroke(mask, cx, cy, r, sw):
    pts = []
    for i in range(73):
        a = 2 * math.pi * i / 72
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    draw_polyline(mask, pts, sw)


def _cubic(p0, p1, p2, p3, steps=32):
    out = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        out.append((x, y))
    return out


def shape_home(sw):
    m = [0] * (W * W)
    draw_polyline(m, [(3.5, 10.5), (12, 3.5), (20.5, 10.5)], sw)
    draw_polyline(m, [(5.5, 9), (5.5, 19.5), (18.5, 19.5), (18.5, 9)], sw)
    draw_polyline(m, [(9.5, 19.5), (9.5, 14.5), (14.5, 14.5), (14.5, 19.5)], sw)
    return m


def shape_orders(sw):
    m = [0] * (W * W)
    for y in (6, 12, 18):
        draw_polyline(m, [(8, y), (20, y)], sw)
        _disc(m, 3.8 * SCALE, y * SCALE, 1.25 * SCALE)
    return m


def shape_user(sw):
    m = [0] * (W * W)
    draw_circle_stroke(m, 12, 8, 3.6, sw)
    b1 = _cubic((4.5, 20), (5.9, 16.6), (8.7, 15), (12, 15))
    b2 = _cubic((12, 15), (15.3, 15), (18.1, 16.6), (19.5, 20))
    draw_polyline(m, b1 + b2[1:], sw)
    return m


def write_png(path, mask, rgb):
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter type 0
        for x in range(SIZE):
            cov = sum(
                mask[(y * SS + dy) * W + (x * SS + dx)]
                for dy in range(SS) for dx in range(SS)
            )
            alpha = round(cov * 255 / (SS * SS))
            raw.extend((rgb[0], rgb[1], rgb[2], alpha))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    blob = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
    path.write_bytes(blob)


def main():
    out = pathlib.Path(__file__).resolve().parents[1] / "assets" / "tabbar"
    out.mkdir(parents=True, exist_ok=True)
    shapes = {"home": shape_home, "orders": shape_orders, "mine": shape_user}
    for name, fn in shapes.items():
        write_png(out / f"{name}.png", fn(1.8), NORMAL_RGB)
        write_png(out / f"{name}-active.png", fn(2.0), ACTIVE_RGB)
        print("wrote", (out / f"{name}.png").relative_to(out.parents[1]), (out / f"{name}-active.png").name)


if __name__ == "__main__":
    main()
