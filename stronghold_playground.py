"""Generate Minecraft 1.16.1 stronghold positions from a world seed.

This is a self-contained Python port of the relevant cubiomes generator,
``initFirstStronghold``, ``nextStronghold``, and layered biome lookup paths.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from typing import Optional


_MASK48 = (1 << 48) - 1
_MASK64 = (1 << 64) - 1
C = 25214903917


def _i32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def _i64(value: int) -> int:
    value &= _MASK64
    return value - (1 << 64) if value & (1 << 63) else value


def _step(seed: int, salt: int) -> int:
    return (seed * (seed * 6364136223846793005 + 1442695040888963407) + salt) & _MASK64


def _layer_salt(salt: int) -> int:
    seed = _step(salt, salt)
    seed = _step(seed, salt)
    return _step(seed, salt)


def _chunk_seed(start_seed: int, x: int, z: int) -> int:
    seed = (start_seed + x) & _MASK64
    seed = _step(seed, z)
    seed = _step(seed, x)
    return _step(seed, z)


def _first_int(seed: int, bound: int) -> int:
    value = _i64(seed) >> 24
    return value % bound


def _first_zero(seed: int, bound: int) -> bool:
    return _first_int(seed, bound) == 0


class JavaRandom:
    """The 48-bit java.util.Random generator used by stronghold placement."""

    def __init__(self, seed: int):
        self.seed = (seed ^ C) & _MASK48

    def next(self, bits: int) -> int:
        self.seed = (self.seed * C + 11) & _MASK48
        return self.seed >> (48 - bits)

    def next_int(self, bound: int) -> int:
        if bound <= 0:
            raise ValueError("bound must be positive")
        if bound & (bound - 1) == 0:
            return (bound * self.next(31)) >> 31
        while True:
            bits = self.next(31)
            value = bits % bound
            if bits - value + bound - 1 < 1 << 31:
                return value

    def next_long(self) -> int:
        high = _i32(self.next(32))
        low = _i32(self.next(32))
        return ((high << 32) + low) & _MASK64

    def next_double(self) -> float:
        return ((self.next(26) << 27) + self.next(27)) / float(1 << 53)


# Biome IDs used by the 1.16.1 layered generator.
OCEAN, PLAINS, DESERT, MOUNTAINS, FOREST, TAIGA, SWAMP, RIVER = range(8)
FROZEN_OCEAN, FROZEN_RIVER, SNOWY_TUNDRA, SNOWY_MOUNTAINS = range(10, 14)
MUSHROOM_FIELDS, MUSHROOM_SHORE, BEACH = 14, 15, 16
DESERT_HILLS, WOODED_HILLS, TAIGA_HILLS, MOUNTAIN_EDGE = range(17, 21)
JUNGLE, JUNGLE_HILLS, JUNGLE_EDGE, DEEP_OCEAN = range(21, 25)
STONE_SHORE, SNOWY_BEACH, BIRCH_FOREST, BIRCH_HILLS = range(25, 29)
DARK_FOREST = 29
SNOWY_TAIGA, SNOWY_TAIGA_HILLS, GIANT_TAIGA, GIANT_TAIGA_HILLS = range(30, 34)
WOODED_MOUNTAINS, SAVANNA, SAVANNA_PLATEAU = 34, 35, 36
BADLANDS, WOODED_BADLANDS_PLATEAU, BADLANDS_PLATEAU = 37, 38, 39
WARM_OCEAN, LUKEWARM_OCEAN, COLD_OCEAN = 44, 45, 46
DEEP_WARM_OCEAN, DEEP_LUKEWARM_OCEAN = 48, 49
DEEP_COLD_OCEAN, DEEP_FROZEN_OCEAN = 50, 51
BAMBOO_JUNGLE, BAMBOO_JUNGLE_HILLS = 168, 169

OCEANIC = 0
WARM, LUSH, COLD, FREEZING = 1, 2, 3, 4


def _is_oceanic(biome: int) -> bool:
    return biome in {
        OCEAN, FROZEN_OCEAN, WARM_OCEAN, LUKEWARM_OCEAN, COLD_OCEAN,
        DEEP_OCEAN, DEEP_WARM_OCEAN, DEEP_LUKEWARM_OCEAN,
        DEEP_COLD_OCEAN, DEEP_FROZEN_OCEAN,
    }


def _is_shallow_ocean(biome: int) -> bool:
    return biome in {OCEAN, FROZEN_OCEAN, WARM_OCEAN, LUKEWARM_OCEAN, COLD_OCEAN}


def _is_deep_ocean(biome: int) -> bool:
    return biome in {
        DEEP_OCEAN, DEEP_WARM_OCEAN, DEEP_LUKEWARM_OCEAN,
        DEEP_COLD_OCEAN, DEEP_FROZEN_OCEAN,
    }


def _is_snowy(biome: int) -> bool:
    return biome in {
        FROZEN_OCEAN, FROZEN_RIVER, SNOWY_TUNDRA, SNOWY_MOUNTAINS,
        SNOWY_BEACH, SNOWY_TAIGA, SNOWY_TAIGA_HILLS, SNOWY_TUNDRA + 128,
        SNOWY_TAIGA + 128,
    }


def _is_mesa(biome: int) -> bool:
    return biome in {
        BADLANDS, WOODED_BADLANDS_PLATEAU, BADLANDS_PLATEAU,
        BADLANDS + 128, WOODED_BADLANDS_PLATEAU + 128, BADLANDS_PLATEAU + 128,
    }


def _category(biome: int) -> int:
    categories = {
        PLAINS: PLAINS, PLAINS + 128: PLAINS,
        DESERT: DESERT, DESERT_HILLS: DESERT, DESERT + 128: DESERT,
        MOUNTAINS: MOUNTAINS, MOUNTAIN_EDGE: MOUNTAINS,
        WOODED_MOUNTAINS: MOUNTAINS, MOUNTAINS + 128: MOUNTAINS,
        WOODED_MOUNTAINS + 128: MOUNTAINS,
        FOREST: FOREST, WOODED_HILLS: FOREST, BIRCH_FOREST: FOREST,
        BIRCH_HILLS: FOREST, DARK_FOREST: FOREST, FOREST + 128: FOREST,
        WOODED_HILLS + 128: FOREST, BIRCH_FOREST + 128: FOREST,
        BIRCH_HILLS + 128: FOREST, DARK_FOREST + 128: FOREST,
        SNOWY_TUNDRA: SNOWY_TUNDRA, SNOWY_MOUNTAINS: SNOWY_TUNDRA,
        SNOWY_TUNDRA + 128: SNOWY_TUNDRA, SNOWY_TAIGA + 128: TAIGA,
        JUNGLE + 128: JUNGLE,
        JUNGLE: JUNGLE, JUNGLE_HILLS: JUNGLE, JUNGLE_EDGE: JUNGLE,
        JUNGLE_HILLS + 128: JUNGLE, JUNGLE_EDGE + 128: JUNGLE,
        BAMBOO_JUNGLE: JUNGLE, BAMBOO_JUNGLE_HILLS: JUNGLE,
        BADLANDS: BADLANDS, BADLANDS + 128: BADLANDS,
        WOODED_BADLANDS_PLATEAU: BADLANDS_PLATEAU,
        BADLANDS_PLATEAU: BADLANDS_PLATEAU,
        WOODED_BADLANDS_PLATEAU + 128: BADLANDS,
        BADLANDS_PLATEAU + 128: BADLANDS,
        MUSHROOM_FIELDS: MUSHROOM_FIELDS, MUSHROOM_SHORE: MUSHROOM_FIELDS,
        OCEAN: OCEAN, FROZEN_OCEAN: OCEAN, DEEP_OCEAN: OCEAN,
        WARM_OCEAN: OCEAN, LUKEWARM_OCEAN: OCEAN, COLD_OCEAN: OCEAN,
        DEEP_WARM_OCEAN: OCEAN, DEEP_LUKEWARM_OCEAN: OCEAN,
        DEEP_COLD_OCEAN: OCEAN, DEEP_FROZEN_OCEAN: OCEAN,
        RIVER: RIVER, FROZEN_RIVER: RIVER,
        SAVANNA: SAVANNA, SAVANNA_PLATEAU: SAVANNA,
        SAVANNA + 128: SAVANNA, SAVANNA_PLATEAU + 128: SAVANNA,
        SWAMP: SWAMP, SWAMP + 128: SWAMP,
        TAIGA: TAIGA, TAIGA_HILLS: TAIGA, SNOWY_TAIGA: TAIGA,
        SNOWY_TAIGA_HILLS: TAIGA, GIANT_TAIGA: TAIGA,
        GIANT_TAIGA_HILLS: TAIGA, TAIGA + 128: TAIGA,
        SNOWY_TAIGA + 128: TAIGA, GIANT_TAIGA + 128: TAIGA,
        GIANT_TAIGA_HILLS + 128: TAIGA,
    }
    return categories.get(biome, -1)


def _similar(first: int, second: int) -> bool:
    return first == second or _category(first) == _category(second)


def _mutated(biome: int) -> int:
    return {
        PLAINS: PLAINS + 128, DESERT: DESERT + 128,
        MOUNTAINS: MOUNTAINS + 128, FOREST: FOREST + 128,
        TAIGA: TAIGA + 128, SWAMP: SWAMP + 128,
        SNOWY_TUNDRA: SNOWY_TUNDRA + 128, JUNGLE: JUNGLE + 128,
        JUNGLE_EDGE: JUNGLE_EDGE + 128, BIRCH_FOREST: BIRCH_FOREST + 128,
        BIRCH_HILLS: BIRCH_HILLS + 128, DARK_FOREST: DARK_FOREST + 128,
        SNOWY_TAIGA: SNOWY_TAIGA + 128, GIANT_TAIGA: GIANT_TAIGA + 128,
        GIANT_TAIGA_HILLS: GIANT_TAIGA_HILLS + 128,
        WOODED_MOUNTAINS: WOODED_MOUNTAINS + 128,
        SAVANNA: SAVANNA + 128, SAVANNA_PLATEAU: SAVANNA_PLATEAU + 128,
        BADLANDS: BADLANDS + 128,
        WOODED_BADLANDS_PLATEAU: WOODED_BADLANDS_PLATEAU + 128,
        BADLANDS_PLATEAU: BADLANDS_PLATEAU + 128,
    }.get(biome, -1)


def _round_away(value: float) -> int:
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


@dataclass
class _Layer:
    name: str
    salt_base: int
    parent: Optional["_Layer"] = None
    parent2: Optional["_Layer"] = None
    salt: int = 0
    start_salt: int = 0
    start_seed: int = 0


class BiomeGenerator:
    """The 1.16.1 overworld biome layers needed by stronghold lookup."""

    def __init__(self, seed: int):
        self.seed = seed & _MASK64
        self._build_layers()
        self._apply_seed()

    @staticmethod
    def _layer(name: str, salt: int, parent: Optional[_Layer] = None,
               parent2: Optional[_Layer] = None) -> _Layer:
        return _Layer(name, salt, parent, parent2)

    def _build_layers(self) -> None:
        layer = self._layer
        p = layer("continent", 1)
        p = layer("zoom_fuzzy", 2000, p)
        p = layer("land", 1, p)
        p = layer("zoom", 2001, p)
        p = layer("land", 2, p)
        p = layer("land", 50, p)
        p = layer("land", 70, p)
        p = layer("island", 2, p)
        p = layer("snow", 2, p)
        p = layer("land", 3, p)
        p = layer("cool", 2, p)
        p = layer("heat", 2, p)
        p = layer("special", 3, p)
        p = layer("zoom", 2002, p)
        p = layer("zoom", 2003, p)
        p = layer("land", 4, p)
        p = layer("mushroom", 5, p)
        deep_ocean = layer("deep_ocean", 4, p)
        p = layer("biome", 200, deep_ocean)
        p = layer("bamboo", 1001, p)
        p = layer("zoom", 1000, p)
        p = layer("zoom", 1001, p)
        biome_edge = layer("biome_edge", 1000, p)
        river_init = layer("noise", 100, deep_ocean)
        river_hills = layer("zoom", 1000, river_init)
        river_hills = layer("zoom", 1001, river_hills)
        hills = layer("hills", 1000, biome_edge, river_hills)
        p = layer("sunflower", 1001, hills)
        p = layer("zoom", 1000, p)
        p = layer("land", 3, p)
        p = layer("zoom", 1001, p)
        p = layer("shore", 1000, p)
        p = layer("zoom", 1002, p)
        p = layer("zoom", 1003, p)
        smooth_biomes = layer("smooth", 1000, p)

        river = layer("zoom", 1000, river_init)
        river = layer("zoom", 1001, river)
        river = layer("zoom", 1000, river)
        river = layer("zoom", 1001, river)
        river = layer("zoom", 1002, river)
        river = layer("zoom", 1003, river)
        river = layer("river", 1, river)
        smooth_rivers = layer("smooth", 1000, river)
        # 1.16.1's ocean mix only changes ocean IDs, which the stronghold
        # biome mask rejects; the river-mixed parent is sufficient here.
        self.entry = layer("river_mix", 100, smooth_biomes, smooth_rivers)

        seen: set[int] = set()

        def initialize(node: Optional[_Layer]) -> None:
            if node is None or id(node) in seen:
                return
            seen.add(id(node))
            initialize(node.parent2)
            initialize(node.parent)
            node.salt = node.salt_base if node.salt_base == 0 else _layer_salt(node.salt_base)

        initialize(self.entry)

    def _apply_seed(self) -> None:
        # Layer seeds are initialized while constructing the fixed-version
        # graph, after which applying a world seed sets each layer's state.
        seen: set[int] = set()

        def apply(node: Optional[_Layer]) -> None:
            if node is None or id(node) in seen:
                return
            seen.add(id(node))
            apply(node.parent2)
            apply(node.parent)
            if node.salt:
                state = self.seed
                state = _step(state, node.salt)
                state = _step(state, node.salt)
                state = _step(state, node.salt)
                node.start_salt = state
                node.start_seed = _step(state, 0)

        apply(self.entry)

    def get_biomes(self, x: int, z: int, width: int, height: int) -> list[int]:
        """Return scale-4 biome IDs in row-major order."""
        return self._get(self.entry, x, z, width, height)

    def _get(self, layer: _Layer, x: int, z: int,
             width: int, height: int) -> list[int]:
        name = layer.name
        if name == "continent":
            out = [
                int(_first_zero(_chunk_seed(layer.start_seed, x + i, z + j), 10))
                for j in range(height) for i in range(width)
            ]
            if -width < x <= 0 and -height < z <= 0:
                out[-z * width - x] = 1
            return out

        if name in {"zoom", "zoom_fuzzy"}:
            px, pz = x >> 1, z >> 1
            pw, ph = ((x + width) >> 1) - px + 1, ((z + height) >> 1) - pz + 1
            parent = self._get(layer.parent, px, pz, pw, ph)
            parent.extend([0] * (pw + 1))
            expanded = [0] * (pw * 2 * ph * 2)
            for j in range(ph):
                for i in range(pw):
                    v00 = parent[j * pw + i]
                    v10 = parent[j * pw + i + 1]
                    v01 = parent[(j + 1) * pw + i]
                    v11 = parent[(j + 1) * pw + i + 1]
                    cx, cz = (i + px) * 2, (j + pz) * 2
                    cs = layer.start_seed & 0xFFFFFFFF
                    cs = ((cs + cx) * ((cs + cx) * 1284865837 + 4150755663)) & 0xFFFFFFFF
                    cs = ((cs + cz) * ((cs + cz) * 1284865837 + 4150755663)) & 0xFFFFFFFF
                    cs = ((cs + cx) * ((cs + cx) * 1284865837 + 4150755663)) & 0xFFFFFFFF
                    cs = (cs + cz) & 0xFFFFFFFF
                    if v00 == v01 == v10 == v11:
                        choices = (v00, v00, v00, v00)
                    else:
                        south = v01 if (cs >> 24) & 1 else v00
                        cs = (cs * (cs * 1284865837 + 4150755663) + (layer.start_salt & 0xFFFFFFFF)) & 0xFFFFFFFF
                        if name == "zoom_fuzzy":
                            east = v10 if (cs >> 24) & 1 else v00
                            cs = (cs * (cs * 1284865837 + 4150755663) + (layer.start_salt & 0xFFFFFFFF)) & 0xFFFFFFFF
                            corner = (v00, v10, v01, v11)[(cs >> 24) & 3]
                        else:
                            east = v10 if (cs >> 24) & 1 else v00
                            corner = self._select4(cs, layer.start_salt & 0xFFFFFFFF,
                                                   v00, v01, v10, v11)
                        choices = (v00, east, south, corner)
                    base = (j * 2) * (pw * 2) + i * 2
                    expanded[base] = choices[0]
                    expanded[base + 1] = choices[1]
                    expanded[base + pw * 2] = choices[2]
                    expanded[base + pw * 2 + 1] = choices[3]
            return [
                expanded[(j + (z & 1)) * (pw * 2) + (i + (x & 1))]
                for j in range(height) for i in range(width)
            ]

        if name in {"land", "island", "snow", "cool", "heat", "mushroom",
                    "deep_ocean", "biome_edge", "hills", "shore", "river",
                    "smooth"}:
            parent = self._get(layer.parent, x - 1, z - 1, width + 2, height + 2)
            river_parent = (
                self._get(layer.parent2, x - 1, z - 1, width + 2, height + 2)
                if name == "hills" else None
            )
            pwidth = width + 2
            out = [0] * (width * height)
            for j in range(height):
                for i in range(width):
                    at = (j + 1) * pwidth + i + 1
                    center = parent[at]
                    north, east = parent[at - pwidth], parent[at + 1]
                    west, south = parent[at - 1], parent[at + pwidth]
                    nw, ne = parent[at - pwidth - 1], parent[at - pwidth + 1]
                    sw, se = parent[at + pwidth - 1], parent[at + pwidth + 1]
                    pos = j * width + i
                    seed = _chunk_seed(layer.start_seed, x + i, z + j)
                    if name == "land":
                        out[pos] = self._land(center, (nw, ne, sw, se), seed, layer.start_salt)
                    elif name == "island":
                        out[pos] = 1 if center == OCEANIC and all(
                            parent[q] == OCEANIC for q in
                            (at-pwidth, at+1, at-1, at+pwidth)
                        ) and _first_zero(seed, 2) else center
                    elif name == "snow":
                        out[pos] = center if _is_shallow_ocean(center) else (
                            FREEZING if _first_int(seed, 6) == 0 else
                            COLD if _first_int(seed, 6) == 1 else WARM
                        )
                    elif name == "cool":
                        out[pos] = LUSH if center == WARM and (
                            north in (COLD, FREEZING) or east in (COLD, FREEZING)
                            or west in (COLD, FREEZING) or south in (COLD, FREEZING)
                        ) else center
                    elif name == "heat":
                        out[pos] = COLD if center == FREEZING and (
                            north in (WARM, LUSH) or east in (WARM, LUSH)
                            or west in (WARM, LUSH) or south in (WARM, LUSH)
                        ) else center
                    elif name == "mushroom":
                        out[pos] = MUSHROOM_FIELDS if center == OCEANIC and all(
                            parent[q] == OCEANIC for q in
                            (at-pwidth-1, at-pwidth+1, at+pwidth-1, at+pwidth+1)
                        ) and _first_zero(seed, 100) else center
                    elif name == "deep_ocean":
                        oceans = sum(_is_shallow_ocean(parent[q]) for q in
                                     (at-pwidth, at+1, at-1, at+pwidth))
                        if _is_shallow_ocean(center) and oceans >= 4:
                            out[pos] = {
                                WARM_OCEAN: DEEP_WARM_OCEAN,
                                LUKEWARM_OCEAN: DEEP_LUKEWARM_OCEAN,
                                OCEAN: DEEP_OCEAN,
                                COLD_OCEAN: DEEP_COLD_OCEAN,
                                FROZEN_OCEAN: DEEP_FROZEN_OCEAN,
                            }[center]
                        else:
                            out[pos] = center
                    elif name == "biome_edge":
                        out[pos] = self._biome_edge(center, north, east, west, south)
                    elif name == "hills":
                        out[pos] = self._hill(center, north, east, west, south,
                                              river_parent[at], seed, layer.start_salt)
                    elif name == "shore":
                        out[pos] = self._shore(center, north, east, west, south)
                    elif name == "river":
                        vals = [self._reduce(parent[q]) for q in
                                (at - pwidth, at + 1, at - 1, at + pwidth, at)]
                        out[pos] = -1 if len(set(vals)) == 1 else RIVER
                    else:
                        out[pos] = self._smooth(center, north, east, west, south, seed)
            return out

        if name in {"special", "biome", "noise", "bamboo", "sunflower"}:
            parent = self._get(layer.parent, x, z, width, height)
            out = parent[:]
            for j in range(height):
                for i in range(width):
                    pos = j * width + i
                    biome = parent[pos]
                    seed = _chunk_seed(layer.start_seed, x + i, z + j)
                    if name == "special":
                        if biome != OCEANIC and _first_zero(seed, 13):
                            seed = _step(seed, layer.start_salt)
                            out[pos] = biome | (((1 + _first_int(seed, 15)) << 8) & 0xF00)
                    elif name == "biome":
                        out[pos] = self._choose_biome(biome & ~0xF00,
                            bool(biome & 0xF00), seed)
                    elif name == "noise":
                        out[pos] = _first_int(seed, 299999) + 2 if biome > 0 else 0
                    elif name == "bamboo" and biome == JUNGLE:
                        out[pos] = BAMBOO_JUNGLE if _first_zero(seed, 10) else biome
                    elif name == "sunflower" and biome == PLAINS:
                        out[pos] = PLAINS + 128 if _first_zero(seed, 57) else biome
            return out

        if name == "river_mix":
            biomes = self._get(layer.parent, x, z, width, height)
            rivers = self._get(layer.parent2, x, z, width, height)
            for index, river in enumerate(rivers):
                biome = biomes[index]
                if river == RIVER and biome != OCEAN and not _is_oceanic(biome):
                    if biome == SNOWY_TUNDRA:
                        biomes[index] = FROZEN_RIVER
                    elif biome in (MUSHROOM_FIELDS, MUSHROOM_SHORE):
                        biomes[index] = MUSHROOM_SHORE
                    else:
                        biomes[index] = RIVER
            return biomes

        raise ValueError("Unsupported biome layer: " + name)

    @staticmethod
    def _select4(seed: int, salt: int, v00: int, v01: int, v10: int, v11: int) -> int:
        c00 = int(v00 == v10) + int(v00 == v01) + int(v00 == v11)
        c10 = int(v10 == v01) + int(v10 == v11)
        c01 = int(v01 == v11)
        if c00 > c10 and c00 > c01:
            return v00
        if c10 > c00:
            return v10
        if c01 > c00:
            return v01
        seed = (seed * (seed * 1284865837 + 4150755663) + salt) & 0xFFFFFFFF
        return (v00, v10, v01, v11)[(seed >> 24) & 3]

    @staticmethod
    def _land(center: int, corners: tuple[int, int, int, int],
              seed: int, salt: int) -> int:
        nw, ne, sw, se = corners
        if center == OCEAN:
            if not (nw or ne or sw or se):
                return center
            state = seed
            count = 0
            result = 1
            for value in (nw, ne, sw, se):
                if value != OCEAN:
                    count += 1
                    if count == 1 or _first_zero(state, count):
                        result = value
                    state = _step(state, salt)
            if result != FOREST and not _first_zero(state, 3):
                return OCEAN
            return result
        if center == FOREST:
            return center
        else:
            if nw == OCEAN or ne == OCEAN or sw == OCEAN or se == OCEAN:
                return 0 if _first_zero(seed, 5) else center
            return center

    @staticmethod
    def _choose_biome(temp: int, special: bool, seed: int) -> int:
        if _is_oceanic(temp) or temp == MUSHROOM_FIELDS:
            return temp
        if temp == WARM:
            if special:
                return BADLANDS_PLATEAU if _first_zero(seed, 3) else WOODED_BADLANDS_PLATEAU
            return (DESERT, DESERT, DESERT, SAVANNA, SAVANNA, PLAINS)[_first_int(seed, 6)]
        if temp == LUSH:
            if special:
                return JUNGLE
            return (FOREST, DARK_FOREST, MOUNTAINS, PLAINS, BIRCH_FOREST, SWAMP)[_first_int(seed, 6)]
        if temp == COLD:
            if special:
                return GIANT_TAIGA
            return (FOREST, MOUNTAINS, TAIGA, PLAINS)[_first_int(seed, 4)]
        if temp == FREEZING:
            return (SNOWY_TUNDRA, SNOWY_TUNDRA, SNOWY_TUNDRA, SNOWY_TAIGA)[_first_int(seed, 4)]
        return MUSHROOM_FIELDS

    @staticmethod
    def _biome_edge(center: int, north: int, east: int, west: int, south: int) -> int:
        neighbors = (north, east, west, south)
        if center in (WOODED_BADLANDS_PLATEAU, BADLANDS_PLATEAU):
            return center if all(_similar(n, center) for n in neighbors) else BADLANDS
        if center == GIANT_TAIGA:
            return center if all(_similar(n, GIANT_TAIGA) for n in neighbors) else TAIGA
        if center == DESERT and SNOWY_TUNDRA in neighbors:
            return WOODED_MOUNTAINS
        if center == SWAMP:
            if any(n in (DESERT, SNOWY_TAIGA, SNOWY_TUNDRA) for n in neighbors):
                return PLAINS
            if any(n in (JUNGLE, BAMBOO_JUNGLE) for n in neighbors):
                return JUNGLE_EDGE
        return center

    @staticmethod
    def _hill(center: int, north: int, east: int, west: int, south: int,
              river: int, seed: int, salt: int) -> int:
        noise = (river - 2) % 29
        if noise == 1 and river >= 2 and not _is_shallow_ocean(center):
            mutated = _mutated(center)
            return mutated if mutated > 0 else center
        if noise != 0 and not _first_zero(seed, 3):
            return center
        hill = {
            DESERT: DESERT_HILLS, FOREST: WOODED_HILLS,
            BIRCH_FOREST: BIRCH_HILLS, DARK_FOREST: PLAINS,
            TAIGA: TAIGA_HILLS, GIANT_TAIGA: GIANT_TAIGA_HILLS,
            SNOWY_TAIGA: SNOWY_TAIGA_HILLS, SNOWY_TUNDRA: SNOWY_MOUNTAINS,
            JUNGLE: JUNGLE_HILLS, BAMBOO_JUNGLE: BAMBOO_JUNGLE_HILLS,
            OCEAN: DEEP_OCEAN, MOUNTAINS: WOODED_MOUNTAINS,
            SAVANNA: SAVANNA_PLATEAU,
        }.get(center, center)
        if center == PLAINS:
            state = _step(seed, salt)
            hill = WOODED_HILLS if _first_zero(state, 3) else FOREST
        elif center in (WOODED_BADLANDS_PLATEAU, BADLANDS_PLATEAU):
            hill = BADLANDS
        elif _is_deep_ocean(center):
            state = _step(seed, salt)
            if _first_zero(state, 3):
                state = _step(state, salt)
                hill = PLAINS if _first_zero(state, 2) else FOREST
        if noise == 0 and hill != center:
            hill = _mutated(hill)
            if hill < 0:
                hill = center
        if hill == center:
            return center
        count = sum(_similar(n, center) for n in (north, east, west, south))
        return hill if count >= 3 else center

    @staticmethod
    def _shore(center: int, north: int, east: int, west: int, south: int) -> int:
        neighbors = (north, east, west, south)
        ocean = any(_is_oceanic(n) for n in neighbors)
        if center == MUSHROOM_FIELDS:
            return MUSHROOM_SHORE if OCEAN in neighbors else center
        if _category(center) == JUNGLE:
            friendly = all(
                _category(n) == JUNGLE or n in (FOREST, TAIGA) or _is_oceanic(n)
                for n in neighbors
            )
            return (BEACH if ocean else center) if friendly else JUNGLE_EDGE
        if center in (MOUNTAINS, WOODED_MOUNTAINS):
            return STONE_SHORE if ocean else center
        if _is_snowy(center):
            return SNOWY_BEACH if ocean else center
        if center in (BADLANDS, WOODED_BADLANDS_PLATEAU):
            if not ocean and not all(_is_mesa(n) for n in neighbors):
                return DESERT
            return center
        if center not in (OCEAN, DEEP_OCEAN, RIVER, SWAMP) and ocean:
            return BEACH
        return center

    @staticmethod
    def _reduce(biome: int) -> int:
        return 2 + (biome & 1) if biome >= 2 else biome

    @staticmethod
    def _smooth(center: int, north: int, east: int, west: int,
                south: int, seed: int) -> int:
        if center == west and center == north:
            return center
        if west == east and north == south:
            return north if seed & (1 << 24) else west
        if west == east:
            return west
        if north == south:
            return north
        return center


@dataclass
class StrongholdIterator:
    rng: JavaRandom
    angle: float
    distance: float
    approximate: tuple[int, int]
    index: int = 0
    ring_number: int = 0
    ring_max: int = 3
    ring_index: int = 0


def init_first_stronghold(seed: int) -> tuple[StrongholdIterator, tuple[int, int]]:
    rng = JavaRandom(seed)
    angle = 2.0 * math.pi * rng.next_double()
    distance = 128 + (rng.next_double() - 0.5) * 80
    approximate = (
        _round_away(math.cos(angle) * distance) * 16 + 8,
        _round_away(math.sin(angle) * distance) * 16 + 8,
    )
    return StrongholdIterator(rng, angle, distance, approximate), approximate


def _is_stronghold_biome(biome: int) -> bool:
    if _is_oceanic(biome):
        return False
    return biome not in {
        RIVER, FROZEN_RIVER, BEACH, SNOWY_BEACH, SWAMP + 128,
    }


def _advance_stronghold_iterator(iterator: StrongholdIterator) -> None:
    iterator.ring_index += 1
    iterator.angle += 2.0 * math.pi / iterator.ring_max
    if iterator.ring_index == iterator.ring_max:
        iterator.ring_number += 1
        iterator.ring_index = 0
        iterator.ring_max += 2 * iterator.ring_max // (iterator.ring_number + 1)
        iterator.ring_max = min(iterator.ring_max, 128 - iterator.index)
        iterator.angle += iterator.rng.next_double() * 2.0 * math.pi

    iterator.distance = 4.0 * 32.0 + 6.0 * iterator.ring_number * 32.0 + (
        iterator.rng.next_double() - 0.5
    ) * 32.0 * 2.5
    iterator.approximate = (
        _round_away(math.cos(iterator.angle) * iterator.distance) * 16 + 8,
        _round_away(math.sin(iterator.angle) * iterator.distance) * 16 + 8,
    )
    iterator.index += 1


def next_stronghold(iterator: StrongholdIterator,
                    generator: BiomeGenerator) -> tuple[int, int]:
    x, z = iterator.approximate
    x1, z1 = (x - 112) >> 2, (z - 112) >> 2
    x2, z2 = (x + 112) >> 2, (z + 112) >> 2
    width, height = x2 - x1 + 1, z2 - z1 + 1
    biomes = generator.get_biomes(x1, z1, width, height)

    selected = (x, z)
    seen = 0
    for index, biome in enumerate(biomes):
        if not _is_stronghold_biome(biome):
            continue
        if seen == 0 or iterator.rng.next_int(seen + 1) == 0:
            selected = ((x1 + index % width) * 4, (z1 + index // width) * 4)
        seen += 1

    x, z = selected
    position = ((x & ~15) + 4, (z & ~15) + 4)

    _advance_stronghold_iterator(iterator)
    return position


def generate_strongholds(seed: int, count: int = 19) -> list[tuple[int, int]]:
    """Return up to ``count`` stronghold staircase positions for a world seed."""
    if count < 0 or count > 128:
        raise ValueError("count must be between 0 and 128")
    generator = BiomeGenerator(seed)
    iterator, _ = init_first_stronghold(seed)
    return [next_stronghold(iterator, generator) for _ in range(count)]


def generate_strongholds_without_biome_check(
    seed: int, count: int = 19
) -> list[tuple[int, int]]:
    """Return candidate positions before the nearby-biome search is applied."""
    if count < 0 or count > 128:
        raise ValueError("count must be between 0 and 128")
    iterator, _ = init_first_stronghold(seed)
    positions = []
    for _ in range(count):
        x, z = iterator.approximate
        positions.append(((x & ~15) + 4, (z & ~15) + 4))
        _advance_stronghold_iterator(iterator)
    return positions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=int, help="Minecraft world seed")
    parser.add_argument("-n", "--count", type=int, default=19,
                        help="number of strongholds to print (default: 19)")
    args = parser.parse_args()
    for index, (x, z) in enumerate(generate_strongholds(args.seed, args.count), 1):
        print(f"{index}: {x}, {z}")


if __name__ == "__main__":
    main()
