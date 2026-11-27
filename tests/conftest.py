import os

os.environ.setdefault("STORE", "memory")
os.environ.setdefault("DASHBOARD_TOKEN", "test-token")
os.environ.setdefault("DASHBOARD_ORIGINS", "http://localhost:8501")  # tests never touch data/ unless they ask for a SQLite file
