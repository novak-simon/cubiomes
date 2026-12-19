
from html import escape
from pathlib import Path
import sqlite3

import matplotlib.pyplot as plt
import numpy as np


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


def save_seed_position_graph(connection, output_path="nether_seed_positions.png"):
    region_size = 432
    bounds = (-region_size, region_size)
    seed_values = sorted(
        (row[0] for row in connection.execute("SELECT seed FROM seeds")),
        key=int,
    )
    if not seed_values:
        raise ValueError("No seeds found in the database.")

    coordinates = [
        tuple(row)
        for row in connection.execute("""
            SELECT DISTINCT x, z
            FROM structures
            WHERE type IN ('BASTION', 'FORTRESS')
                AND x >= ? AND x < ? AND z >= ? AND z < ?
            ORDER BY z, x
        """, (*bounds, *bounds))
    ]
    if not coordinates:
        raise ValueError("No Nether structure positions found in the four regions around the origin.")

    seed_rows = {seed: index for index, seed in enumerate(seed_values)}
    coordinate_columns = {
        coordinate: index for index, coordinate in enumerate(coordinates)
    }
    colors = {"BASTION": "#d97706", "FORTRESS": "#7c3aed"}
    points = {structure_type: ([], []) for structure_type in colors}

    for seed, structure_type, x, z in connection.execute("""
        SELECT seed, type, x, z
        FROM structures
        WHERE type IN ('BASTION', 'FORTRESS')
            AND x >= ? AND x < ? AND z >= ? AND z < ?
    """, (*bounds, *bounds)):
        x_values, y_values = points[structure_type]
        x_values.append(coordinate_columns[(x, z)])
        y_values.append(seed_rows[seed])

    fig, ax = plt.subplots(figsize=(18, 10))
    for structure_type, color in colors.items():
        x_values, y_values = points[structure_type]
        ax.scatter(
            x_values,
            y_values,
            s=2,
            alpha=0.4,
            color=color,
            label=f"{structure_type} ({len(x_values):,})",
        )

    x_ticks = np.linspace(
        0, len(coordinates) - 1, min(11, len(coordinates)), dtype=int
    )
    y_ticks = np.linspace(
        0, len(seed_values) - 1, min(9, len(seed_values)), dtype=int
    )
    ax.set_xticks(x_ticks)
    ax.set_xticklabels(
        [f"({coordinates[index][0]}, {coordinates[index][1]})" for index in x_ticks],
        rotation=45,
        ha="right",
    )
    ax.set_yticks(y_ticks)
    ax.set_yticklabels([seed_values[index] for index in y_ticks])
    ax.invert_yaxis()
    ax.set(
        title="Viable Nether structure positions in the four regions around (0, 0)",
        xlabel="Possible coordinates (x, z), ordered by z then x",
        ylabel="Seed (numeric order)",
    )
    ax.grid(True, alpha=0.2)
    ax.legend(markerscale=4)
    fig.tight_layout()

    output = Path(output_path)
    fig.savefig(output, dpi=200)
    plt.close(fig)
    print(f"\nSeed-to-position graph saved to {output.resolve()}")
    return output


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

save_seed_position_graph(connection)
connection.close()
