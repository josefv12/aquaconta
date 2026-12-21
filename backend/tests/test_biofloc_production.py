from app.api.integrations_biofloc import _seeded_fish_count


def test_actual_zero_stocked_fish_does_not_fall_back_to_planned_quantity():
    assert _seeded_fish_count({"cantidad_sembrada": 0, "cantidad_prevista": 2500}) == 0


def test_actual_stocked_fish_count_takes_precedence_over_planned_quantity():
    assert _seeded_fish_count({"cantidad_sembrada": 1100, "cantidad_prevista": 2570}) == 1100


def test_planned_quantity_is_only_a_fallback_when_actual_quantity_is_missing():
    assert _seeded_fish_count({"cantidad_prevista": 2570}) == 2570
