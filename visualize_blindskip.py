#!/usr/bin/env python3
"""Create exploratory plots from the existing seed database."""

import argparse
import csv
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
import numpy as np


ROOT = Path(__file__).resolve().parent
STRONGHOLD_COUNT = 19
SUPPLEMENT_COUNT = STRONGHOLD_COUNT - 3
C_SOURCES = (
    "main.c",
    "noise.c",
    "biomes.c",
    "layers.c",
    "biomenoise.c",
    "generator.c",
    "finders.c",
    "util.c",
    "quadbase.c",
)

FEATURES = (
    "distance_spawn_bastion",
    "distance_spawn_fortress",
    "distance_spawn_stronghold",
    "distance_bastion_fortress",
    "distance_bastion_stronghold",
    "distance_fortress_stronghold",
    "angle_bastion_from_spawn",
    "angle_fortress_from_spawn",
    "angle_stronghold_from_spawn",
    "relative_angle_fortress_vs_bastion",
    "bastion_from_spawn_x",
    "bastion_from_spawn_z",
    "fortress_from_spawn_x",
    "fortress_from_spawn_z",
    "stronghold_from_spawn_x",
    "stronghold_from_spawn_z",
    "stronghold_from_blind_x",
    "stronghold_from_blind_z",
)


def compiler_command(requested):
    if requested:
        return [requested]
    env_compiler = os.environ.get("CC")
    if env_compiler:
        return [env_compiler]
    compiler = shutil.which("gcc")
    if compiler:
        return [compiler]
    if os.name == "nt":
        for candidate in (
            Path("C:/msys64/ucrt64/bin/gcc.exe"),
            Path("C:/msys64/mingw64/bin/gcc.exe"),
        ):
            if candidate.exists():
                return [str(candidate)]
    raise RuntimeError("GCC was not found; pass --compiler or set CC.")


def compiler_environment(compiler):
    env = os.environ.copy()
    if os.name == "nt":
        compiler_path = Path(compiler[0])
        if compiler_path.exists() and compiler_path.parent.parent.name.lower() in (
            "ucrt64", "mingw64",
        ):
            msys_root = compiler_path.parent.parent.parent
            env["MSYSTEM"] = compiler_path.parent.parent.name.upper()
            env["PATH"] = os.pathsep.join((
                str(compiler_path.parent),
                str(msys_root / "usr" / "bin"),
                env.get("PATH", ""),
            ))
    return env


def generate_supplement(seed_values, output_path, requested_compiler):
    compiler = compiler_command(requested_compiler)
    env = compiler_environment(compiler)
    with tempfile.TemporaryDirectory(prefix="blindskip-") as temp_dir:
        temp = Path(temp_dir)
        seed_path = temp / "existing-seeds.txt"
        executable = temp / (
            "cubiomes_supplement.exe" if os.name == "nt" else "cubiomes_supplement"
        )
        seed_path.write_text("".join(f"{seed}\n" for seed in seed_values), encoding="ascii")
        command = compiler + [
            "-O2", "-Wall", "-Wextra", "-Wformat=2", "-fwrapv",
        ] + [str(ROOT / source) for source in C_SOURCES] + [
            "-lm", "-o", str(executable),
        ]
        subprocess.run(command, cwd=ROOT, env=env, check=True)
        subprocess.run(
            [
                str(executable),
                "--stronghold-supplement",
                str(seed_path),
                str(output_path),
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )


def take_seed_group(iterator, pending, seed):
    rows = []
    while pending is not None and pending[0] == seed:
        rows.append(pending[1:])
        pending = next(iterator, None)
    if pending is not None and pending[0] < seed:
        raise ValueError(f"Unmatched data for seed {pending[0]}")
    return rows, pending


def geometry_metrics(spawn, bastion_nether, fortress_nether, stronghold):
    sx, sz = spawn
    bx, bz = 8 * bastion_nether[0], 8 * bastion_nether[1]
    fx, fz = 8 * fortress_nether[0], 8 * fortress_nether[1]
    hx, hz = stronghold

    b = np.array((bx - sx, bz - sz), dtype=np.float64)
    f = np.array((fx - sx, fz - sz), dtype=np.float64)
    h = np.array((hx - sx, hz - sz), dtype=np.float64)
    bf = np.array((fx - bx, fz - bz), dtype=np.float64)
    bh = np.array((hx - bx, hz - bz), dtype=np.float64)
    fh = np.array((hx - fx, hz - fz), dtype=np.float64)

    angle_b = math.atan2(b[1], b[0])
    angle_f = math.atan2(f[1], f[0])
    angle_h = math.atan2(h[1], h[0])
    values = {
        "distance_spawn_bastion": float(np.linalg.norm(b)),
        "distance_spawn_fortress": float(np.linalg.norm(f)),
        "distance_spawn_stronghold": float(np.linalg.norm(h)),
        "distance_bastion_fortress": float(np.linalg.norm(bf)),
        "distance_bastion_stronghold": float(np.linalg.norm(bh)),
        "distance_fortress_stronghold": float(np.linalg.norm(fh)),
        "angle_bastion_from_spawn": angle_b,
        "angle_fortress_from_spawn": angle_f,
        "angle_stronghold_from_spawn": angle_h,
        "relative_angle_fortress_vs_bastion": (angle_f - angle_b + math.pi) % (2 * math.pi) - math.pi,
        "bastion_from_spawn_x": float(b[0]),
        "bastion_from_spawn_z": float(b[1]),
        "fortress_from_spawn_x": float(f[0]),
        "fortress_from_spawn_z": float(f[1]),
        "stronghold_from_spawn_x": float(h[0]),
        "stronghold_from_spawn_z": float(h[1]),
        "stronghold_from_blind_x": float(fh[0]),
        "stronghold_from_blind_z": float(fh[1]),
    }
    return values


def save_plots(features, output_dir):
    valid = np.isfinite(features["distance_spawn_bastion"])
    vals = {name: values[valid] for name, values in features.items()}
    n = int(valid.sum())

    fig, axes = plt.subplots(1, 3, figsize=(15, 5), constrained_layout=True)
    position_panels = (
        ("bastion_from_spawn_x", "bastion_from_spawn_z", "Bastion"),
        ("fortress_from_spawn_x", "fortress_from_spawn_z", "Fortress"),
        ("stronghold_from_spawn_x", "stronghold_from_spawn_z", "Selected stronghold"),
    )
    norm = LogNorm(vmin=1, vmax=max(n, 2))
    for ax, (x_name, z_name, title) in zip(axes, position_panels):
        x, z = vals[x_name], vals[z_name]
        limit = np.percentile(np.abs(np.concatenate((x, z))), 99.5)
        image = ax.hist2d(
            x, z, bins=70, range=((-limit, limit), (-limit, limit)),
            norm=norm, cmin=1,
        )
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("X offset from Overworld spawn (blocks)")
        ax.set_ylabel("Z offset from Overworld spawn (blocks)")
        ax.set_title(f"{title} positions (n={n:,})")
    fig.colorbar(image[3], ax=axes, label="Count (log color scale)")
    fig.savefig(output_dir / "structure_position_density.png", dpi=160)
    plt.close(fig)

    rng = np.random.default_rng(20261216)
    sample_count = min(n, 10000)
    sample = rng.choice(n, size=sample_count, replace=False)
    fig, ax = plt.subplots(figsize=(8, 8), constrained_layout=True)
    points = (
        ("bastion_from_spawn_x", "bastion_from_spawn_z", "Bastion", "#d97706"),
        ("fortress_from_spawn_x", "fortress_from_spawn_z", "Fortress", "#7c3aed"),
        ("stronghold_from_spawn_x", "stronghold_from_spawn_z", "Stronghold", "#168aad"),
    )
    for x_name, z_name, label, color in points:
        ax.scatter(vals[x_name][sample], vals[z_name][sample], s=5,
                   alpha=0.25, label=label, color=color, rasterized=True)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X offset from Overworld spawn (blocks)")
    ax.set_ylabel("Z offset from Overworld spawn (blocks)")
    ax.set_title(f"Selected structures, deterministic sample (n={sample_count:,})")
    ax.legend()
    ax.grid(alpha=0.2)
    fig.savefig(output_dir / "selected_structure_scatter.png", dpi=160)
    plt.close(fig)

    distance_names = (
        "distance_spawn_bastion",
        "distance_bastion_fortress",
        "distance_spawn_fortress",
        "distance_spawn_stronghold",
        "distance_bastion_stronghold",
        "distance_fortress_stronghold",
    )
    fig, axes = plt.subplots(2, 3, figsize=(15, 9), constrained_layout=True)
    for ax, name in zip(axes.flat, distance_names):
        ax.hist(vals[name], bins=60, color="#4477aa", alpha=0.85)
        ax.set_title(f"{name.replace('_', ' ')} (n={n:,})")
        ax.set_xlabel("Overworld-equivalent blocks")
        ax.set_ylabel("Seeds")
    fig.savefig(output_dir / "distance_histograms.png", dpi=160)
    plt.close(fig)

    angle_names = (
        ("angle_bastion_from_spawn", "Bastion from spawn"),
        ("angle_fortress_from_spawn", "Fortress from spawn"),
        ("angle_stronghold_from_spawn", "Stronghold from spawn"),
    )
    fig, axes = plt.subplots(
        1, 3, figsize=(14, 5), subplot_kw={"projection": "polar"},
        constrained_layout=True,
    )
    for ax, (name, title) in zip(axes, angle_names):
        ax.hist(vals[name], bins=24, color="#228833", alpha=0.8)
        ax.set_title(f"{title} (n={n:,})", pad=18)
    fig.savefig(output_dir / "angular_histograms.png", dpi=160)
    plt.close(fig)

    pairs = (
        ("distance_spawn_bastion", "distance_bastion_fortress"),
        ("distance_spawn_bastion", "distance_spawn_stronghold"),
        ("distance_bastion_fortress", "distance_spawn_stronghold"),
        ("distance_bastion_fortress", "distance_fortress_stronghold"),
    )
    fig, axes = plt.subplots(2, 2, figsize=(13, 10), constrained_layout=True)
    for ax, (x_name, y_name) in zip(axes.flat, pairs):
        image = ax.hist2d(
            vals[x_name], vals[y_name], bins=60, norm=LogNorm(), cmin=1
        )
        ax.set_xlabel(x_name.replace("_", " "))
        ax.set_ylabel(y_name.replace("_", " "))
        ax.set_title(f"2D density (n={n:,})")
        fig.colorbar(image[3], ax=ax, label="Count (log color scale)")
    fig.savefig(output_dir / "pairwise_distance_density.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    x = vals["distance_bastion_fortress"]
    y = vals["relative_angle_fortress_vs_bastion"]
    image = axes[0].hist2d(x, y, bins=(50, 36), norm=LogNorm(), cmin=1)
    axes[0].set_xlabel("Bastion–fortress distance (Overworld-equivalent blocks)")
    axes[0].set_ylabel("Fortress vs bastion radial angle (radians)")
    axes[0].set_title(f"Configuration density (n={n:,})")
    fig.colorbar(image[3], ax=axes[0], label="Count (log color scale)")

    hexes = axes[1].hexbin(
        x, y,
        C=vals["distance_fortress_stronghold"],
        reduce_C_function=np.median,
        gridsize=35,
        mincnt=20,
        cmap="viridis",
    )
    axes[1].set_xlabel("Bastion–fortress distance (Overworld-equivalent blocks)")
    axes[1].set_ylabel("Fortress vs bastion radial angle (radians)")
    axes[1].set_title(f"Median blind-to-stronghold distance (n={n:,})")
    fig.colorbar(hexes, ax=axes[1], label="Median distance (blocks)")
    fig.savefig(output_dir / "combined_geometry.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    image = axes[0].hist2d(
        vals["stronghold_from_blind_x"],
        vals["stronghold_from_blind_z"],
        bins=70,
        norm=LogNorm(),
        cmin=1,
    )
    axes[0].set_aspect("equal", adjustable="box")
    axes[0].set_xlabel("Stronghold X offset from blind target (blocks)")
    axes[0].set_ylabel("Stronghold Z offset from blind target (blocks)")
    axes[0].set_title(f"Stronghold positions relative to blind (n={n:,})")
    fig.colorbar(image[3], ax=axes[0], label="Count (log color scale)")

    ax = axes[1]
    ax.hist(vals["distance_fortress_stronghold"], bins=60, color="#cc6677", alpha=0.85)
    ax.set_xlabel("Blind-target to selected stronghold (blocks)")
    ax.set_ylabel("Seeds")
    ax.set_title(f"Nearest among first {STRONGHOLD_COUNT} (n={n:,})")
    fig.savefig(output_dir / "stronghold_relative_to_blind.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / "worldgen.db")
    parser.add_argument("--output", type=Path, default=ROOT / "blindskip_visualizations")
    parser.add_argument("--compiler", help="GCC executable; defaults to CC, PATH, or MSYS2 GCC.")
    args = parser.parse_args()

    database = args.database.resolve()
    output_dir = args.output.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    supplement_path = output_dir / ".stronghold_supplement.csv"

    uri = database.as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.execute("PRAGMA query_only = ON")
    seed_rows = connection.execute(
        "SELECT seed, spawn_x, spawn_z FROM seeds ORDER BY seed COLLATE BINARY"
    ).fetchall()
    if not seed_rows:
        raise RuntimeError(f"No seeds found in {database}")
    seed_values = [row[0] for row in seed_rows]

    if not supplement_path.exists():
        generate_supplement(seed_values, supplement_path, args.compiler)

    structure_iter = iter(connection.execute("""
        SELECT seed, type, x, z
        FROM structures
        WHERE type IN (
            'BASTION', 'FORTRESS',
            'STRONGHOLD_1', 'STRONGHOLD_2', 'STRONGHOLD_3'
        )
        ORDER BY seed COLLATE BINARY
    """))
    pending_db = next(structure_iter, None)
    features = {
        name: np.full(len(seed_rows), np.nan, dtype=np.float64)
        for name in FEATURES
    }
    valid_count = 0
    missing_fortress = 0

    with open(supplement_path, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        def extra_rows():
            for row in reader:
                yield row["seed"], row["type"], int(row["x"]), int(row["z"])

        extra_iter = iter(extra_rows())
        pending_extra = next(extra_iter, None)
        for index, (seed, spawn_x, spawn_z) in enumerate(seed_rows):
            db_rows, pending_db = take_seed_group(structure_iter, pending_db, seed)
            extra, pending_extra = take_seed_group(extra_iter, pending_extra, seed)
            if len(extra) != SUPPLEMENT_COUNT:
                raise ValueError(
                    f"Seed {seed} has {len(extra)} supplemental rows; "
                    f"expected {SUPPLEMENT_COUNT}"
                )

            all_rows = set(tuple(row) for row in db_rows + extra)
            bastions = sorted((x, z) for typ, x, z in all_rows if typ == "BASTION")
            fortresses = sorted((x, z) for typ, x, z in all_rows if typ == "FORTRESS")
            strongholds = {}
            for typ, x, z in all_rows:
                if typ.startswith("STRONGHOLD_"):
                    number = int(typ.split("_")[1])
                    old = strongholds.get(number)
                    if old is not None and old != (x, z):
                        raise ValueError(f"Conflicting stronghold {number} for seed {seed}")
                    strongholds[number] = (x, z)
            if set(strongholds) != set(range(1, STRONGHOLD_COUNT + 1)):
                raise ValueError(f"Seed {seed} does not have all {STRONGHOLD_COUNT} candidates")

            if not bastions:
                continue
            bastion = min(
                bastions,
                key=lambda pos: ((8 * pos[0] - spawn_x) ** 2 + (8 * pos[1] - spawn_z) ** 2, pos),
            )
            if not fortresses:
                missing_fortress += 1
                continue
            fortress = min(
                fortresses,
                key=lambda pos: ((pos[0] - bastion[0]) ** 2 + (pos[1] - bastion[1]) ** 2, pos),
            )
            blind_x, blind_z = 8 * fortress[0], 8 * fortress[1]
            _, stronghold = min(
                strongholds.items(),
                key=lambda item: (
                    (item[1][0] - blind_x) ** 2 + (item[1][1] - blind_z) ** 2,
                    item[0],
                    item[1],
                ),
            )
            metrics = geometry_metrics(
                (spawn_x, spawn_z), bastion, fortress, stronghold
            )
            for name, value in metrics.items():
                features[name][index] = value
            valid_count += 1

        if pending_db is not None or pending_extra is not None:
            raise ValueError("Unmatched structure rows remain after processing all seeds")

    connection.close()
    save_plots(features, output_dir)
    if supplement_path.exists():
        supplement_path.unlink()
    print(
        f"Created visualizations for {valid_count:,} seeds "
        f"({missing_fortress} missing fortress) in {output_dir}"
    )
    print(
        f"Strongholds are selected from the first {STRONGHOLD_COUNT} candidates only; "
        "the globally closest one is not guaranteed."
    )


if __name__ == "__main__":
    main()
