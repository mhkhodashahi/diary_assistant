import csv
from datetime import date
from pathlib import Path

from scripts.shift_generated_csv_dates import shift_directory_dates, shift_near_anchor


def test_shift_near_anchor_preserves_month_day_and_uses_anchor_window() -> None:
    anchor = date(2026, 6, 26)

    assert shift_near_anchor(date(2012, 5, 29), anchor) == date(2026, 5, 29)
    assert shift_near_anchor(date(2016, 8, 31), anchor) == date(2025, 8, 31)


def test_shift_generated_csv_dates_writes_shifted_copy(tmp_path: Path) -> None:
    input_dir = tmp_path / "generated_per_cow"
    output_dir = tmp_path / "generated_per_cow_current"
    input_dir.mkdir()
    source_file = input_dir / "test_2540.csv"
    source_file.write_text(
        "\n".join(
            [
                "MLP,,,,,,,,,,,,,,",
                "Datum,,Tag,Mkg,ECM,Fett%,Eiweiß%,F/E,Laktose%,Zellzahl,Harnstoff,Status,Trocken,LMU,Notiz",
                "-,Lakt. : 4 (2),,,,,,,,,,,,,",
                ",2012-05-29,20,55.4,,3,3.56,0.84,,15,,,,,source_row=2",
                ",2016-08-31,208,36.67,,1.76,3.17,0.56,,74,,,,,source_row=2",
            ]
        ),
        encoding="utf-8",
    )

    stats = shift_directory_dates(
        input_dir,
        output_dir,
        anchor_date=date(2026, 6, 26),
        in_place=False,
        include_dry_marker_date=False,
        glob_pattern="*.csv",
    )

    assert stats.files_processed == 1
    assert stats.rows_processed == 2
    assert stats.dates_shifted == 2

    with (output_dir / "test_2540.csv").open(newline="", encoding="utf-8") as shifted:
        rows = list(csv.reader(shifted))

    assert rows[3][1] == "2026-05-29"
    assert rows[4][1] == "2025-08-31"
