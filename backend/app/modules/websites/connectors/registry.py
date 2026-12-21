from app.modules.websites.connectors.base import TenderConnector
from app.modules.websites.connectors.portal_bs4 import ConfigurableBs4Connector

_CONNECTOR_MAP: dict[str, type[TenderConnector]] = {
    "generic_bs4": ConfigurableBs4Connector,
    "portal_bs4": ConfigurableBs4Connector,
}


def get_connector(
    portal_key: str,
    connector_config: dict[str, object] | None = None,
) -> TenderConnector:
    """Resolve connector implementation from connector_config or portal_key."""
    config_key = str((connector_config or {}).get("connector_type") or "").strip()
    cls = (
        _CONNECTOR_MAP.get(config_key)
        or _CONNECTOR_MAP.get(portal_key)
        or ConfigurableBs4Connector
    )
    return cls()
