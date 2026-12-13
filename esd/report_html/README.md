# MOS 6581 ESD guide

Open [esd_6581_report.html](esd_6581_report.html) directly in a browser.
That file is the entire guide, including all pictures and six downloadable
Xschem files. It works offline. Choose a pin on the package to see its
circuit or rail description. Select a figure to enlarge it; **Esc** closes
the viewer. Printing expands the notes and includes all six sheets. Without
JavaScript the circuit index links to six consecutive figures.

## Build from the existing evidence

From the repository root, using Python with Pillow:

```sh
ESD=experiments/mechanicus_round21/esd
.venv/bin/python "$ESD/report_html/build_report.py"
```

The builder rewrites `../xschem_esd/*.sch`, `renders/esd_*.svg` and the HTML.
Edit the sources below, not the generated files. The normal build uses the
saved crops, KLayout renders, census CSVs and ngspice outputs. No server,
JavaScript toolchain, X display, simulator or network access is required.

| Source | What to change |
|---|---|
| `report.html.in` | Section order, narrative and captions. Python `string.Template` placeholders use `$name`; write `$$` for a literal dollar sign. |
| `report.css` | Colours, package, figures, small-screen tables and print layout. |
| `report.js` | Circuit selection, deep links, active chapter, zoom dialog and print expansion. |
| `build_report.py` | Pin links and matrix, evidence windows and labels, embedded downloads, result tables and values. |
| `make_esd_schematics.py` | Shared layout for each Xschem sheet and its inline SVG. |
| `report_graphics.py` | Three current-path figures, candidate TVS placement and the AC plot. |
| `../REPORT.md` | Detailed investigation, evidence limits and bench proposal. |

## Schematics and verification

To render just the schematics, run the generator below without the flag.
With the flag, Xschem also produces a fresh SPICE netlist for each sheet:

```sh
.venv/bin/python "$ESD/report_html/make_esd_schematics.py" --check-netlists
```

The checker uses `$XSCHEM`, `xschem` on `PATH`, or
`~/opt/xschem/bin/xschem`, in that order. Set `SID_XSCHEM_SHAREDIR` if
the share directory is not `<installation>/share/xschem`. It must contain
`xschem_library/devices/`. Verification runs headlessly and fails on a
nonzero exit, a missing or duplicate device, or a terminal-order mismatch.
After edits, rebuild the HTML to update both the figures and the downloads.

The SVGs use the same component centres, rotations, wires and label positions
as the editable `.sch` files. They use a small vector symbol set for the
page. Inspect the native sheets in Xschem when changing a symbol or its
orientation. Split wires at tees and use real label components: `lab=` on a
wire alone does not name the extracted net. `nmos4` is D/G/S/B; diode pin 1
is the anode. In `esd_analog_octagon`, `D_oct` must read **GND MID**, with
`area=2` a model multiplier.

These drawings explain topology. RX is the drain-side receiver tap, and
the 100 Ω feed values are placeholders. The plate drawing follows
`../revisions/esd_candidates.lib` (18 Ω + 18 Ω, diode at midpoint).
The board study uses its own pad-side diode and 50 Ω nominal series model.
The headless check verifies connections, not ESD behaviour.

## Refresh source data when needed

Run only the steps for changed inputs, followed by the page build:

```sh
# Re-isolate the pad routes from the R2/R3/R4 traces (NumPy, SciPy, Pillow).
.venv/bin/python "$ESD/digital_pads/feed_paths.py"

# Rerun the board study (ngspice on PATH, NumPy, SciPy).
.venv/bin/python "$ESD/external_pcb/runner.py"

# Load the 57 native layouts and rewrite klayout/inventory.csv (klayout.db).
.venv/bin/python "$ESD/klayout/build_index.py"

# Optional: refresh the clean RESET and south-edge windows while building.
.venv/bin/python "$ESD/report_html/build_report.py" --refresh-traces
```

- **Pin mapping:** `../digital_pads/revision_comparison.csv` supplies pin
  numbers, names and R4 pad centres. The builder checks grounded-gate and
  octagon membership on all three revisions. For isolated routes, see
  [Feed paths](../digital_pads/NOTES.md#feed-paths--from-a-single-net-to-the-receiver-tap)
  and `../digital_pads/feed_paths.csv`. The route script also uses the
  existing census JSON files in `digital_pads/`, `r3/` and `r2/`.
- **Large images:** `--refresh-traces` requires
  `build/esd_traces/MOS_6581R{3,4}_full.png` and
  `../optical/raw_tiles/full_q30.jpg`. The route script also needs R2.
  Keep `renders/reset_R3.png`, `renders/reset_R4.png`, `renders/south.jpg`
  and `../digital_pads/crops/feed_*.png` for builds without the large scans.
  Other evidence comes from `../optical/crops/`, the `*/klayout/png/`
  directories and `../external_pcb/stock_board/251469_AUDIO_OUT_crop.png`.
  See [photo provenance](../optical/tiles.md) and the [GDS guide](../klayout/INDEX.md).
- **Simulation:** the table and pulse peaks use `results_ac.csv` and
  `results_esd.csv` in `../external_pcb/`. The plot uses
  `runs/{base_oct_RES15,cap_cj20,leak_cap_100nA}_ac.tsv` from the same run.
  It shows `20 log10 |V(lp)/V(voice)|` from 50 Hz to 2 kHz. Cutoff in
  the table is relative to each run's own low-frequency gain. The pulse
  cases compare model voltages, not measured survival levels.
