import os

# Tests never touch the network or data/: these win over any real .env (load_dotenv does not override).
os.environ["GEMINI_API_KEY"] = ""
os.environ["LYZR_API_KEY"] = ""
os.environ["REFERENCE_PHOTO_URL"] = ""
os.environ["SAMPLE_PHOTO_URL"] = ""
os.environ["STORE"] = "memory"
os.environ["ORCHESTRATOR"] = "local"
os.environ["APPROVAL_RULE"] = "majority"
os.environ["DASHBOARD_TOKEN"] = "test-token"
os.environ["DASHBOARD_ORIGINS"] = "http://localhost:8501"
