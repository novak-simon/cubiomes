import csv
import sqlite3

CSV_FILE = "structures.csv"
DB_FILE = "worldgen.db"
BATCH_SIZE = 10_000


def flush_batches(cursor, seed_batch, structure_batch):
    if seed_batch:
        cursor.executemany("""
        INSERT OR REPLACE INTO seeds (seed, spawn_x, spawn_z)
        VALUES (?, ?, ?)
        """, seed_batch)
        seed_batch.clear()

    if structure_batch:
        cursor.executemany("""
        INSERT INTO structures (seed, type, x, z)
        VALUES (?, ?, ?, ?)
        """, structure_batch)
        structure_batch.clear()


def import_data(csv_file=CSV_FILE, db_file=DB_FILE, batch_size=BATCH_SIZE):
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero.")

    connection = sqlite3.connect(db_file)
    try:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")

        cursor.executescript("""
        CREATE TABLE IF NOT EXISTS seeds (
            seed TEXT PRIMARY KEY,
            spawn_x INTEGER NOT NULL,
            spawn_z INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS structures (
            id INTEGER PRIMARY KEY,
            seed TEXT NOT NULL,
            type TEXT NOT NULL,
            x INTEGER NOT NULL,
            z INTEGER NOT NULL,
            FOREIGN KEY (seed) REFERENCES seeds(seed)
        );

        CREATE INDEX IF NOT EXISTS idx_structures_seed
        ON structures(seed);

        CREATE INDEX IF NOT EXISTS idx_structures_type
        ON structures(type);
        """)
        # A structure row can appear before its SPAWN row in the CSV.
        cursor.execute("PRAGMA defer_foreign_keys = ON")

        seed_batch = []
        structure_batch = []
        seed_count = 0
        structure_count = 0

        with open(csv_file, newline="") as file:
            reader = csv.DictReader(file)

            for row in reader:
                seed = row["seed"]
                structure_type = row["type"]
                x = int(row["x"])
                z = int(row["z"])

                if structure_type == "SPAWN":
                    seed_batch.append((seed, x, z))
                    seed_count += 1
                else:
                    structure_batch.append((seed, structure_type, x, z))
                    structure_count += 1

                if (
                    len(seed_batch) >= batch_size
                    or len(structure_batch) >= batch_size
                ):
                    flush_batches(cursor, seed_batch, structure_batch)

        flush_batches(cursor, seed_batch, structure_batch)
        connection.commit()
    finally:
        connection.close()

    print(f"Imported {seed_count:,} seed rows.")
    print(f"Imported {structure_count:,} structures.")
    print(f"Database saved as {db_file}.")


if __name__ == "__main__":
    import_data()
