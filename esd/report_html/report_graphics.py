"""Standalone SVG figures for the ESD report. No fonts or IDs shared across figures."""
from math import log10

from make_esd_schematics import GROUND, INK, MUTED, PAD, glyph, svg_start, svg_text

FLOW = "#00765e"


def strike(digital=False, negative=False):
    """Keep the same pad, branch and internal-node positions in all three views.

    Arrows show conventional current, never the polarity of the applied voltage.
    With a reverse-biased plate we show a voltage, not current into the oxide.
    """
    if digital:
        title = "Positive strike on a digital input"
        desc = "If snapback starts, the discharge branch carries current from the pad to ground."
    elif negative:
        title = "Negative strike on a diffusion plate"
        desc = "Conventional current runs from ground through the forward-biased diode to the negative pad."
    else:
        title = "Positive strike on CAP1B or CAP2B"
        desc = "The plate diode is reverse-biased. The internal gate can rise with the pad voltage."
    s = [svg_start(560, 255, title, desc)]
    conducting = digital or negative
    branch = FLOW if conducting else "#77898b"
    left = FLOW if conducting else PAD
    right = INK if conducting else PAD

    def line(path, colour, width=3):
        s.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="{width}"/>')

    def arrow(x, y, angle):
        s.append(f'<path transform="translate({x} {y}) rotate({angle})" d="M-8 -8L9 0L-8 8Z" fill="{FLOW}"/>')

    # In the RESET example the receiver taps the drain end of the feed.
    # In the plate views the junction is halfway along the diffusion.
    s.extend([svg_text(60, 39, "− PAD" if negative else "+ PAD", 18, "middle", PAD, True),
              svg_text(477, 39, "Receiver" if digital else ("Internal node" if negative else "Input gate"),
                       18, "middle", right, True)])
    if digital:
        line("M60 68H145 M205 68H270", left, 4)
        s.extend([glyph("res", 175, 68, 3, left), svg_text(175, 42, "Feed", 16, "middle", MUTED),
                  svg_text(270, 42, "RX", 16, "middle", MUTED)])
        line("M270 68H477", right)
        line("M270 68V209", branch, 4)
        s.append('<rect x="207" y="113" width="126" height="48" rx="5" fill="#e4f5ee" '
                 f'stroke="{FLOW}" stroke-width="2"/>')
        s.append(svg_text(270, 143, "ggNMOS", 18, "middle", FLOW, True))
        s.append(svg_text(351, 143, "If triggered", 17, colour=MUTED))
        arrow(108, 68, 0)
        arrow(270, 187, 90)
    else:
        line("M60 68H145 M205 68H270", left, 4)
        line("M270 68H335 M395 68H477", right)
        line("M270 68V209", branch, 4 if negative else 2)
        s.extend([glyph("res", 175, 68, 3, left), glyph("res", 365, 68, 3, right),
                  svg_text(175, 42, "Ra", 16, "middle", MUTED),
                  svg_text(365, 42, "Rb", 16, "middle", MUTED),
                  glyph("diode", 270, 137, 2, branch),
                  svg_text(301, 143, "Forward bias" if negative else "Reverse bias", 17,
                           colour=branch if negative else MUTED, bold=True)])
        if negative:
            arrow(108, 68, 180)
            arrow(270, 184, -90)
        else:
            s.append(svg_text(477, 99, "V rises", 17, "middle", PAD, True))

    s.extend([glyph("port", 60, 68, colour=left), glyph("port", 477, 68, colour=right),
              f'<circle cx="270" cy="68" r="5" fill="{left}"/>',
              glyph("gnd", 270, 209, colour=GROUND),
              svg_text(302, 225, "GND · 14", 16, colour=GROUND, bold=True), "</svg>"])
    return "\n".join(s)


def cap_network():
    """Board proposal for one filter pair; green boxes denote added parts."""
    s = [svg_start(480, 236, "Proposed shunts for CAP2A and CAP2B",
                   "C11 stays between pins 3 and 4. Each pin has a separate TVS to ground."),
         f'<path d="M50 83H210 M270 83H430" stroke="{INK}" stroke-width="3" fill="none"/>',
         glyph("capa", 240, 83, 3),
         svg_text(240, 32, "C11", 18, "middle", INK, True),
         svg_text(240, 55, "470 pF", 17, "middle", MUTED)]
    for pin, x, label in [(50, 105, "3 · CAP2A"), (430, 375, "4 · CAP2B")]:
        s.extend([svg_text(x, 60, label, 18, "middle", PAD, True),
                  glyph("port", pin, 83, colour=PAD),
                  f'<path d="M{x} 83V181" stroke="{FLOW}" stroke-width="3"/>',
                  f'<circle cx="{x}" cy="83" r="5" fill="{INK}"/>',
                  f'<rect x="{x-42}" y="111" width="84" height="42" rx="5" fill="#e4f5ee" '
                  f'stroke="{FLOW}" stroke-width="2"/>',
                  svg_text(x, 139, "TVS", 18, "middle", FLOW, True),
                  glyph("gnd", x, 181, colour=GROUND),
                  svg_text(x, 220, "GND", 15, "middle", GROUND, True)])
    return "\n".join(s + ["</svg>"])


def response_plot(runs):
    """Plot the raw LP/voice traces, on a common dB scale near the filter corner."""
    s = [svg_start(880, 355, "Low-pass gain near cutoff, RES15",
                   "The 20 pF curve almost coincides with the baseline. At 100 nA leakage the peak moves right.")]
    # Same division as external_pcb/runner.py:ac_case. Limit the frequency
    # range to the resonance and rolloff so the leakage effect is legible.
    def x(hz):
        return 72 + 776 * log10(hz / 50) / log10(2000 / 50)

    def y(db):
        return 64 + 230 * (10 - db) / 40

    for hz, label in [(50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1k"), (2000, "2k")]:
        s.append(f'<path d="M{x(hz):.1f} 64V294" stroke="#d9e3df"/>')
        s.append(svg_text(round(x(hz)), 319, label, 16, "middle", MUTED))
    for db in (10, 0, -10, -20, -30):
        s.append(f'<path d="M72 {y(db)}H848" stroke="{"#8ea5a1" if db == 0 else "#d9e3df"}"/>')
        s.append(svg_text(58, y(db)+5, str(db).replace("-", "−"), 16, "end", MUTED))
    s.extend([svg_text(28, 38, "dB", 16, "middle", MUTED, True),
              svg_text(460, 346, "Frequency (Hz)", 16, "middle", MUTED)])
    for case, colour, dash, pos, caption in [
        ("base_oct_RES15", INK, "", 110, "Baseline"),
        ("cap_cj20", "#008d75", "9 7", 315, "20 pF per pin"),
        ("leak_cap_100nA", PAD, "3 6", 565, "100 nA per pin"),
    ]:
        points = []
        with (runs / f"{case}_ac.tsv").open() as f:
            header = next(f).split()
            vi, li = header.index("v(voice)"), header.index("v(lp)")
            for line in f:
                data = line.split()
                hz = float(data[0])
                if 50 <= hz <= 2000:
                    voice = complex(float(data[vi]), float(data[vi+1]))
                    lp = complex(float(data[li]), float(data[li+1]))
                    points.append(f"{x(hz):.2f},{y(20*log10(abs(lp/voice))):.2f}")
        style = f'fill="none" stroke="{colour}" stroke-width="3.5" stroke-linecap="round"'
        if dash:
            style += f' stroke-dasharray="{dash}"'
        s.extend([f'<path d="M{pos} 32h45" {style}/>',
                  svg_text(pos+57, 38, caption, 17, colour=colour, bold=True),
                  f'<polyline points="{" ".join(points)}" {style}/>'])
    return "\n".join(s + ["</svg>"])
