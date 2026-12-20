"""Find database seeds sharing a sampled seed's nearest Nether structure pair."""

import argparse
from contextlib import closing
from html import escape
import math
from pathlib import Path
import sqlite3

from stronghold_playground import generate_strongholds_without_biome_check


ROOT = Path(__file__).resolve().parent
DEFAULT_DATABASE = ROOT / "worldgen.db"
DEFAULT_GRAPH = ROOT / "matching_strongholds.svg"
DEFAULT_UNFILTERED_GRAPH = ROOT / "matching_strongholds_without_biome_check.svg"
STRONGHOLD_COLORS = {
    "STRONGHOLD_1": "#2563eb",
    "STRONGHOLD_2": "#d97706",
    "STRONGHOLD_3": "#16a34a",
}


def choose_structure_pair(connection):
    row = connection.execute(
        "SELECT seed FROM seeds ORDER BY RANDOM() LIMIT 1"
    ).fetchone()
    if row is None:
        raise ValueError("The database contains no seeds.")
    seed = row[0]

    structures = connection.execute(
        """
        SELECT type, x, z
        FROM structures
        WHERE seed = ? AND type IN ('BASTION', 'FORTRESS')
        """,
        (seed,),
    ).fetchall()
    bastions = [
        (x, z) for structure_type, x, z in structures
        if structure_type == "BASTION"
    ]
    fortresses = [
        (x, z) for structure_type, x, z in structures
        if structure_type == "FORTRESS"
    ]
    if not bastions or not fortresses:
        raise ValueError(f"Seed {seed} does not have both a bastion and a fortress.")

    bastion = min(
        bastions,
        key=lambda point: (point[0] ** 2 + point[1] ** 2, point),
    )
    fortress = min(
        fortresses,
        key=lambda point: (
            (point[0] - bastion[0]) ** 2 + (point[1] - bastion[1]) ** 2,
            point,
        ),
    )
    return seed, bastion, fortress


def find_matching_seeds(connection, bastion, fortress):
    return [
        row[0]
        for row in connection.execute(
            """
            SELECT DISTINCT b.seed
            FROM structures AS b
            JOIN structures AS f ON f.seed = b.seed
            WHERE b.type = 'BASTION' AND b.x = ? AND b.z = ?
                AND f.type = 'FORTRESS' AND f.x = ? AND f.z = ?
            ORDER BY b.seed
            """,
            (*bastion, *fortress),
        )
    ]


def get_first_ring_strongholds(connection, seed):
    rows = connection.execute(
        """
        SELECT DISTINCT type, x, z
        FROM structures
        WHERE seed = ? AND type IN ('STRONGHOLD_1', 'STRONGHOLD_2', 'STRONGHOLD_3')
        ORDER BY type
        """,
        (seed,),
    ).fetchall()
    strongholds = {}
    for structure_type, x, z in rows:
        strongholds.setdefault(structure_type, set()).add((x, z))

    expected_types = ("STRONGHOLD_1", "STRONGHOLD_2", "STRONGHOLD_3")
    if any(
        len(strongholds.get(structure_type, ())) != 1
        for structure_type in expected_types
    ):
        raise ValueError(
            f"Seed {seed} does not have exactly three unambiguous first-ring strongholds."
        )
    return {
        structure_type: next(iter(strongholds[structure_type]))
        for structure_type in expected_types
    }


def save_stronghold_graph(
    seed, bastion, fortress, strongholds_by_seed, output_path, title
):
    grouped_points = {structure_type: {} for structure_type in STRONGHOLD_COLORS}
    for matching_seed, strongholds in strongholds_by_seed.items():
        for structure_type, coordinates in strongholds.items():
            grouped_points[structure_type].setdefault(coordinates, []).append(
                matching_seed
            )

    coordinates = [
        point
        for points_by_coordinate in grouped_points.values()
        for point in points_by_coordinate
    ]
    xs = [x for x, _ in coordinates]
    zs = [z for _, z in coordinates]

    width, height = 900, 650
    left, top, plot_width, plot_height = 90, 100, 770, 480
    x_center = (min(xs) + max(xs)) / 2
    z_center = (min(zs) + max(zs)) / 2
    padding = max(max(max(xs) - min(xs), max(zs) - min(zs)) * 0.08, 64)
    scale = min(
        plot_width / (max(xs) - min(xs) + 2 * padding),
        plot_height / (max(zs) - min(zs) + 2 * padding),
    )
    x_min = x_center - plot_width / scale / 2
    x_max = x_center + plot_width / scale / 2
    z_min = z_center - plot_height / scale / 2
    z_max = z_center + plot_height / scale / 2

    def point(x, z):
        return left + (x - x_min) * scale, top + (z_max - z) * scale

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.grid{stroke:#ddd;stroke-width:1}.axis{stroke:#555;stroke-width:1}</style>',
        f'<text x="{width / 2}" y="28" text-anchor="middle" font-size="18">{escape(title)}</text>',
        f'<text x="{width / 2}" y="52" text-anchor="middle" font-size="12">Sample seed {escape(str(seed))}; bastion {bastion}; fortress {fortress}</text>',
    ]

    divisions = 5
    for index in range(divisions + 1):
        x = x_min + (x_max - x_min) * index / divisions
        px, _ = point(x, z_min)
        svg.extend([
            f'<line class="grid" x1="{px:.1f}" y1="{top}" x2="{px:.1f}" y2="{top + plot_height}"/>',
            f'<text x="{px:.1f}" y="{top + plot_height + 20}" text-anchor="middle" font-size="11">{x:.0f}</text>',
        ])

        z = z_min + (z_max - z_min) * index / divisions
        _, py = point(x_min, z)
        svg.extend([
            f'<line class="grid" x1="{left}" y1="{py:.1f}" x2="{left + plot_width}" y2="{py:.1f}"/>',
            f'<text x="{left - 10}" y="{py + 4:.1f}" text-anchor="end" font-size="11">{z:.0f}</text>',
        ])

    svg.extend([
        f'<line class="axis" x1="{left}" y1="{top + plot_height}" x2="{left + plot_width}" y2="{top + plot_height}"/>',
        f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}"/>',
        f'<text x="{left + plot_width / 2}" y="{height - 18}" text-anchor="middle">X coordinate</text>',
        f'<text x="20" y="{top + plot_height / 2}" text-anchor="middle" transform="rotate(-90 20 {top + plot_height / 2})">Z coordinate</text>',
    ])

    for index, (structure_type, color) in enumerate(STRONGHOLD_COLORS.items()):
        points_by_coordinate = grouped_points[structure_type]
        legend_x = left + index * 235
        svg.append(
            f'<circle cx="{legend_x}" cy="76" r="6" fill="{color}"/>'
            f'<text x="{legend_x + 12}" y="80" font-size="12">'
            f'{structure_type} ({sum(map(len, points_by_coordinate.values()))} seeds, '
            f'{len(points_by_coordinate)} locations)</text>'
        )
        for (x, z), matching_seeds in points_by_coordinate.items():
            px, py = point(x, z)
            seed_list = ", ".join(escape(str(value)) for value in matching_seeds)
            title = (
                f"{structure_type} ({x}, {z}); "
                f"matching seeds: {seed_list}"
            )
            svg.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{color}" '
                f'stroke="#fff" stroke-width="1"><title>{title}</title></circle>'
            )

    svg.append("</svg>")
    output_path.write_text("\n".join(svg), encoding="utf-8")
    print(f"Stronghold graph saved to {output_path.resolve()}")


def main():
    parser = argparse.ArgumentParser(
        description="Find database seeds sharing a sampled Nether bastion/fortress pair."
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE,
        help=f"SQLite database path (default: {DEFAULT_DATABASE})",
    )
    parser.add_argument(
        "--graph",
        type=Path,
        default=DEFAULT_GRAPH,
        help=f"SVG graph output path (default: {DEFAULT_GRAPH})",
    )
    parser.add_argument(
        "--unfiltered-graph",
        type=Path,
        default=DEFAULT_UNFILTERED_GRAPH,
        help=f"Pre-biome-check SVG graph output path (default: {DEFAULT_UNFILTERED_GRAPH})",
    )
    args = parser.parse_args()

    with closing(sqlite3.connect(args.database)) as connection:
        seed, bastion, fortress = choose_structure_pair(connection)
        matches = find_matching_seeds(connection, bastion, fortress)
        strongholds_by_seed = {
            matching_seed: get_first_ring_strongholds(connection, matching_seed)
            for matching_seed in matches
        }
    unfiltered_strongholds_by_seed = {
        matching_seed: {
            f"STRONGHOLD_{index}": position
            for index, position in enumerate(
                generate_strongholds_without_biome_check(int(matching_seed), 3),
                1,
            )
        }
        for matching_seed in matches
    }
    if not matches:
        raise ValueError("No seeds match the selected bastion and fortress coordinates.")

    bastion_distance = math.hypot(*bastion)
    fortress_distance = math.hypot(
        fortress[0] - bastion[0], fortress[1] - bastion[1]
    )
    print(f"Sample seed: {seed}")
    print(
        f"Nearest bastion to Nether (0, 0): {bastion} "
        f"(distance {bastion_distance:.2f})"
    )
    print(
        f"Nearest fortress to that bastion: {fortress} "
        f"(distance {fortress_distance:.2f})"
    )
    print(f"Seeds matching both exact coordinates: {len(matches)}")
    for matching_seed, strongholds in strongholds_by_seed.items():
        locations = ", ".join(
            f"{structure_type}={coordinates}"
            for structure_type, coordinates in strongholds.items()
        )
        print(f"{matching_seed}: first-ring strongholds {locations}")
    save_stronghold_graph(
        seed,
        bastion,
        fortress,
        strongholds_by_seed,
        args.graph,
        "Biome-checked first-ring strongholds for matching seeds",
    )
    save_stronghold_graph(
        seed,
        bastion,
        fortress,
        unfiltered_strongholds_by_seed,
        args.unfiltered_graph,
        "First-ring stronghold candidates before biome check",
    )


if __name__ == "__main__":
    main()
