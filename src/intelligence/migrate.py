"""Apply the versioned initial corpus schema under a database transaction."""
import os

from dotenv import load_dotenv

from . import jobs  # Register the job table on the corpus metadata before migration.
from .store import Corpus, SCHEMA_VERSION


def main():
    load_dotenv()
    url = os.getenv("REVIEW_DATABASE_URL", "sqlite:///data/corpus.sqlite")
    corpus = Corpus(url, os.getenv("REVIEWER_SECRET"), auto_migrate=True)
    try:
        print(f"Corpus schema {SCHEMA_VERSION} ready")
    finally:
        corpus.engine.dispose()


if __name__ == "__main__":
    main()
