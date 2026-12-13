#!/usr/bin/env python3
"""Rebuild the offline MOS 6581 report from the pad census, image crops and ngspice runs."""
import argparse
import base64
import csv
import io
from html import escape
from pathlib import Path
from string import Template

from PIL import Image

import make_esd_schematics as mes
from report_graphics import cap_network, response_plot, strike

HERE = Path(__file__).resolve().parent
ESD = HERE.parent
PCB = ESD / "external_pcb"
OUT = HERE / "esd_6581_report.html"
SOUTH = (1500, 12640, 12000, 14616)  # Huth R4AR photo, full-resolution pixels


def keyed_rows(path, key="case"):
    with path.open(newline="", encoding="utf-8") as source:
        return {row[key]: row for row in csv.DictReader(source)}


# Numbers and original pin names come from the revision census. POT is an
# analogue function with digital-style pad protection; group by structure.
GROUPS = {
    "plate": "Diffusion plate", "direct": "Direct strap",
    "gg": "Grounded-gate NMOS", "rail": "Supply or ground",
}


def pin_info(n):
    if n in (1, 2, 3, 4, 26):
        return "plate", "esd_analog_octagon", {
            1: "Low-pass amplifier output (LP).", 2: "First integrator input (C1), including its gate oxide.",
            3: "Band-pass amplifier output (BP).", 4: "Second integrator input (C2), including its gate oxide.",
            26: "Filter and bypass switch diffusions; no gate terminal on the pin net.",
        }[n]
    if n == 27:
        return "direct", "esd_audio_out", "Output follower source. No intervening plate or clamp transistor."
    if 5 <= n <= 13:
        count = 5 if n in (6, 7, 8) else 2
        return "gg", "esd_digital_large_r4", f"{count} receiver gates on R4. Small cell on R2/R3, large cell on R4."
    if 15 <= n <= 22:
        return "gg", "esd_data_pin", "Small cell on R2–R4. Two sense gates and 16 output fingers on R4."
    if n in (23, 24):
        return "gg", "esd_pot", "Paddle discharge and threshold devices. Small cell on R2/R3, large cell on R4."
    return "rail", "supplies", {
        14: "Substrate return. Double-width pad on the north edge.",
        25: "+5 V logic supply. Elongated southwest pad, connected to DAC_COM.",
        28: "+12 V analogue supply on the south edge.",
    }[n]


def pin_views():
    rows = keyed_rows(ESD / "digital_pads/revision_comparison.csv", "pin")
    pins, table, markers, south = [], [], [], []
    for n in range(1, 29):
        row = rows[str(n)]
        name = {"PHI2": "Φ2", "RW": "R/W"}.get(row["name"], row["name"].replace("_", " "))
        group, target, note = pin_info(n)
        for rev in ("R2", "R3", "R4"):
            if (int(row[f"{rev}_gg_n"]) != int(group == "gg") or
                    bool(row[f"{rev}_oct_area"]) != (group == "plate")):
                raise ValueError(f"Pin {n} on {rev}: check pad classification against the revision census")
        side, index = ("left", n) if n <= 14 else ("right", 29-n)
        pins.append(f'<a class="pin {side} {group}" style="grid-row:{index}" href="#{target}" '
                    f'aria-label="Pin {n}, {name}: {GROUPS[group]}"><span>{name}</span><b>{n}</b></a>')
        table.append(f'<tr><td>{n}</td><th scope="row"><a href="#{target}">{name}</a></th>'
                     f'<td class="{group}"><span class="key">{GROUPS[group]}</span></td><td>{note}</td></tr>')
        # Labels go in the margin, so no pad or contact is covered up.
        x, y = int(row["R4_pad_cx"]) / 16820, int(row["R4_pad_cy"]) / 14629
        if n <= 4 or n >= 26:
            edge, position = "south", x
        elif n <= 10:
            edge, position = "east", y
        elif n <= 18:
            edge, position = "north", x
        else:
            edge, position = "west", y
        markers.append(f'<span class="{edge} {group}" style="--at:{position:.2%}">{n}</span>')
        if edge == "south" and SOUTH[0] <= int(row["R4_pad_cx"]) < SOUTH[2]:
            at = (int(row["R4_pad_cx"]) - SOUTH[0]) / (SOUTH[2] - SOUTH[0])
            south.append(f'<span class="south {group}" style="--at:{at:.2%}">{n}</span>')
    return "".join(pins), "\n".join(table), "".join(markers), "".join(south)


def data_uri(mime, data):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def prepare_crops(refresh):
    """Cache unlabelled windows so rebuilding the page doesn't require full die scans."""
    limit = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 16820 * 14629
        for revision in ("R3", "R4"):
            dest = mes.REN_DIR / f"reset_{revision}.png"
            if refresh or not dest.exists():
                src = HERE.parents[3] / "build/esd_traces" / f"MOS_6581{revision}_full.png"
                with Image.open(src) as die:
                    if die.size != (16820, 14629):
                        raise ValueError(f"Check RESET crop coordinates for {src}")
                    die.crop((14990, 12650, 16690, 13770)).save(dest, optimize=True)
        dest = mes.REN_DIR / "south.jpg"
        if refresh or not dest.exists():
            with Image.open(ESD / "optical/raw_tiles/full_q30.jpg") as die:
                if die.size != (16775, 14617):
                    raise ValueError("Check south-edge photograph registration")
                die.draft("RGB", (2700, 2300))  # decode JPEG at 1:4
                die.crop(tuple(v//4 for v in SOUTH)).save(dest, quality=92, optimize=True)
    finally:
        Image.MAX_IMAGE_PIXELS = limit


def photo(path, title, caption, *, crop=None, markers="", callouts=()):
    """Keep layout renders lossless; crop only the copy used in the article."""
    with Image.open(ESD / path) as src:
        im = (src.crop(crop) if crop else src).convert("RGB")
        buf = io.BytesIO()
        if src.format == "JPEG":
            im.save(buf, "JPEG", quality=88, optimize=True)
            uri = data_uri("image/jpeg", buf.getvalue())
        else:
            im.save(buf, "PNG", optimize=True)
            uri = data_uri("image/png", buf.getvalue())
    img = f'<img src="{uri}" width="{im.width}" height="{im.height}" alt="{escape(title)}">'
    if markers:
        img = f'<div class="ring"><div>{img}<span aria-hidden="true">{markers}</span></div></div>'
    for letter, side, x, y in callouts:
        # Anchor at the feature edge in percent of the cropped image. The
        # marker extends away from it; the source pixels are never painted on.
        img += (f'<span aria-hidden="true" class="callout {side}" style="left:{x}%;top:{y}%">'
                f'<b>{letter}</b></span>')
    return figure(title, img, caption)


def figure(title, content, caption):
    return (f'<figure><div class="art" data-title="{escape(title)}">{content}</div>'
            f'<figcaption><strong>{title}</strong> {caption}</figcaption></figure>')


def evidence(markers, south):
    cap = (10, 225, 850, 855)
    return {
        "die": photo("optical/crops/tile_probe/full_q30_view.jpg", "Optical · R4AR 3488",
                     "The bond pads sit just inside the perimeter. The four filter pins are at bottom right.",
                     markers=markers),
        "ring": photo("optical/klayout/png/sid_esd_pad_ring_overview.png", "KLayout · R4 pad ring",
                      "The bright rectangles mark the pads. This view shows only the outer metal and pad layers.",
                      markers=markers),
        "cap_photo": photo("optical/crops/oct_CAP1A_photo.jpg", "01 · Die photo",
                           "Follow the pad’s right edge to the four contact dots inside the red box.", crop=cap),
        "cap_trace": photo("optical/crops/oct_CAP1A_trace.jpg", "02 · Layer trace",
                           "The same site. Two metal fingers end on one octagon, with no gate crossing it.", crop=cap),
        "cap_layout": photo("analog_pads/klayout/png/CAP1A_pad.png", "03 · KLayout",
                            "The yellow net continues up the narrow track. Magenta outlines the plate and contacts.",
                            crop=(1380, 850, 2000, 1315)),
        "south": photo(mes.REN_DIR / "south.jpg", "South edge · R4AR 3488",
                       "From left: EXT IN (26), AUDIO OUT (27), VDD (28), CAP1A (1) and CAP1B (2). "
                       "The small squares between the audio pins are die test pads.", markers=south),
        "plate_redraw": photo("analog_pads/klayout/png/redraw_octagon.png", "KLayout · plate contact model",
                              "A schematic redraw, with the plate straightened to show the two pairs of contacts. "
                              "Blue is metal; red is diffusion; magenta marks the overlap.", crop=(0, 590, 2000, 1470)),
        "audio_photo": photo("optical/crops/trace_probe/AUDIO_photo.jpg", "Optical · AUDIO OUT",
                             "The wide metal strap leaves the right side of the pad without a contact island.",
                             crop=(410, 442, 1200, 738)),
        "audio_layout": photo("analog_pads/klayout/png/AUDIO_OUT_pad.png", "KLayout · AUDIO OUT",
                              "The yellow metal extends all the way to the follower source, outlined at right."),
        "reset_photo": photo("optical/crops/trace_probe/RESETbar_photo.jpg", "Optical · RESET",
                             "The wedge (A) is just left of the bond pad. Look below it for the transistor’s two rows of contacts (B).",
                             crop=(530, 0, 1400, 770), callouts=(("A", "left", 46, 32), ("B", "below", 31, 82))),
        "reset_layout": photo("digital_pads/klayout/png/DIE_RESET.png", "KLayout · RESET",
                              "Follow the red diffusion loop from the pink wedge (A) to the horizontal transistor (B).",
                              callouts=(("A", "left", 39, 39), ("B", "below", 25, 75))),
        "r3_reset": photo(mes.REN_DIR / "reset_R3.png", "R3 · serpentine",
                          "The folded feed (A) runs along the right side of the cyan pad. The small transistor (B) sits above it.",
                          callouts=(("A", "right", 87, 52), ("B", "left", 77, 25))),
        "r4_reset": photo(mes.REN_DIR / "reset_R4.png", "R4 · wedge",
                          "The wedge (A) is on the left of the pad. Its feed loops down to the larger transistor (B).",
                          callouts=(("A", "left", 38, 44), ("B", "below", 28, 82))),
        "r3_feed": photo("digital_pads/crops/feed_R3_RESET.png", "R3 · RESET",
                         "Start at the two black dots beside the pad. The folded diffusion leads up to the green "
                         "gate. The receiver connection leaves the top of the diffusion and turns left."),
        "r4_feed": photo("digital_pads/crops/feed_R4_RESET.png", "R4 · RESET",
                         "Follow the red loop from the wedge to the row of contacts above the green gate. "
                         "A second piece of metal connects those contacts to the receiver polysilicon."),
        "data_feed": photo("digital_pads/crops/feed_R4_D0.png", "R4 · D0, pin 15",
                           "The pad metal reaches the output contacts on the right. A folded diffusion runs "
                           "from the first column to the small green gate at top left. "
                           '<a href="#esd_data_pin">Data circuit</a>'),
        "pot_feed": photo("digital_pads/crops/feed_R4_POTX.png", "R4 · POTX, pin 24",
                          "The discharge transistor contacts the pad at lower left. The separate path through "
                          "the wedge reaches the green gate on the left. "
                          '<a href="#esd_pot">Paddle circuit</a>'),
        "stock": photo("external_pcb/stock_board/251469_AUDIO_OUT_crop.png", "Commodore schematic 251469 · sheet 1",
                       "From U18 pin 27, read right through R7 to the base of Q2, then from the emitter through C13 "
                       "to CN5 pin 3. R6 and C37 are shunts, not series parts.",
                       crop=(202, 163, 1410, 962)),
    }


SHEETS = {
    "esd_analog_octagon": ("Plate", "CAP1A/B, CAP2A/B and EXT IN", "1–4, 26",
        "Ra and Rb represent the two halves of one continuous plate. The diode’s anode is the grounded "
        "substrate and its cathode is the diffusion. INT goes to the amplifier, integrator or switches."),
    "esd_audio_out": ("Audio out", "AUDIO OUT and the stock C64 buffer", "27",
        "The source of the output transistor connects directly to pin 27. On board 250425, R6 loads that node; "
        "R7 drives the base of Q2. The emitter, not the SID pin, drives the coupling capacitor C13."),
    "esd_digital_large_r4": ("R4 input", "R4 inputs · large cell with wedge", "5–13",
        "On RESET (pin 5), the receiver gates tap the drain side of the feed at RX. Rwedge represents "
        "the wedge and the diffusion loop together. Their resistance is unknown."),
    "esd_digital_small_r3": ("R2/R3 input", "R2/R3 inputs · small cell with serpentine feed", "5–13",
        "The corresponding RESET cell has a narrower transistor and a folded feed. Rserp is a placeholder. "
        "This is the comparison to use for the project’s R3 4383 specimen."),
    "esd_data_pin": ("Data bus", "D0–D7 · bidirectional data", "15–22",
        "The two output banks drive the pad directly. Each represents eight parallel fingers. "
        "The folded feed leads to the small clamp and the two input gates at RX."),
    "esd_pot": ("Paddles", "POTY and POTX · R2/R3 example", "23–24",
        "The discharge transistor connects on the pad side of the feed. The threshold device connects "
        "on the clamp side. The ≈1.1 kΩ estimate comes from the ttlworks redraw."),
}


def sheet_views():
    links, views = [], []
    for name, (short, title, pins, caption) in SHEETS.items():
        svg = (mes.REN_DIR / f"{name}.svg").read_text()
        download = data_uri("text/plain", (mes.SCH_DIR / f"{name}.sch").read_bytes())
        links.append(f'<a href="#{name}">{short}</a>')
        views.append(f"""
        <figure id="{name}" class="sheet">
          <div class="sheet-title"><h3>{title}</h3><span>PIN{"S" if len(pins)>2 else ""} {pins}</span></div>
          <div class="art" data-title="{title}">{svg}</div>
          <figcaption><span>{caption}</span>
            <a class="download" download="{name}.sch" href="{download}" aria-label="Download {name}.sch">↓ Xschem .sch</a>
          </figcaption>
        </figure>""")
    return "".join(links), "".join(views)


def simulation():
    ac = keyed_rows(PCB / "results_ac.csv")
    esd = keyed_rows(PCB / "results_esd.csv")
    rows = []
    for case, label in [("base_oct_RES15", "Baseline"), ("cap_cj1", "1 pF"), ("cap_cj5", "5 pF"),
                        ("cap_cj20", "20 pF"), ("leak_cap_1nA", "1 nA"), ("leak_cap_100nA", "100 nA")]:
        row = ac[case]
        delta = row["d_fc_hz_pct"]
        change = f"{float(delta):+.2f}%".replace("-", "−") if delta else "—"
        rows.append(f'<tr><th scope="row">{label}</th><td>{float(row["fc_hz"]):.1f} Hz</td><td>{change}</td></tr>')
    return {
        "ac_table": "\n".join(rows),
        "response": figure("Filter response · ngspice", response_plot(PCB / "runs"),
                           "Low-pass output divided by voice input. The green trace nearly covers the baseline. "
                           "Leakage shifts the resonance to the right."),
        "ext20": f'{float(ac["ext_cj20"]["d_g20k_db"]):.2f}'.replace("-", "−"),
        "ext100": f'{float(ac["ext_cj100"]["d_g20k_db"]):.2f}'.replace("-", "−"),
        "pulse_small": f'{float(esd["esd_cap2b_hbm"]["pad_peak_V"]):.1f}',
        "pulse_large": f'{float(esd["esd_cap2b_30A"]["pad_peak_V"]):.1f}',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-traces", action="store_true", help="recrop RESET and the south-edge photo")
    args = parser.parse_args()
    mes.generate()
    prepare_crops(args.refresh_traces)
    pins, table, markers, south = pin_views()
    links, views = sheet_views()
    template = Template((HERE / "report.html.in").read_text(encoding="utf-8"))
    html = template.substitute(
        css=(HERE / "report.css").read_text(), js=(HERE / "report.js").read_text(),
        pins=pins, pin_table=table, sheet_links=links, sheets=views,
        digital_path=strike(digital=True), negative_path=strike(negative=True), positive_path=strike(),
        cap_network=cap_network(), **evidence(markers, south), **simulation(),
    )
    OUT.write_text(html, encoding="utf-8")
    print(f"{OUT}: {OUT.stat().st_size/1e6:.2f} MB, {html.count('data:image/')} images, "
          f"{html.count('<svg ')} SVGs, {html.count('download=')} Xschem downloads")


if __name__ == "__main__":
    main()
