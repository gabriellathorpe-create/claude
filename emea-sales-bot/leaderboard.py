import random
from dataclasses import dataclass, field

DAILY_TARGET = 2


@dataclass
class RepEntry:
    name: str
    count: int = 0


@dataclass
class Leaderboard:
    ae_entries: list[RepEntry] = field(default_factory=list)
    adr_entries: list[RepEntry] = field(default_factory=list)


def _indicator(count: int) -> str:
    if count > DAILY_TARGET:
        return "🔥"
    if count == DAILY_TARGET:
        return "✅"
    filled = count
    empty = DAILY_TARGET - count
    return "▓" * filled + "░" * empty


def _progress_bar(filled: int, total: int, width: int = 10) -> str:
    if total == 0:
        return "░" * width
    ratio = filled / total
    blocks = round(ratio * width)
    return "▓" * blocks + "░" * (width - blocks)


def sort_entries(entries: list[RepEntry]) -> list[RepEntry]:
    return sorted(entries, key=lambda e: e.count, reverse=True)


def build_ae_entries(
    raw: dict[str, int], ae_id_to_name: dict[str, str]
) -> list[RepEntry]:
    """
    raw: {owner_id: count} from data source
    ae_id_to_name: {owner_id: display_name}
    All AEs appear; missing from raw means count=0.
    """
    entries = []
    for owner_id, display_name in ae_id_to_name.items():
        entries.append(RepEntry(name=display_name, count=raw.get(owner_id, 0)))
    return sort_entries(entries)


def build_adr_entries(
    raw: dict[str, int], adr_name_map: dict[str, str]
) -> list[RepEntry]:
    """
    raw: {display_name: count} from data source (already resolved via normalisation)
    adr_name_map: {normalised: display_name}
    All ADRs appear; missing means count=0.
    """
    display_names = set(adr_name_map.values())
    entries = []
    for display_name in display_names:
        entries.append(RepEntry(name=display_name, count=raw.get(display_name, 0)))
    return sort_entries(entries)


def team_progress(leaderboard: Leaderboard) -> tuple[int, int, float]:
    all_entries = leaderboard.ae_entries + leaderboard.adr_entries
    total_meetings = sum(e.count for e in all_entries)
    total_target = len(all_entries) * DAILY_TARGET
    pct = (total_meetings / total_target * 100) if total_target else 0.0
    return total_meetings, total_target, pct


def render_team_progress(leaderboard: Leaderboard) -> str:
    meetings, target, pct = team_progress(leaderboard)
    bar = _progress_bar(meetings, target)
    return f"Team: {bar} {meetings}/{target} meetings — {pct:.0f}%"


def render_ae_rows(entries: list[RepEntry]) -> list[str]:
    rows = []
    for rank, entry in enumerate(entries, 1):
        ind = _indicator(entry.count)
        rows.append(f"{rank}. {entry.name} — {entry.count} {ind}")
    return rows


def render_adr_rows(entries: list[RepEntry]) -> list[str]:
    return render_ae_rows(entries)  # same format


# ---------------------------------------------------------------------------
# Mock data
# ---------------------------------------------------------------------------

def mock_ae_raw(ae_ids: list[str]) -> dict[str, int]:
    """Return realistic random meeting counts keyed by owner_id."""
    random.seed()
    return {ae_id: random.choice([0, 0, 1, 1, 2, 2, 3]) for ae_id in ae_ids}


def mock_adr_raw(adr_name_map: dict[str, str]) -> dict[str, int]:
    """Return realistic random meeting counts keyed by display_name."""
    random.seed()
    return {
        display: random.choice([0, 0, 1, 1, 2, 2, 3])
        for display in adr_name_map.values()
    }
