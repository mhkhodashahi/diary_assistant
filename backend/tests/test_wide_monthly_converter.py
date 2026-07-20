from pathlib import Path

from backend.app.services.imports import CowCsvParser
from scripts.convert_wide_monthly_csv import convert_wide_monthly_csv


CSV_TEST_PATH = Path(__file__).resolve().parents[2] / "data" / "csv" / "test.csv"


def test_wide_monthly_converter_writes_parser_compatible_per_cow_files(tmp_path: Path) -> None:
    stats = convert_wide_monthly_csv(
        CSV_TEST_PATH,
        tmp_path,
        cow_id_columns=["BODY_ID", "BODY_ID2", "D"],
        calving_date_column="engzdate",
        parity_column="Parity",
        filename_prefix="test_",
        max_records=10,
        include_zero_milk=False,
        overwrite=False,
    )

    output_path = tmp_path / "test_2540.csv"
    assert stats.source_rows == 7
    assert stats.cows_written == 7
    assert stats.observations_written == 63
    assert output_path.exists()
    assert (tmp_path / "conversion_manifest.csv").exists()

    output_text = output_path.read_text(encoding="utf-8")
    assert "source__MASTITIS" in output_text
    assert "source__Milk_recorod_1" in output_text

    parsed = CowCsvParser().parse(output_path.name, output_path.read_bytes())
    assert parsed.detected_cow_id == "test_2540"
    assert len(parsed.observations) == 9
    assert parsed.observations[0].observation_date.isoformat() == "2013-02-24"
    assert parsed.observations[0].days_in_milk == 20
    assert parsed.observations[0].milk_kg == 55.4
    assert parsed.observations[0].fat_pct == 3
    assert parsed.observations[0].protein_pct == 3.56
    assert parsed.observations[0].somatic_cell_count == 15
