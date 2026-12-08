"""Build the IVFlow final BTP poster (A1 landscape) as an editable PPTX and a print PDF.

One layout, two outputs: every element is placed in millimetres here, then written by
`write_pptx` (python-pptx, editable in PowerPoint / Canva) and `write_html` (rendered to
PDF with headless Edge). Text heights are measured with the Arial font files so that
boxes are sized to their content.

    python build_poster.py            # writes IVFlow_BTP_poster.pptx, poster.html, IVFlow_BTP_poster.pdf
"""
import base64, html, os, re, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, "assets")
W, H = 841.0, 594.0                     # A1 landscape, mm
PT = 25.4 / 72                          # mm per point
SIM_URL = "https://claude.ai/artifact/HG1Qwn5SW2CdyF9TroF4qh"

# palette (matches the final report: navy + teal; amber for caveats)
NAVY, TEAL, TEAL_D, TEAL_L, TEAL_M = "1E3A5F", "1F7A8C", "17606E", "E4F1F3", "B9DDE3"
BODY, MUTED, LINE = "1F2933", "5B6B7A", "D5DEE3"
AMBER, AMBER_L = "8A5A12", "FBF1DF"
GOOD, WARN, NEUT = "2E7D32", "B7791F", "8A96A3"
WHITE = "FFFFFF"

# ---------------------------------------------------------------- text measuring
FONT_FILES = {(0, 0): "arial.ttf", (1, 0): "arialbd.ttf", (0, 1): "ariali.ttf", (1, 1): "arialbi.ttf"}
_fc = {}
def _font(size, b, i):
    k = (round(size * 20), b, i)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join("C:/Windows/Fonts", FONT_FILES[(b, i)]), k[0])
    return _fc[k]
def text_w(s, size, b=0, i=0):          # width in pt
    return _font(size, b, i).getlength(s) / 20


def P(text, size=20, lead=None, bullet=False, color=BODY, italic=False, bold=False,
      after=None, align="l", bu_color=TEAL):
    """Paragraph. **bold** marks bold runs; {c:HEX}text{/c} colours a run."""
    runs = []
    for k, seg in enumerate(text.split("**")):
        for part in re.split(r"(\{c:[0-9A-F]{6}\}.*?\{/c\})", seg):
            if not part:
                continue
            m = re.match(r"\{c:([0-9A-F]{6})\}(.*?)\{/c\}", part)
            runs.append({"t": m.group(2) if m else part, "b": int(bold or k % 2 == 1),
                         "i": int(italic), "c": m.group(1) if m else color})
    return {"runs": runs, "size": size, "lead": lead or round(size * 1.27, 1), "bullet": bullet,
            "after": size * 0.35 if after is None else after, "align": align, "bu_color": bu_color}


def bullet_indent(p):                   # pt
    return p["size"] * 1.05 if p["bullet"] else 0


def wrap_lines(p, width_pt):
    avail = width_pt * 0.975 - bullet_indent(p)
    words = []
    for r in p["runs"]:
        for w in re.findall(r"[^ ]+ *| +", r["t"]):
            words.append((w, r))
    lines, cur = 1, 0.0
    for w, r in words:
        ww = text_w(w.rstrip(" "), p["size"], r["b"], r["i"])
        sp = text_w(w, p["size"], r["b"], r["i"]) - ww
        if cur > 0 and cur + ww > avail:
            lines += 1
            cur = 0.0
        cur += ww + sp
    return lines


def pars_height(pars, width_mm):       # mm
    h = 0.0
    for k, p in enumerate(pars):
        h += wrap_lines(p, width_mm / PT) * p["lead"]
        if k < len(pars) - 1:
            h += p["after"]
    return h * PT


# ---------------------------------------------------------------- layout model
E = []      # elements, drawn in order
def text(x, y, w, pars, h=None, valign="t", name=None):
    hh = h if h is not None else pars_height(pars, w) + 1.0
    E.append({"t": "text", "x": x, "y": y, "w": w, "h": hh, "pars": pars, "valign": valign, "name": name})
    return hh
def rect(x, y, w, h, fill=None, line=None, lw=0.75, radius=0, dash=False, name=None):
    E.append({"t": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill, "line": line, "lw": lw,
              "radius": radius, "dash": dash, "name": name})
def arrow(x1, y1, x2, y2, color=TEAL, lw=2.0, dash=False, head=True):
    E.append({"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "lw": lw,
              "dash": dash, "head": head})
def image(path, x, y, w=None, h=None, border=None, name=None):
    iw, ih = Image.open(path).size
    if w is None:
        w = h * iw / ih
    if h is None:
        h = w * ih / iw
    E.append({"t": "img", "path": path, "x": x, "y": y, "w": w, "h": h, "border": border, "name": name})
    return w, h
def table(x, y, cols, rows, head_fill=TEAL, size=17, pad=2.4, zebra=TEAL_L, name=None):
    """rows: list of rows, each a list of cell paragraph lists; first row is the header."""
    heights = []
    for r in rows:
        heights.append(max(pars_height(c, cw - 2 * pad) for c, cw in zip(r, cols)) + 2 * pad + 0.6)
    E.append({"t": "table", "x": x, "y": y, "cols": cols, "rows": rows, "heights": heights,
              "head_fill": head_fill, "zebra": zebra, "pad": pad, "name": name})
    return sum(heights)
def chart(x, y, w, h, cats, vals, labels, name=None):
    E.append({"t": "chart", "x": x, "y": y, "w": w, "h": h, "cats": cats, "vals": vals,
              "labels": labels, "name": name})


# ---------------------------------------------------------------- content
M, G = 14.0, 12.0
CW = (W - 2 * M - 2 * G) / 3
COLX = [M, M + CW + G, M + 2 * (CW + G)]
TOP, BOTTOM = 80.0, H - 10.0
SEC_H, SEC_GAP, BLOCK_GAP = 12.5, 5.0, 8.0
col_y = [TOP, TOP, TOP]


def section(c, title):
    x, y = COLX[c], col_y[c]
    rect(x, y, CW, SEC_H, fill=TEAL, radius=2.2, name=f"Section: {title}")
    text(x + 4.5, y, CW - 9, [P(title, 26, bold=True, color=WHITE, after=0)], h=SEC_H, valign="m")
    col_y[c] = y + SEC_H + SEC_GAP


def flow(c, pars, gap=BLOCK_GAP * 0.6, x_off=0.0, w=None):
    w = w or CW - x_off
    h = text(COLX[c] + x_off, col_y[c], w, pars)
    col_y[c] += h + gap
    return h


def note(c, msg, gap=BLOCK_GAP):
    pars = [P(msg, 16, italic=True, color=AMBER, after=0)]
    h = pars_height(pars, CW - 9) + 6
    rect(COLX[c], col_y[c], CW, h, fill=AMBER_L, radius=2)
    text(COLX[c] + 4.5, col_y[c] + 3, CW - 9, pars)
    col_y[c] += h + gap


def field_visits(c):
    """Infographic: where we went, and the three suggestions that shaped the design."""
    section(c, "Field visits: what doctors and staff told us")
    x0, y0 = COLX[c], col_y[c]

    # --- band: where we went
    bh = 21
    rect(x0, y0, CW, bh, fill=NAVY, radius=2.5, name="Field visits band")
    big = lambda s: [P(s, 42, bold=True, color=WHITE, after=0, lead=44)]
    lab = lambda a, b: [P(a, 16, bold=True, color=WHITE, after=0), P(b, 14, color=TEAL_M, after=0)]
    text(x0 + 5, y0, 22, big("≈5"), h=bh, valign="m")
    text(x0 + 28, y0, 50, lab("sites visited", "hospitals and clinics, Delhi"), h=bh, valign="m")
    rect(x0 + 82, y0 + 4, 0.5, bh - 8, fill=TEAL_M)
    icon("doctor", x0 + 87, y0 + 3, bh - 6)
    text(x0 + 105, y0, 92, lab("Apollo · Max · Sanjay Gandhi", "and smaller clinics"), h=bh, valign="m")
    rect(x0 + 200, y0 + 4, 0.5, bh - 8, fill=TEAL_M)
    text(x0 + 205, y0, 14, big("3"), h=bh, valign="m")
    text(x0 + 219, y0, CW - 221, lab("suggestions", "that shaped the design"), h=bh, valign="m")
    y = y0 + bh + 5

    # --- two cards: 3D design, accuracy
    pad, d, gap = 4.0, 16.0, 6.0
    cw = (CW - gap) / 2
    tw = cw - 2 * pad
    cards = [("design", "Feedback on our 3D design", "nurses and ward staff",
              "make it quick to fit, small enough for a crowded IV stand, and able to take the IV sets "
              "already in use.",
              "hinged door and a moulded chamber holder; one slim housing; the tubing passes through "
              "unchanged."),
             ("accuracy", "Doctor: accuracy comes first", "advice from a doctor",
              "the drop count and the flow rate must be accurate, or the alarms cannot be trusted.",
              "fixed sensor openings in a black, light-shielded insert: ≈95 % now; a written "
              "validation protocol is next.")]
    heard = [[P("**We heard:** " + k[3], 16, after=0)] for k in cards]
    did = [[P("**{c:%s}We did:{/c}** %s" % (TEAL_D, k[4]), 16, after=0)] for k in cards]
    hh = max(pars_height(p, tw) for p in heard)
    dh = max(pars_height(p, tw - 6) for p in did) + 6
    ch = pad + d + 3.5 + hh + 3.5 + dh + pad
    for k, (ic, title, who, _, _) in enumerate(cards):
        x = x0 + k * (cw + gap)
        rect(x, y, cw, ch, fill=WHITE, line=TEAL_M, lw=1.5, radius=3, name=f"Card: {title}")
        icon(ic, x + pad, y + pad, d)
        text(x + pad + d + 4, y + pad, tw - d - 4, [P(title, 19, bold=True, color=NAVY, after=1),
                                                     P(who, 14, color=MUTED, after=0)], h=d, valign="m")
        text(x + pad, y + pad + d + 3.5, tw, heard[k])
        yd = y + pad + d + 3.5 + hh + 3.5
        rect(x + pad, yd, tw, dh, fill=TEAL_L, radius=2)
        text(x + pad + 3, yd + 3, tw - 6, did[k])
    y += ch + 5

    # --- alarm card, full width, two triggers
    rect(x0, y, CW, 10, fill=TEAL_L, radius=3, name="Card: alarm system")   # height patched below
    card = E[-1]
    icon("alarm", x0 + pad, y + pad, d)
    text(x0 + pad + d + 4, y + pad, CW - 2 * pad - d - 4, [
        P("Doctor: build in an alarm system with two triggers", 19, bold=True, color=NAVY, after=1),
        P("so that neither the patient nor the drip is left unattended", 14, color=MUTED, after=0)], h=d,
        valign="m")
    yp = y + pad + d + 4
    sw = (CW - 2 * pad - 5) / 2
    ip, sd = 3.5, 11.0
    stw = sw - 2 * ip
    # left: patient call
    lt = [P("A patient who feels discomfort (pain or swelling at the needle, a tight line) presses a call "
            "button: the buzzer sounds and the screen shows the call, so a nurse comes.", 15.5, after=0)]
    tag_l = [P("Planned · the board already has a button input", 14, italic=True, color=AMBER, after=0)]
    lh = sd + 3 + pars_height(lt, stw) + 3 + pars_height(tag_l, stw - 6) + 4
    # right: automatic alarms
    chips = [("empty", "Bottle empty"), ("stop", "Flow stopped"), ("rate", "Wrong drip rate"),
             ("battery", "Low battery")]
    chh, chg = 10.0, 3.0
    chw = (stw - chg) / 2
    tag_r = [P("Buzzer + screen alert · all four run in our simulation", 14, italic=True, color=TEAL_D, after=0)]
    rh = sd + 3 + 2 * chh + chg + 3 + pars_height(tag_r, stw - 6) + 4
    ph = max(lh, rh) + 2 * ip
    for k, (ic, title) in enumerate([("patient", "Patient-call alarm"), ("auto", "Automatic alarms")]):
        x = x0 + pad + k * (sw + 5)
        rect(x, yp, sw, ph, fill=WHITE, line=TEAL_M, lw=1, radius=2.5, name=f"Panel: {title}")
        icon(ic, x + ip, yp + ip, sd)
        text(x + ip + sd + 3, yp + ip, stw - sd - 3, [P(title, 17.5, bold=True, color=NAVY, after=0)], h=sd,
             valign="m")
    # left content
    x = x0 + pad
    yy = yp + ip + sd + 3
    yy += text(x + ip, yy, stw, lt) + 2
    th = pars_height(tag_l, stw - 6) + 3
    rect(x + ip, yy, stw, th, fill=AMBER_L, radius=th / 2)
    text(x + ip + 3, yy + 1.5, stw - 6, tag_l)
    # right content
    x = x0 + pad + sw + 5
    yy = yp + ip + sd + 3
    for k, (ic, s) in enumerate(chips):
        cx = x + ip + (k % 2) * (chw + chg)
        cy = yy + (k // 2) * (chh + chg)
        rect(cx, cy, chw, chh, fill=TEAL_L, radius=chh / 2)
        icon(ic, cx + 2, cy + 1.5, chh - 3, bare=True)
        text(cx + chh + 1, cy, chw - chh - 2, [P(s, 15, bold=True, color=BODY, after=0)], h=chh, valign="m")
    yy += 2 * chh + chg + 3
    th = pars_height(tag_r, stw - 6) + 3
    text(x + ip + 1, yy + 1.5, stw - 6, tag_r)
    card["h"] = (yp + ph + pad) - y
    col_y[c] = y + card["h"] + 4
    note(c, "Informal visits, no recorded survey; a structured usability study with nurses is planned.")



def build():
    # ---------------- header
    rect(0, 0, W, 70, fill=TEAL_L, name="Header background")
    image(os.path.join(A, "logo_iiitd.png"), 20, 13, h=44, name="IIIT-Delhi logo")
    lw, _ = Image.open(os.path.join(A, "logo_cipd.png")).size, None
    cw_, ch_ = Image.open(os.path.join(A, "logo_cipd.png")).size
    image(os.path.join(A, "logo_cipd.png"), W - 20 - 40 * cw_ / ch_, 15, h=40, name="CIPD logo")
    hx, hw = 125, W - 250
    text(hx, 7, hw, [
        P("IVFlow: Smart IV Monitoring and Automatic Flow Control", 50, bold=True, color=NAVY, align="c", after=2),
        P("From Proof-of-Concept to a Compact, Field-Informed Device", 32, color=TEAL_D, align="c", after=8),
        P("Balvinder Kumar, Karanpreet Singh, Dr. Anuj Grover", 24, bold=True, align="c", after=2),
        P("balvinder23166@iiitd.ac.in · karanpreet23274@iiitd.ac.in · anuj@iiitd.ac.in", 19, color=TEAL_D,
          align="c", after=0),
    ], name="Title block")

    # ================= column 1
    c = 0
    section(c, "Introduction")
    flow(c, [
        P("Most wards in India still run gravity IV sets, set by hand with a roller clamp. The flow drifts "
          "when the bottle height changes, the patient moves or the tube bends, and a nurse looking after "
          "many patients can only check each set now and then. Infusion pumps solve this, but they are "
          "costly and found mostly in ICUs."),
        P("**IVFlow** is a low-cost add-on for a standard drip chamber. It counts drops optically, shows "
          "the flow rate and raises alarms; last semester it also corrected the flow with a motorised clamp.",
          after=0),
    ], gap=5)
    q = [P("This semester’s question:  **“Does it work?”**  →  **“Is it practical?”**",
           23, color=NAVY, after=0)]
    qh = pars_height(q, CW - 12) + 8
    rect(COLX[c], col_y[c], CW, qh, fill=TEAL_L, radius=2.5)
    text(COLX[c] + 6, col_y[c] + 4, CW - 12, q)
    col_y[c] += qh + BLOCK_GAP

    section(c, "Where we started: previous semester")
    half = (CW - 8) / 2
    y0 = col_y[c]
    h1 = text(COLX[c], y0, half, [
        P("LED–LDR drop counting → mL/h", 18, bullet=True, after=2),
        P("Servo pinch clamp, closed loop", 18, bullet=True, after=2),
        P("Load cell; empty-bottle and flow alerts", 18, bullet=True, after=2),
        P("20×4 LCD + Wi-Fi web dashboard", 18, bullet=True, after=0)])
    h2 = text(COLX[c] + half + 8, y0, half, [
        P("**What held it back:** two boxes and loose wires, a 6.8 × 7.0 cm board, sensor "
          "alignment that depended on the clip, and no input from users yet.", 18, after=0)])
    col_y[c] = y0 + max(h1, h2) + BLOCK_GAP

    field_visits(c)

    section(c, "Interactive 3D simulation")
    y0 = col_y[c]
    simw = 88
    _, simh = image(os.path.join(A, "sim_screenshot.jpg"), COLX[c], y0, w=simw, border=LINE, name="Simulation screenshot")
    qr = 40
    image(os.path.join(A, "qr_simulation.png"), COLX[c] + simw + 6, y0, w=qr, name="QR code to the simulation")
    rx = COLX[c] + simw + 6 + qr + 5
    text(rx, y0, CW - (rx - COLX[c]), [P("**Scan to try it**", 19, color=NAVY, after=3),
                                       P("Drops being counted, the live sensor signal, the OLED and every alarm, "
                                         "in your browser.", 16, after=0)])
    text(COLX[c] + simw + 6, y0 + qr + 2, CW - simw - 6, [
        P("Live demo at our stall. A model of the planned firmware, not measured data.", 14, italic=True,
          color=MUTED, after=0)])
    col_y[c] = y0 + max(simh, qr + 16) + BLOCK_GAP


    # ================= column 2
    c = 1
    section(c, "Design evolution: from two boxes to one device")
    stages = [("evo1_poc.jpg", "Proof of concept", "two boxes, loose wires"),
              ("evo2_cad_v1.jpg", "CAD v1", "one box; no access to fit the sensors"),
              ("evo3_cad_v2.jpg", "CAD v2", "rounded slim body, smoked face"),
              ("evo4_printed.jpg", "Printed prototype", "hinged door, black sensor insert"),
              ("evo5_final.jpg", "Final design", "pearl white, black acrylic face, OLED")]
    hs = [48, 55, 62, 69, 76]
    ws = [h * 0.72 for h in hs]
    eg = (CW - sum(ws)) / (len(ws) - 1)
    y0 = col_y[c]
    ground = y0 + hs[-1]
    x = COLX[c]
    xs = []
    for k, (f, t, s) in enumerate(stages):
        image(os.path.join(A, f), x, ground - hs[k], w=ws[k], border=LINE, name=f"Design stage {k + 1}: {t}")
        xs.append(x)
        x += ws[k] + eg
    for k in range(len(stages) - 1):
        ya = ground - hs[k] / 2
        arrow(xs[k] + ws[k] + 1.5, ya, xs[k + 1] - 1.8, ya, color=TEAL, lw=3)
    rect(COLX[c], ground + 1.5, CW, 1.6, fill=NAVY, name="Ground line")
    yc = ground + 5
    capw = ws[0] + eg - 2
    for k, (f, t, s) in enumerate(stages):
        cx = xs[k] + ws[k] / 2
        bw = max(capw, ws[k])
        r = 3.3
        rect(cx - r, yc, 2 * r, 2 * r, fill=TEAL, radius=r)
        text(cx - r, yc, 2 * r, [P(str(k + 1), 13, bold=True, color=WHITE, align="c", after=0)], h=2 * r,
             valign="m")
        tx_ = min(max(cx - bw / 2, COLX[c]), COLX[c] + CW - bw)
        text(tx_, yc + 2 * r + 1.5, bw, [P(t, 15, bold=True, color=NAVY, align="c", after=0.5),
                                                  P(s, 13.5, color=MUTED, align="c", after=0)])
    caph = max(pars_height([P(t, 15, after=0.5), P(s, 13.5, after=0)], capw) for _, t, s in stages)
    text(COLX[c], y0, 120, [P("previous semester  →  this semester", 14, italic=True, color=MUTED, after=0)])
    col_y[c] = yc + 2 * 3.3 + 1.5 + caph + 5
    flow(c, [
        P("The IV line enters through a U-notch at the top; a hinged door with a snap latch closes over it.",
          18, bullet=True, after=3),
        P("A **black printed insert** holds the drip chamber between the LED and LDR openings: the same beam "
          "path every time, and less room light.", 18, bullet=True, after=3),
        P("**Fitting takes 3 steps:** open the door, seat the chamber, close the door.", 18, bullet=True, after=0),
    ], gap=BLOCK_GAP)

    section(c, "Upgraded PCB")
    y0 = col_y[c]
    x0 = COLX[c]
    # board outlines at actual size: previous 68 x 70 mm, new 46 x 41.5 mm
    rect(x0, y0, 68, 70, fill="EEF1F4", line=NEUT, lw=1.5, dash=True, name="Previous board outline (actual size)")
    rect(x0, y0 + 70 - 41.5, 46, 41.5, fill=TEAL_M, line=TEAL, lw=2.25, name="New board outline (actual size)")
    text(x0 + 3, y0 + 3, 62, [P("Previous", 15, color=MUTED, after=0, align="r"),
                              P("6.8\u00a0×\u00a07.0\u00a0cm", 15, color=MUTED, after=0, align="r")])
    text(x0 + 3, y0 + 70 - 41.5 + 3, 41, [P("New", 15, bold=True, color=NAVY, after=0),
                                          P("4.6\u00a0×\u00a04.15\u00a0cm", 15, bold=True, color=NAVY, after=0)])
    text(x0, y0 + 71.5, 68, [P("Outlines at actual size", 14, italic=True, color=MUTED, after=0, align="c")])
    pcb_w = 74
    _, pcb_h = image(os.path.join(A, "pcb_top.jpg"), x0 + 74, y0, w=pcb_w, border=LINE, name="Render: upgraded PCB")
    text(x0 + 74, y0 + pcb_h + 1.5, pcb_w, [P("Upgraded board (KiCad render)", 14, italic=True, color=MUTED,
                                               after=0, align="c")])
    sx = x0 + 74 + pcb_w + 6
    text(sx, y0 - 2, CW - (sx - x0), [
        P("−59.9\u00a0%", 58, bold=True, color=TEAL, after=0, lead=64),
        P("board area", 20, color=NAVY, bold=True, after=6),
        P("47.60\u00a0cm² → 19.09\u00a0cm², 2.5× smaller. The smaller board is what made one slim housing "
          "possible.", 18, after=0),
    ], name="PCB stat")
    col_y[c] = y0 + 78
    flow(c, [
        P("**On the board:** ESP32-C3 SuperMini · connectors for the 4-LDR drop sensor and the green LED · "
          "0.96″ OLED · Li-Po battery with USB-C charging, automatic USB/battery switching and battery-level "
          "sensing · buzzer and button · spare header for the clamp servo.", after=5),
        P("2-layer board designed in KiCad; design-rule check clean; fabrication files ready to order.",
          18, color=MUTED, after=0),
    ], gap=BLOCK_GAP)

    section(c, "System architecture")
    y0 = col_y[c]
    bx = COLX[c]
    lw_, cw2, rw = 70, 92, 70
    gx = (CW - lw_ - cw2 - rw) / 2
    def box(x, y, w, h, label, size=16, fill=WHITE, line=TEAL, dash=False, bold=False, color=BODY):
        rect(x, y, w, h, fill=fill, line=line, lw=1.5, radius=2, dash=dash)
        text(x + 2.5, y, w - 5, [P(label, size, after=0, align="c", bold=bold, color=color)], h=h, valign="m")
    ih_ = 25
    ins = [("4-LDR drop sensor + green LED", TEAL_L, TEAL), ("Button", TEAL_L, TEAL),
           ("Battery level sensing", TEAL_L, TEAL), ("Li-Po + USB-C charging", "F3F5F7", NEUT)]
    outs = [("OLED screen", False), ("Buzzer alarms", False), ("Servo pinch clamp", True), ("Wi-Fi dashboard", True)]
    for k, (s, f, l) in enumerate(ins):
        box(bx, y0 + k * (ih_ + 4), lw_, ih_, s, fill=f, line=l)
    ch = 4 * ih_ + 3 * 4
    cx = bx + lw_ + gx
    rect(cx, y0, cw2, ch, fill=WHITE, line=NAVY, lw=1.5, radius=2)
    text(cx + 4, y0, cw2 - 8, [P("ESP32-C3 on the compact PCB", 18, bold=True, color=NAVY, align="c", after=6),
                              P("counts drops", 16, align="c", after=2),
                              P("drops/min · mL/h", 16, align="c", after=2),
                              P("volume infused · time left", 16, align="c", after=2),
                              P("alarm checks", 16, align="c", after=0)], h=ch, valign="m")
    ox = cx + cw2 + gx
    for k, (s, d) in enumerate(outs):
        box(ox, y0 + k * (ih_ + 4), rw, ih_, s, dash=d, line=NEUT if d else TEAL, color=MUTED if d else BODY,
            fill=WHITE if d else TEAL_L)
    for k in range(4):
        yy = y0 + k * (ih_ + 4) + ih_ / 2
        arrow(bx + lw_ + 0.5, yy, cx - 0.8, yy, color=NEUT if k == 3 else TEAL)
    for k, (_, d) in enumerate(outs):
        yy = y0 + k * (ih_ + 4) + ih_ / 2
        arrow(cx + cw2 + 0.5, yy, ox - 0.8, yy, color=NEUT if d else TEAL, dash=d)
    col_y[c] = y0 + ch + 3
    flow(c, [P("Dashed: built last semester, to be connected to the new board next.  "
               "Flow (mL/h) = drops/min ÷ drop factor × 60", 15, color=MUTED, after=0)], gap=0)

    # ================= column 3
    c = 2
    section(c, "Sensor development")
    chart(COLX[c], col_y[c], CW, 70, ["Stage 1", "Stage 2", "Stage 3", "Stage 4", "Stage 5"],
          [0.60, 0.65, 0.78, 0.87, 0.95], {0: "≈60\u00a0%", 4: "≈95\u00a0%"}, name="Chart: drop-detection accuracy")
    col_y[c] += 72
    flow(c, [P("Drop-detection accuracy rose about 35 points over five development stages "
               "(≈60 → 65 → 78 → 87 → 95\u00a0%). Fixed alignment and light shielding in the new insert helped "
               "most. At ≈95\u00a0%, about 1 drop in 20 is missed or miscounted (≈5\u00a0% flow error), so "
               "sensing stays the top priority.", 19, after=0)], gap=4)
    note(c, "Approximate milestones recalled by the team; trial conditions were not recorded. "
            "Protocol-based validation is planned.")

    section(c, "Status at the end of the project")
    dot = lambda col, s: [P("{c:%s}●{/c}  %s" % (col, s), 16, after=0)]
    S = lambda s: [P(s, 16, after=0)]
    hd = lambda s: [P(s, 16, bold=True, color=WHITE, after=0)]
    rows = [[hd("Subsystem"), hd("Status")],
            [S("Optical drop detection"), dot(GOOD, "Refined, ≈95\u00a0% (approximate)")],
            [S("Flow and volume calculation"), dot(GOOD, "Implemented")],
            [S("Integrated enclosure"), dot(GOOD, "Prototype printed; v2 design ready")],
            [S("Upgraded PCB"), dot(GOOD, "Designed, checks passed, ready to order")],
            [S("Servo clamp control"), dot(WARN, "Proof of concept; header ready on new board")],
            [S("Wi-Fi dashboard"), dot(WARN, "Proof of concept; link to new board next")],
            [S("Clinical validation"), dot(NEUT, "Not started")]]
    col_y[c] += table(COLX[c], col_y[c], [96, CW - 96], rows, name="Table: project status") + 4
    y0 = col_y[c]
    sw, sh = image(os.path.join(A, "sdg_3_9.png"), COLX[c] + CW - 33 * 1.382, y0, h=33, name="SDG 3 and 9")
    tw_ = CW - sw - 6
    rect(COLX[c], y0, tw_, 33, fill=NAVY, radius=2.5, name="TRL badge")
    text(COLX[c] + 5, y0, tw_ - 10, [P("TRL 4", 30, bold=True, color=WHITE, after=1),
                                     P("validated in the laboratory", 17, color=WHITE, after=0)], h=33, valign="m")
    col_y[c] = y0 + 33 + BLOCK_GAP

    section(c, "Future work")
    flow(c, [
        P("**Immediate:** accuracy validation with a written protocol; order and assemble the upgraded PCB; "
          "a timed installation usability test", 18, bullet=True, after=4),
        P("**Next revision:** servo clamp through the expansion header; Wi-Fi link to the dashboard; "
          "IR emitter + phototransistor option; air-bubble detection (concept); PID control", 18,
          bullet=True, after=4),
        P("**Longer term:** ISO 14971 risk file, IEC 60601-1 electrical safety, ethics-approved pilot, "
          "CDSCO regulatory pathway", 18, bullet=True, after=0),
    ], gap=BLOCK_GAP)

    section(c, "Lessons learned")
    flow(c, [P("**Go to users early** · **the enclosure is part of the sensor** · **board size drives product "
               "size** · **record every test**", 18, color=NAVY, after=0)], gap=BLOCK_GAP)

    section(c, "References")
    flow(c, [P(s, 13.5, color=MUTED, after=1.5) for s in [
        "[1] K. Singh, B. Kumar, IVFlow BTP report (8 credits), IIIT Delhi, 2026.",
        "[2] “Smart Intravenous Infusion Dosing System,” MDPI Applied Sciences, 2021.",
        "[3] “Opto-Electronic System for IV Drip Monitoring,” ScienceDirect.",
        "[4] “Flow Rate Measurement of Gravity Infusion System,” SCIRP JBiSE, 2024.",
        "[5] IEC 62366-1 (usability) and ISO 14971 (risk management) for medical devices."]], gap=0)


# ---------------------------------------------------------------- icons (Segoe UI Emoji, colour)
ICONS = {"design": "📐", "accuracy": "🎯", "alarm": "🔔", "patient": "🙋", "auto": "⚠", "doctor": "🩺",
         "hospital": "🏥", "empty": "💧", "stop": "🚫", "rate": "📈", "battery": "🪫"}


def make_icons():
    """Writes assets/icon_<name>.png: the emoji on a light teal disc, and icon_<name>_bare.png without it."""
    f = ImageFont.truetype("C:/Windows/Fonts/seguiemj.ttf", 200)
    for name, ch in ICONS.items():
        for disc in (True, False):
            n = 400
            im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            if disc:
                d.ellipse([4, 4, n - 5, n - 5], fill="#" + WHITE, outline="#" + TEAL_M, width=14)
            l, t, r, b = d.textbbox((0, 0), ch, font=f, embedded_color=True)
            s = 0.62 if disc else 0.92
            g = Image.new("RGBA", (r - l + 20, b - t + 20), (0, 0, 0, 0))
            ImageDraw.Draw(g).text((10 - l, 10 - t), ch, font=f, embedded_color=True)
            k = s * n / max(g.size)
            g = g.resize((round(g.width * k), round(g.height * k)), Image.LANCZOS)
            im.alpha_composite(g, ((n - g.width) // 2, (n - g.height) // 2))
            im = im.resize((200, 200), Image.LANCZOS)
            im.save(os.path.join(A, f"icon_{name}{'' if disc else '_bare'}.png"))


def icon(name, x, y, d, bare=False):
    image(os.path.join(A, f"icon_{name}{'_bare' if bare else ''}.png"), x, y, w=d, name=f"Icon: {name}")


# ---------------------------------------------------------------- QR code
def make_qr(path):
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    q = QRCode(None, QRErrorCorrectLevel.M)
    q.addData(SIM_URL)
    q.make()
    n, box, quiet = q.getModuleCount(), 20, 2
    im = Image.new("RGB", ((n + 2 * quiet) * box,) * 2, "white")
    d = ImageDraw.Draw(im)
    for r in range(n):
        for c in range(n):
            if q.isDark(r, c):
                d.rectangle([(c + quiet) * box, (r + quiet) * box, (c + quiet + 1) * box - 1,
                             (r + quiet + 1) * box - 1], fill="black")
    im.save(path)


# ---------------------------------------------------------------- PPTX writer
def write_pptx(path):
    from pptx import Presentation
    from pptx.util import Mm, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
    from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
    from pptx.enum.dml import MSO_LINE
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_MARKER_STYLE
    from pptx.oxml.ns import qn
    from lxml import etree

    rgb = lambda h: RGBColor.from_string(h)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Mm(W), Mm(H)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    AL = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}

    def fill_tf(tf, pars):
        for k, p in enumerate(pars):
            para = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
            para.alignment = AL[p["align"]]
            para.line_spacing = Pt(p["lead"])
            para.space_after = Pt(p["after"])
            if p["bullet"]:
                pPr = para._p.get_or_add_pPr()
                ind = int(Pt(bullet_indent(p)))
                pPr.set("marL", str(ind))
                pPr.set("indent", str(-ind))
                bc = etree.SubElement(pPr, qn("a:buClr"))
                etree.SubElement(bc, qn("a:srgbClr")).set("val", p["bu_color"])
                etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
                etree.SubElement(pPr, qn("a:buChar")).set("char", "•")
            for r in p["runs"]:
                run = para.add_run()
                run.text = r["t"]
                f = run.font
                f.name, f.size, f.bold, f.italic = "Arial", Pt(p["size"]), bool(r["b"]), bool(r["i"])
                f.color.rgb = rgb(r["c"])

    def frame(tf, valign="t"):
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE}[valign]

    for e in E:
        t = e["t"]
        if t == "rect":
            shp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if e["radius"] else MSO_SHAPE.RECTANGLE,
                                     Mm(e["x"]), Mm(e["y"]), Mm(e["w"]), Mm(e["h"]))
            if e["radius"]:
                shp.adjustments[0] = e["radius"] / min(e["w"], e["h"])
            if e["fill"]:
                shp.fill.solid()
                shp.fill.fore_color.rgb = rgb(e["fill"])
            else:
                shp.fill.background()
            if e["line"]:
                shp.line.color.rgb = rgb(e["line"])
                shp.line.width = Pt(e["lw"])
                if e["dash"]:
                    shp.line.dash_style = MSO_LINE.DASH
            else:
                shp.line.fill.background()
            shp.shadow.inherit = False
            if e["name"]:
                shp.name = e["name"]
        elif t == "text":
            tb = s.shapes.add_textbox(Mm(e["x"]), Mm(e["y"]), Mm(e["w"]), Mm(e["h"]))
            frame(tb.text_frame, e["valign"])
            fill_tf(tb.text_frame, e["pars"])
            if e["name"]:
                tb.name = e["name"]
        elif t == "img":
            pic = s.shapes.add_picture(e["path"], Mm(e["x"]), Mm(e["y"]), Mm(e["w"]), Mm(e["h"]))
            if e["border"]:
                pic.line.color.rgb = rgb(e["border"])
                pic.line.width = Pt(0.75)
            if e["name"]:
                pic.name = e["name"]
                pic._element.nvPicPr.cNvPr.set("descr", e["name"])
        elif t == "line":
            cn = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Mm(e["x1"]), Mm(e["y1"]), Mm(e["x2"]), Mm(e["y2"]))
            cn.line.color.rgb = rgb(e["color"])
            cn.line.width = Pt(e["lw"])
            if e["dash"]:
                cn.line.dash_style = MSO_LINE.DASH
            if e["head"]:
                ln = cn.line._get_or_add_ln()
                te = etree.SubElement(ln, qn("a:tailEnd"))
                te.set("type", "triangle"); te.set("w", "med"); te.set("len", "med")
        elif t == "table":
            rows, cols = e["rows"], e["cols"]
            gf = s.shapes.add_table(len(rows), len(cols), Mm(e["x"]), Mm(e["y"]), Mm(sum(cols)),
                                    Mm(sum(e["heights"])))
            if e["name"]:
                gf.name = e["name"]
            tbl = gf.table
            tbl.first_row, tbl.horz_banding = True, False
            for j, cw in enumerate(cols):
                tbl.columns[j].width = Mm(cw)
            for i, rh in enumerate(e["heights"]):
                tbl.rows[i].height = Mm(rh)
                for j in range(len(cols)):
                    cell = tbl.cell(i, j)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = rgb(e["head_fill"] if i == 0 else (e["zebra"] if i % 2 == 0 else WHITE))
                    cell.margin_left = cell.margin_right = Mm(e["pad"])
                    cell.margin_top = cell.margin_bottom = Mm(e["pad"] * 0.6)
                    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                    tf = cell.text_frame
                    tf.word_wrap = True
                    fill_tf(tf, rows[i][j])
        elif t == "chart":
            cd = CategoryChartData()
            cd.categories = e["cats"]
            cd.add_series("Approximate drop-detection accuracy", e["vals"])
            gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Mm(e["x"]), Mm(e["y"]), Mm(e["w"]), Mm(e["h"]), cd)
            if e["name"]:
                gf.name = e["name"]
            ch = gf.chart
            ch.has_legend = False
            ch.has_title = False
            ch.font.name, ch.font.size = "Arial", Pt(15)
            ch.font.color.rgb = rgb(MUTED)
            ser = ch.plots[0].series[0]
            ser.smooth = False
            ser.format.line.color.rgb = rgb(TEAL)
            ser.format.line.width = Pt(3.5)
            ser.marker.style = XL_MARKER_STYLE.CIRCLE
            ser.marker.size = 13
            ser.marker.format.fill.solid()
            ser.marker.format.fill.fore_color.rgb = rgb(TEAL)
            ser.marker.format.line.color.rgb = rgb(WHITE)
            ser.marker.format.line.width = Pt(2)
            for i, lab in e["labels"].items():
                dl = ser.points[i].data_label
                dl.position = XL_LABEL_POSITION.ABOVE if i else XL_LABEL_POSITION.BELOW
                dl.has_text_frame = True
                dl.text_frame.text = lab
                f = dl.text_frame.paragraphs[0].runs[0].font
                f.size, f.bold, f.name = Pt(18), True, "Arial"
                f.color.rgb = rgb(NAVY)
            va = ch.value_axis
            va.minimum_scale, va.maximum_scale, va.major_unit = 0, 1, 0.25
            va.has_major_gridlines = True
            va.major_gridlines.format.line.color.rgb = rgb("E3E8EC")
            va.major_gridlines.format.line.width = Pt(1)
            va.format.line.fill.background()
            va.tick_labels.number_format, va.tick_labels.number_format_is_linked = "0%", False
            va.tick_labels.font.size = Pt(15)
            ca = ch.category_axis
            ca.format.line.color.rgb = rgb("C9D2D8")
            ca.tick_labels.font.size = Pt(15)
    prs.core_properties.title = "IVFlow final BTP poster"
    prs.core_properties.author = "Karanpreet Singh, Balvinder Kumar"
    prs.save(path)


# ---------------------------------------------------------------- HTML writer
def write_html(path, check=False):
    def data_uri(p):
        ext = "png" if p.endswith(".png") else "jpeg"
        return f"data:image/{ext};base64," + base64.b64encode(open(p, "rb").read()).decode()

    def pars_html(pars):
        out = []
        for k, p in enumerate(pars):
            ind = bullet_indent(p)
            st = (f"font-size:{p['size']}pt;line-height:{p['lead']}pt;margin:0 0 {0 if k == len(pars) - 1 else p['after']}pt 0;"
                  f"padding-left:{ind}pt;text-align:{ {'l': 'left', 'c': 'center', 'r': 'right'}[p['align']] };")
            bu = (f"<span class='bu' style='color:#{p['bu_color']}'>•</span>" if p["bullet"] else "")
            runs = "".join(
                f"<span style='color:#{r['c']};font-weight:{700 if r['b'] else 400};"
                f"font-style:{'italic' if r['i'] else 'normal'}'>{html.escape(r['t'])}</span>" for r in p["runs"])
            out.append(f"<p style='{st}'>{bu}{runs}</p>")
        return "".join(out)

    body, svg = [], []
    for e in E:
        t = e["t"]
        if t == "rect":
            st = (f"left:{e['x']}mm;top:{e['y']}mm;width:{e['w']}mm;height:{e['h']}mm;"
                  f"background:{'#' + e['fill'] if e['fill'] else 'transparent'};border-radius:{e['radius']}mm;")
            if e["line"]:
                st += f"outline:{e['lw']}pt {'dashed' if e['dash'] else 'solid'} #{e['line']};outline-offset:-{e['lw'] / 2}pt;"
            body.append(f"<div class='r' style='{st}'></div>")
        elif t == "text":
            va = "center" if e["valign"] == "m" else "flex-start"
            body.append(f"<div class='tb' style='left:{e['x']}mm;top:{e['y']}mm;width:{e['w']}mm;height:{e['h']}mm;"
                        f"justify-content:{va}'><div>{pars_html(e['pars'])}</div></div>")
        elif t == "img":
            bd = f"outline:0.75pt solid #{e['border']};outline-offset:-0.375pt;" if e["border"] else ""
            body.append(f"<img alt='{html.escape(e['name'] or '')}' src='{data_uri(e['path'])}' style='left:{e['x']}mm;"
                        f"top:{e['y']}mm;width:{e['w']}mm;height:{e['h']}mm;{bd}'>")
        elif t == "line":
            dash = "stroke-dasharray='2.2 1.6'" if e["dash"] else ""
            mk = f"marker-end='url(#ah{e['color']})'" if e["head"] else ""
            svg.append(f"<line x1='{e['x1']}' y1='{e['y1']}' x2='{e['x2']}' y2='{e['y2']}' stroke='#{e['color']}' "
                       f"stroke-width='{e['lw'] * PT}' {dash} {mk}/>")
        elif t == "table":
            y = e["y"]
            for i, (row, rh) in enumerate(zip(e["rows"], e["heights"])):
                x = e["x"]
                bg = e["head_fill"] if i == 0 else (e["zebra"] if i % 2 == 0 else WHITE)
                for cell, cw in zip(row, e["cols"]):
                    body.append(f"<div class='tb' style='left:{x}mm;top:{y}mm;width:{cw}mm;height:{rh}mm;background:#{bg};"
                                f"justify-content:center;padding:0 {e['pad']}mm;box-sizing:border-box;"
                                f"border:0.5pt solid #fff'><div>{pars_html(cell)}</div></div>")
                    x += cw
                y += rh
        elif t == "chart":
            x, y, w, h = e["x"], e["y"], e["w"], e["h"]
            pl, pr, ptp, pb = 17, 6, 6, 10
            px0, px1, py0, py1 = x + pl, x + w - pr, y + ptp, y + h - pb
            n = len(e["vals"])
            X = lambda i: px0 + (px1 - px0) * (i + 0.5) / n
            Y = lambda v: py1 - (py1 - py0) * v
            g = []
            for v in (0, .25, .5, .75, 1):
                g.append(f"<line x1='{px0}' x2='{px1}' y1='{Y(v)}' y2='{Y(v)}' stroke='#{'C9D2D8' if v == 0 else 'E3E8EC'}' stroke-width='{PT}'/>")
                g.append(f"<text x='{px0 - 2.5}' y='{Y(v) + 1.8}' text-anchor='end' class='ax'>{int(v * 100)}%</text>")
            for i, cname in enumerate(e["cats"]):
                g.append(f"<text x='{X(i)}' y='{py1 + 7}' text-anchor='middle' class='ax'>{cname}</text>")
            pts = " ".join(f"{X(i)},{Y(v)}" for i, v in enumerate(e["vals"]))
            g.append(f"<polyline points='{pts}' fill='none' stroke='#{TEAL}' stroke-width='{3.5 * PT}' stroke-linejoin='round'/>")
            for i, v in enumerate(e["vals"]):
                g.append(f"<circle cx='{X(i)}' cy='{Y(v)}' r='{6.5 * PT}' fill='#{TEAL}' stroke='#fff' stroke-width='{2 * PT}'/>")
            for i, lab in e["labels"].items():
                yy = Y(e["vals"][i]) + (-4.5 if i else 8.5)
                g.append(f"<text x='{X(i)}' y='{yy}' text-anchor='middle' class='dl'>{lab}</text>")
            svg.append("".join(g))
    heads = "".join(
        f"<marker id='ah{c}' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='5' markerHeight='5' orient='auto-start-reverse'>"
        f"<path d='M0,0 L10,5 L0,10 z' fill='#{c}'/></marker>" for c in {e["color"] for e in E if e["t"] == "line"})
    chk = """<script>
      const bad=[];document.querySelectorAll('.tb').forEach((b,i)=>{const inner=b.firstElementChild;
        if(inner.scrollHeight>b.clientHeight+1||inner.scrollWidth>b.clientWidth+1){b.style.outline='2px solid red';
        bad.push(i+':'+inner.textContent.slice(0,40)+' need '+inner.scrollHeight+' have '+b.clientHeight)}});
      document.body.setAttribute('data-overflow',JSON.stringify(bad));</script>""" if check else ""
    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>IVFlow final BTP poster</title><style>
@page {{ size: {W}mm {H}mm; margin: 0 }}
html,body {{ margin:0; padding:0 }}
body {{ width:{W}mm; height:{H}mm; position:relative; overflow:hidden; font-family:Arial, Helvetica, sans-serif;
  color:#{BODY}; -webkit-print-color-adjust:exact; print-color-adjust:exact; font-kerning:none }}
.r,.tb,img {{ position:absolute }}
.tb {{ display:flex; flex-direction:column; overflow:hidden }}
.tb p {{ position:relative }}
.bu {{ position:absolute; left:0 }}
svg {{ position:absolute; left:0; top:0; width:{W}mm; height:{H}mm }}
.ax {{ font:{15 * PT}px Arial; fill:#{MUTED} }}
.dl {{ font:bold {18 * PT}px Arial; fill:#{NAVY} }}
</style></head><body>{''.join(body)}
<svg viewBox="0 0 {W} {H}"><defs>{heads}</defs>{''.join(svg)}</svg>{chk}</body></html>"""
    open(path, "w", encoding="utf-8").write(doc)


EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

if __name__ == "__main__":
    make_qr(os.path.join(A, "qr_simulation.png"))
    make_icons()
    build()
    for k, y in enumerate(col_y):
        print(f"column {k + 1} ends at {y:.1f} mm (limit {BOTTOM})")
    write_pptx(os.path.join(HERE, "IVFlow_BTP_poster.pptx"))
    write_html(os.path.join(HERE, "poster.html"))
    write_html(os.path.join(HERE, "poster_check.html"), check=True)
    pdf = os.path.join(HERE, "IVFlow_BTP_poster.pdf")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
                    "file:///" + os.path.join(HERE, "poster.html").replace("\\", "/")], check=True, timeout=180,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--dump-dom",
                        "file:///" + os.path.join(HERE, "poster_check.html").replace("\\", "/")],
                       capture_output=True, text=True, encoding="utf-8", timeout=180)
    m = re.search(r'data-overflow="([^"]*)"', r.stdout)
    print("overflowing text boxes:", html.unescape(m.group(1)) if m else "check failed")
    os.remove(os.path.join(HERE, "poster_check.html"))
    print("wrote", pdf)
