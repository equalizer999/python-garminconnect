"""Garmin Connect MCP Server.

This module exposes the Garmin Connect API as an MCP (Model Context Protocol) server,
allowing AI assistants to retrieve and manage Garmin fitness data.

Authentication
--------------
Credentials are resolved in this priority order:

1. **CLI arguments** - ``--email`` / ``--password`` / ``--tokenstore`` passed at
   startup (highest priority, ideal for MCP client config files).
2. **Environment variables** - ``GARMIN_EMAIL``, ``GARMIN_PASSWORD``,
   ``GARMINTOKENS`` (fallback when no CLI args are given).
3. **Token files only** - when neither email nor password are supplied the server
   attempts to load stored OAuth tokens from the token-store path.

Quick start
-----------
1. Obtain tokens by running ``example.py`` once (saves to ``~/.garminconnect``),
   OR supply credentials directly via CLI arguments (see below).

2. Start the server::

       # Token-file auth (default token path):
       garminconnect-mcp

       # Explicit token path:
       garminconnect-mcp --tokenstore /path/to/.garminconnect

       # Email + password (no pre-existing tokens required):
       garminconnect-mcp --email user@example.com --password secret

       # python -m also works:
       python -m garminconnect.mcp_server --email user@example.com --password secret

3. Configure your MCP client to connect to the server (see the project README
   for full examples).

CLI arguments
-------------
``--email EMAIL``
    Garmin Connect account e-mail address.
``--password PASSWORD``
    Garmin Connect account password.
``--tokenstore PATH``
    Directory that holds the stored OAuth tokens
    (default: ``~/.garminconnect``).
``--transport {stdio,sse}``
    MCP transport to use (default: ``stdio``).

Environment variables
---------------------
``GARMIN_EMAIL``
    E-mail address - used when ``--email`` is not provided.
``GARMIN_PASSWORD``
    Password - used when ``--password`` is not provided.
``GARMINTOKENS``
    Token directory - used when ``--tokenstore`` is not provided
    (default: ``~/.garminconnect``).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

logger = logging.getLogger(__name__)

mcp = FastMCP(
    "Garmin Connect",
    instructions=(
        "Access and manage your Garmin Connect fitness data. "
        "Credentials can be supplied via --email/--password CLI args or "
        "GARMIN_EMAIL/GARMIN_PASSWORD environment variables."
    ),
)

# ---------------------------------------------------------------------------
# Runtime configuration - populated by main() from CLI args.
# _get_client() consults this dict first, then falls back to env vars.
# ---------------------------------------------------------------------------

_config: dict[str, str | None] = {
    "email": None,
    "password": None,
    "tokenstore": None,
}

# ---------------------------------------------------------------------------
# Singleton Garmin client - initialised lazily on first tool call
# ---------------------------------------------------------------------------

_client: Garmin | None = None


def _get_client() -> Garmin:
    """Return an authenticated :class:`~garminconnect.Garmin` instance.

    The client is created once and reused for subsequent calls.

    Credential resolution order:

    1. CLI arguments stored in ``_config`` (populated by :func:`main`).
    2. Environment variables ``GARMIN_EMAIL`` / ``GARMIN_PASSWORD`` /
       ``GARMINTOKENS``.
    3. Token-file-only login when no credentials are available.

    Raises
    ------
    GarminConnectAuthenticationError
        If authentication fails.

    """
    global _client  # noqa: PLW0603
    if _client is not None:
        return _client

    email = _config["email"] or os.getenv("GARMIN_EMAIL")
    password = _config["password"] or os.getenv("GARMIN_PASSWORD")
    tokenstore = (
        _config["tokenstore"]
        or os.getenv("GARMINTOKENS")
        or "~/.garminconnect"
    )

    client = Garmin(email=email, password=password)
    client.login(tokenstore)
    _client = client
    return _client


def _call(method: str, *args: Any, **kwargs: Any) -> Any:
    """Call *method* on the Garmin client and return the result as JSON.

    Handles authentication, connection and rate-limiting errors uniformly.
    """
    try:
        client = _get_client()
        func = getattr(client, method)
        return func(*args, **kwargs)
    except GarminConnectAuthenticationError as exc:
        return {"error": "authentication_error", "message": str(exc)}
    except GarminConnectTooManyRequestsError as exc:
        return {"error": "rate_limit_exceeded", "message": str(exc)}
    except GarminConnectConnectionError as exc:
        return {"error": "connection_error", "message": str(exc)}
    except Exception as exc:
        logger.exception("Unexpected error calling %s", method)
        return {"error": "unexpected_error", "message": str(exc)}


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _json(value: Any) -> str:
    """Serialize *value* to a JSON string."""
    return json.dumps(value, default=str)


# ===========================================================================
# User & Profile tools
# ===========================================================================


@mcp.tool()
def get_full_name() -> str:
    """Return the authenticated user's full name."""
    return _json(_call("get_full_name"))


@mcp.tool()
def get_unit_system() -> str:
    """Return the user's preferred unit system (e.g. 'metric' or 'statute')."""
    return _json(_call("get_unit_system"))


@mcp.tool()
def get_user_profile() -> str:
    """Return the full user profile including account settings."""
    return _json(_call("get_user_profile"))


@mcp.tool()
def get_userprofile_settings() -> str:
    """Return the user's personal profile settings (locale, display preferences, etc.)."""
    return _json(_call("get_userprofile_settings"))


# ===========================================================================
# Daily Summary & Steps
# ===========================================================================


@mcp.tool()
def get_user_summary(date: str) -> str:
    """Return the user's daily activity summary for *date* (``YYYY-MM-DD``).

    Includes total kilocalories, active kilocalories, steps, distance,
    floors climbed, and more.
    """
    return _json(_call("get_user_summary", date))


@mcp.tool()
def get_stats(date: str) -> str:
    """Alias for ``get_user_summary``.  Returns daily activity summary for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_stats", date))


@mcp.tool()
def get_steps_data(date: str) -> str:
    """Return intra-day step data for *date* (``YYYY-MM-DD``).

    Each entry in the returned list represents a time-bucketed step count.
    """
    return _json(_call("get_steps_data", date))


@mcp.tool()
def get_floors(date: str) -> str:
    """Return floors-climbed data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_floors", date))


@mcp.tool()
def get_daily_steps(start: str, end: str) -> str:
    """Return daily step totals for each day between *start* and *end* (``YYYY-MM-DD``).

    For ranges longer than 28 days the library automatically splits the
    request into multiple API calls and merges the results.
    """
    return _json(_call("get_daily_steps", start, end))


@mcp.tool()
def get_weekly_steps(end: str, weeks: int = 52) -> str:
    """Return weekly step aggregates for the *weeks* weeks ending on *end* (``YYYY-MM-DD``).

    Parameters
    ----------
    end:
        Last date of the range in ``YYYY-MM-DD`` format.
    weeks:
        Number of weeks to include (default: 52).

    """
    return _json(_call("get_weekly_steps", end, weeks))


@mcp.tool()
def get_weekly_stress(end: str, weeks: int = 52) -> str:
    """Return weekly stress aggregates for the *weeks* weeks ending on *end* (``YYYY-MM-DD``).

    Parameters
    ----------
    end:
        Last date of the range in ``YYYY-MM-DD`` format.
    weeks:
        Number of weeks to include (default: 52).

    """
    return _json(_call("get_weekly_stress", end, weeks))


@mcp.tool()
def get_weekly_intensity_minutes(end: str, weeks: int = 52) -> str:
    """Return weekly intensity-minutes aggregates for *weeks* weeks ending on *end* (``YYYY-MM-DD``).

    Parameters
    ----------
    end:
        Last date of the range in ``YYYY-MM-DD`` format.
    weeks:
        Number of weeks to include (default: 52).

    """
    return _json(_call("get_weekly_intensity_minutes", end, weeks))


# ===========================================================================
# Heart Rate
# ===========================================================================


@mcp.tool()
def get_heart_rates(date: str) -> str:
    """Return heart-rate data (including resting heart rate) for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_heart_rates", date))


# ===========================================================================
# Body Composition & Weight
# ===========================================================================


@mcp.tool()
def get_stats_and_body(date: str) -> str:
    """Return combined activity stats and body composition metrics for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_stats_and_body", date))


@mcp.tool()
def get_body_composition(start: str, end: str | None = None) -> str:
    """Return body composition data (weight, BMI, body fat, metabolic age, etc.).

    Parameters
    ----------
    start:
        Start date in ``YYYY-MM-DD`` format.
    end:
        End date in ``YYYY-MM-DD`` format (defaults to *start* when omitted).

    """
    if end is None:
        return _json(_call("get_body_composition", start))
    return _json(_call("get_body_composition", start, end))


@mcp.tool()
def get_weigh_ins(start: str, end: str) -> str:
    """Return all weigh-in records between *start* and *end* (``YYYY-MM-DD``)."""
    return _json(_call("get_weigh_ins", start, end))


@mcp.tool()
def get_daily_weigh_ins(date: str) -> str:
    """Return weigh-in records for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_daily_weigh_ins", date))


@mcp.tool()
def add_weigh_in(weight: float, unit: str = "kg", timestamp: str | None = None) -> str:
    """Record a new weigh-in.

    Parameters
    ----------
    weight:
        Body weight value (must be positive).
    unit:
        Unit of measurement - either ``'kg'`` or ``'lbs'`` (default: ``'kg'``).
    timestamp:
        Optional ISO-8601 timestamp (e.g. ``'2024-01-15T08:30:00'``).  Defaults
        to the current date/time.

    """
    if timestamp is not None:
        return _json(_call("add_weigh_in_with_timestamps", weight, unit, timestamp))
    return _json(_call("add_weigh_in", weight, unit))


@mcp.tool()
def delete_weigh_in(weight_pk: str, date: str) -> str:
    """Delete a specific weigh-in record identified by *weight_pk* on *date* (``YYYY-MM-DD``)."""
    return _json(_call("delete_weigh_in", weight_pk, date))


# ===========================================================================
# Blood Pressure
# ===========================================================================


@mcp.tool()
def get_blood_pressure(start: str, end: str) -> str:
    """Return blood pressure readings between *start* and *end* (``YYYY-MM-DD``)."""
    return _json(_call("get_blood_pressure", start, end))


@mcp.tool()
def set_blood_pressure(
    systolic: int,
    diastolic: int,
    pulse: int,
    timestamp: str | None = None,
    notes: str | None = None,
) -> str:
    """Record a blood pressure measurement.

    Parameters
    ----------
    systolic:
        Systolic pressure in mmHg.
    diastolic:
        Diastolic pressure in mmHg.
    pulse:
        Heart rate in bpm.
    timestamp:
        ISO-8601 timestamp (e.g. ``'2024-01-15T08:30:00'``).  Defaults to now.
    notes:
        Optional free-text notes.

    """
    kwargs: dict[str, Any] = {}
    if timestamp is not None:
        kwargs["timestamp"] = timestamp
    if notes is not None:
        kwargs["notes"] = notes
    return _json(_call("set_blood_pressure", systolic, diastolic, pulse, **kwargs))


@mcp.tool()
def delete_blood_pressure(version: str, date: str) -> str:
    """Delete a blood pressure record identified by *version* on *date* (``YYYY-MM-DD``)."""
    return _json(_call("delete_blood_pressure", version, date))


# ===========================================================================
# Body Battery
# ===========================================================================


@mcp.tool()
def get_body_battery(date: str, end_date: str | None = None) -> str:
    """Return body battery data for *date* (``YYYY-MM-DD``).

    Parameters
    ----------
    date:
        Start date in ``YYYY-MM-DD`` format.
    end_date:
        Optional end date.  When omitted only *date* is queried.

    """
    if end_date is not None:
        return _json(_call("get_body_battery", date, end_date))
    return _json(_call("get_body_battery", date))


@mcp.tool()
def get_body_battery_events(date: str) -> str:
    """Return body battery charging/draining events for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_body_battery_events", date))


# ===========================================================================
# Hydration
# ===========================================================================


@mcp.tool()
def get_hydration_data(date: str) -> str:
    """Return hydration data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_hydration_data", date))


@mcp.tool()
def add_hydration_data(
    value_in_ml: float,
    timestamp: str | None = None,
    date: str | None = None,
) -> str:
    """Add (or subtract) a hydration entry.

    Parameters
    ----------
    value_in_ml:
        Volume of water in millilitres.  Use a negative value to subtract.
    timestamp:
        Optional ISO-8601 timestamp (e.g. ``'2024-01-15T08:30:00.000'``).
    date:
        Optional calendar date in ``YYYY-MM-DD`` format.

    """
    kwargs: dict[str, Any] = {}
    if timestamp is not None:
        kwargs["timestamp"] = timestamp
    if date is not None:
        kwargs["cdate"] = date
    return _json(_call("add_hydration_data", value_in_ml, **kwargs))


# ===========================================================================
# Sleep, Stress & Wellness
# ===========================================================================


@mcp.tool()
def get_sleep_data(date: str) -> str:
    """Return sleep data (stages, duration, scores) for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_sleep_data", date))


@mcp.tool()
def get_stress_data(date: str) -> str:
    """Return stress level data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_stress_data", date))


@mcp.tool()
def get_all_day_stress(date: str) -> str:
    """Return all-day stress summary (average, max, stress values array) for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_all_day_stress", date))


@mcp.tool()
def get_all_day_events(date: str) -> str:
    """Return all wellness events for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_all_day_events", date))


@mcp.tool()
def get_respiration_data(date: str) -> str:
    """Return respiration (breathing rate) data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_respiration_data", date))


@mcp.tool()
def get_spo2_data(date: str) -> str:
    """Return blood oxygen saturation (SpO2) data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_spo2_data", date))


@mcp.tool()
def get_hrv_data(date: str) -> str:
    """Return heart rate variability (HRV) data for *date* (``YYYY-MM-DD``).

    Returns ``null`` when no HRV data is recorded for the requested date.
    """
    return _json(_call("get_hrv_data", date))


@mcp.tool()
def get_intensity_minutes_data(date: str) -> str:
    """Return intensity minutes (moderate and vigorous activity) for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_intensity_minutes_data", date))


@mcp.tool()
def get_rhr_day(date: str) -> str:
    """Return resting heart rate data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_rhr_day", date))


@mcp.tool()
def get_lifestyle_logging_data(date: str) -> str:
    """Return lifestyle logging entries (food, water, etc.) for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_lifestyle_logging_data", date))


# ===========================================================================
# Fitness & Performance Metrics
# ===========================================================================


@mcp.tool()
def get_max_metrics(date: str) -> str:
    """Return VO2 max and other performance metrics for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_max_metrics", date))


@mcp.tool()
def get_training_readiness(date: str) -> str:
    """Return training readiness score and contributing factors for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_training_readiness", date))


@mcp.tool()
def get_morning_training_readiness(date: str) -> str:
    """Return morning training readiness data for *date* (``YYYY-MM-DD``).

    Returns ``null`` when no morning readiness data is available.
    """
    return _json(_call("get_morning_training_readiness", date))


@mcp.tool()
def get_training_status(date: str) -> str:
    """Return training status (maintaining, improving, etc.) for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_training_status", date))


@mcp.tool()
def get_endurance_score(
    start: str | None = None, end: str | None = None
) -> str:
    """Return endurance score data.

    Parameters
    ----------
    start:
        Optional start date in ``YYYY-MM-DD`` format.
    end:
        Optional end date in ``YYYY-MM-DD`` format.

    """
    kwargs: dict[str, Any] = {}
    if start is not None:
        kwargs["start_date"] = start
    if end is not None:
        kwargs["end_date"] = end
    return _json(_call("get_endurance_score", **kwargs))


@mcp.tool()
def get_race_predictions() -> str:
    """Return race time predictions for common distances (5 K, 10 K, half marathon, marathon)."""
    return _json(_call("get_race_predictions"))


@mcp.tool()
def get_fitnessage_data(date: str) -> str:
    """Return fitness age data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_fitnessage_data", date))


@mcp.tool()
def get_hill_score(
    start: str | None = None, end: str | None = None
) -> str:
    """Return hill score data.

    Parameters
    ----------
    start:
        Optional start date in ``YYYY-MM-DD`` format.
    end:
        Optional end date in ``YYYY-MM-DD`` format.

    """
    kwargs: dict[str, Any] = {}
    if start is not None:
        kwargs["start_date"] = start
    if end is not None:
        kwargs["end_date"] = end
    return _json(_call("get_hill_score", **kwargs))


@mcp.tool()
def get_lactate_threshold(
    latest: bool = True,
    start: str | None = None,
    end: str | None = None,
    aggregation: str = "daily",
) -> str:
    """Return lactate threshold information (speed, heart rate, power).

    Parameters
    ----------
    latest:
        When ``True`` (default) returns only the most recent values.
        Set to ``False`` to query a date range.
    start:
        Start date in ``YYYY-MM-DD`` format (required when *latest* is ``False``).
    end:
        End date in ``YYYY-MM-DD`` format (defaults to today).
    aggregation:
        Aggregation period - one of ``'daily'``, ``'weekly'``, ``'monthly'``,
        ``'yearly'`` (default: ``'daily'``).

    """
    kwargs: dict[str, Any] = {"latest": latest, "aggregation": aggregation}
    if start is not None:
        kwargs["start_date"] = start
    if end is not None:
        kwargs["end_date"] = end
    return _json(_call("get_lactate_threshold", **kwargs))


@mcp.tool()
def get_cycling_ftp() -> str:
    """Return the latest cycling Functional Threshold Power (FTP)."""
    return _json(_call("get_cycling_ftp"))


@mcp.tool()
def get_personal_record() -> str:
    """Return all personal records (PRs) for the authenticated user."""
    return _json(_call("get_personal_record"))


# ===========================================================================
# Devices
# ===========================================================================


@mcp.tool()
def get_devices() -> str:
    """Return a list of all Garmin devices registered to the account."""
    return _json(_call("get_devices"))


@mcp.tool()
def get_device_settings(device_id: str) -> str:
    """Return settings for the device identified by *device_id*."""
    return _json(_call("get_device_settings", device_id))


@mcp.tool()
def get_primary_training_device() -> str:
    """Return information about the primary training device."""
    return _json(_call("get_primary_training_device"))


@mcp.tool()
def get_device_solar_data(device_id: str, start: str, end: str) -> str:
    """Return solar panel data for *device_id* between *start* and *end* (``YYYY-MM-DD``).

    Only applicable to solar-enabled Garmin devices.
    """
    return _json(_call("get_device_solar_data", device_id, start, end))


@mcp.tool()
def get_device_alarms() -> str:
    """Return all alarms configured on the user's devices."""
    return _json(_call("get_device_alarms"))


@mcp.tool()
def get_device_last_used() -> str:
    """Return information about the most recently used device."""
    return _json(_call("get_device_last_used"))


# ===========================================================================
# Activities
# ===========================================================================


@mcp.tool()
def count_activities() -> str:
    """Return the total number of activities recorded in the account."""
    return _json(_call("count_activities"))


@mcp.tool()
def get_activities(
    start: int = 0, limit: int = 20, activity_type: str | None = None
) -> str:
    """Return a paginated list of activities.

    Parameters
    ----------
    start:
        Zero-based offset of the first activity to return (0 = most recent).
    limit:
        Maximum number of activities to return (max 1000, default 20).
    activity_type:
        Optional activity type filter (e.g. ``'running'``, ``'cycling'``).

    """
    return _json(_call("get_activities", start, limit, activity_type))


@mcp.tool()
def get_activities_fordate(date: str) -> str:
    """Return activities that took place on *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_activities_fordate", date))


@mcp.tool()
def get_activities_by_date(
    start: str,
    end: str | None = None,
    activity_type: str | None = None,
    sort_order: str | None = None,
) -> str:
    """Return activities between *start* and *end* (``YYYY-MM-DD``).

    Parameters
    ----------
    start:
        Start date in ``YYYY-MM-DD`` format.
    end:
        End date in ``YYYY-MM-DD`` format (defaults to today).
    activity_type:
        Optional activity type filter (e.g. ``'running'``).
    sort_order:
        Optional sort order (e.g. ``'asc'`` or ``'desc'``).

    """
    kwargs: dict[str, Any] = {}
    if end is not None:
        kwargs["enddate"] = end
    if activity_type is not None:
        kwargs["activitytype"] = activity_type
    if sort_order is not None:
        kwargs["sortorder"] = sort_order
    return _json(_call("get_activities_by_date", start, **kwargs))


@mcp.tool()
def get_last_activity() -> str:
    """Return a summary of the most recent activity."""
    return _json(_call("get_last_activity"))


@mcp.tool()
def get_activity(activity_id: str) -> str:
    """Return a summary of the activity with *activity_id*."""
    return _json(_call("get_activity", activity_id))


@mcp.tool()
def get_activity_details(
    activity_id: str, max_chart: int = 2000, max_poly: int = 4000
) -> str:
    """Return detailed data for the activity with *activity_id*.

    Parameters
    ----------
    activity_id:
        The numeric Garmin activity ID.
    max_chart:
        Maximum number of chart data points (default 2000).
    max_poly:
        Maximum number of polyline points (default 4000).

    """
    return _json(_call("get_activity_details", activity_id, max_chart, max_poly))


@mcp.tool()
def get_activity_splits(activity_id: str) -> str:
    """Return lap/split data for the activity with *activity_id*."""
    return _json(_call("get_activity_splits", activity_id))


@mcp.tool()
def get_activity_typed_splits(activity_id: str) -> str:
    """Return typed (e.g. run/walk) split data for the activity with *activity_id*."""
    return _json(_call("get_activity_typed_splits", activity_id))


@mcp.tool()
def get_activity_split_summaries(activity_id: str) -> str:
    """Return split summary statistics for the activity with *activity_id*."""
    return _json(_call("get_activity_split_summaries", activity_id))


@mcp.tool()
def get_activity_weather(activity_id: str) -> str:
    """Return weather conditions recorded during the activity with *activity_id*."""
    return _json(_call("get_activity_weather", activity_id))


@mcp.tool()
def get_activity_hr_in_timezones(activity_id: str) -> str:
    """Return heart rate zone distribution for the activity with *activity_id*."""
    return _json(_call("get_activity_hr_in_timezones", activity_id))


@mcp.tool()
def get_activity_power_in_timezones(activity_id: str) -> str:
    """Return power zone distribution for the activity with *activity_id*."""
    return _json(_call("get_activity_power_in_timezones", activity_id))


@mcp.tool()
def get_activity_exercise_sets(activity_id: str) -> str:
    """Return exercise sets (strength training) for the activity with *activity_id*."""
    return _json(_call("get_activity_exercise_sets", activity_id))


@mcp.tool()
def get_activity_gear(activity_id: str) -> str:
    """Return gear used during the activity with *activity_id*."""
    return _json(_call("get_activity_gear", activity_id))


@mcp.tool()
def get_activity_types() -> str:
    """Return the list of all Garmin activity types and their identifiers."""
    return _json(_call("get_activity_types"))


@mcp.tool()
def set_activity_name(activity_id: str, title: str) -> str:
    """Rename the activity with *activity_id*.

    Parameters
    ----------
    activity_id:
        The numeric Garmin activity ID.
    title:
        New name for the activity.

    """
    return _json(_call("set_activity_name", activity_id, title))


@mcp.tool()
def delete_activity(activity_id: str) -> str:
    """Permanently delete the activity with *activity_id*.

    .. warning::
        This action cannot be undone.
    """
    return _json(_call("delete_activity", activity_id))


@mcp.tool()
def get_progress_summary_between_dates(
    start: str,
    end: str,
    metric: str = "distance",
    group_by_activity_type: bool = False,
) -> str:
    """Return a progress summary aggregated between *start* and *end* (``YYYY-MM-DD``).

    Parameters
    ----------
    start:
        Start date in ``YYYY-MM-DD`` format.
    end:
        End date in ``YYYY-MM-DD`` format.
    metric:
        Metric to summarise (e.g. ``'distance'``, ``'duration'``, ``'calories'``).
    group_by_activity_type:
        When ``True`` the results are grouped by activity type.

    """
    return _json(
        _call(
            "get_progress_summary_between_dates",
            start,
            end,
            metric,
            group_by_activity_type,
        )
    )


@mcp.tool()
def create_manual_activity(
    start_datetime: str,
    time_zone: str,
    type_key: str,
    distance_km: float,
    duration_min: int,
    activity_name: str,
) -> str:
    """Create a manual (private) activity entry.

    Parameters
    ----------
    start_datetime:
        Local start time in ``YYYY-MM-DDTHH:MM:SS.000`` format.
    time_zone:
        IANA timezone name, e.g. ``'Europe/Amsterdam'``.
    type_key:
        Garmin activity type key (without the ``activity_type_`` prefix),
        e.g. ``'running'`` or ``'resort_skiing'``.
    distance_km:
        Activity distance in kilometres.
    duration_min:
        Activity duration in minutes.
    activity_name:
        Title for the new activity.

    """
    return _json(
        _call(
            "create_manual_activity",
            start_datetime,
            time_zone,
            type_key,
            distance_km,
            duration_min,
            activity_name,
        )
    )


@mcp.tool()
def download_activity(activity_id: str, download_format: str = "TCX") -> str:
    """Download an activity file and return its content as a base-64 encoded string.

    Parameters
    ----------
    activity_id:
        The numeric Garmin activity ID.
    download_format:
        File format - one of ``'ORIGINAL'``, ``'TCX'`` (default), ``'GPX'``,
        ``'KML'``, ``'CSV'``.

    """
    import base64

    fmt_map = {
        "ORIGINAL": Garmin.ActivityDownloadFormat.ORIGINAL,
        "TCX": Garmin.ActivityDownloadFormat.TCX,
        "GPX": Garmin.ActivityDownloadFormat.GPX,
        "KML": Garmin.ActivityDownloadFormat.KML,
        "CSV": Garmin.ActivityDownloadFormat.CSV,
    }
    fmt = fmt_map.get(download_format.upper())
    if fmt is None:
        return _json(
            {
                "error": "invalid_format",
                "message": f"Format must be one of {list(fmt_map.keys())}",
            }
        )
    try:
        client = _get_client()
        data: bytes = client.download_activity(activity_id, fmt)
        return _json(
            {
                "activity_id": activity_id,
                "format": download_format.upper(),
                "data_base64": base64.b64encode(data).decode(),
                "size_bytes": len(data),
            }
        )
    except Exception as exc:
        return _json({"error": "download_failed", "message": str(exc)})


# ===========================================================================
# Gear
# ===========================================================================


@mcp.tool()
def get_gear(user_profile_number: str) -> str:
    """Return all gear registered for *user_profile_number*.

    The profile number can be obtained from ``get_device_last_used``.
    """
    return _json(_call("get_gear", user_profile_number))


@mcp.tool()
def get_gear_stats(gear_uuid: str) -> str:
    """Return usage statistics for the gear item identified by *gear_uuid*."""
    return _json(_call("get_gear_stats", gear_uuid))


@mcp.tool()
def get_gear_defaults(user_profile_number: str) -> str:
    """Return default gear assignments per activity type for *user_profile_number*."""
    return _json(_call("get_gear_defaults", user_profile_number))


@mcp.tool()
def get_gear_activities(gear_uuid: str, limit: int = 100) -> str:
    """Return activities that used the gear identified by *gear_uuid*.

    Parameters
    ----------
    gear_uuid:
        UUID of the gear item.
    limit:
        Maximum number of activities to return (default 100).

    """
    return _json(_call("get_gear_activities", gear_uuid, limit))


@mcp.tool()
def add_gear_to_activity(gear_uuid: str, activity_id: str) -> str:
    """Associate gear *gear_uuid* with activity *activity_id*."""
    return _json(_call("add_gear_to_activity", gear_uuid, activity_id))


@mcp.tool()
def remove_gear_from_activity(gear_uuid: str, activity_id: str) -> str:
    """Remove the association between gear *gear_uuid* and activity *activity_id*."""
    return _json(_call("remove_gear_from_activity", gear_uuid, activity_id))


# ===========================================================================
# Goals
# ===========================================================================


@mcp.tool()
def get_goals(
    status: str = "active", start: int = 0, limit: int = 30
) -> str:
    """Return fitness goals filtered by *status*.

    Parameters
    ----------
    status:
        Goal status - one of ``'active'`` (default), ``'future'``, or ``'past'``.
    start:
        Zero-based offset into the result set.
    limit:
        Maximum number of goals per page (default 30).

    """
    return _json(_call("get_goals", status, start, limit))


# ===========================================================================
# Badges & Challenges
# ===========================================================================


@mcp.tool()
def get_earned_badges() -> str:
    """Return all badges earned by the authenticated user."""
    return _json(_call("get_earned_badges"))


@mcp.tool()
def get_available_badges() -> str:
    """Return all badges available (not yet fully earned)."""
    return _json(_call("get_available_badges"))


@mcp.tool()
def get_in_progress_badges() -> str:
    """Return badges that the user has started but not yet completed."""
    return _json(_call("get_in_progress_badges"))


@mcp.tool()
def get_adhoc_challenges(start: int = 0, limit: int = 20) -> str:
    """Return historical ad-hoc challenges.

    Parameters
    ----------
    start:
        Zero-based offset (default 0).
    limit:
        Maximum number of results (default 20).

    """
    return _json(_call("get_adhoc_challenges", start, limit))


@mcp.tool()
def get_badge_challenges(start: int = 0, limit: int = 20) -> str:
    """Return completed badge challenges.

    Parameters
    ----------
    start:
        Zero-based offset (default 0).
    limit:
        Maximum number of results (default 20).

    """
    return _json(_call("get_badge_challenges", start, limit))


@mcp.tool()
def get_available_badge_challenges(start: int = 0, limit: int = 20) -> str:
    """Return badge challenges that are available to join.

    Parameters
    ----------
    start:
        Zero-based offset (default 0).
    limit:
        Maximum number of results (default 20).

    """
    return _json(_call("get_available_badge_challenges", start, limit))


@mcp.tool()
def get_non_completed_badge_challenges(start: int = 0, limit: int = 20) -> str:
    """Return badge challenges that the user has not yet completed.

    Parameters
    ----------
    start:
        Zero-based offset (default 0).
    limit:
        Maximum number of results (default 20).

    """
    return _json(_call("get_non_completed_badge_challenges", start, limit))


@mcp.tool()
def get_inprogress_virtual_challenges(start: int = 0, limit: int = 20) -> str:
    """Return virtual challenges currently in progress.

    Parameters
    ----------
    start:
        Zero-based offset (default 0).
    limit:
        Maximum number of results (default 20).

    """
    return _json(_call("get_inprogress_virtual_challenges", start, limit))


# ===========================================================================
# Workouts
# ===========================================================================


@mcp.tool()
def get_workouts(start: int = 0, limit: int = 100) -> str:
    """Return planned/structured workouts stored in Garmin Connect.

    Parameters
    ----------
    start:
        Zero-based offset (default 0).
    limit:
        Maximum number of workouts to return (default 100).

    """
    return _json(_call("get_workouts", start, limit))


@mcp.tool()
def get_workout_by_id(workout_id: str) -> str:
    """Return the structured workout definition for *workout_id*."""
    return _json(_call("get_workout_by_id", workout_id))


@mcp.tool()
def get_scheduled_workout_by_id(scheduled_workout_id: str) -> str:
    """Return a scheduled workout entry by its *scheduled_workout_id*."""
    return _json(_call("get_scheduled_workout_by_id", scheduled_workout_id))


# ===========================================================================
# Training Plans
# ===========================================================================


@mcp.tool()
def get_training_plans() -> str:
    """Return all available Garmin Connect training plans."""
    return _json(_call("get_training_plans"))


@mcp.tool()
def get_training_plan_by_id(plan_id: str) -> str:
    """Return details for the training plan identified by *plan_id*."""
    return _json(_call("get_training_plan_by_id", plan_id))


@mcp.tool()
def get_adaptive_training_plan_by_id(plan_id: str) -> str:
    """Return details for the adaptive training plan identified by *plan_id*."""
    return _json(_call("get_adaptive_training_plan_by_id", plan_id))


# ===========================================================================
# Menstrual & Pregnancy
# ===========================================================================


@mcp.tool()
def get_menstrual_data_for_date(date: str) -> str:
    """Return menstrual tracking data for *date* (``YYYY-MM-DD``)."""
    return _json(_call("get_menstrual_data_for_date", date))


@mcp.tool()
def get_menstrual_calendar_data(start: str, end: str) -> str:
    """Return menstrual cycle summaries for cycles that overlap the *start*-*end* range.

    Parameters
    ----------
    start:
        Start date in ``YYYY-MM-DD`` format.
    end:
        End date in ``YYYY-MM-DD`` format.

    """
    return _json(_call("get_menstrual_calendar_data", start, end))


@mcp.tool()
def get_pregnancy_summary() -> str:
    """Return a snapshot of the pregnancy tracking data."""
    return _json(_call("get_pregnancy_summary"))


# ===========================================================================
# Misc
# ===========================================================================


@mcp.tool()
def request_reload(date: str) -> str:
    """Request Garmin to reload archived data for *date* (``YYYY-MM-DD``).

    Garmin offloads older data; calling this endpoint prompts the server to
    make it accessible again before querying.
    """
    return _json(_call("request_reload", date))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """CLI entry point for the Garmin Connect MCP server.

    Parses command-line arguments so that credentials can be supplied directly
    in MCP client startup configurations (e.g. Claude Desktop ``args`` array)
    without requiring environment variables to be set separately.

    Examples
    --------
    Token-store only (default path)::

        garminconnect-mcp

    Explicit token store path::

        garminconnect-mcp --tokenstore /home/user/.garminconnect

    Email + password (tokens are not required)::

        garminconnect-mcp --email user@example.com --password secret

    """
    parser = argparse.ArgumentParser(
        prog="garminconnect-mcp",
        description="Garmin Connect MCP server - exposes Garmin Connect as MCP tools.",
    )
    parser.add_argument(
        "--email",
        metavar="EMAIL",
        default=None,
        help="Garmin Connect account e-mail address.",
    )
    parser.add_argument(
        "--password",
        metavar="PASSWORD",
        default=None,
        help="Garmin Connect account password.",
    )
    parser.add_argument(
        "--tokenstore",
        metavar="PATH",
        default=None,
        help=(
            "Directory containing stored OAuth tokens "
            "(default: ~/.garminconnect or GARMINTOKENS env var)."
        ),
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse"],
        default="stdio",
        help="MCP transport to use (default: stdio).",
    )
    args = parser.parse_args()

    # Populate the module-level config so _get_client() picks up CLI values.
    _config["email"] = args.email
    _config["password"] = args.password
    _config["tokenstore"] = args.tokenstore

    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
