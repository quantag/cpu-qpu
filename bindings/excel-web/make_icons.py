# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Draws the icons of QNative for Excel on the web (icon-16.png ... icon-80.png, and icon-300.png for the Marketplace): a blue tile with a white Q, its tail
a qubit's arrow. Needs cairocffi (pip install cairocffi).

    python3 bindings/excel-web/make_icons.py"""
import math
import os

import cairocffi as cairo

HERE = os.path.dirname(os.path.abspath(__file__))


def icon(size):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    c = cairo.Context(s)
    c.scale(size / 64, size / 64)
    r = 12                                       # the tile, rounded
    c.new_sub_path()
    c.arc(64 - r, r, r, -math.pi / 2, 0)
    c.arc(64 - r, 64 - r, r, 0, math.pi / 2)
    c.arc(r, 64 - r, r, math.pi / 2, math.pi)
    c.arc(r, r, r, math.pi, 3 * math.pi / 2)
    c.close_path()
    c.set_source_rgb(0x1b / 255, 0x4f / 255, 0x9c / 255)
    c.fill()
    c.set_source_rgb(1, 1, 1)                    # the Q: a ring and a tail
    c.set_line_width(7 if size > 20 else 9)
    c.arc(30, 30, 16, 0, 2 * math.pi)
    c.stroke()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(38, 38)
    c.line_to(50, 50)
    c.stroke()
    if size > 20:                                # a point on the ring: the state
        c.arc(30, 14, 5, 0, 2 * math.pi)
        c.set_source_rgb(0xf9 / 255, 0xab / 255, 0x00 / 255)
        c.fill()
    s.write_to_png(os.path.join(HERE, f"icon-{size}.png"))


if __name__ == "__main__":
    for n in (16, 32, 64, 80, 300):            # 300: the logo for the Marketplace listing
        icon(n)
    print("icon-16.png, icon-32.png, icon-64.png, icon-80.png, icon-300.png")
