#!/usr/bin/env python3
"""Draw the six ESD sheets. Each placement drives both Xschem and the report SVG.

Run with --check-netlists to check the actual Xschem terminal order against the
intended circuit. These are explanatory circuits, not calibrated ESD models.
"""
import argparse
import os
import shutil
import subprocess
from collections import Counter
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SCH_DIR = HERE.parent / "xschem_esd"
REN_DIR = HERE / "renders"

INK = "#183338"
MUTED = "#496265"
PAD = "#b33920"
GROUND = "#185d9a"
NET_COLOUR = {"PAD": PAD, "PAD_IN": PAD, "PAD27": PAD, "GND": GROUND}

# Pin centres follow the stock devices/*.sym library. In particular the first
# diode pin is the anode at (0,-30) BEFORE rotation; nmos4 is D,G,S,B.
GLYPH = {
    "res": '<rect x="-7" y="-21" width="14" height="42" fill="white"/>'
           '<path d="M0 -30V-21 M0 21V30"/>',
    "capa": '<path d="M0 -30V-6 M-15 -6H15 M-15 6H15 M0 6V30"/>',
    "diode": '<path d="M0 -30V-11 M-12 -11H12L0 11Z M-13 11H13 M0 11V30" fill="white"/>',
    "nmos4": '<path d="M-20 0H-7 M-7 -17V17 M1 -21V21 M20 -30V-20H1 '
             'M1 20H20V30 M20 0H3"/><path d="M2 0L11 -5V5Z" fill="currentColor"/>',
    "npn": '<circle r="20" fill="white"/><path d="M-20 0H-8 M-8 -15V15 '
           'M-8 -7L20 -24V-30 M-8 7L20 24V30"/>'
           '<path d="M17 22L5 20L10 12Z" fill="currentColor"/>',
    "gnd": '<path d="M0 0V6 M-14 6H14 M-9 12H9 M-4 18H4"/>',
    "port": '<circle r="5" fill="white"/>',
}


def glyph(kind, x, y, rotation=0, colour=INK):
    return (f'<g transform="translate({x} {y}) rotate({90 * rotation})" '
            f'color="{colour}" stroke="currentColor" fill="none" stroke-width="2.6" '
            f'stroke-linecap="round" stroke-linejoin="round">{GLYPH[kind]}</g>')


def svg_text(x, y, text, size=17, align="start", colour=INK, bold=False):
    return (f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
            f'fill="{colour}" font-weight="{700 if bold else 400}">{escape(text)}</text>')


def svg_start(width, height, title, description):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'font-family="Helvetica, Arial, sans-serif" role="img" aria-label="{escape(title)}">'
            f'<title>{escape(title)}</title><desc>{escape(description)}</desc>'
            '<rect width="100%" height="100%" fill="white"/>')


class Sch:
    def __init__(self, title, description, width, height):
        self.title = title
        self.description = description
        self.width = width
        self.height = height
        self.sch = ["v {xschem version=3.4.8 file_version=1.2}", "G {}", "K {}", "V {}", "S {}", "E {}",
                    f"T {{{title}}} 20 -75 0 0 0.52 0.52 {{weight=bold}}",
                    f"T {{{description}}} 20 -36 0 0 0.29 0.29 {{}}"]
        self.svg = [svg_start(width, height, title, description)]
        self.terminals = {}
        self.ends = Counter()
        self.labels = 0

    def text(self, x, y, text, size=17, align="start", colour=INK, bold=False):
        # SVG is baseline-aligned. Xschem uses the top left of the text box.
        scale = round(size / 50, 3)
        attrs = {"start": "", "middle": "hcenter=true", "end": "hcenter=false"}[align]
        if bold:
            attrs += " weight=bold"
        flip = int(align == "end")
        self.sch.append(f"T {{{text}}} {x} {y-size} 0 {flip} {scale} {scale} {{{attrs}}}")
        self.svg.append(svg_text(x, y, text, size, align, colour, bold))

    def pair(self, x, y, label, detail, align="start"):
        self.text(x, y, label, 18, align, bold=True)
        self.text(x, y+23, detail, 16, align, MUTED)

    def zone(self, left, right, label, tint=False):
        """A functional group; the top 60 units are reserved for its heading."""
        bottom = self.height - 12
        fill = "#edf7f3" if tint else "#f5f7f8"
        self.svg.append(f'<rect x="{left}" y="12" width="{right-left}" height="{bottom-12}" '
                        f'rx="10" fill="{fill}" stroke="#cfdfdb"/>')
        # Xschem can fill B boxes with the symbol colour. Use outline lines.
        corners = [(left, 12), (right, 12), (right, bottom), (left, bottom)]
        for (x, y), (u, v) in zip(corners, corners[1:] + corners[:1]):
            self.sch.append(f"L 8 {x} {y} {u} {v} {{dash=5}}")
        self.text(left+18, 43, label, 16, colour="#126653" if tint else MUTED, bold=True)

    def wire(self, net, *points):
        # Split buses at every tee. This also makes the SVG dot count exact.
        colour = NET_COLOUR.get(net, INK)
        for (x, y), (u, v) in zip(points, points[1:]):
            if (x == u) == (y == v):
                raise ValueError(f"Non-orthogonal or empty segment on {net}: {points}")
            self.sch.append(f"N {x} {y} {u} {v} {{lab={net}}}")
            self.ends[net, x, y] += 1
            self.ends[net, u, v] += 1
        d = " L".join(f"{x} {y}" for x, y in points)
        self.svg.append(f'<path d="M{d}" stroke="{colour}" fill="none" stroke-width="2.6" '
                        'stroke-linejoin="round" stroke-linecap="round"/>')

    def label(self, x, y, net, kind="lab_wire"):
        # The N-line lab= annotation alone does not name the extracted net.
        self.labels += 1
        self.sch.append(f"C {{devices/{kind}.sym}} {x} {y} 0 0 "
                        f"{{name=p{self.labels} lab={net} hide_texts=true}}")

    def port(self, x, y, net, side="top", display=None, *, control=False):
        self.label(x, y, net, "ipin" if control else "lab_pin")
        colour = NET_COLOUR.get(net, INK)
        self.svg.append(glyph("port", x, y, colour=colour))
        dx, dy, align = {"top": (0, -14, "middle"), "bottom": (0, 29, "middle"),
                         "left": (-24, 6, "end"), "right": (15, 6, "start")}[side]
        self.text(x+dx, y+dy, display or net, 17, align, colour, True)

    def ground(self, x, y):
        self.label(x, y, "GND", "gnd")
        self.svg.append(glyph("gnd", x, y, colour=GROUND))
        self.text(x, y+40, "GND", 15, "middle", GROUND, True)

    def device(self, kind, x, y, name, nets, props, rotation=0):
        self.sch.append(f"C {{devices/{kind}.sym}} {x} {y} {rotation} 0 "
                        f"{{name={name} {props} hide_texts=true}}")
        self.svg.append(glyph(kind, x, y, rotation))
        # Independent of wire geometry. Xschem reads the actual symbol pins.
        self.terminals[name] = nets.split()

    def mos(self, x, y, name, nets, w, length, mult=1):
        """Place with drain at (x, y-30) and source at (x, y+30)."""
        self.device("nmos4", x-20, y, name, nets, f"model=SID_N w={w}u l={length}u m={mult}")

    def grounded(self, x, y, *, gate=False):
        """Join a grounded MOS body *beside* the symbol, not through the source."""
        self.wire("GND", (x, y), (x+40, y), (x+40, y+50), (x, y+50))
        self.wire("GND", (x, y+30), (x, y+50), (x, y+60))
        if gate:
            self.wire("GND", (x-40, y), (x-80, y), (x-80, y+50), (x, y+50))
        self.ground(x, y+60)

    def render(self, name):
        dots = [f'<circle cx="{x}" cy="{y}" r="4.8" fill="{NET_COLOUR.get(net, INK)}"/>'
                for (net, x, y), count in self.ends.items() if count >= 3]
        (SCH_DIR / f"{name}.sch").write_text("\n".join(self.sch) + "\n", encoding="utf-8")
        (REN_DIR / f"{name}.svg").write_text("\n".join(self.svg + dots + ["</svg>"]), encoding="utf-8")


def sch_analog_octagon():
    s = Sch("Diffusion plate · CAP1A/B, CAP2A/B and EXT IN",
            "Lumped model: 36 Ω lateral resistance. Substrate is the anode; the diffusion is the cathode.",
            840, 320)
    s.zone(160, 680, "One contacted diffusion plate", True)
    s.wire("PAD", (70, 120), (260, 120))
    s.wire("MID", (320, 120), (420, 120), (520, 120))
    s.wire("INT", (580, 120), (770, 120))
    s.port(70, 120, "PAD")
    s.port(770, 120, "INT")
    s.text(70, 157, "Bond pad", 16, "middle", MUTED)
    s.text(770, 157, "To circuit", 16, "middle", MUTED)
    for x, name, nets in [(290, "Ra", "PAD MID"), (550, "Rb", "MID INT")]:
        s.device("res", x, 120, name, nets, "value=18", rotation=3)
        s.text(x, 96, f"{name}  18 Ω", 18, "middle", bold=True)
    s.label(420, 120, "MID")
    s.text(420, 96, "MID", 16, "middle", MUTED)
    s.wire("MID", (420, 120), (420, 160))
    # Match ESD_OCTAGON in revisions/device_model/esd_candidates.lib. The
    # model's area is a multiplier, not the physical area in square microns.
    s.device("diode", 420, 190, "D_oct", "GND MID", "model=SID_ESD_DIODE area=2", rotation=2)
    s.wire("GND", (420, 220), (420, 245))
    s.ground(420, 245)
    s.pair(460, 186, "D_oct", "Substrate junction")
    s.text(385, 178, "Cathode", 16, "end", MUTED)
    s.text(385, 211, "Anode", 16, "end", GROUND)
    return s


def sch_audio_out():
    s = Sch("AUDIO OUT · SID pin 27 to CN5 pin 3",
            "6581 source follower and C64 250425 output stage. The follower drain and Q2 collector share the +12 V rail.",
            1140, 460)
    s.zone(12, 310, "6581 die", True)
    s.zone(338, 1128, "C64 board  /  250425")
    s.mos(180, 160, "Mfollower", "VDD VOLOUT PAD27 GND", 650, 10)
    s.wire("VDD", (180, 90), (180, 130))
    s.port(180, 90, "VDD", display="VDD  +12 V")
    s.wire("VOLOUT", (130, 160), (140, 160))
    s.port(130, 160, "VOLOUT", "left", control=True)
    s.wire("GND", (180, 160), (250, 160), (250, 175))
    s.ground(250, 175)
    s.wire("PAD27", (180, 190), (180, 250), (400, 250), (460, 250))
    s.label(280, 250, "PAD27")
    s.text(255, 283, "Pin 27", 18, "middle", PAD, True)
    s.pair(45, 330, "Mfollower", "Source to pad metal")
    s.device("res", 490, 250, "R7", "PAD27 BASE", "value=10k", rotation=3)
    s.text(490, 225, "R7  10 kΩ", 18, "middle", bold=True)
    s.wire("BASE", (520, 250), (590, 250), (680, 250))
    s.label(630, 250, "BASE")
    s.text(631, 231, "BASE", 16, "middle", MUTED)
    s.device("npn", 700, 250, "Q2", "VDD BASE EMIT", "model=2SC1815 area=1")
    s.pair(757, 192, "Q2", "2SC1815")
    s.wire("VDD", (720, 90), (720, 220))
    s.port(720, 90, "VDD", display="VDD  +12 V")
    s.wire("EMIT", (720, 280), (720, 300), (850, 300), (950, 300))
    s.label(800, 300, "EMIT")
    s.text(783, 280, "EMIT", 16, "middle", MUTED)
    for x, name, net, y, value, unit in [
        (400, "R6", "PAD27", 250, "1k", "1 kΩ"),
        (590, "C37", "BASE", 250, "1000p", "1 nF"),
        (720, "R38", "EMIT", 300, "1k", "1 kΩ"),
        (850, "C205", "EMIT", 300, "220p", "220 pF"),
    ]:
        s.wire(net, (x, y), (x, 320))
        s.device("res" if name[0] == "R" else "capa", x, 350, name, f"{net} GND", f"value={value}")
        s.pair(x+23, 346, name, unit)
        s.wire("GND", (x, 380), (x, 390))
        s.ground(x, 390)
    s.device("capa", 980, 300, "C13", "EMIT CN5.3_AUD_OUT", "value=10u", rotation=3)
    s.text(959, 281, "+", 19, "middle", bold=True)
    s.pair(980, 227, "C13", "10 µF / 25 V", "middle")
    s.wire("CN5.3_AUD_OUT", (1010, 300), (1070, 300))
    s.port(1070, 300, "CN5.3_AUD_OUT", "bottom", "CN5 · 3")
    return s


def gg(s, x, y, name, net, large=False):
    w, length = (97, 5.4) if large else (43, 8.5)
    s.mos(x, y, name, f"{net} GND GND GND", w, length)
    s.grounded(x, y, gate=True)
    s.pair(x+57, y-4, name, f"{w} / {length} µm")


def receiver(s, x, y, bus_y, name, drain):
    s.mos(x, y, name, f"{drain} RX GND GND", 60, 20)
    s.wire("RX", (x-70, bus_y), (x-70, y), (x-40, y))
    top = max(90, y-60)
    s.wire(drain, (x, y-30), (x, top))
    s.port(x, top, drain)
    s.grounded(x, y)
    s.text(x+53, y+6, name, 17, bold=True)


def feed(s, x, y, name):
    # digital_pads/feed_paths.csv: RESET and D0–D7 receiver taps are on
    # the drain side of the diffusion. The value is not measured.
    s.device("res", x, y, name, "PAD RX", "value=100", rotation=3)
    s.text(x, y-23, name, 17, "middle", bold=True)
    s.text(x, y+36, "Unknown", 15, "middle", MUTED)
    s.label(x+70, y, "RX")
    s.text(x+90, y-22, "RX", 16, "middle", MUTED, True)


def sch_input(large):
    rev = "R4" if large else "R2 / R3"
    name, feature = ("Rwedge", "Wedge") if large else ("Rserp", "Serpentine")
    s = Sch(f"Digital input · {rev} · RESET example",
            f"{feature} feed: 100 Ω placeholder. Both receiver gates tap the drain side of the feed.",
            940, 390)
    s.zone(122, 442, f"{rev}  /  Feed and clamp", True)
    s.zone(468, 928, "Receiver gates")
    s.wire("PAD", (65, 115), (150, 115))
    s.port(65, 115, "PAD")
    feed(s, 180, 115, name)
    s.wire("RX", (210, 115), (270, 115), (510, 115), (720, 115))
    s.wire("RX", (270, 115), (270, 230))
    gg(s, 270, 260, "MggL" if large else "MggS", "RX", large)
    receiver(s, 580, 240, 115, "MrxA", "INT1")
    receiver(s, 790, 240, 115, "MrxB", "INT2")
    return s


def sch_data_pin():
    s = Sch("Data bus · D0–D7",
            "Two banks of eight output fingers drive the pad. Rserp (100 Ω placeholder) feeds the clamp and receivers.",
            1040, 500)
    s.zone(100, 410, "Output banks")
    s.zone(430, 738, "Feed and clamp", True)
    s.zone(758, 1028, "Input pair")
    s.wire("PAD", (52, 250), (245, 250), (460, 250))
    s.port(52, 250, "PAD")
    s.mos(245, 140, "MoutU", "VCC UP PAD GND", 150, 20, 8)
    s.wire("VCC", (245, 90), (245, 110))
    s.port(245, 90, "VCC", display="VCC  +5 V")
    s.wire("GND", (245, 140), (305, 140), (305, 165))
    s.ground(305, 165)
    s.wire("PAD", (245, 170), (245, 250), (245, 320))
    s.mos(245, 350, "MoutD", "PAD DOWN GND GND", 150, 20, 8)
    s.grounded(245, 350)
    for y, net in [(140, "UP"), (350, "DOWN")]:
        s.wire(net, (190, y), (205, y))
        s.port(190, y, net, "left", control=True)
    s.text(286, 113, "MoutU × 8", 17, bold=True)
    s.text(293, 328, "MoutD × 8", 17, bold=True)
    s.pair(460, 118, "Small cell", "Folded diffusion feed")
    feed(s, 490, 250, "Rserp")
    s.wire("RX", (520, 250), (580, 250), (790, 250), (830, 250))
    s.wire("RX", (580, 250), (580, 320))
    gg(s, 580, 350, "MggS", "RX")
    receiver(s, 860, 130, 250, "MinA", "INT1")
    receiver(s, 900, 365, 250, "MinB", "INT2")
    return s


def sch_pot():
    s = Sch("Paddle inputs · POTY and POTX · R2 / R3 example",
            "The discharge transistor connects to the pad before the resistive lead. The resistance is a redraw estimate.",
            1040, 410)
    s.zone(15, 333, "Capacitor discharge")
    s.zone(353, 700, "Feed and clamp", True)
    s.zone(720, 1025, "Threshold detector")
    s.port(65, 210, "PAD")
    s.wire("PAD", (65, 210), (175, 210), (390, 210))
    s.mos(175, 280, "Mdisch", "PAD DISCHARGE GND GND", 80, 20)
    s.wire("PAD", (175, 210), (175, 250))
    s.wire("DISCHARGE", (120, 280), (135, 280))
    s.port(120, 280, "DISCHARGE", "left", "MSB", control=True)
    s.grounded(175, 280)
    s.pair(230, 276, "Mdisch", "Discharge")
    s.device("res", 420, 210, "Rlead", "PAD RX", "value=1.1k", rotation=3)
    s.pair(420, 145, "Rlead", "≈1.1 kΩ", "middle")
    s.wire("RX", (450, 210), (530, 210), (880, 210), (880, 160))
    s.label(530, 210, "RX")
    s.text(530, 190, "RX", 16, "middle", MUTED, True)
    s.wire("RX", (530, 210), (530, 250))
    gg(s, 530, 280, "Mgg", "RX")
    s.pair(385, 82, "Small cell", "R4 uses the large cell")
    s.mos(880, 130, "Mthr", "INT SENSE RX GND", 20, 9)
    s.wire("INT", (880, 100), (880, 80))
    s.port(880, 80, "INT")
    s.wire("SENSE", (810, 130), (840, 130))
    s.port(810, 130, "SENSE", "left", control=True)
    s.wire("GND", (880, 130), (955, 130), (955, 148))
    s.ground(955, 148)
    s.text(925, 104, "Mthr", 17, bold=True)
    return s


SCHEMATICS = {
    "esd_analog_octagon": sch_analog_octagon,
    "esd_audio_out": sch_audio_out,
    "esd_digital_large_r4": lambda: sch_input(True),
    "esd_digital_small_r3": lambda: sch_input(False),
    "esd_data_pin": sch_data_pin,
    "esd_pot": sch_pot,
}


def generate():
    SCH_DIR.mkdir(parents=True, exist_ok=True)
    REN_DIR.mkdir(parents=True, exist_ok=True)
    sheets = {name: build() for name, build in SCHEMATICS.items()}
    for name, sheet in sheets.items():
        sheet.render(name)
    return sheets


def check_netlists(sheets):
    """Require a fresh netlist, clean exit, all devices and ordered terminal names."""
    xschem = Path(os.getenv("XSCHEM") or shutil.which("xschem") or Path.home() / "opt/xschem/bin/xschem")
    share = os.getenv("SID_XSCHEM_SHAREDIR", str(xschem.resolve().parents[1] / "share/xschem"))
    with TemporaryDirectory(prefix="esd-sch-") as tmp:
        for name, sheet in sheets.items():
            cmd = [str(xschem), "--preinit", "set XSCHEM_SHAREDIR $::env(SID_XSCHEM_SHAREDIR)",
                   "--tcl", "append XSCHEM_LIBRARY_PATH :${XSCHEM_SHAREDIR}/xschem_library",
                   "-x", "-q", "-n", "-s", "--netlist_path", tmp, str(SCH_DIR / f"{name}.sch")]
            result = subprocess.run(cmd, cwd=SCH_DIR, env=dict(os.environ, SID_XSCHEM_SHAREDIR=share),
                                    capture_output=True, text=True, timeout=120)
            path = Path(tmp) / f"{name}.spice"
            lines = path.read_text().splitlines() if path.exists() else []
            devices = [line.split() for line in lines if line and line[0] in "MDRCQ"]
            actual = {d[0]: d[1:1+len(sheet.terminals.get(d[0], []))] for d in devices}
            if result.returncode or actual != sheet.terminals or len(devices) != len(actual):
                raise RuntimeError(f"{name}: Xschem exit {result.returncode}\n{result.stdout}{result.stderr}"
                                   f"\nExpected: {sheet.terminals}\nGot:\n" + "\n".join(lines))
            print(f"{name}: {len(devices)} devices, terminal order OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-netlists", action="store_true", help="verify terminal order with Xschem")
    args = parser.parse_args()
    generated = generate()
    print(f"Wrote {len(generated)} Xschem sheets and SVGs")
    if args.check_netlists:
        check_netlists(generated)
