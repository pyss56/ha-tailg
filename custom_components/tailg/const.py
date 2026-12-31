"""Constants for the TAILG Smart integration."""

from datetime import timedelta

DOMAIN = "tailg"
CONF_TOKEN = "token"
CONF_PHONE = "phone"
CONF_SMS_CODE = "sms_code"
CONF_CAPTCHA_PASS_TOKEN = "captcha_pass_token"
CONF_MAC_CODE = "mac_code"
CONF_PHONE_MODEL = "phone_model"

DEFAULT_PHONE_MODEL = "Home Assistant"
DEFAULT_SCAN_INTERVAL = timedelta(minutes=5)
TAILG_API_URL = "https://www.tailgdd.com/v1/api/"

PLATFORMS = ["sensor", "binary_sensor", "device_tracker", "button"]
