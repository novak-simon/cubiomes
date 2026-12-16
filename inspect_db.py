
from html import escape
from pathlib import Path
import sqlite3


def save_nether_graph(seed, structures):
    width, height = 800, 600
    left, top, plot_width, plot_height = 90, 80, 650, 440
    region_size = 432
    xs = [row[1] for row in structures]
    zs = [row[2] for row in structures]
    x_min = min(xs) // region_size * region_size
    x_max = (max(xs) // region_size + 1) * region_size
    z_min = min(zs) // region_size * region_size
    z_max = (max(zs) // region_size + 1) * region_size
    scale = min(plot_width / (x_max - x_min), plot_height / (z_max - z_min))
    graph_width = (x_max - x_min) * scale
    graph_height = (z_max - z_min) * scale
    graph_left = left + (plot_width - graph_width) / 2
    graph_top = top + (plot_height - graph_height) / 2

    def point(x, z):
        px = graph_left + (x - x_min) * scale
        py = graph_top + (z_max - z) * scale
        return px, py

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#222} .grid{stroke:#ddd;stroke-width:1} .axis{stroke:#222;stroke-width:2}</style>',
        f'<text x="{width / 2}" y="30" text-anchor="middle" font-size="18">Nether structures for seed {escape(seed)}</text>',
    ]

    for x in range(x_min, x_max, region_size):
        for z in range(z_min, z_max, region_size):
            px, py = point(x, z + region_size)
            shade = "#f4f4f4" if (x // region_size + z // region_size) % 2 else "#fff"
            svg.append(
                f'<rect class="grid" x="{px:.1f}" y="{py:.1f}" '
                f'width="{region_size * scale:.1f}" height="{region_size * scale:.1f}" '
                f'fill="{shade}"/>'
            )

    for x in range(x_min, x_max + 1, region_size):
        px, _ = point(x, z_min)
        svg.append(
            f'<text x="{px:.1f}" y="{graph_top + graph_height + 22:.1f}" '
            f'text-anchor="middle" font-size="12">{x}</text>'
        )
    for z in range(z_min, z_max + 1, region_size):
        _, py = point(x_min, z)
        svg.append(
            f'<text x="{graph_left - 10:.1f}" y="{py + 4:.1f}" '
            f'text-anchor="end" font-size="12">{z}</text>'
        )

    svg.extend([
        f'<line class="axis" x1="{graph_left}" y1="{graph_top + graph_height}" x2="{graph_left + graph_width}" y2="{graph_top + graph_height}"/>',
        f'<line class="axis" x1="{graph_left}" y1="{graph_top}" x2="{graph_left}" y2="{graph_top + graph_height}"/>',
        f'<text x="{graph_left + graph_width / 2}" y="{height - 18}" text-anchor="middle">X coordinate</text>',
        f'<text x="20" y="{graph_top + graph_height / 2}" text-anchor="middle" transform="rotate(-90 20 {graph_top + graph_height / 2})">Z coordinate</text>',
    ])

    colors = {"BASTION": "#d97706", "FORTRESS": "#7c3aed"}
    for structure_type, color in colors.items():
        points = [row for row in structures if row[0] == structure_type]
        for _, x, z in points:
            px, py = point(x, z)
            svg.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{color}">'
                f'<title>{structure_type} ({x}, {z})</title></circle>'
            )
        legend_y = 52
        legend_x = left + (0 if structure_type == "BASTION" else 150)
        svg.append(f'<circle cx="{legend_x}" cy="{legend_y}" r="6" fill="{color}"/>')
        svg.append(f'<text x="{legend_x + 12}" y="{legend_y + 4}" font-size="13">{structure_type} ({len(points)})</text>')

    svg.append("</svg>")
    output = Path("nether_structures.svg")
    output.write_text("\n".join(svg), encoding="utf-8")
    print(f"\nNether structure graph saved to {output.resolve()}")


connection = sqlite3.connect("worldgen.db")

print("Structure counts:")
for row in connection.execute("""
    SELECT type, COUNT(*)
    FROM structures
    GROUP BY type
"""):
    print(row)

print("\nAverage structure counts per seed:")
for row in connection.execute("""
    SELECT type, ROUND(COUNT(*) * 1.0 /
        (SELECT COUNT(*) FROM seeds), 3)
    FROM structures
    GROUP BY type
"""):
    print(row)

print("\nExample seed:")
seed = connection.execute(
    "SELECT seed FROM seeds ORDER BY RANDOM() LIMIT 1"
).fetchone()[0]

print("Seed:", seed)

for row in connection.execute("""
    SELECT type, x, z
    FROM structures
    WHERE seed = ?
""", (seed,)):
    print(row)

nether_structures = connection.execute("""
    SELECT type, x, z
    FROM structures
    WHERE seed = ? AND type IN ('BASTION', 'FORTRESS')
""", (seed,)).fetchall()
if nether_structures:
    save_nether_graph(seed, nether_structures)
else:
    print("No Nether structures found for this seed; graph not created.")

connection.close()
