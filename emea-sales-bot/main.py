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
# Allow up to 30 minutes of clock drift / container downtime before skipping a missed post.
MISFIRE_GRACE_SECONDS = 30 * 60

ALWAYS_REQUIRED = ["SLACK_BOT_TOKEN", "SLACK_CHANNEL_ID", "DATA_SOURCE"]
SOURCE_REQUIRED = {
    "salesforce": ["SALESFORCE_USERNAME", "SALESFORCE_PASSWORD", "SALESFORCE_SECURITY_TOKEN"],
    "databricks": ["DATABRICKS_HOST", "DATABRICKS_TOKEN", "DATABRICKS_WAREHOUSE_ID"],
}
TEAM_REQUIRED = ["AE_OWNER_IDS", "ADR_NAMES"]


def validate_config() -> None:
    missing = [k for k in ALWAYS_REQUIRED + TEAM_REQUIRED if not os.getenv(k)]
    source = os.getenv("DATA_SOURCE", "mock").lower()
    if source in SOURCE_REQUIRED:
        missing += [k for k in SOURCE_REQUIRED[source] if not os.getenv(k)]
    if missing:
        raise EnvironmentError(f"Missing required env vars: {', '.join(missing)}")

    ae_ids = [i for i in os.getenv("AE_OWNER_IDS", "").split(",") if i.strip()]
    ae_names = [n for n in os.getenv("AE_NAMES", "").split(",") if n.strip()]
    if ae_names and len(ae_names) != len(ae_ids):
        raise EnvironmentError(
            f"AE_NAMES has {len(ae_names)} entries but AE_OWNER_IDS has {len(ae_ids)} — counts must match"
        )
    if not ae_ids:
        raise EnvironmentError("AE_OWNER_IDS is empty — add at least one AE owner ID")
    if not os.getenv("ADR_NAMES", "").strip():
        raise EnvironmentError("ADR_NAMES is empty — add at least one ADR name")

    logger.info("Config OK — data_source=%s AEs=%d ADRs=%d", source, len(ae_ids),
                len([n for n in os.getenv("ADR_NAMES", "").split(",") if n.strip()]))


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

    try:
        validate_config()
    except EnvironmentError as exc:
        logger.error("Config error: %s", exc)
        sys.exit(1)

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
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
        )
        logger.info("Scheduled leaderboard post: %s %02d:00 %s", SCHEDULE_DAY.upper(), h, tz)

    logger.info("Scheduler started. Waiting for next Tuesday post...")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


if __name__ == "__main__":
    main()
