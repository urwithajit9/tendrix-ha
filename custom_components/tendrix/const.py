"""Constants for the Tendrix integration."""

DOMAIN = "tendrix"

CONF_SITE = "site"
CONF_FINGERPRINT = "fingerprint"

DEFAULT_PORT = 8443  # HUB-060

# The hub's own bounds for a manual run (cambium-svc MANUAL_MIN_S / MANUAL_MAX_S, PRD-011).
WATER_MIN_S = 60
WATER_MAX_S = 900
