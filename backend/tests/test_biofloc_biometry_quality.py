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


def test_six_calendar_month_fallback_preserves_month_end():
    from datetime import date

    from app.api.integrations_biofloc import cycle_harvest_target_date

    assert cycle_harvest_target_date(date(2026, 10, 31), None) == date(2027, 4, 30)


def test_source_estimated_harvest_date_takes_precedence_over_fallback():
    from datetime import date

    from app.api.integrations_biofloc import cycle_harvest_target_date

    assert cycle_harvest_target_date(date(2026, 10, 14), None, date(2027, 4, 14)) == date(2027, 4, 14)


def test_actual_closing_date_takes_precedence_over_estimates():
    from datetime import date

    from app.api.integrations_biofloc import cycle_harvest_target_date

    assert cycle_harvest_target_date(date(2026, 10, 14), date(2027, 3, 28), date(2027, 4, 14)) == date(2027, 3, 28)


def test_missing_feed_dates_are_reported_only_inside_observed_interval():
    from datetime import date

    from app.api.integrations_biofloc import missing_dates_in_range

    recorded = {date(2026, 11, 27), date(2026, 11, 29), date(2026, 11, 30)}
    assert missing_dates_in_range(date(2026, 11, 27), date(2026, 11, 30), recorded) == [date(2026, 11, 28)]


def test_zero_weight_is_not_a_valid_biometric_baseline():
    rows = [
        {"id": "1", "average_weight_g": Decimal("0")},
        {"id": "2", "average_weight_g": Decimal("3.1")},
    ]

    valid = annotate_biometry_quality(rows)

    assert [row["id"] for row in valid] == ["2"]
    assert rows[0]["quality_flag"] == "PESO_NO_CALCULABLE"


def test_real_cycle_sequence_flags_only_the_decimal_shift_record():
    rows = [
        {"id": "3", "average_weight_g": Decimal("3.1")},
        {"id": "4", "average_weight_g": Decimal("6")},
        {"id": "5", "average_weight_g": Decimal("12")},
        {"id": "6", "average_weight_g": Decimal("12")},
        {"id": "7", "average_weight_g": Decimal("23")},
        {"id": "8", "average_weight_g": Decimal("27")},
        {"id": "9", "average_weight_g": Decimal("73")},
        {"id": "10", "average_weight_g": Decimal("83")},
        {"id": "11", "average_weight_g": Decimal("90")},
        {"id": "12", "average_weight_g": Decimal("0.11")},
        {"id": "13", "average_weight_g": Decimal("110")},
        {"id": "14", "average_weight_g": Decimal("130")},
    ]

    valid = annotate_biometry_quality(rows)

    assert [row["id"] for row in valid] == ["3", "4", "5", "6", "7", "8", "9", "10", "11", "13", "14"]
    assert rows[9]["quality_flag"] == "POSIBLE_ERROR_DE_DIGITACION"
