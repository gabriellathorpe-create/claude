import json
import os
from datetime import datetime

import pytz
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from leaderboard import Leaderboard, render_ae_rows, render_adr_rows, render_team_progress
from motivations import random_closer
from utils import get_logger

logger = get_logger(__name__)

HEADERS_BY_HOUR = {
    8:  "The hunt begins — let's fill those calendars! 📅",
    11: "Midday check — who's on the board? 👀",
    14: "Afternoon sprint — attack the phones! 📞",
    17: "That's a wrap — final score! 🏁",
}


def _header_text(hour: int) -> str:
    return HEADERS_BY_HOUR.get(hour, "Sales update — let's go! 🚀")


def _footer_text(hour: int) -> str:
    if hour >= 17:
        return "See you next Tuesday! 🎯"
    hours_to_next = 3
    return f"Next update in {hours_to_next} hours"


def build_blocks(leaderboard: Leaderboard, hour: int, post_time: datetime) -> list[dict]:
    blocks: list[dict] = []

    # Header
    blocks.append({
        "type": "header",
        "text": {"type": "plain_text", "text": _header_text(hour), "emoji": True},
    })
    blocks.append({"type": "divider"})

    # AE section
    ae_rows = render_ae_rows(leaderboard.ae_entries)
    ae_text = "\n".join(ae_rows) if ae_rows else "_No AE data available_"
    blocks.append({
        "type": "section",
        "text": {
            "type": "mrkdwn",
            "text": f"*📊 AEs — Demo Scheduled Today*\n{ae_text}",
        },
    })
    blocks.append({"type": "divider"})

    # ADR section
    adr_rows = render_adr_rows(leaderboard.adr_entries)
    adr_text = "\n".join(adr_rows) if adr_rows else "_No ADR data available_"
    blocks.append({
        "type": "section",
        "text": {
            "type": "mrkdwn",
            "text": f"*📋 ADRs — Transferred Today*\n{adr_text}",
        },
    })
    blocks.append({"type": "divider"})

    # Team progress
    progress = render_team_progress(leaderboard)
    blocks.append({
        "type": "section",
        "text": {"type": "mrkdwn", "text": f"*{progress}*"},
    })

    # Motivational closer
    blocks.append({
        "type": "section",
        "text": {"type": "mrkdwn", "text": f"_{random_closer()}_"},
    })
    blocks.append({"type": "divider"})

    # Footer
    ts_str = post_time.strftime("%A %d %b %Y, %H:%M %Z")
    footer_str = _footer_text(hour)
    blocks.append({
        "type": "context",
        "elements": [
            {"type": "mrkdwn", "text": f"Posted at {ts_str}  •  {footer_str}"},
        ],
    })

    return blocks


def print_dry_run(blocks: list[dict]) -> None:
    print("\n" + "=" * 60)
    print("DRY RUN — Slack message blocks:")
    print("=" * 60)
    for block in blocks:
        btype = block.get("type")
        if btype == "header":
            print(f"\n[HEADER] {block['text']['text']}")
        elif btype == "divider":
            print("-" * 40)
        elif btype == "section":
            text_obj = block.get("text", {})
            print(f"\n{text_obj.get('text', '')}")
        elif btype == "context":
            for el in block.get("elements", []):
                print(f"\n[footer] {el.get('text', '')}")
    print("=" * 60 + "\n")


def post_leaderboard(
    leaderboard: Leaderboard,
    hour: int,
    dry_run: bool = False,
) -> None:
    tz = pytz.timezone(os.getenv("TIMEZONE", "Europe/London"))
    now = datetime.now(tz)
    blocks = build_blocks(leaderboard, hour, now)

    if dry_run:
        print_dry_run(blocks)
        return

    token = os.getenv("SLACK_BOT_TOKEN")
    channel = os.getenv("SLACK_CHANNEL_ID")
    if not token or not channel:
        raise ValueError("SLACK_BOT_TOKEN and SLACK_CHANNEL_ID must be set")

    client = WebClient(token=token)
    try:
        resp = client.chat_postMessage(channel=channel, blocks=blocks, text="EMEA Sales Leaderboard")
        logger.info("Posted leaderboard to Slack: ts=%s", resp["ts"])
    except SlackApiError as exc:
        logger.error("Slack API error: %s", exc.response["error"])
        raise


def post_fallback(dry_run: bool = False) -> None:
    message = "Data's taking a breather — but we know you're all out there smashing it! 💪"
    if dry_run:
        print(f"\n[FALLBACK] {message}\n")
        return

    token = os.getenv("SLACK_BOT_TOKEN")
    channel = os.getenv("SLACK_CHANNEL_ID")
    if not token or not channel:
        logger.error("Cannot post fallback: missing SLACK_BOT_TOKEN or SLACK_CHANNEL_ID")
        return

    client = WebClient(token=token)
    try:
        client.chat_postMessage(channel=channel, text=message)
        logger.info("Posted fallback message to Slack")
    except SlackApiError as exc:
        logger.error("Slack API error posting fallback: %s", exc.response["error"])
