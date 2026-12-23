"""Draws the README's pictures: docs/images/hero.svg (an agent using a check) and docs/images/catch-*.svg (one card per
kind of bug). The numbers on the cards are findings gv-unreal reports on unreal/Example.
Run: python tools_dev/gen_readme_art.py"""
import html
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "images")
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,'Helvetica Neue',Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,Menlo,monospace"
BG, PANEL, LINE, SHAPE = "#12181f", "#1a222b", "#2c3743", "#3b4856"
INK, SOFT, BLUE, RED, GREEN = "#f0f4f8", "#9fb0c0", "#5aa9e6", "#ff6f61", "#4cc38a"


def text(x, y, s, size=20, fill=INK, weight=400, font=SANS, anchor="start"):
    return ('<text x="%s" y="%s" font-family="%s" font-size="%s" font-weight="%s" fill="%s" text-anchor="%s" xml:space="preserve">%s</text>'
            % (x, y, font, size, weight, fill, anchor, html.escape(s)))


def rect(x, y, w, h, fill=SHAPE, r=0, stroke="none", sw=0, extra=""):
    return '<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" stroke="%s" stroke-width="%s" %s/>' % (x, y, w, h, r, fill, stroke, sw, extra)


def line(x1, y1, x2, y2, stroke=SHAPE, sw=3, extra=""):
    return '<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" stroke-linecap="round" %s/>' % (x1, y1, x2, y2, stroke, sw, extra)


def circle(x, y, r, fill=SHAPE, stroke="none", sw=0, extra=""):
    return '<circle cx="%s" cy="%s" r="%s" fill="%s" stroke="%s" stroke-width="%s" %s/>' % (x, y, r, fill, stroke, sw, extra)


def measure(x1, x2, y, label, colour=RED):
    """A dimension line: two end ticks and the measured value above it."""
    return (line(x1, y, x2, y, colour, 2.5) + line(x1, y - 8, x1, y + 8, colour, 2.5) + line(x2, y - 8, x2, y + 8, colour, 2.5)
            + text((x1 + x2) / 2, y - 14, label, 22, colour, 600, anchor="middle"))


def svg(w, h, body, title):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img"><title>%s</title>\n%s\n</svg>\n'
            % (w, h, w, h, html.escape(title), "\n".join(body)))


def hero():
    b = [rect(0, 0, 1200, 500, BG, 20)]
    for i, s in enumerate(("AI agents can", "write your game.")):
        b.append(text(56, 146 + i * 58, s, 50, INK, 700))
    b.append(text(56, 262, "They can't see it.", 50, BLUE, 700))
    for i, s in enumerate(("48 checks look inside the running", "engine and answer with numbers", "your agent can act on.")):
        b.append(text(56, 330 + i * 34, s, 24, SOFT))
    x = 580
    b.append(rect(x, 48, 572, 404, PANEL, 14, LINE, 1.5))

    def said(y, s):
        return text(x + 32, y, "Agent", 18, BLUE, 600) + text(x + 32, y + 32, s, 23)
    b.append(said(92, "The gate is in. Players can walk through."))
    b.append(line(x, 150, x + 572, 150, LINE, 1.5))
    b.append(text(x + 32, 190, "gv-unreal level verify/level.json", 20, SOFT, font=MONO))
    b.append(rect(x + 32, 212, 72, 32, RED, 6) + text(x + 68, 235, "FAIL", 19, BG, 700, anchor="middle"))
    b.append(text(x + 120, 236, "Door_Gate is too narrow", 23, INK, 600))
    b.append(text(x + 120, 268, "A 1.00 m wide body is blocked 0.10 m in.", 21, SOFT))
    b.append(line(x, 298, x + 572, 298, LINE, 1.5))
    b.append(said(338, "Moved the fence and checked again."))
    b.append(rect(x + 32, 392, 72, 32, GREEN, 6) + text(x + 68, 415, "PASS", 19, BG, 700, anchor="middle"))
    b.append(text(x + 120, 416, "Every body fits. Every goal is reachable.", 21, SOFT))
    return svg(1200, 500, b, "An agent says a gate is done; Game-Dev-Verify measures that the player doesn't fit; the agent fixes it")


def person(x, y, s=1.0, fill=SOFT):
    """A standing figure, feet at (x, y)."""
    return ('<g transform="translate(%s %s) scale(%s)">' % (x, y, s) + circle(0, -132, 17, fill)
            + '<g stroke="%s" stroke-linecap="round" fill="none"><path d="M0 -98V-62" stroke-width="32"/>'
              '<path d="M-8 -52L-11 -7M8 -52L11 -7" stroke-width="13"/></g></g>' % fill)


def card(name, title, finding, art):
    b = [rect(0, 0, 600, 390, BG, 18), '<g>' + "".join(art) + '</g>',
         text(36, 318, title, 29, INK, 700), text(36, 354, finding, 22, SOFT)]
    return name, svg(600, 390, b, title + ": " + finding)


def level():
    # The doorway from above: two fence ends and a body wider than the gap.
    a = [rect(0, 118, 236, 34), rect(364, 118, 236, 34), circle(300, 196, 74, "none", RED, 3, 'stroke-dasharray="7 7"'), circle(300, 196, 22, SOFT),
         line(236, 100, 236, 60, LINE, 2), line(364, 100, 364, 60, LINE, 2)]
    a += [text(300, 66, "gate", 21, SOFT, anchor="middle"), line(244, 82, 356, 82, SOFT, 2), line(226, 196, 252, 196, RED, 2.5),
          line(348, 196, 374, 196, RED, 2.5), text(394, 203, "1.00 m", 24, RED, 600)]
    return card("level", "Doors nobody fits through", "A 1.00 m wide body is blocked at the gate.", a)


def anim():
    # A sword held at the right that runs through the torso.
    a = [line(120, 262, 480, 262, LINE, 3), person(300, 262, 1.4),
         line(412, 126, 236, 158, INK, 8), line(396, 108, 402, 150, INK, 7), line(326, 142, 277, 151, RED, 10)]
    a.insert(2, line(318, 142, 398, 134, SOFT, 15))  # the arm that holds it
    a += [line(300, 158, 356, 206, RED, 2.5), text(366, 216, "0.10 m", 24, RED, 600)]
    return card("anim", "Weapons through the body", "The sword goes 0.10 m into the spine.", a)


def ui():
    a = [rect(110, 44, 350, 216, PANEL, 8, SHAPE, 3)]
    for i, s in enumerate(("Play", "Options")):
        a += [rect(142, 80 + i * 56, 150, 40, SHAPE, 6), text(217, 107 + i * 56, s, 20, INK, anchor="middle")]
    a += [rect(402, 196, 138, 40, "none", 6, RED, 3, 'stroke-dasharray="7 6"'), rect(402, 196, 58, 40, RED, 6, extra='opacity="0.35"'),
          text(471, 223, "Credits", 20, INK, anchor="middle"), text(128, 244, "1280 x 800", 18, SOFT)]
    return card("ui", "Buttons off the screen", "Credits is cut off at 1280x800.", a)


def network():
    def screen(x, label, on):
        return (rect(x, 76, 180, 130, PANEL, 8, SHAPE, 3) + rect(x + 58, 109, 64, 64, GREEN if on else "none", 6, GREEN if on else RED, 3, "" if on else 'stroke-dasharray="7 6"')
                + text(x + 90, 242, label, 21, SOFT, anchor="middle"))
    a = [screen(72, "Server: painted", True), screen(348, "Client: not painted", False), line(268, 141, 332, 141, RED, 3, 'stroke-dasharray="2 10"')]
    return card("network", "Players out of sync", "The server painted the box. The client never saw it.", a)


def ai():
    a = [line(60, 222, 540, 222, LINE, 3), person(130, 222, 0.95, RED), person(470, 222, 0.95, SOFT), measure(150, 450, 98, "7.00 m"),
         line(150, 134, 196, 134, INK, 6)]
    a += [line(150, 246, 214, 246, GREEN, 4), text(228, 253, "reach 1.5 m", 20, GREEN)]
    return card("ai", "Enemies that cheat", "A melee hit landed from across the room.", a)


def travel():
    def level_box(x, name, gold, colour):
        return (rect(x, 72, 170, 142, PANEL, 10, SHAPE, 3) + text(x + 85, 110, name, 21, SOFT, anchor="middle") + circle(x + 46, 160, 15, "#e8b84a")
                + text(x + 72, 171, gold, 32, colour, 700))
    a = [level_box(82, "Cave", "250", INK), level_box(348, "Town", "100", RED), line(270, 143, 328, 143, SOFT, 3), '<path d="M318 133L330 143L318 153" fill="none" stroke="%s" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>' % SOFT]
    return card("travel", "Progress that disappears", "250 gold became 100 after a level change.", a)


if __name__ == "__main__":
    pictures = [("hero", hero())] + [("catch-" + n, s) for n, s in (level(), anim(), ui(), network(), ai(), travel())]
    for name, picture in pictures:
        with open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(picture)
    print("wrote %d pictures to %s" % (len(pictures), OUT))
