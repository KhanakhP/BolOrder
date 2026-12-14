from pathlib import Path

from bolorder.catalog_schema import check_data_dir

DATA = Path(__file__).resolve().parents[1] / "data"


def test_repo_data_files_have_expected_headers():
    assert check_data_dir(DATA) == []


def test_missing_file_is_reported(tmp_path):
    problems = check_data_dir(tmp_path)
    assert "missing products.csv" in problems


def test_unknown_canonical_unit_is_reported(tmp_path):
    for f in DATA.glob("*.csv"):
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    with open(tmp_path / "units.csv", "a", encoding="utf-8") as fh:
        fh.write("bori,sack,\n")
    assert any("unknown unit" in p for p in check_data_dir(tmp_path))
