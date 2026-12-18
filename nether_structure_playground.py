seed = 8832083440362974766
rx = 0
rz = 0

A = 341873128712
B = 132897987541
C = 25214903917
salt = 30084232

def get_local_seed(seed, rx, rz):
    if seed % 2**24 == 0:
        print(seed)
    const = rx*A + rz*B + seed + salt
    local_seed = (C^const) & ((1 << 48) - 1)
    return local_seed

def find_coords(local_seed, i, j):
    x_seed = (local_seed * C + 11) & ((1 << 48) - 1)
    z_seed = (x_seed * C + 11) & ((1 << 48) - 1)
    x = rx*27+(x_seed//(2**17)) % 23
    z = rz*27+(z_seed//(2**17)) % 23
    return x*16, z*16

print(find_coords(get_local_seed(seed, rx, rz), 1, 1))