import os

from simple_salesforce import Salesforce

from utils import build_adr_name_map, cached, get_logger, normalise_name

logger = get_logger(__name__)

_sf_instance: Salesforce | None = None


def _get_sf() -> Salesforce:
    global _sf_instance
    if _sf_instance is None:
        _sf_instance = Salesforce(
            username=os.environ["SALESFORCE_USERNAME"],
            password=os.environ["SALESFORCE_PASSWORD"],
            security_token=os.environ["SALESFORCE_SECURITY_TOKEN"],
            instance_url=os.getenv("SALESFORCE_INSTANCE_URL"),
        )
    return _sf_instance


def fetch_ae_meetings(ae_owner_ids: list[str]) -> dict[str, int]:
    """
    Return {owner_id: meeting_count} for all AEs.
    Count contacts where:
      - Status = 'Demo Scheduled'
      - Scheduled_Demo_Date__c = TODAY
      - Status_Changed_Date__c = TODAY
      - OwnerId IN ae_owner_ids
    """
    def _fetch() -> dict[str, int]:
        sf = _get_sf()
        ids_csv = "', '".join(ae_owner_ids)
        soql = (
            "SELECT OwnerId, Count(Id) total "
            "FROM Contact "
            "WHERE Status = 'Demo Scheduled' "
            "AND Scheduled_Demo_Date__c = TODAY "
            "AND Status_Changed_Date__c = TODAY "
            f"AND OwnerId IN ('{ids_csv}') "
            "GROUP BY OwnerId"
        )
        result = sf.query(soql)
        return {row["OwnerId"]: row["total"] for row in result.get("records", [])}

    return cached("sf_ae", _fetch)


def fetch_adr_meetings(adr_names_csv: str) -> dict[str, int]:
    """
    Return {display_name: meeting_count} for all ADRs.
    ADR_Transfer_By__c is a free-text field; normalise on the Python side.
    Count contacts where ADR_Transfer_Date__c = TODAY.
    """
    adr_name_map = build_adr_name_map(adr_names_csv)

    def _fetch() -> dict[str, int]:
        sf = _get_sf()
        names_csv = "', '".join(adr_name_map.values())
        # Fetch broadly then normalise in Python to handle casing/whitespace drift
        soql = (
            "SELECT ADR_Transfer_By__c, Count(Id) total "
            "FROM Contact "
            "WHERE ADR_Transfer_Date__c = TODAY "
            f"AND ADR_Transfer_By__c IN ('{names_csv}') "
            "GROUP BY ADR_Transfer_By__c"
        )
        result = sf.query(soql)
        counts: dict[str, int] = {}
        for row in result.get("records", []):
            raw_name: str = row["ADR_Transfer_By__c"] or ""
            display = adr_name_map.get(normalise_name(raw_name))
            if display is None:
                logger.warning("Unrecognised ADR name: '%s' — check ADR_NAMES config", raw_name)
                continue
            counts[display] = counts.get(display, 0) + row["total"]
        return counts

    return cached("sf_adr", _fetch)
