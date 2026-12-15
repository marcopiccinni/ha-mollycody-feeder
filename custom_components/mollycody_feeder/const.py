"""Constants for the Molly&Cody Smart Feeder integration."""

from __future__ import annotations

DOMAIN = "mollycody_feeder"
TUYA_DOMAIN = "tuya"

CONF_DEVICE_ID = "device_id"
CONF_HOST = "host"

# How many DP changes / raw cloud messages to keep for diagnostics.
MAX_CHANGES = 200
MAX_CLOUD_MESSAGES = 100
# Values longer than this are truncated in entity attributes and diagnostics.
MAX_VALUE_LEN = 300

# Local protocol versions tried when the version is not known from discovery.
LOCAL_VERSIONS = (3.5, 3.4, 3.3)
HEARTBEAT_INTERVAL = 9  # seconds
FULL_STATUS_INTERVAL = 300  # seconds
RECONNECT_DELAY = 30  # seconds
REDISCOVER_DELAY = 120  # seconds

SERVICE_FEED = "feed"
SERVICE_SET_LOCAL_DP = "set_local_dp"
SERVICE_SEND_CLOUD_COMMAND = "send_cloud_command"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_DP = "dp"
ATTR_CODE = "code"
ATTR_VALUE = "value"
ATTR_PORTIONS = "portions"
