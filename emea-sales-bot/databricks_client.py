import os

from databricks import sql as dbsql

from utils import build_adr_name_map, cached, get_logger, normalise_name

logger = get_logger(__name__)


def _get_connection():
    return dbsql.connect(
        server_hostname=os.environ["DATABRICKS_HOST"].replace("https://", ""),
        http_path=f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}",
        access_token=os.environ["DATABRICKS_TOKEN"],
    )


def fetch_ae_meetings(ae_owner_ids: list[str]) -> dict[str, int]:
    """
    Return {owner_id: meeting_count} for all AEs.

    Business logic:
      - contact_status = 'Demo Scheduled'
      - scheduled_demo_date = current_date  (demo is today)
      - status_changed_date = current_date  (prevents stale records)
      - owner_id IN ae_owner_ids
    """
    def _fetch() -> dict[str, int]:
        ids_list = ", ".join(f"'{i}'" for i in ae_owner_ids)
        query = f"""
            -- AE meeting count: contacts with Demo Scheduled status set today,
            -- demo date = today, filtered to the configured AE team.
            SELECT owner_id, COUNT(*) AS total
            FROM contacts
            WHERE contact_status = 'Demo Scheduled'
              AND scheduled_demo_date = current_date()
              AND status_changed_date = current_date()
              AND owner_id IN ({ids_list})
            GROUP BY owner_id
        """
        with _get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query)
                rows = cursor.fetchall()
        return {row[0]: row[1] for row in rows}

    return cached("db_ae", _fetch)


def fetch_adr_meetings(adr_names_csv: str) -> dict[str, int]:
    """
    Return {display_name: meeting_count} for all ADRs.

    Business logic:
      - adr_transfer_date = current_date
      - LOWER(TRIM(adr_transfer_by)) IN (normalised adr_names list)
    ADR_transfer_by is a free-text field; normalise on the Python side after fetch.
    """
    adr_name_map = build_adr_name_map(adr_names_csv)

    def _fetch() -> dict[str, int]:
        normalised_list = ", ".join(f"'{n}'" for n in adr_name_map.keys())
        query = f"""
            -- ADR meeting count: contacts transferred today by an ADR in the configured list.
            -- Normalise adr_transfer_by with LOWER(TRIM()) to handle casing/whitespace.
            SELECT adr_transfer_by, COUNT(*) AS total
            FROM contacts
            WHERE adr_transfer_date = current_date()
              AND LOWER(TRIM(adr_transfer_by)) IN ({normalised_list})
            GROUP BY adr_transfer_by
        """
        with _get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query)
                rows = cursor.fetchall()

        counts: dict[str, int] = {}
        for raw_name, total in rows:
            display = adr_name_map.get(normalise_name(str(raw_name or "")))
            if display is None:
                logger.warning("Unrecognised ADR name: '%s' — check ADR_NAMES config", raw_name)
                continue
            counts[display] = counts.get(display, 0) + total
        return counts

    return cached("db_adr", _fetch)
