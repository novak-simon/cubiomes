seed = 2466975172287755897
rx = 1
rz = 0

A = 341873128712
B = 132897987541
C = 25214903917
salt = 30084232

def next_seed(seed):
    return (seed * C + 11) & ((1 << 48) - 1)

def next_seed_mod(seed):
    return (seed * C + 11) % (2**48)

def repeat_seed(seed, times):
    for _ in range(times):
        seed = next_seed(seed)
    return seed

const = rx*A + rz*B + seed + salt
local_seed = (C^const) & ((1 << 48) - 1)

def find_coords(local_seed, i, j):
    x_seed = repeat_seed(local_seed, i)
    z_seed = repeat_seed(x_seed, j)
    x = rx*27+(x_seed//(2**17)) % 23
    z = rz*27+(z_seed//(2**17)) % 23
    return x, z


print(find_coords(local_seed, 1, 1))

