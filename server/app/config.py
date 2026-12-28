"""Configuración leída de variables de entorno (fichero .env en Docker)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    database_url: str
    api_token: str
    igdb_client_id: str
    igdb_client_secret: str
    steamgriddb_key: str
    hltb_enabled: bool
    # Días que se considera fresca la caché de metadatos antes de volver a pedirlos.
    metadata_ttl_days: int
    data_dir: str = "./data"
    itad_api_key: str = ""
    # País para los precios de IsThereAnyDeal (código ISO de 2 letras).
    itad_country: str = "ES"
    backups_to_keep: int = 14
    steam_api_key: str = ""
    steam_id: str = ""
    psn_npsso: str = ""
    gw2_api_key: str = ""
    blizzard_client_id: str = ""
    blizzard_client_secret: str = ""
    romm_url: str = ""
    romm_public_url: str = ""
    romm_user: str = ""
    romm_password: str = ""
    ra_user: str = ""
    ra_api_key: str = ""
    # Zona horaria en la que juegas: las tiendas dan las horas en UTC y una partida de madrugada cambia de día.
    timezone: str = "Europe/Madrid"


@lru_cache
def get_settings() -> Settings:
    data_dir = os.environ.get("BI_DATA_DIR", "./data")
    return Settings(
        database_url=os.environ.get("BI_DATABASE_URL", f"sqlite:///{data_dir}/backlog.db"),
        api_token=os.environ.get("BI_API_TOKEN", ""),
        igdb_client_id=os.environ.get("IGDB_CLIENT_ID", ""),
        igdb_client_secret=os.environ.get("IGDB_CLIENT_SECRET", ""),
        steamgriddb_key=os.environ.get("STEAMGRIDDB_API_KEY", ""),
        hltb_enabled=os.environ.get("HLTB_ENABLED", "true").lower() in ("1", "true", "yes", "si", "sí"),
        metadata_ttl_days=int(os.environ.get("BI_METADATA_TTL_DAYS", "30")),
        data_dir=data_dir,
        itad_api_key=os.environ.get("ITAD_API_KEY", ""),
        itad_country=os.environ.get("ITAD_COUNTRY", "ES").upper(),
        backups_to_keep=int(os.environ.get("BI_BACKUPS_TO_KEEP", "14")),
        steam_api_key=os.environ.get("STEAM_API_KEY", ""),
        steam_id=os.environ.get("STEAM_ID", "").strip(),
        psn_npsso=os.environ.get("PSN_NPSSO", "").strip(),
        gw2_api_key=os.environ.get("GW2_API_KEY", "").strip(),
        blizzard_client_id=os.environ.get("BLIZZARD_CLIENT_ID", "").strip(),
        blizzard_client_secret=os.environ.get("BLIZZARD_CLIENT_SECRET", "").strip(),
        romm_url=os.environ.get("ROMM_URL", "").strip().rstrip("/"),
        romm_public_url=os.environ.get("ROMM_PUBLIC_URL", "").strip().rstrip("/"),
        romm_user=os.environ.get("ROMM_USER", "").strip(),
        romm_password=os.environ.get("ROMM_PASSWORD", ""),
        ra_user=os.environ.get("RA_USER", "").strip(),
        ra_api_key=os.environ.get("RA_API_KEY", "").strip(),
        timezone=os.environ.get("BI_TIMEZONE", "").strip() or "Europe/Madrid",
    )
