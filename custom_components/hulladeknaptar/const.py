"""Constants for the Hulladéknaptár integration."""
from __future__ import annotations

DOMAIN = "hulladeknaptar"
VERSION = "0.1.0"
CARD_URL = f"/{DOMAIN}/hulladeknaptar-card.js"
EVENT_REMINDER = f"{DOMAIN}_emlekezteto"
SERVICE_OUT = "kitettem"
ACTION_OUT = "HULLADEKNAPTAR_KITETTEM_"  # the button of the phone notification

CONF_SOURCE = "forras"
ONLINE, PDF, MANUAL = "online", "pdf", "kezi"
CONF_PROVIDER = "szolgaltato"
CONF_PLACE = "cim"  # what the provider has to know: telepules, utca, korzet, kerulet, hazszam

# options
CONF_PDF_DAYS = "pdf_napok"
CONF_RULES = "szabalyok"
CONF_MOVES = "athelyezesek"
CONF_TIME = "emlekezteto_ido"
CONF_NOTIFY = "emlekezteto_kinek"
DEFAULT_TIME = "18:00:00"
