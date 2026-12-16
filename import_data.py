
import csv
import sqlite3

CSV_FILE = "structures.csv"
DB_FILE = "worldgen.db"

# Connect to the database (creates it if necessary).
connection = sqlite3.connect(DB_FILE)
cursor = connection.cursor()

# Enable foreign key constraints.
cursor.execute("PRAGMA foreign_keys = ON")

# Create tables.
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

# Read CSV.
seeds = {}
structures = []

with open(CSV_FILE, newline="") as file:
    reader = csv.DictReader(file)

    for row in reader:
        seed = row["seed"]
        structure_type = row["type"]
        x = int(row["x"])
        z = int(row["z"])

        if structure_type == "SPAWN":
            seeds[seed] = (seed, x, z)
        else:
            structures.append((seed, structure_type, x, z))

# Insert data.
cursor.executemany("""
INSERT OR REPLACE INTO seeds (seed, spawn_x, spawn_z)
VALUES (?, ?, ?)
""", seeds.values())

cursor.executemany("""
INSERT INTO structures (seed, type, x, z)
VALUES (?, ?, ?, ?)
""", structures)

connection.commit()

# Report results.
print(f"Imported {len(seeds)} seeds.")
print(f"Imported {len(structures)} structures.")

connection.close()
print(f"Database saved as {DB_FILE}.")
