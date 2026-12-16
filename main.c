
#include "generator.h"
#include "finders.h"

#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <math.h>

#define NUM_SEEDS 100000
#define NETHER_RANGE 1000

// Reproducible 64-bit pseudorandom number generator
uint64_t splitmix64(uint64_t *state)
{
    uint64_t z = (*state += UINT64_C(0x9E3779B97F4A7C15));
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}

int main()
{
    const int mc = MC_1_16_1;

    // Change this to generate a different reproducible sample.
    uint64_t randomState = UINT64_C(123456789);

    FILE *file = fopen("structures.csv", "w");

    if (file == NULL)
    {
        printf("Could not create structures.csv\n");
        return 1;
    }

    fprintf(file, "seed,type,x,z\n");

    Generator g;
    setupGenerator(&g, mc, 0);

    int structureTypes[] = {Bastion, Fortress};
    const char *structureNames[] = {"BASTION", "FORTRESS"};

    for (int s = 0; s < NUM_SEEDS; s++)
    {
        uint64_t seed = splitmix64(&randomState);

        // -------------------------------
        // OVERWORLD
        // -------------------------------

        applySeed(&g, DIM_OVERWORLD, seed);

        Pos spawn = getSpawn(&g);

        fprintf(file, "%" PRId64 ",SPAWN,%d,%d\n",
                (int64_t)seed, spawn.x, spawn.z);

        // First three strongholds
        StrongholdIter sh;
        initFirstStronghold(&sh, mc, seed);

        for (int i = 0; i < 3; i++)
        {
            if (nextStronghold(&sh, &g) <= 0)
                break;

            fprintf(file, "%" PRId64 ",STRONGHOLD_%d,%d,%d\n",
                    (int64_t)seed, i + 1, sh.pos.x, sh.pos.z);
        }

        // -------------------------------
        // NETHER
        // -------------------------------

        applySeed(&g, DIM_NETHER, seed);

        for (int t = 0; t < 2; t++)
        {
            StructureConfig config;

            if (!getStructureConfig(structureTypes[t], mc, &config))
                continue;

            int regionSize = config.regionSize * 16;

            int minRegion = (int)floor(-NETHER_RANGE / (double)regionSize);
            int maxRegion = (int)ceil(NETHER_RANGE / (double)regionSize);

            for (int rx = minRegion; rx <= maxRegion; rx++)
            {
                for (int rz = minRegion; rz <= maxRegion; rz++)
                {
                    Pos pos;

                    if (!getStructurePos(
                        structureTypes[t], mc, seed, rx, rz, &pos))
                        continue;

                    if (pos.x < -NETHER_RANGE || pos.x > NETHER_RANGE ||
                        pos.z < -NETHER_RANGE || pos.z > NETHER_RANGE)
                        continue;

                    if (!isViableStructurePos(
                        structureTypes[t], &g, pos.x, pos.z, 0))
                        continue;

                    fprintf(file, "%" PRId64 ",%s,%d,%d\n",
                            (int64_t)seed, structureNames[t], pos.x, pos.z);
                }
            }
        }

        if ((s + 1) % 100 == 0)
        {
            printf("Processed %d / %d seeds\n", s + 1, NUM_SEEDS);
            fflush(file);
        }
    }

    fclose(file);

    printf("Finished. Results saved to structures.csv\n");

    return 0;
}
