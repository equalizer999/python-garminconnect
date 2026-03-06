#!/usr/bin/env python3
"""Export Garmin Connect activities to JSON.

This script fetches activities from Garmin Connect and exports them to a JSON file.
It supports filtering by date range and activity type (default: running).

Usage:
    python export_running_data.py [options]

Options:
    --start-date YYYY-MM-DD  Start date for filtering activities (required)
    --end-date   YYYY-MM-DD  End date for filtering activities (optional, defaults to today)
    --activity-type TYPE     Activity type filter (default: running)
                             Possible values: cycling, running, swimming, multi_sport,
                             fitness_equipment, hiking, walking, other
    --output FILE            Output JSON file path (default: running_data.json)

Environment Variables:
    EMAIL            Garmin Connect email address
    PASSWORD         Garmin Connect password
    GARMINTOKENS     Path to token storage directory (default: ~/.garminconnect)
                     Can also be a base64-encoded token string (>512 chars)

Examples:
    # Export running activities for the last 30 days
    python export_running_data.py --start-date 2024-01-01 --end-date 2024-01-31

    # Export cycling activities
    python export_running_data.py --start-date 2024-01-01 --activity-type cycling

    # Export to a custom output file
    python export_running_data.py --start-date 2024-01-01 --output my_runs.json

"""

import argparse
import json
import logging
import os
import sys
from datetime import date, timedelta
from getpass import getpass
from pathlib import Path

import requests
from garth.exc import GarthException, GarthHTTPError

from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Suppress verbose garminconnect library logging
logging.getLogger("garminconnect").setLevel(logging.CRITICAL)

VALID_ACTIVITY_TYPES = [
    "cycling",
    "running",
    "swimming",
    "multi_sport",
    "fitness_equipment",
    "hiking",
    "walking",
    "other",
]


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    today = date.today().isoformat()
    thirty_days_ago = (date.today() - timedelta(days=30)).isoformat()

    parser = argparse.ArgumentParser(
        description="Export Garmin Connect activities to JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--start-date",
        default=thirty_days_ago,
        metavar="YYYY-MM-DD",
        help=f"Start date for filtering activities (default: 30 days ago, {thirty_days_ago})",
    )
    parser.add_argument(
        "--end-date",
        default=today,
        metavar="YYYY-MM-DD",
        help=f"End date for filtering activities (default: today, {today})",
    )
    parser.add_argument(
        "--activity-type",
        default="running",
        choices=VALID_ACTIVITY_TYPES,
        metavar="TYPE",
        help=(
            "Activity type to export (default: running). "
            f"Choices: {', '.join(VALID_ACTIVITY_TYPES)}"
        ),
    )
    parser.add_argument(
        "--output",
        default="running_data.json",
        metavar="FILE",
        help="Output JSON file path (default: running_data.json)",
    )
    return parser.parse_args()


def init_api() -> Garmin | None:
    """Initialize Garmin API with token-based or credential-based authentication.

    Tries token-based auth first (from GARMINTOKENS env var), then falls back
    to credential-based login using EMAIL and PASSWORD environment variables
    or interactive prompts.
    """
    tokenstore = os.getenv("GARMINTOKENS", "~/.garminconnect")

    # Try token-based authentication first
    try:
        garmin = Garmin()
        garmin.login(tokenstore)
        logger.info("Authenticated using stored tokens.")
        return garmin
    except (
        FileNotFoundError,
        GarthHTTPError,
        GarminConnectAuthenticationError,
        GarminConnectConnectionError,
    ):
        logger.info("No valid tokens found; falling back to credential login.")

    # Credential-based login
    email = os.getenv("EMAIL")
    password = os.getenv("PASSWORD")

    if not email:
        email = input("Garmin Connect email: ").strip()
    if not password:
        password = getpass("Garmin Connect password: ")

    while True:
        try:
            garmin = Garmin(
                email=email, password=password, is_cn=False, return_on_mfa=True
            )
            result1, result2 = garmin.login()

            if result1 == "needs_mfa":
                mfa_code = input("MFA code: ").strip()
                try:
                    garmin.resume_login(result2, mfa_code)
                except GarthHTTPError as e:
                    error_str = str(e)
                    if "429" in error_str:
                        logger.exception(
                            "Too many MFA attempts. Please wait and retry."
                        )
                        return None
                    if "401" in error_str or "403" in error_str:
                        logger.warning("Invalid MFA code, please try again.")
                        continue
                    logger.exception("MFA authentication failed: %s", e)
                    return None
                except GarthException as e:
                    logger.warning("MFA authentication failed: %s. Retrying.", e)
                    continue

            # Persist tokens for future runs
            tokenstore_path = Path(tokenstore).expanduser()
            tokenstore_path.mkdir(parents=True, exist_ok=True)
            garmin.garth.dump(str(tokenstore_path))
            logger.info("Tokens saved to %s", tokenstore_path)
            return garmin

        except GarminConnectAuthenticationError:
            logger.exception("Authentication failed. Check your email and password.")
            email = input("Garmin Connect email: ").strip()
            password = getpass("Garmin Connect password: ")
            continue

        except (
            FileNotFoundError,
            GarthHTTPError,
            GarminConnectConnectionError,
            requests.exceptions.HTTPError,
        ) as e:
            logger.exception("Login error: %s", e)
            return None

        except KeyboardInterrupt:
            logger.info("Login cancelled by user.")
            return None


def export_activities(
    api: Garmin,
    start_date: str,
    end_date: str,
    activity_type: str,
    output_path: Path,
) -> int:
    """Fetch activities from Garmin Connect and write them to a JSON file.

    :param api: Authenticated Garmin API instance.
    :param start_date: Start date string in YYYY-MM-DD format.
    :param end_date: End date string in YYYY-MM-DD format.
    :param activity_type: Activity type filter string.
    :param output_path: Path object for the output JSON file.
    :return: Number of activities exported.
    """
    logger.info(
        "Fetching '%s' activities from %s to %s ...",
        activity_type,
        start_date,
        end_date,
    )
    try:
        activities = api.get_activities_by_date(
            startdate=start_date,
            enddate=end_date,
            activitytype=activity_type,
        )
    except (
        GarminConnectConnectionError,
        GarminConnectTooManyRequestsError,
        GarthHTTPError,
    ) as e:
        logger.exception("Failed to fetch activities: %s", e)
        return 0

    count = len(activities)
    logger.info("Found %d activit%s.", count, "y" if count == 1 else "ies")

    if count == 0:
        return 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(activities, fh, indent=2, default=str, ensure_ascii=False)

    logger.info(
        "Exported %d activit%s to '%s'.",
        count,
        "y" if count == 1 else "ies",
        output_path,
    )
    return count


def main() -> None:
    """Entry point: parse arguments, authenticate, and export activities."""
    args = parse_args()

    api = init_api()
    if api is None:
        logger.error("Authentication failed. Cannot export data.")
        sys.exit(1)

    output_path = Path(args.output)
    count = export_activities(
        api=api,
        start_date=args.start_date,
        end_date=args.end_date,
        activity_type=args.activity_type,
        output_path=output_path,
    )

    if count == 0:
        logger.info(
            "No activities found for the given filters. Output file not written."
        )
        sys.exit(0)


if __name__ == "__main__":
    main()
