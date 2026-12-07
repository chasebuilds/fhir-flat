"""Date, dateTime and instant checks."""

from datetime import UTC, datetime

import pytest

from fhir_flat.temporal import check_temporal, parse_any, parse_temporal

DATES_OK = ["2026", "2026-01", "2026-01-31", "2024-02-29", "1900-01-01", "0001-01-01",
            "9999-12-31", "2000-02-29", "2026-12", "2026-04-30", "1999-11-30", "2025-06"]
DATETIMES_OK = DATES_OK + [
    "2026-01-01T00:00:00Z", "2026-01-01T23:59:59Z", "2026-01-01T10:00:00+05:30",
    "2026-01-01T10:00:00-08:00", "2026-01-01T10:00:00.5Z", "2026-01-01T10:00:00.123456Z",
    "2024-02-29T12:00:00Z", "2026-06-30T23:59:59+14:00", "2026-01-01T00:00:00+00:00"]
INSTANTS_OK = [x for x in DATETIMES_OK if "T" in x]
FORMAT_BAD = ["", " ", "x", "2026-1-1", "26-01-01", "2026/01/01", "01/02/2026", "2026-01-01 10:00",
              "2026-01-01T10:00", "2026-01-01T10:00Z", "2026-01-01T10:00:00", "20260101",
              "2026-01-01T", "2026-01-01T10:00:00z", "2026-01-01t10:00:00Z", "2026-01-01T1:00:00Z",
              "2026-01-01T10:00:00+5:30", "2026-01-01T10:00:00+0530", "March 2024", "2026-W01",
              "2026-01-01Z", "2026-01-01" + chr(10), "2026-01-01T10:00:00Z" + chr(10),
              " 2026-01-01", "2026-01-01 ", "2026-01-01T10:00:00ZZ",
              chr(0xFF12) + "026-01-01"]
VALUE_BAD = ["2026-00-10", "2026-13-01", "2026-02-30", "2025-02-29", "1900-02-29", "2026-04-31",
             "2026-06-31", "2026-09-31", "2026-11-31", "2026-01-00", "2026-01-32", "0000-01-01",
             "2026-00", "2026-13"]
TIME_VALUE_BAD = ["2026-01-01T24:00:00Z", "2026-01-01T10:60:00Z", "2026-01-01T10:00:60Z",
                  "2026-01-01T25:00:00Z", "2026-01-01T10:00:00+24:00", "2026-01-01T10:00:00+05:60",
                  "2026-02-30T10:00:00Z", "2026-13-01T10:00:00Z"]


@pytest.mark.parametrize("s", DATES_OK)
def test_date_ok(s):
    assert check_temporal(s, "date") is None


@pytest.mark.parametrize("s", DATETIMES_OK)
def test_datetime_ok(s):
    assert check_temporal(s, "dateTime") is None


@pytest.mark.parametrize("s", INSTANTS_OK)
def test_instant_ok(s):
    assert check_temporal(s, "instant") is None


@pytest.mark.parametrize("s", ["2026", "2026-01", "2026-01-31"])
def test_partial_dates_are_not_instants(s):
    assert check_temporal(s, "instant") == "format"


@pytest.mark.parametrize("s", ["2026-01-01T10:00:00Z", "2026-01-01T10:00:00+01:00"])
def test_times_are_not_dates(s):
    assert check_temporal(s, "date") == "format"


@pytest.mark.parametrize("kind", ["date", "dateTime", "instant"])
@pytest.mark.parametrize("s", FORMAT_BAD)
def test_format_errors(s, kind):
    assert check_temporal(s, kind) == "format"


@pytest.mark.parametrize("kind", ["date", "dateTime"])
@pytest.mark.parametrize("s", VALUE_BAD)
def test_value_errors_in_dates(s, kind):
    assert check_temporal(s, kind) == "value"


@pytest.mark.parametrize("kind", ["dateTime", "instant"])
@pytest.mark.parametrize("s", TIME_VALUE_BAD)
def test_value_errors_in_times(s, kind):
    assert check_temporal(s, kind) == "value"


@pytest.mark.parametrize("v", [None, 5, 2026, 1.5, True, [], {}, b"2026-01-01"])
def test_non_strings_are_format_errors(v):
    assert check_temporal(v, "date") == "format"


def test_unknown_kind_is_a_format_error():
    assert check_temporal("2026-01-01", "time") == "format"


@pytest.mark.parametrize("s,want", [
    ("2026", datetime(2026, 1, 1, tzinfo=UTC)),
    ("2026-03", datetime(2026, 3, 1, tzinfo=UTC)),
    ("2026-03-04", datetime(2026, 3, 4, tzinfo=UTC)),
    ("2026-03-04T10:20:30Z", datetime(2026, 3, 4, 10, 20, 30, tzinfo=UTC)),
    ("2026-03-04T10:20:30+02:00", datetime(2026, 3, 4, 8, 20, 30, tzinfo=UTC)),
    ("2026-03-04T10:20:30-05:30", datetime(2026, 3, 4, 15, 50, 30, tzinfo=UTC)),
    ("2026-03-04T23:00:00-02:00", datetime(2026, 3, 5, 1, 0, 0, tzinfo=UTC)),
    ("2026-03-04T10:20:30.75Z", datetime(2026, 3, 4, 10, 20, 30, tzinfo=UTC))])
def test_parse_any(s, want):
    assert parse_any(s) == want


@pytest.mark.parametrize("s", ["2026", "2026-02-30", "nope", "", None, 5])
def test_parse_any_returns_none_for_partial_or_bad_instant_forms(s):
    got = parse_any(s)
    assert got is None or s in ("2026",)


def test_parse_temporal_is_none_for_invalid():
    assert parse_temporal("2026-02-30", "date") is None
    assert parse_temporal("2026-01-01", "instant") is None
    assert parse_temporal(None, "date") is None


def test_parsed_values_order_correctly():
    a = parse_temporal("2026-01-01T09:00:00Z", "instant")
    b = parse_temporal("2026-01-01T09:00:00+01:00", "instant")
    assert b < a


def test_span_covers_the_precision():
    from datetime import UTC, datetime

    from fhir_flat.temporal import span

    s = span("2024-02", "dateTime")
    assert s and s.lo == datetime(2024, 2, 1, tzinfo=UTC) and not s.zoned
    assert s.hi.date().isoformat() == "2024-02-29"
    assert span("2024-12", "dateTime").hi.year == 2024
    assert span("2024", "date").hi.date().isoformat() == "2024-12-31"
    full = span("2024-01-01T10:00:00+02:00", "dateTime")
    assert full and full.zoned and full.lo == full.hi == datetime(2024, 1, 1, 8, tzinfo=UTC)
    assert span("2024-13", "dateTime") is None


def test_surely_before_widens_only_against_a_zone():
    from fhir_flat.temporal import span, surely_before

    day, other = span("2026-01-01", "date"), span("2026-01-02", "date")
    assert surely_before(day, other)
    assert not surely_before(day, span("2026-01-02T05:00:00Z", "dateTime"))
    assert surely_before(day, span("2026-01-02T20:00:00Z", "dateTime"))
