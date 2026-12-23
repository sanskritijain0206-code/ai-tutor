"""All settings in one place. Each can be changed with an environment variable."""

import os

# Models
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.getenv("CHAT_MODEL", "llama3.2:3b")

# Cutting the chapter into chunks
CHUNK_WORDS = int(os.getenv("CHUNK_WORDS", "140"))
OVERLAP_WORDS = int(os.getenv("OVERLAP_WORDS", "30"))

# Search
SEARCH_MODE = os.getenv("SEARCH_MODE", "hybrid")  # "hybrid" or "meaning"
TOP_K = int(os.getenv("TOP_K", "4"))
MIN_SIM = float(os.getenv("MIN_SIM", "0.59"))  # below this: "not in this chapter"
IMAGE_MIN_SIM = float(os.getenv("IMAGE_MIN_SIM", "0.74"))  # below this: no diagram

# Answer check: a sentence is flagged if fewer of its key words are in the passages
MIN_SUPPORT = float(os.getenv("MIN_SUPPORT", "0.7"))

# Files
MAX_PDF_MB = int(os.getenv("MAX_PDF_MB", "20"))
DATA_DIR = os.getenv("DATA_DIR", "data")
