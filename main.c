
#include "generator.h"
#include "finders.h"

#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <math.h>
#include <string.h>

#define NUM_SEEDS 1000000
#define NETHER_RANGE 1000
#define STRONGHOLD_CANDIDATES 19

// Reproducible 64-bit pseudorandom number generator
uint64_t splitmix64(uint64_t *state)
{
    uint64_t z = (*state += UINT64_C(0x9E3779B97F4A7C15));
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}

static int writeStrongholds(
        FILE *file, Generator *g, int mc, uint64_t seed,
        int firstIndex, int endIndex)
{
    applySeed(g, DIM_OVERWORLD, seed);

    StrongholdIter sh;
    initFirstStronghold(&sh, mc, seed);

    for (int i = 0; i < endIndex; i++)
    {
        if (nextStronghold(&sh, g) <= 0)
        {
            fprintf(stderr, "Could not locate stronghold %d for seed %" PRId64 "\n",
                    i + 1, (int64_t)seed);
            return 0;
        }

        if (i >= firstIndex &&
            fprintf(file, "%" PRId64 ",STRONGHOLD_%d,%d,%d\n",
                    (int64_t)seed, i + 1, sh.pos.x, sh.pos.z) < 0)
            return 0;
    }

    return 1;
}

static int generateStrongholdSupplement(
        const char *seedPath, const char *outputPath)
{
    FILE *seedsFile = fopen(seedPath, "r");
    if (seedsFile == NULL)
    {
        fprintf(stderr, "Could not open seed list: %s\n", seedPath);
        return 1;
    }

    FILE *file = fopen(outputPath, "w");
    if (file == NULL)
    {
        fprintf(stderr, "Could not create stronghold output: %s\n", outputPath);
        fclose(seedsFile);
        return 1;
    }

    if (fprintf(file, "seed,type,x,z\n") < 0)
    {
        fprintf(stderr, "Could not write stronghold output header\n");
        fclose(seedsFile);
        fclose(file);
        return 1;
    }

    const int mc = MC_1_16_1;
    Generator g;
    setupGenerator(&g, mc, 0);

    int64_t signedSeed;
    int seedsProcessed = 0;
    int scanResult;
    while ((scanResult = fscanf(seedsFile, "%" SCNd64, &signedSeed)) == 1)
    {
        if (!writeStrongholds(file, &g, mc, (uint64_t)signedSeed,
                3, STRONGHOLD_CANDIDATES))
        {
            fclose(seedsFile);
            fclose(file);
            return 1;
        }
        seedsProcessed++;
    }

    if (scanResult != EOF || ferror(seedsFile))
    {
        fprintf(stderr, "Invalid or unreadable seed list: %s\n", seedPath);
        fclose(seedsFile);
        fclose(file);
        return 1;
    }

    fclose(seedsFile);
    if (fclose(file) != 0)
    {
        fprintf(stderr, "Could not finish writing stronghold output: %s\n", outputPath);
        return 1;
    }

    printf("Wrote strongholds 4-%d for %d existing seeds to %s\n",
            STRONGHOLD_CANDIDATES, seedsProcessed, outputPath);
    return 0;
}

int main(int argc, char **argv)
{
    const int mc = MC_1_16_1;

    if (argc == 4 && strcmp(argv[1], "--stronghold-supplement") == 0)
        return generateStrongholdSupplement(argv[2], argv[3]);

    if (argc != 1)
    {
        fprintf(stderr,
                "Usage: %s [--stronghold-supplement SEEDS_FILE OUTPUT_CSV]\n",
                argv[0]);
        return 2;
    }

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

        // First three stronghold rings (3 + 6 + 10 positions).
        if (!writeStrongholds(file, &g, mc, seed, 0, STRONGHOLD_CANDIDATES))
        {
            fclose(file);
            return 1;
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
