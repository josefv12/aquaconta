from decimal import Decimal

from app.api.integrations_biofloc import annotate_biometry_quality, estimate_mortality_biomass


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



def test_mortality_estimate_uses_sample_average_from_closest_valid_biometry():
    from datetime import date

    mortality_rows = [{
        "source_id": "mort-1",
        "event_date": date(2026, 10, 15),
        "occurred_at": None,
        "quantity": 20,
    }]
    valid_biometrics = [{
        "id": "bio-1",
        "measured_at": "2026-10-14T08:00:00-05:00",
        "sample_count": Decimal("10"),
        "sample_total_g": Decimal("31"),
        "average_weight_g": Decimal("3.1"),
    }]

    estimates, total = estimate_mortality_biomass(
        mortality_rows, valid_biometrics, date(2026, 10, 1), Decimal("1")
    )

    assert estimates[0]["reference_biometry_date"] == "2026-10-14"
    assert estimates[0]["reference_average_weight_g"] == Decimal("3.1")
    assert estimates[0]["estimated_biomass_removed_kg"] == Decimal("0.062")
    assert total == Decimal("0.062")


def test_mortality_estimate_prefers_previous_measurement_on_equal_distance():
    from datetime import date

    mortality_rows = [{
        "source_id": "mort-2",
        "event_date": date(2026, 10, 15),
        "occurred_at": None,
        "quantity": 20,
    }]
    valid_biometrics = [
        {"id": "before", "measured_at": "2026-10-14", "average_weight_g": Decimal("3.0")},
        {"id": "after", "measured_at": "2026-10-16", "average_weight_g": Decimal("4.0")},
    ]

    estimates, total = estimate_mortality_biomass(
        mortality_rows, valid_biometrics, date(2026, 10, 1), Decimal("1")
    )

    assert estimates[0]["reference_biometry_date"] == "2026-10-14"
    assert estimates[0]["reference_average_weight_g"] == Decimal("3.0")
    assert estimates[0]["estimate_timing"] == "ANTERIOR_OR_SAME"
    assert total == Decimal("0.060")


def test_mortality_estimate_marks_a_closer_later_biometry_as_retrospective():
    from datetime import date

    mortality_rows = [{
        "source_id": "mort-3",
        "event_date": date(2026, 10, 15),
        "occurred_at": None,
        "quantity": 20,
    }]
    valid_biometrics = [{
        "id": "after",
        "measured_at": "2026-10-16",
        "average_weight_g": Decimal("4.0"),
    }]

    estimates, total = estimate_mortality_biomass(
        mortality_rows, valid_biometrics, date(2026, 10, 1), Decimal("1")
    )

    assert estimates[0]["reference_biometry_date"] == "2026-10-16"
    assert estimates[0]["estimate_timing"] == "POSTERIOR"
    assert estimates[0]["reference_days_difference"] == 1
    assert total == Decimal("0.080")


def test_mortality_estimate_falls_back_to_initial_lot_weight_when_no_biometry_exists():
    from datetime import date

    mortality_rows = [{
        "source_id": "mort-4",
        "event_date": date(2026, 10, 1),
        "occurred_at": None,
        "quantity": 50,
    }]

    estimates, total = estimate_mortality_biomass(
        mortality_rows, [], date(2026, 10, 1), Decimal("1")
    )

    assert estimates[0]["reference_source"] == "PESO_INICIAL_LOTE"
    assert estimates[0]["estimated_biomass_removed_kg"] == Decimal("0.050")
    assert total == Decimal("0.050")


def test_mortality_estimate_keeps_unresolvable_event_visible_without_fabricating_weight():
    mortality_rows = [{
        "source_id": "mort-5",
        "event_date": None,
        "occurred_at": None,
        "quantity": 7,
    }]

    estimates, total = estimate_mortality_biomass(
        mortality_rows, [], None, Decimal("0")
    )

    assert estimates[0]["estimated_biomass_removed_kg"] is None
    assert estimates[0]["reference_source"] is None
    assert estimates[0]["estimate_timing"] == "UNKNOWN"
    assert total == Decimal("0")

def test_nearest_valid_biometry_takes_precedence_over_closer_initial_weight():
    from datetime import date

    mortality_rows = [{
        "source_id": "mort-nearest-biometry",
        "event_date": date(2026, 10, 15),
        "occurred_at": None,
        "quantity": 20,
    }]
    valid_biometrics = [{
        "id": "bio-next",
        "measured_at": "2026-10-21",
        "average_weight_g": Decimal("3.1"),
    }]

    estimates, total = estimate_mortality_biomass(
        mortality_rows, valid_biometrics, date(2026, 10, 14), Decimal("1")
    )

    assert estimates[0]["reference_source"] == "BIOMETRIA"
    assert estimates[0]["reference_biometry_date"] == "2026-10-21"
    assert estimates[0]["reference_average_weight_g"] == Decimal("3.1")
    assert estimates[0]["reference_days_difference"] == 6
    assert estimates[0]["estimated_biomass_removed_kg"] == Decimal("0.062")
    assert total == Decimal("0.062")
