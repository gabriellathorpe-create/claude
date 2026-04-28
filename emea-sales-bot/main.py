"""
Scheduler entry point for the EMEA sales leaderboard bot.

Flags:
  --dry-run    Print the formatted Slack message to stdout without posting.
  --post-now   Trigger an immediate post regardless of schedule (useful for testing).
"""

import argparse
import os
import sys

import pytz
from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

from leaderboard import (
    Leaderboard,
    build_ae_entries,
    build_adr_entries,
    mock_ae_raw,
    mock_adr_raw,
)
from slack_client import post_fallback, post_leaderboard
from utils import build_adr_name_map, get_logger, invalidate_cache

load_dotenv()
logger = get_logger(__name__)

SCHEDULE_HOURS = [8, 11, 14, 17]
SCHEDULE_DAY = "tue"

# Mapping from Salesforce owner_id → display name (built from AE_OWNER_IDS + optional AE_NAMES)
# If AE_NAMES is not provided we fall back to using the raw owner_id as display name.


def _ae_id_to_name() -> dict[str, str]:
    ae_ids = [i.strip() for i in os.getenv("AE_OWNER_IDS", "").split(",") if i.strip()]
    ae_names_csv = os.getenv("AE_NAMES", "")
    ae_names = [n.strip() for n in ae_names_csv.split(",") if n.strip()]
    mapping = {}
    for idx, ae_id in enumerate(ae_ids):
        mapping[ae_id] = ae_names[idx] if idx < len(ae_names) else ae_id
    return mapping


def _adr_name_map() -> dict[str, str]:
    return build_adr_name_map(os.getenv("ADR_NAMES", ""))


def _current_hour() -> int:
    tz = pytz.timezone(os.getenv("TIMEZONE", "Europe/London"))
    from datetime import datetime
    return datetime.now(tz).hour


def fetch_leaderboard() -> Leaderboard:
    data_source = os.getenv("DATA_SOURCE", "mock").lower()
    ae_id_map = _ae_id_to_name()
    adr_map = _adr_name_map()

    if data_source == "mock":
        ae_raw = mock_ae_raw(list(ae_id_map.keys()))
        adr_raw = mock_adr_raw(adr_map)
    elif data_source == "salesforce":
        import salesforce_client as sf
        ae_raw = sf.fetch_ae_meetings(list(ae_id_map.keys()))
        adr_raw = sf.fetch_adr_meetings(os.getenv("ADR_NAMES", ""))
    elif data_source == "databricks":
        import databricks_client as db
        ae_raw = db.fetch_ae_meetings(list(ae_id_map.keys()))
        adr_raw = db.fetch_adr_meetings(os.getenv("ADR_NAMES", ""))
    else:
        raise ValueError(f"Unknown DATA_SOURCE: {data_source!r}")

    return Leaderboard(
        ae_entries=build_ae_entries(ae_raw, ae_id_map),
        adr_entries=build_adr_entries(adr_raw, adr_map),
    )


def run_post(hour: int, dry_run: bool = False) -> None:
    logger.info("Running leaderboard post for hour=%d dry_run=%s", hour, dry_run)
    invalidate_cache()
    try:
        board = fetch_leaderboard()
        post_leaderboard(board, hour, dry_run=dry_run)
    except Exception as exc:
        logger.error("Failed to fetch/post leaderboard: %s", exc, exc_info=True)
        post_fallback(dry_run=dry_run)


def main() -> None:
    parser = argparse.ArgumentParser(description="EMEA Sales Leaderboard Bot")
    parser.add_argument("--dry-run", action="store_true", help="Print to stdout, do not post")
    parser.add_argument("--post-now", action="store_true", help="Post immediately and exit")
    args = parser.parse_args()

    if args.post_now or args.dry_run:
        hour = _current_hour()
        # Snap to the nearest scheduled hour for correct header
        closest = min(SCHEDULE_HOURS, key=lambda h: abs(h - hour))
        run_post(closest, dry_run=args.dry_run)
        if not args.dry_run or args.post_now:
            sys.exit(0)
        return

    tz = pytz.timezone(os.getenv("TIMEZONE", "Europe/London"))
    scheduler = BlockingScheduler(timezone=tz)

    for h in SCHEDULE_HOURS:
        scheduler.add_job(
            run_post,
            trigger="cron",
            day_of_week=SCHEDULE_DAY,
            hour=h,
            minute=0,
            kwargs={"hour": h, "dry_run": False},
            id=f"leaderboard_{h:02d}00",
            name=f"Leaderboard post at {h:02d}:00",
        )
        logger.info("Scheduled leaderboard post: %s %02d:00 %s", SCHEDULE_DAY.upper(), h, tz)

    logger.info("Scheduler started. Waiting for next Tuesday post...")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


if __name__ == "__main__":
    main()
