"""Unit tests for the Garmin Connect MCP server.

All tests mock the underlying :class:`~garminconnect.Garmin` client so no
real network calls are made.
"""

from __future__ import annotations

import importlib
import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

import garminconnect.mcp_server as mcp_mod
from garminconnect import (
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse(result: Any) -> Any:
    """Parse the JSON string returned by every MCP tool."""
    if isinstance(result, str):
        return json.loads(result)
    return result


def _make_mock_client(**method_return_values: Any) -> MagicMock:
    """Create a :class:`MagicMock` pretending to be a :class:`~garminconnect.Garmin`
    instance.  Keyword arguments map method names to their return values.
    """
    client = MagicMock()
    for method_name, return_value in method_return_values.items():
        getattr(client, method_name).return_value = return_value
    return client


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_client():
    """Reset the module-level singleton and _config between tests."""
    original_client = mcp_mod._client  # noqa: SLF001
    original_config = mcp_mod._config.copy()  # noqa: SLF001
    mcp_mod._client = None  # noqa: SLF001
    mcp_mod._config.update({"email": None, "password": None, "tokenstore": None})  # noqa: SLF001
    yield
    mcp_mod._client = original_client  # noqa: SLF001
    mcp_mod._config.update(original_config)  # noqa: SLF001


@pytest.fixture()
def mock_client(monkeypatch):
    """Patch ``_get_client`` so tests never touch the network."""
    client = MagicMock()
    monkeypatch.setattr(mcp_mod, "_get_client", lambda: client)
    return client


# ===========================================================================
# _get_client tests
# ===========================================================================


class TestGetClient:
    """Tests for the lazy client initialisation logic."""

    def test_returns_cached_client(self):
        """When a client is already stored the function returns it without
        creating a new instance."""
        existing = MagicMock()
        mcp_mod._client = existing  # noqa: SLF001
        result = mcp_mod._get_client()
        assert result is existing

    def test_creates_client_with_tokenstore(self, monkeypatch, tmp_path):
        """A new client is created and ``login`` is called with the token path."""
        token_dir = tmp_path / ".garminconnect"
        token_dir.mkdir()

        monkeypatch.setenv("GARMINTOKENS", str(token_dir))
        monkeypatch.delenv("GARMIN_EMAIL", raising=False)
        monkeypatch.delenv("GARMIN_PASSWORD", raising=False)

        mock = MagicMock()
        mock.login.return_value = (None, None)

        with patch("garminconnect.mcp_server.Garmin", return_value=mock):
            mcp_mod._client = None  # noqa: SLF001
            client = mcp_mod._get_client()

        assert client is mock
        mock.login.assert_called_once_with(str(token_dir))

    def test_passes_credentials_from_env(self, monkeypatch, tmp_path):
        """Email and password env vars are forwarded to the ``Garmin`` constructor."""
        monkeypatch.setenv("GARMIN_EMAIL", "user@example.com")
        monkeypatch.setenv("GARMIN_PASSWORD", "secret")
        monkeypatch.setenv("GARMINTOKENS", str(tmp_path))

        mock = MagicMock()
        mock.login.return_value = (None, None)

        with patch("garminconnect.mcp_server.Garmin", return_value=mock) as garmin_cls:
            mcp_mod._client = None  # noqa: SLF001
            mcp_mod._get_client()

        garmin_cls.assert_called_once_with(
            email="user@example.com", password="secret"
        )

    def test_cli_config_takes_priority_over_env(self, monkeypatch, tmp_path):
        """Credentials in ``_config`` (from CLI args) override environment variables."""
        monkeypatch.setenv("GARMIN_EMAIL", "env@example.com")
        monkeypatch.setenv("GARMIN_PASSWORD", "env_secret")
        monkeypatch.setenv("GARMINTOKENS", str(tmp_path))

        # Simulate values written by main() after parsing CLI args.
        mcp_mod._config["email"] = "cli@example.com"  # noqa: SLF001
        mcp_mod._config["password"] = "cli_secret"  # noqa: SLF001
        mcp_mod._config["tokenstore"] = str(tmp_path)  # noqa: SLF001

        mock = MagicMock()
        mock.login.return_value = (None, None)

        with patch("garminconnect.mcp_server.Garmin", return_value=mock) as garmin_cls:
            mcp_mod._client = None  # noqa: SLF001
            mcp_mod._get_client()

        garmin_cls.assert_called_once_with(
            email="cli@example.com", password="cli_secret"
        )
        mock.login.assert_called_once_with(str(tmp_path))

    def test_cli_tokenstore_overrides_env(self, monkeypatch, tmp_path):
        """``_config['tokenstore']`` overrides the ``GARMINTOKENS`` env var."""
        cli_tokens = tmp_path / "cli_tokens"
        cli_tokens.mkdir()
        env_tokens = tmp_path / "env_tokens"
        env_tokens.mkdir()

        monkeypatch.setenv("GARMINTOKENS", str(env_tokens))
        monkeypatch.delenv("GARMIN_EMAIL", raising=False)
        monkeypatch.delenv("GARMIN_PASSWORD", raising=False)

        mcp_mod._config["tokenstore"] = str(cli_tokens)  # noqa: SLF001

        mock = MagicMock()
        with patch("garminconnect.mcp_server.Garmin", return_value=mock):
            mcp_mod._client = None  # noqa: SLF001
            mcp_mod._get_client()

        mock.login.assert_called_once_with(str(cli_tokens))


# ===========================================================================
# main() / CLI argument parsing tests
# ===========================================================================


class TestMain:
    """Tests for the CLI entry-point function."""

    def test_main_sets_config_from_args(self, monkeypatch):
        """``main()`` populates ``_config`` from CLI arguments."""
        monkeypatch.setattr(
            "sys.argv",
            [
                "garminconnect-mcp",
                "--email", "test@example.com",
                "--password", "testpass",
                "--tokenstore", "/tmp/tokens",
            ],
        )

        with patch.object(mcp_mod.mcp, "run"):
            mcp_mod.main()

        assert mcp_mod._config["email"] == "test@example.com"  # noqa: SLF001
        assert mcp_mod._config["password"] == "testpass"  # noqa: SLF001
        assert mcp_mod._config["tokenstore"] == "/tmp/tokens"  # noqa: SLF001

    def test_main_defaults_when_no_args(self, monkeypatch):
        """``main()`` leaves ``_config`` values as ``None`` when no CLI args given."""
        monkeypatch.setattr("sys.argv", ["garminconnect-mcp"])

        with patch.object(mcp_mod.mcp, "run"):
            mcp_mod.main()

        assert mcp_mod._config["email"] is None  # noqa: SLF001
        assert mcp_mod._config["password"] is None  # noqa: SLF001
        assert mcp_mod._config["tokenstore"] is None  # noqa: SLF001

    def test_main_passes_transport_to_run(self, monkeypatch):
        """``main()`` forwards ``--transport`` to ``mcp.run()``."""
        monkeypatch.setattr("sys.argv", ["garminconnect-mcp", "--transport", "sse"])

        with patch.object(mcp_mod.mcp, "run") as mock_run:
            mcp_mod.main()

        mock_run.assert_called_once_with(transport="sse")

    def test_main_default_transport_is_stdio(self, monkeypatch):
        """Default transport is ``stdio``."""
        monkeypatch.setattr("sys.argv", ["garminconnect-mcp"])

        with patch.object(mcp_mod.mcp, "run") as mock_run:
            mcp_mod.main()

        mock_run.assert_called_once_with(transport="stdio")


# _call error handling tests
# ===========================================================================


class TestCallErrorHandling:
    """Tests that ``_call`` converts Garmin exceptions into error dicts."""

    def test_authentication_error(self, monkeypatch):
        client = MagicMock()
        client.get_full_name.side_effect = GarminConnectAuthenticationError("auth failed")
        monkeypatch.setattr(mcp_mod, "_get_client", lambda: client)

        result = _parse(mcp_mod.get_full_name())
        assert result["error"] == "authentication_error"
        assert "auth failed" in result["message"]

    def test_rate_limit_error(self, monkeypatch):
        client = MagicMock()
        client.get_full_name.side_effect = GarminConnectTooManyRequestsError("429")
        monkeypatch.setattr(mcp_mod, "_get_client", lambda: client)

        result = _parse(mcp_mod.get_full_name())
        assert result["error"] == "rate_limit_exceeded"

    def test_connection_error(self, monkeypatch):
        client = MagicMock()
        client.get_full_name.side_effect = GarminConnectConnectionError("connection refused")
        monkeypatch.setattr(mcp_mod, "_get_client", lambda: client)

        result = _parse(mcp_mod.get_full_name())
        assert result["error"] == "connection_error"

    def test_unexpected_error(self, monkeypatch):
        client = MagicMock()
        client.get_full_name.side_effect = RuntimeError("boom")
        monkeypatch.setattr(mcp_mod, "_get_client", lambda: client)

        result = _parse(mcp_mod.get_full_name())
        assert result["error"] == "unexpected_error"
        assert "boom" in result["message"]


# ===========================================================================
# User & Profile tools
# ===========================================================================


class TestUserProfileTools:
    def test_get_full_name(self, mock_client):
        mock_client.get_full_name.return_value = "Jane Doe"
        assert _parse(mcp_mod.get_full_name()) == "Jane Doe"

    def test_get_unit_system(self, mock_client):
        mock_client.get_unit_system.return_value = "metric"
        assert _parse(mcp_mod.get_unit_system()) == "metric"

    def test_get_user_profile(self, mock_client):
        payload = {"userData": {"measurementSystem": "metric"}}
        mock_client.get_user_profile.return_value = payload
        assert _parse(mcp_mod.get_user_profile()) == payload

    def test_get_userprofile_settings(self, mock_client):
        payload = {"locale": "en_US"}
        mock_client.get_userprofile_settings.return_value = payload
        assert _parse(mcp_mod.get_userprofile_settings()) == payload


# ===========================================================================
# Daily Summary & Steps tools
# ===========================================================================


class TestStepsAndSummaryTools:
    DATE = "2024-06-01"

    def test_get_user_summary(self, mock_client):
        payload = {"totalKilocalories": 2000, "totalSteps": 8000}
        mock_client.get_user_summary.return_value = payload
        result = _parse(mcp_mod.get_user_summary(self.DATE))
        assert result == payload
        mock_client.get_user_summary.assert_called_once_with(self.DATE)

    def test_get_stats(self, mock_client):
        payload = {"totalKilocalories": 1800}
        mock_client.get_stats.return_value = payload
        result = _parse(mcp_mod.get_stats(self.DATE))
        assert result == payload

    def test_get_steps_data(self, mock_client):
        payload = [{"steps": 500, "startGMT": "2024-06-01 07:00:00"}]
        mock_client.get_steps_data.return_value = payload
        assert _parse(mcp_mod.get_steps_data(self.DATE)) == payload

    def test_get_floors(self, mock_client):
        payload = {"floorValuesArray": [[1000, 3]]}
        mock_client.get_floors.return_value = payload
        assert _parse(mcp_mod.get_floors(self.DATE)) == payload

    def test_get_daily_steps(self, mock_client):
        payload = [{"calendarDate": "2024-06-01", "totalSteps": 8000}]
        mock_client.get_daily_steps.return_value = payload
        result = _parse(mcp_mod.get_daily_steps("2024-06-01", "2024-06-07"))
        assert result == payload
        mock_client.get_daily_steps.assert_called_once_with("2024-06-01", "2024-06-07")

    def test_get_weekly_steps(self, mock_client):
        payload = [{"totalSteps": 56000}]
        mock_client.get_weekly_steps.return_value = payload
        result = _parse(mcp_mod.get_weekly_steps(self.DATE, weeks=4))
        assert result == payload
        mock_client.get_weekly_steps.assert_called_once_with(self.DATE, 4)

    def test_get_weekly_stress(self, mock_client):
        payload = [{"averageStressLevel": 35}]
        mock_client.get_weekly_stress.return_value = payload
        assert _parse(mcp_mod.get_weekly_stress(self.DATE)) == payload

    def test_get_weekly_intensity_minutes(self, mock_client):
        payload = [{"moderateIntensityMinutes": 150}]
        mock_client.get_weekly_intensity_minutes.return_value = payload
        assert _parse(mcp_mod.get_weekly_intensity_minutes(self.DATE)) == payload


# ===========================================================================
# Heart Rate tools
# ===========================================================================


class TestHeartRateTools:
    def test_get_heart_rates(self, mock_client):
        payload = {"calendarDate": "2024-06-01", "restingHeartRate": 58}
        mock_client.get_heart_rates.return_value = payload
        assert _parse(mcp_mod.get_heart_rates("2024-06-01")) == payload


# ===========================================================================
# Body Composition & Weight tools
# ===========================================================================


class TestBodyAndWeightTools:
    def test_get_stats_and_body(self, mock_client):
        payload = {"calendarDate": "2024-06-01", "metabolicAge": 30}
        mock_client.get_stats_and_body.return_value = payload
        assert _parse(mcp_mod.get_stats_and_body("2024-06-01")) == payload

    def test_get_body_composition_no_end(self, mock_client):
        payload = {"totalAverage": {"bmi": 22.5}}
        mock_client.get_body_composition.return_value = payload
        result = _parse(mcp_mod.get_body_composition("2024-06-01"))
        assert result == payload
        mock_client.get_body_composition.assert_called_once_with("2024-06-01")

    def test_get_body_composition_with_end(self, mock_client):
        payload = {"totalAverage": {"bmi": 22.5}}
        mock_client.get_body_composition.return_value = payload
        result = _parse(mcp_mod.get_body_composition("2024-06-01", "2024-06-30"))
        assert result == payload
        mock_client.get_body_composition.assert_called_once_with(
            "2024-06-01", "2024-06-30"
        )

    def test_get_weigh_ins(self, mock_client):
        payload = {"dateWeightList": [{"weight": 75.0}]}
        mock_client.get_weigh_ins.return_value = payload
        assert _parse(mcp_mod.get_weigh_ins("2024-06-01", "2024-06-30")) == payload

    def test_get_daily_weigh_ins(self, mock_client):
        payload = {"totalAverage": {"weight": 75.0}}
        mock_client.get_daily_weigh_ins.return_value = payload
        assert _parse(mcp_mod.get_daily_weigh_ins("2024-06-01")) == payload

    def test_add_weigh_in_no_timestamp(self, mock_client):
        mock_client.add_weigh_in.return_value = {"created": True}
        result = _parse(mcp_mod.add_weigh_in(75.0, "kg"))
        assert result == {"created": True}
        mock_client.add_weigh_in.assert_called_once_with(75.0, "kg")

    def test_add_weigh_in_with_timestamp(self, mock_client):
        mock_client.add_weigh_in_with_timestamps.return_value = {"created": True}
        result = _parse(
            mcp_mod.add_weigh_in(75.0, "kg", timestamp="2024-06-01T08:00:00")
        )
        assert result == {"created": True}
        mock_client.add_weigh_in_with_timestamps.assert_called_once_with(
            75.0, "kg", "2024-06-01T08:00:00"
        )

    def test_delete_weigh_in(self, mock_client):
        mock_client.delete_weigh_in.return_value = {}
        result = _parse(mcp_mod.delete_weigh_in("123", "2024-06-01"))
        assert result == {}
        mock_client.delete_weigh_in.assert_called_once_with("123", "2024-06-01")


# ===========================================================================
# Blood Pressure tools
# ===========================================================================


class TestBloodPressureTools:
    def test_get_blood_pressure(self, mock_client):
        payload = {"measurements": []}
        mock_client.get_blood_pressure.return_value = payload
        assert (
            _parse(mcp_mod.get_blood_pressure("2024-06-01", "2024-06-30")) == payload
        )

    def test_set_blood_pressure_minimal(self, mock_client):
        mock_client.set_blood_pressure.return_value = {"created": True}
        result = _parse(mcp_mod.set_blood_pressure(120, 80, 65))
        assert result == {"created": True}
        mock_client.set_blood_pressure.assert_called_once_with(120, 80, 65)

    def test_set_blood_pressure_with_extras(self, mock_client):
        mock_client.set_blood_pressure.return_value = {"created": True}
        mcp_mod.set_blood_pressure(
            120, 80, 65, timestamp="2024-06-01T08:00:00", notes="morning"
        )
        mock_client.set_blood_pressure.assert_called_once_with(
            120, 80, 65, timestamp="2024-06-01T08:00:00", notes="morning"
        )

    def test_delete_blood_pressure(self, mock_client):
        mock_client.delete_blood_pressure.return_value = {}
        result = _parse(mcp_mod.delete_blood_pressure("v1", "2024-06-01"))
        assert result == {}


# ===========================================================================
# Body Battery tools
# ===========================================================================


class TestBodyBatteryTools:
    def test_get_body_battery_no_end(self, mock_client):
        payload = [{"date": "2024-06-01", "charged": 95}]
        mock_client.get_body_battery.return_value = payload
        result = _parse(mcp_mod.get_body_battery("2024-06-01"))
        assert result == payload
        mock_client.get_body_battery.assert_called_once_with("2024-06-01")

    def test_get_body_battery_with_end(self, mock_client):
        payload = [{"date": "2024-06-01", "charged": 95}]
        mock_client.get_body_battery.return_value = payload
        mcp_mod.get_body_battery("2024-06-01", end_date="2024-06-07")
        mock_client.get_body_battery.assert_called_once_with("2024-06-01", "2024-06-07")

    def test_get_body_battery_events(self, mock_client):
        payload = [{"eventType": "SLEEP"}]
        mock_client.get_body_battery_events.return_value = payload
        assert _parse(mcp_mod.get_body_battery_events("2024-06-01")) == payload


# ===========================================================================
# Hydration tools
# ===========================================================================


class TestHydrationTools:
    def test_get_hydration_data(self, mock_client):
        payload = {"calendarDate": "2024-06-01", "valueInML": 2000}
        mock_client.get_hydration_data.return_value = payload
        assert _parse(mcp_mod.get_hydration_data("2024-06-01")) == payload

    def test_add_hydration_data_minimal(self, mock_client):
        mock_client.add_hydration_data.return_value = {"updated": True}
        result = _parse(mcp_mod.add_hydration_data(500.0))
        assert result == {"updated": True}
        mock_client.add_hydration_data.assert_called_once_with(500.0)

    def test_add_hydration_data_with_date(self, mock_client):
        mock_client.add_hydration_data.return_value = {"updated": True}
        mcp_mod.add_hydration_data(500.0, date="2024-06-01")
        mock_client.add_hydration_data.assert_called_once_with(
            500.0, cdate="2024-06-01"
        )

    def test_add_hydration_data_with_timestamp(self, mock_client):
        mock_client.add_hydration_data.return_value = {"updated": True}
        mcp_mod.add_hydration_data(500.0, timestamp="2024-06-01T10:00:00.000")
        mock_client.add_hydration_data.assert_called_once_with(
            500.0, timestamp="2024-06-01T10:00:00.000"
        )


# ===========================================================================
# Sleep, Stress & Wellness tools
# ===========================================================================


class TestWellnessTools:
    DATE = "2024-06-01"

    def test_get_sleep_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "sleepTimeSeconds": 28800}
        mock_client.get_sleep_data.return_value = payload
        assert _parse(mcp_mod.get_sleep_data(self.DATE)) == payload

    def test_get_stress_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "overallStressLevel": 42}
        mock_client.get_stress_data.return_value = payload
        assert _parse(mcp_mod.get_stress_data(self.DATE)) == payload

    def test_get_all_day_stress(self, mock_client):
        payload = {
            "calendarDate": self.DATE,
            "avgStressLevel": 35,
            "maxStressLevel": 75,
            "stressValuesArray": [],
        }
        mock_client.get_all_day_stress.return_value = payload
        assert _parse(mcp_mod.get_all_day_stress(self.DATE)) == payload

    def test_get_all_day_events(self, mock_client):
        payload = {"calendarDate": self.DATE, "events": []}
        mock_client.get_all_day_events.return_value = payload
        assert _parse(mcp_mod.get_all_day_events(self.DATE)) == payload

    def test_get_respiration_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "avgSleepRespirationValue": 14}
        mock_client.get_respiration_data.return_value = payload
        assert _parse(mcp_mod.get_respiration_data(self.DATE)) == payload

    def test_get_spo2_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "averageSpO2": 97}
        mock_client.get_spo2_data.return_value = payload
        assert _parse(mcp_mod.get_spo2_data(self.DATE)) == payload

    def test_get_hrv_data(self, mock_client):
        payload = {"hrvSummary": {"weeklyAvg": 55}}
        mock_client.get_hrv_data.return_value = payload
        assert _parse(mcp_mod.get_hrv_data(self.DATE)) == payload

    def test_get_hrv_data_none(self, mock_client):
        mock_client.get_hrv_data.return_value = None
        assert _parse(mcp_mod.get_hrv_data(self.DATE)) is None

    def test_get_intensity_minutes_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "moderateIntensityMinutes": 30}
        mock_client.get_intensity_minutes_data.return_value = payload
        assert _parse(mcp_mod.get_intensity_minutes_data(self.DATE)) == payload

    def test_get_rhr_day(self, mock_client):
        payload = {"calendarDate": self.DATE, "restingHeartRateValue": 58}
        mock_client.get_rhr_day.return_value = payload
        assert _parse(mcp_mod.get_rhr_day(self.DATE)) == payload

    def test_get_lifestyle_logging_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "items": []}
        mock_client.get_lifestyle_logging_data.return_value = payload
        assert _parse(mcp_mod.get_lifestyle_logging_data(self.DATE)) == payload


# ===========================================================================
# Fitness & Performance tools
# ===========================================================================


class TestFitnessTools:
    DATE = "2024-06-01"

    def test_get_max_metrics(self, mock_client):
        payload = {"calendarDate": self.DATE, "vo2MaxPreciseValue": 50.2}
        mock_client.get_max_metrics.return_value = payload
        assert _parse(mcp_mod.get_max_metrics(self.DATE)) == payload

    def test_get_training_readiness(self, mock_client):
        payload = {"calendarDate": self.DATE, "score": 85}
        mock_client.get_training_readiness.return_value = payload
        assert _parse(mcp_mod.get_training_readiness(self.DATE)) == payload

    def test_get_morning_training_readiness(self, mock_client):
        payload = {"score": 90}
        mock_client.get_morning_training_readiness.return_value = payload
        assert _parse(mcp_mod.get_morning_training_readiness(self.DATE)) == payload

    def test_get_training_status(self, mock_client):
        payload = {"calendarDate": self.DATE, "trainingStatusDTO": {}}
        mock_client.get_training_status.return_value = payload
        assert _parse(mcp_mod.get_training_status(self.DATE)) == payload

    def test_get_endurance_score_no_dates(self, mock_client):
        payload = {"score": 72}
        mock_client.get_endurance_score.return_value = payload
        result = _parse(mcp_mod.get_endurance_score())
        assert result == payload
        mock_client.get_endurance_score.assert_called_once_with()

    def test_get_endurance_score_with_dates(self, mock_client):
        payload = {"score": 72}
        mock_client.get_endurance_score.return_value = payload
        mcp_mod.get_endurance_score(start="2024-01-01", end="2024-06-30")
        mock_client.get_endurance_score.assert_called_once_with(
            start_date="2024-01-01", end_date="2024-06-30"
        )

    def test_get_race_predictions(self, mock_client):
        payload = {"marathon": {"time": "3:45:00"}}
        mock_client.get_race_predictions.return_value = payload
        assert _parse(mcp_mod.get_race_predictions()) == payload

    def test_get_fitnessage_data(self, mock_client):
        payload = {"calendarDate": self.DATE, "fitnessAge": 28}
        mock_client.get_fitnessage_data.return_value = payload
        assert _parse(mcp_mod.get_fitnessage_data(self.DATE)) == payload

    def test_get_hill_score_no_dates(self, mock_client):
        payload = {"score": 55}
        mock_client.get_hill_score.return_value = payload
        result = _parse(mcp_mod.get_hill_score())
        assert result == payload
        mock_client.get_hill_score.assert_called_once_with()

    def test_get_hill_score_with_dates(self, mock_client):
        mock_client.get_hill_score.return_value = {}
        mcp_mod.get_hill_score(start="2024-01-01", end="2024-06-30")
        mock_client.get_hill_score.assert_called_once_with(
            start_date="2024-01-01", end_date="2024-06-30"
        )

    def test_get_lactate_threshold_latest(self, mock_client):
        payload = {"speed_and_heart_rate": {}, "power": {}}
        mock_client.get_lactate_threshold.return_value = payload
        result = _parse(mcp_mod.get_lactate_threshold())
        assert result == payload
        mock_client.get_lactate_threshold.assert_called_once_with(
            latest=True, aggregation="daily"
        )

    def test_get_lactate_threshold_range(self, mock_client):
        payload = {"speed": [], "heart_rate": [], "power": []}
        mock_client.get_lactate_threshold.return_value = payload
        mcp_mod.get_lactate_threshold(latest=False, start="2024-01-01", end="2024-06-30")
        mock_client.get_lactate_threshold.assert_called_once_with(
            latest=False,
            start_date="2024-01-01",
            end_date="2024-06-30",
            aggregation="daily",
        )

    def test_get_cycling_ftp(self, mock_client):
        payload = [{"value": 250}]
        mock_client.get_cycling_ftp.return_value = payload
        assert _parse(mcp_mod.get_cycling_ftp()) == payload

    def test_get_personal_record(self, mock_client):
        payload = [{"typeId": 1, "value": 1000}]
        mock_client.get_personal_record.return_value = payload
        assert _parse(mcp_mod.get_personal_record()) == payload


# ===========================================================================
# Device tools
# ===========================================================================


class TestDeviceTools:
    def test_get_devices(self, mock_client):
        payload = [{"deviceId": "abc", "productDisplayName": "Forerunner 965"}]
        mock_client.get_devices.return_value = payload
        assert _parse(mcp_mod.get_devices()) == payload

    def test_get_device_settings(self, mock_client):
        payload = {"deviceSettingsDTOList": []}
        mock_client.get_device_settings.return_value = payload
        result = _parse(mcp_mod.get_device_settings("device-123"))
        assert result == payload
        mock_client.get_device_settings.assert_called_once_with("device-123")

    def test_get_primary_training_device(self, mock_client):
        payload = {"deviceIdentifier": "device-123"}
        mock_client.get_primary_training_device.return_value = payload
        assert _parse(mcp_mod.get_primary_training_device()) == payload

    def test_get_device_solar_data(self, mock_client):
        payload = {"solarInput": 42}
        mock_client.get_device_solar_data.return_value = payload
        result = _parse(
            mcp_mod.get_device_solar_data("device-123", "2024-06-01", "2024-06-07")
        )
        assert result == payload

    def test_get_device_alarms(self, mock_client):
        payload = [{"alarmTime": "07:00"}]
        mock_client.get_device_alarms.return_value = payload
        assert _parse(mcp_mod.get_device_alarms()) == payload

    def test_get_device_last_used(self, mock_client):
        payload = {"userProfileNumber": "12345", "deviceId": "abc"}
        mock_client.get_device_last_used.return_value = payload
        assert _parse(mcp_mod.get_device_last_used()) == payload


# ===========================================================================
# Activity tools
# ===========================================================================


class TestActivityTools:
    def test_count_activities(self, mock_client):
        mock_client.count_activities.return_value = 42
        assert _parse(mcp_mod.count_activities()) == 42

    def test_get_activities_defaults(self, mock_client):
        payload = [{"activityId": 1}]
        mock_client.get_activities.return_value = payload
        result = _parse(mcp_mod.get_activities())
        assert result == payload
        mock_client.get_activities.assert_called_once_with(0, 20, None)

    def test_get_activities_with_type(self, mock_client):
        mock_client.get_activities.return_value = []
        mcp_mod.get_activities(start=10, limit=5, activity_type="running")
        mock_client.get_activities.assert_called_once_with(10, 5, "running")

    def test_get_activities_fordate(self, mock_client):
        payload = {"activityList": []}
        mock_client.get_activities_fordate.return_value = payload
        assert _parse(mcp_mod.get_activities_fordate("2024-06-01")) == payload

    def test_get_activities_by_date_minimal(self, mock_client):
        payload = [{"activityId": 1}]
        mock_client.get_activities_by_date.return_value = payload
        result = _parse(mcp_mod.get_activities_by_date("2024-06-01"))
        assert result == payload
        mock_client.get_activities_by_date.assert_called_once_with("2024-06-01")

    def test_get_activities_by_date_full(self, mock_client):
        mock_client.get_activities_by_date.return_value = []
        mcp_mod.get_activities_by_date(
            "2024-06-01",
            end="2024-06-30",
            activity_type="running",
            sort_order="desc",
        )
        mock_client.get_activities_by_date.assert_called_once_with(
            "2024-06-01",
            enddate="2024-06-30",
            activitytype="running",
            sortorder="desc",
        )

    def test_get_last_activity(self, mock_client):
        payload = {"activityId": 999}
        mock_client.get_last_activity.return_value = payload
        assert _parse(mcp_mod.get_last_activity()) == payload

    def test_get_activity(self, mock_client):
        payload = {"activityId": 123}
        mock_client.get_activity.return_value = payload
        assert _parse(mcp_mod.get_activity("123")) == payload

    def test_get_activity_details(self, mock_client):
        payload = {"activityId": 123, "metricDescriptors": []}
        mock_client.get_activity_details.return_value = payload
        result = _parse(mcp_mod.get_activity_details("123"))
        assert result == payload
        mock_client.get_activity_details.assert_called_once_with("123", 2000, 4000)

    def test_get_activity_splits(self, mock_client):
        payload = {"lapDTOs": []}
        mock_client.get_activity_splits.return_value = payload
        assert _parse(mcp_mod.get_activity_splits("123")) == payload

    def test_get_activity_typed_splits(self, mock_client):
        payload = {"splitSummaries": []}
        mock_client.get_activity_typed_splits.return_value = payload
        assert _parse(mcp_mod.get_activity_typed_splits("123")) == payload

    def test_get_activity_split_summaries(self, mock_client):
        payload = {"splitSummaries": []}
        mock_client.get_activity_split_summaries.return_value = payload
        assert _parse(mcp_mod.get_activity_split_summaries("123")) == payload

    def test_get_activity_weather(self, mock_client):
        payload = {"weatherDTO": {}}
        mock_client.get_activity_weather.return_value = payload
        assert _parse(mcp_mod.get_activity_weather("123")) == payload

    def test_get_activity_hr_in_timezones(self, mock_client):
        payload = [{"zoneNumber": 1, "secsInZone": 600}]
        mock_client.get_activity_hr_in_timezones.return_value = payload
        assert _parse(mcp_mod.get_activity_hr_in_timezones("123")) == payload

    def test_get_activity_power_in_timezones(self, mock_client):
        payload = [{"zoneNumber": 2}]
        mock_client.get_activity_power_in_timezones.return_value = payload
        assert _parse(mcp_mod.get_activity_power_in_timezones("123")) == payload

    def test_get_activity_exercise_sets(self, mock_client):
        payload = {"exerciseSets": []}
        mock_client.get_activity_exercise_sets.return_value = payload
        assert _parse(mcp_mod.get_activity_exercise_sets("123")) == payload

    def test_get_activity_gear(self, mock_client):
        payload = [{"gearUUID": "gear-001"}]
        mock_client.get_activity_gear.return_value = payload
        assert _parse(mcp_mod.get_activity_gear("123")) == payload

    def test_get_activity_types(self, mock_client):
        payload = {"activityTypes": []}
        mock_client.get_activity_types.return_value = payload
        assert _parse(mcp_mod.get_activity_types()) == payload

    def test_set_activity_name(self, mock_client):
        mock_client.set_activity_name.return_value = {"activityId": "123"}
        result = _parse(mcp_mod.set_activity_name("123", "Morning Run"))
        assert result == {"activityId": "123"}
        mock_client.set_activity_name.assert_called_once_with("123", "Morning Run")

    def test_delete_activity(self, mock_client):
        mock_client.delete_activity.return_value = {}
        result = _parse(mcp_mod.delete_activity("123"))
        assert result == {}

    def test_get_progress_summary_between_dates(self, mock_client):
        payload = [{"activityType": "running", "distance": 42195}]
        mock_client.get_progress_summary_between_dates.return_value = payload
        result = _parse(
            mcp_mod.get_progress_summary_between_dates("2024-01-01", "2024-06-30")
        )
        assert result == payload

    def test_create_manual_activity(self, mock_client):
        payload = {"activityId": 555}
        mock_client.create_manual_activity.return_value = payload
        result = _parse(
            mcp_mod.create_manual_activity(
                "2024-06-01T08:00:00.000",
                "Europe/Amsterdam",
                "running",
                10.0,
                60,
                "Easy run",
            )
        )
        assert result == payload

    def test_download_activity_invalid_format(self, mock_client):
        result = _parse(mcp_mod.download_activity("123", "INVALID"))
        assert result["error"] == "invalid_format"

    def test_download_activity_success(self, mock_client, monkeypatch):
        # _get_client is already patched via the mock_client fixture
        mock_client.download_activity.return_value = b"FIT_DATA"
        monkeypatch.setattr(mcp_mod, "_get_client", lambda: mock_client)

        result = _parse(mcp_mod.download_activity("123", "TCX"))
        assert result["activity_id"] == "123"
        assert result["format"] == "TCX"
        assert result["size_bytes"] == 8
        assert result["data_base64"]  # non-empty base64

    def test_download_activity_error(self, mock_client, monkeypatch):
        mock_client.download_activity.side_effect = RuntimeError("network error")
        monkeypatch.setattr(mcp_mod, "_get_client", lambda: mock_client)

        result = _parse(mcp_mod.download_activity("123", "GPX"))
        assert result["error"] == "download_failed"


# ===========================================================================
# Gear tools
# ===========================================================================


class TestGearTools:
    def test_get_gear(self, mock_client):
        payload = [{"uuid": "gear-001"}]
        mock_client.get_gear.return_value = payload
        assert _parse(mcp_mod.get_gear("12345")) == payload

    def test_get_gear_stats(self, mock_client):
        payload = {"totalDistance": 500000}
        mock_client.get_gear_stats.return_value = payload
        assert _parse(mcp_mod.get_gear_stats("gear-001")) == payload

    def test_get_gear_defaults(self, mock_client):
        payload = [{"activityType": "running", "gearUUID": "gear-001"}]
        mock_client.get_gear_defaults.return_value = payload
        assert _parse(mcp_mod.get_gear_defaults("12345")) == payload

    def test_get_gear_activities(self, mock_client):
        payload = [{"activityId": 1}]
        mock_client.get_gear_activities.return_value = payload
        result = _parse(mcp_mod.get_gear_activities("gear-001", limit=50))
        assert result == payload
        mock_client.get_gear_activities.assert_called_once_with("gear-001", 50)

    def test_add_gear_to_activity(self, mock_client):
        mock_client.add_gear_to_activity.return_value = {"linked": True}
        result = _parse(mcp_mod.add_gear_to_activity("gear-001", "123"))
        assert result == {"linked": True}

    def test_remove_gear_from_activity(self, mock_client):
        mock_client.remove_gear_from_activity.return_value = {"unlinked": True}
        result = _parse(mcp_mod.remove_gear_from_activity("gear-001", "123"))
        assert result == {"unlinked": True}


# ===========================================================================
# Goals tools
# ===========================================================================


class TestGoalsTools:
    def test_get_goals_defaults(self, mock_client):
        payload = [{"goalId": 1, "targetValue": 10000}]
        mock_client.get_goals.return_value = payload
        result = _parse(mcp_mod.get_goals())
        assert result == payload
        mock_client.get_goals.assert_called_once_with("active", 0, 30)

    def test_get_goals_custom(self, mock_client):
        mock_client.get_goals.return_value = []
        mcp_mod.get_goals(status="past", start=10, limit=5)
        mock_client.get_goals.assert_called_once_with("past", 10, 5)


# ===========================================================================
# Badge & Challenge tools
# ===========================================================================


class TestBadgeTools:
    def test_get_earned_badges(self, mock_client):
        payload = [{"badgeId": 1}]
        mock_client.get_earned_badges.return_value = payload
        assert _parse(mcp_mod.get_earned_badges()) == payload

    def test_get_available_badges(self, mock_client):
        payload = [{"badgeId": 2}]
        mock_client.get_available_badges.return_value = payload
        assert _parse(mcp_mod.get_available_badges()) == payload

    def test_get_in_progress_badges(self, mock_client):
        payload = [{"badgeId": 3, "badgeProgressValue": 5}]
        mock_client.get_in_progress_badges.return_value = payload
        assert _parse(mcp_mod.get_in_progress_badges()) == payload

    def test_get_adhoc_challenges(self, mock_client):
        payload = {"challengeList": []}
        mock_client.get_adhoc_challenges.return_value = payload
        result = _parse(mcp_mod.get_adhoc_challenges(0, 10))
        assert result == payload
        mock_client.get_adhoc_challenges.assert_called_once_with(0, 10)

    def test_get_badge_challenges(self, mock_client):
        payload = {}
        mock_client.get_badge_challenges.return_value = payload
        assert _parse(mcp_mod.get_badge_challenges(0, 10)) == payload

    def test_get_available_badge_challenges(self, mock_client):
        payload = {}
        mock_client.get_available_badge_challenges.return_value = payload
        assert _parse(mcp_mod.get_available_badge_challenges(0, 10)) == payload

    def test_get_non_completed_badge_challenges(self, mock_client):
        payload = {}
        mock_client.get_non_completed_badge_challenges.return_value = payload
        assert _parse(mcp_mod.get_non_completed_badge_challenges(0, 10)) == payload

    def test_get_inprogress_virtual_challenges(self, mock_client):
        payload = {"virtualChallenge": []}
        mock_client.get_inprogress_virtual_challenges.return_value = payload
        assert _parse(mcp_mod.get_inprogress_virtual_challenges(0, 10)) == payload


# ===========================================================================
# Workout tools
# ===========================================================================


class TestWorkoutTools:
    def test_get_workouts(self, mock_client):
        payload = {"workouts": []}
        mock_client.get_workouts.return_value = payload
        result = _parse(mcp_mod.get_workouts())
        assert result == payload
        mock_client.get_workouts.assert_called_once_with(0, 100)

    def test_get_workout_by_id(self, mock_client):
        payload = {"workoutId": 42}
        mock_client.get_workout_by_id.return_value = payload
        assert _parse(mcp_mod.get_workout_by_id("42")) == payload

    def test_get_scheduled_workout_by_id(self, mock_client):
        payload = {"scheduledWorkoutId": 7}
        mock_client.get_scheduled_workout_by_id.return_value = payload
        assert _parse(mcp_mod.get_scheduled_workout_by_id("7")) == payload


# ===========================================================================
# Training Plan tools
# ===========================================================================


class TestTrainingPlanTools:
    def test_get_training_plans(self, mock_client):
        payload = {"trainingPlans": []}
        mock_client.get_training_plans.return_value = payload
        assert _parse(mcp_mod.get_training_plans()) == payload

    def test_get_training_plan_by_id(self, mock_client):
        payload = {"planId": 1}
        mock_client.get_training_plan_by_id.return_value = payload
        result = _parse(mcp_mod.get_training_plan_by_id("1"))
        assert result == payload
        mock_client.get_training_plan_by_id.assert_called_once_with("1")

    def test_get_adaptive_training_plan_by_id(self, mock_client):
        payload = {"planId": 2}
        mock_client.get_adaptive_training_plan_by_id.return_value = payload
        result = _parse(mcp_mod.get_adaptive_training_plan_by_id("2"))
        assert result == payload


# ===========================================================================
# Menstrual & Pregnancy tools
# ===========================================================================


class TestMenstrualTools:
    def test_get_menstrual_data_for_date(self, mock_client):
        payload = {"calendarDate": "2024-06-01"}
        mock_client.get_menstrual_data_for_date.return_value = payload
        assert _parse(mcp_mod.get_menstrual_data_for_date("2024-06-01")) == payload

    def test_get_menstrual_calendar_data(self, mock_client):
        payload = {"cycleList": []}
        mock_client.get_menstrual_calendar_data.return_value = payload
        result = _parse(mcp_mod.get_menstrual_calendar_data("2024-01-01", "2024-06-30"))
        assert result == payload

    def test_get_pregnancy_summary(self, mock_client):
        payload = {"weeksPregnant": 20}
        mock_client.get_pregnancy_summary.return_value = payload
        assert _parse(mcp_mod.get_pregnancy_summary()) == payload


# ===========================================================================
# Misc tools
# ===========================================================================


class TestMiscTools:
    def test_request_reload(self, mock_client):
        payload = {"status": "ok"}
        mock_client.request_reload.return_value = payload
        result = _parse(mcp_mod.request_reload("2024-06-01"))
        assert result == payload
        mock_client.request_reload.assert_called_once_with("2024-06-01")


# ===========================================================================
# MCP server registration smoke test
# ===========================================================================


class TestMCPRegistration:
    """Verify that the MCP server has tools registered."""

    def test_tools_registered(self):
        """The FastMCP server should have at least 75 tools registered."""
        # FastMCP stores tools in _tool_manager
        tool_manager = getattr(mcp_mod.mcp, "_tool_manager", None)
        if tool_manager is None:
            pytest.skip("Cannot inspect FastMCP tool manager in this version")

        tools = tool_manager.list_tools()
        assert len(tools) >= 75, (
            f"Expected at least 75 tools, found {len(tools)}"
        )

    def test_mcp_server_name(self):
        """The MCP server should be named 'Garmin Connect'."""
        assert mcp_mod.mcp.name == "Garmin Connect"
