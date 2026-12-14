from datetime import date
from pathlib import Path

import pytest

from bolorder.db import Repo

DATA = Path(__file__).resolve().parents[1] / "data"
TODAY = date(2026, 12, 9)   # the date the committed mock data was generated for


@pytest.fixture
def repo(tmp_path):
    r = Repo(f"sqlite:///{tmp_path / 'test.db'}")
    r.load_csv_dir(DATA)
    return r
