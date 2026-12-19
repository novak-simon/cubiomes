import matplotlib.pyplot as plt
import numpy as np

seed = 8832083440362974766
rx = 0
rz = 0

A = 341873128712
B = 132897987541
C = 25214903917
salt = 30084232

def get_local_seed(seed, rx, rz):
    const = rx*A + rz*B + seed + salt
    local_seed = (C^const) & ((1 << 48) - 1)
    return local_seed

def find_coords(local_seed, rx=0, rz=0):
    x_seed = (local_seed * C + 11) & ((1 << 48) - 1)
    z_seed = (x_seed * C + 11) & ((1 << 48) - 1)
    x = rx*27+(x_seed//(2**17)) % 23
    z = rz*27+(z_seed//(2**17)) % 23
    return x*16, z*16

def plot_seed_coordinate_correlation(num_seeds, start_seed=0, rx=0, rz=0):
    if num_seeds < 2:
        raise ValueError("num_seeds must be at least 2 to calculate correlation")

    seed_offsets = np.arange(num_seeds)
    coordinates = [
        find_coords(get_local_seed(start_seed + offset, rx, rz), rx, rz)
        for offset in range(num_seeds)
    ]
    x_coords, z_coords = np.asarray(coordinates).T

    grid_x = x_coords // 16 - rx * 27
    grid_z = z_coords // 16 - rz * 27
    chunk_indices = grid_z * 23 + grid_x
    correlation = (
        f"{np.corrcoef(seed_offsets, chunk_indices)[0, 1]:.3f}"
        if np.any(chunk_indices != chunk_indices[0]) else "n/a"
    )

    fig, ax = plt.subplots()
    ax.scatter(seed_offsets, chunk_indices, s=12, alpha=0.6,
               label=f"Grid chunk index (r={correlation})")
    ax.set(
        title=f"Nether structure grid positions for {num_seeds} seeds",
        xlabel=f"Seed offset (seed = {start_seed} + offset)",
        ylabel="Chunk index (row-major, 0-based)",
    )
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    plt.show()
    return fig, ax


if __name__ == "__main__":
    plot_seed_coordinate_correlation(100000, start_seed=seed, rx=rx, rz=rz)