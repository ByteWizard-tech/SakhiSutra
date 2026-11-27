import os

os.environ.setdefault("STORE", "memory")  # tests never touch data/ unless they ask for a SQLite file
