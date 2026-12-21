from decimal import Decimal

from app.api.integrations_biofloc import annotate_biometry_quality


def test_flags_large_downward_typing_error_and_keeps_original_record():
    rows = [
        {"id": "1", "average_weight_g": Decimal("110")},
        {"id": "2", "average_weight_g": Decimal("0.11")},
        {"id": "3", "average_weight_g": Decimal("130")},
    ]

    valid = annotate_biometry_quality(rows)

    assert [row["id"] for row in valid] == ["1", "3"]
    assert rows[1]["quality_flag"] == "POSIBLE_ERROR_DE_DIGITACION"
    assert rows[1]["average_weight_g"] == Decimal("0.11")
    assert rows[2]["quality_flag"] is None


def test_flagged_value_does_not_become_baseline_for_following_measurements():
    rows = [
        {"id": "1", "average_weight_g": Decimal("110")},
        {"id": "2", "average_weight_g": Decimal("0.11")},
        {"id": "3", "average_weight_g": Decimal("90")},
    ]

    valid = annotate_biometry_quality(rows)

    assert [row["id"] for row in valid] == ["1", "3"]


def test_missing_average_weight_is_flagged_and_excluded():
    rows = [
        {"id": "1", "average_weight_g": None},
        {"id": "2", "average_weight_g": Decimal("3.1")},
    ]

    valid = annotate_biometry_quality(rows)

    assert [row["id"] for row in valid] == ["2"]
    assert rows[0]["quality_flag"] == "PESO_NO_CALCULABLE"
