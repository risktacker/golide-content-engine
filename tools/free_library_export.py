"""Export GOLIDE's own 3D blocks as a free kit for marketplace.golidee.com/free (owner 2026-12-01: "put the prompt files
and 3D blocks free... each 3D block with a live artifact playing").

Writes <out>/: three.js (MIT, its licence kept), the block players (glass3d.js, hero3d.js, metaphor3d.js and look.js,
the colour look they share, so Goli's own player is not given away), the hero models, blocks.json (the catalogue with
each block's example inputs) and golide-3d-blocks.zip (the whole kit with a ready example page).
Only our own blocks: the recipe styles came from Futurepedia's prompts and stay theirs."""
import json, re, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G3D, THREE, HERO = ROOT / "assets/edit/g3d", ROOT / "assets/three", ROOT / "assets/edit/hero"

GLASS = {"laptop": "Laptop", "phone": "Phone", "server": "Server rack", "chip": "Chip", "battery": "Battery"}
HEROES = {"robot": "Robot", "padlock": "Padlock", "shield": "Shield", "cloud": "Cloud", "database": "Database",
          "brain": "Brain", "key": "Key", "globe": "Globe"}
METAPHORS = {
    "scales": ("Scales", "Two things weighed; the heavier side drops on the word.", {"left": "Free tier", "right": "Paid plan", "winner": "right"}),
    "unlock": ("Unlock", "A lock that opens on the word.", {"label": "Full access"}),
    "magnify": ("Magnify", "A lens finds what was hidden.", {"label": "The hidden cost", "items": ["Fees", "Limits", "Lock-in"]}),
    "funnel": ("Funnel", "Many things pour in, one comes out.", {"items": ["Ideas", "Drafts", "Feedback"], "label": "One video"}),
    "stack": ("Stack", "Layers build on each other.", {"items": ["Model", "Tools", "Memory", "Agent"]}),
    "gauge": ("Gauge", "A needle swings to the number.", {"value": 82, "label": "Accuracy"}),
    "transform": ("Transform", "One thing becomes another.", {"left": "Prompt", "right": "App"}),
    "iceberg": ("Iceberg", "What shows, and what is under the water.", {"label": "The demo", "items": ["Data", "Infra", "Support"]}),
    "cycle": ("Cycle", "Steps that loop back to the start.", {"items": ["Build", "Ship", "Learn", "Fix"]}),
}
USES = {"glass": "A real device in clear glass; one part lifts out with its name. For explaining what is inside.",
        "hero": "A solid hero object that moves on the word. For a concept with a picture: security, data, AI.",
        "metaphor": "An idea as a picture that moves on the spoken word, instead of a text card."}


PALETTE = ("#4C7DFF", "#41E6A1", "#FF7890", "#38BDF8", "#B388FF", "#FFB547", "#2DD4BF")


def colors_for(inputs: dict) -> dict:
    """Each thing in its own colour, as in the videos (left, right, items; the label stays gold)."""
    keys = [k for k in ("left", "right") if inputs.get(k)] + [f"item{i}" for i in range(len(inputs.get("items") or []))]
    return {k: PALETTE[i % len(PALETTE)] for i, k in enumerate(keys)}


def catalogue() -> list[dict]:
    out = [{"id": f"glass-{k}", "group": "glass", "name": f"Glass {v}", "use": USES["glass"], "player": "glass3d.js",
            "args": {"name": k}} for k, v in GLASS.items()]
    out += [{"id": f"hero-{k}", "group": "hero", "name": v, "use": USES["hero"], "player": "hero3d.js",
             "args": {"name": k}} for k, v in HEROES.items()]
    out += [{"id": f"metaphor-{k}", "group": "metaphor", "name": v[0], "use": v[1], "player": "metaphor3d.js",
             "args": {"kind": k, "inputs": v[2], "colors": colors_for(v[2])}} for k, v in METAPHORS.items()]
    return out


def export(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    kit = out / "kit"
    (kit / "g3d").mkdir(parents=True, exist_ok=True)
    shutil.copy(THREE / "lib/three.module.js", kit / "three.module.js")
    shutil.copy(THREE / "LICENSE", kit / "THREE-LICENSE.txt")
    shutil.copytree(THREE / "examples", kit / "examples", dirs_exist_ok=True)
    shutil.copytree(HERO, kit / "hero", dirs_exist_ok=True)
    look = re.search(r"export function punchyAgX\(\) \{.*?\n\}\n", (G3D / "goli_live.js").read_text(), re.S).group(0)
    (kit / "g3d/look.js").write_text("// GOLIDE's colour look (Blender's AgX, punchier), shared by the 3D blocks.\n"
                                     "import * as THREE from 'three';\n\n" + look)
    for f in ("glass3d.js", "hero3d.js", "metaphor3d.js", "blockgl.js"):
        (kit / "g3d" / f).write_text((G3D / f).read_text().replace("from './goli_live.js'", "from './look.js'"))
    shutil.copy(ROOT / "assets/free/player.js", kit / "player.js")
    (kit / "fonts").mkdir(exist_ok=True)
    for f in ("poppins-latin-800-normal.woff", "poppins-latin-900-normal.woff", "LICENSE-Poppins-OFL.txt"):
        shutil.copy(ROOT / "assets/edit/fonts" / f, kit / "fonts" / f)
    for f in ("index.html", "block.html", "embed.html"):
        shutil.copy(ROOT / "assets/free" / f, out / f)
    blocks = catalogue()
    (out / "blocks.json").write_text(json.dumps({"blocks": blocks}, indent=1))
    readme = ("GOLIDE 3D blocks (free)\n\nOpen example.html with any local web server (for example: python3 -m http.server)\n"
              "and add ?id=<block id> from blocks.json. three.js is MIT (THREE-LICENSE.txt). The blocks are free to use\n"
              "in your own videos and pages. Made by GOLIDE: https://marketplace.golidee.com/free\n")
    with zipfile.ZipFile(out / "golide-3d-blocks.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in kit.rglob("*"):
            if p.is_file():
                z.write(p, f"golide-3d-blocks/{p.relative_to(kit)}")
        z.writestr("golide-3d-blocks/blocks.json", json.dumps({"blocks": blocks}, indent=1))
        z.writestr("golide-3d-blocks/README.txt", readme)
        z.writestr("golide-3d-blocks/example.html", EXAMPLE)


EXAMPLE = """<!doctype html><html><head><meta charset="utf-8"><title>GOLIDE 3D block</title>
<script type="importmap">{"imports":{"three":"./three.module.js"}}</script>
<style>@font-face{font-family:Poppins;font-weight:800;src:url(./fonts/poppins-latin-800-normal.woff)}
body{margin:0;background:#07080B;display:grid;place-items:center;height:100vh}canvas{width:min(90vw,800px)}</style>
</head><body><canvas id="c" width="1000" height="1000"></canvas><svg id="o" style="position:absolute;pointer-events:none"></svg>
<script type="module">
import { play } from './player.js';
const id = new URLSearchParams(location.search).get('id') || 'glass-laptop';
const { blocks } = await (await fetch('./blocks.json')).json();
play(document.getElementById('c'), blocks.find((b) => b.id === id), { base: './', overlay: document.getElementById('o') });
</script></body></html>
"""

if __name__ == "__main__":
    export(Path(sys.argv[1]))
