from datetime import datetime, timezone

from golide_engine.providers.social_factory import active_linkedin_version


def test_two_months_back():
    said = [active_linkedin_version(datetime(y, m, 2, tzinfo=timezone.utc)) for y, m in ((2027, 1), (2027, 2), (2027, 3), (2026, 12))]
    assert said == ["202611", "202612", "202701", "202610"]
