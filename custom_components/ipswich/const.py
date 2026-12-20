"""Constants for the Ipswich City Council integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "ipswich"
MANUFACTURER = "Ipswich City Council"
MODEL = "Ipswich Open Data & Disaster Dashboard"

# Config and options keys
CONF_ZONE = "zone"
CONF_RADIUS_KM = "radius_km"
CONF_BUSHFIRE_RADIUS_KM = "bushfire_radius_km"
CONF_EMERGENCY_INTERVAL_MIN = "emergency_interval_min"
CONF_ENVIRONMENT_INTERVAL_MIN = "environment_interval_min"
CONF_COMMUNITY_INTERVAL_HOURS = "community_interval_hours"
CONF_BIN_DAY = "bin_day"
CONF_RECYCLE_WEEK = "recycle_week"

# Defaults and bounds
DEFAULT_ZONE = "zone.home"
DEFAULT_RADIUS_KM = 5.0
DEFAULT_BUSHFIRE_RADIUS_KM = 25.0
DEFAULT_EMERGENCY_INTERVAL = timedelta(minutes=10)
DEFAULT_ENVIRONMENT_INTERVAL = timedelta(minutes=30)
DEFAULT_COMMUNITY_INTERVAL = timedelta(hours=6)
DEFAULT_DAM_REFRESH_INTERVAL = timedelta(hours=6)

MIN_RADIUS_KM = 0.5
MAX_RADIUS_KM = 50.0
MIN_BUSHFIRE_RADIUS_KM = 5.0
MAX_BUSHFIRE_RADIUS_KM = 100.0
MIN_EMERGENCY_INTERVAL_MIN = 5
MAX_EMERGENCY_INTERVAL_MIN = 60
MIN_ENVIRONMENT_INTERVAL_MIN = 15
MAX_ENVIRONMENT_INTERVAL_MIN = 180
MIN_COMMUNITY_INTERVAL_HOURS = 1
MAX_COMMUNITY_INTERVAL_HOURS = 48

# HTTP client tuning
HTTP_TIMEOUT_SECONDS = 15
MAX_CONCURRENT_REQUESTS = 6
HTTP_MAX_RETRIES = 2
HTTP_RETRY_BACKOFF_SECONDS = 0.5

# Device group keys
DEVICE_EMERGENCY = "emergency"
DEVICE_ENVIRONMENT = "environment"
DEVICE_WATER = "water"
DEVICE_COMMUNITY = "community"
DEVICE_HOLIDAYS = "holidays"
DEVICE_WASTE = "waste"

# Ipswich local timezone
LOCAL_TIMEZONE = "Australia/Brisbane"

# Ipswich City Council traffic & road condition feeds (double-JSON encoded)
URL_TRAFFIC_IMS_ROAD = "https://traffic.ipswich.qld.gov.au/dashboard/imsRoad"
URL_TRAFFIC_TMR_ROAD = "https://traffic.ipswich.qld.gov.au/dashboard/tmrRoadData"

# Ipswich City Council Disaster Dashboard (QIT Plus IMS) feeds
DISASTER_BASE_URL = "https://disaster.ipswich.qld.gov.au"
DISASTER_IMS_BASE = f"{DISASTER_BASE_URL}/ims/emd.ipswich.qld.gov.au"
DISASTER_THIRD_PARTY_BASE = f"{DISASTER_BASE_URL}/third-party"

URL_DISASTER_ROADS = f"{DISASTER_IMS_BASE}/roads.json"
URL_EVACUATION_CENTRES = f"{DISASTER_IMS_BASE}/evacuation_centres.json"
URL_COUNCIL_OUTAGES = f"{DISASTER_IMS_BASE}/outages.json"
URL_DISASTER_OPERATIONS = f"{DISASTER_IMS_BASE}/operations.json"
URL_DISASTER_BULLETINS = f"{DISASTER_IMS_BASE}/bulletins.json"

URL_ENERGEX_OUTAGES = (
    f"{DISASTER_THIRD_PARTY_BASE}/energex_unplanned_power_outages.json"
)
URL_QLD_SCHOOL_CLOSURES = f"{DISASTER_THIRD_PARTY_BASE}/qld_school_closures.json"
URL_FIRE_DANGER_V2 = f"{DISASTER_THIRD_PARTY_BASE}/fire_danger_rating_v2.json"
URL_FIRE_DANGER_V1 = f"{DISASTER_THIRD_PARTY_BASE}/fire_danger_rating.json"

# Council filter values matching setting_public.json on the live dashboard
IPSWICH_LGA_FILTER = "ipswich city"
FIRE_DANGER_DISTRICT_V2 = "QLD_FW015"
FIRE_DANGER_DISTRICT_V1 = "QLD_15"

# Queensland Fire Department (QFD) live bushfire warnings GeoJSON
URL_QFD_BUSHFIRE = (
    "https://publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com/"
    "content/Feeds/BushfireCurrentIncidents/bushfireAlert.json"
)

# Bureau of Meteorology (BoM) public feeds (reg.bom.gov.au is the canonical feed host)
URL_BOM_WARNINGS_QLD_RSS = "https://reg.bom.gov.au/fwo/IDZ00056.warnings_qld.xml"
URL_BOM_AMBERLEY_OBS = "https://reg.bom.gov.au/fwo/IDQ60801/IDQ60801.94568.json"
BOM_AMBERLEY_NAME = "Amberley"

# Queensland DESI air quality SEQ XML feed
URL_QLD_AIR_QUALITY_SEQ = (
    "https://apps.des.qld.gov.au/air-quality/xml/feed.php?category=1&region=SEQ"
)

# Seqwater dam levels (key dams supplying and surrounding Ipswich)
URL_SEQWATER_DAMS = "https://www.seqwater.com.au/dam-levels"
SEQWATER_TARGET_DAMS: dict[str, str] = {
    "wivenhoe": "Wivenhoe",
    "somerset": "Somerset",
    "moogerah": "Moogerah",
    "atkinson": "Atkinson",
    "lake_manchester": "Lake Manchester",
}

# Ipswich City Council capital & infrastructure projects GeoJSON
URL_CAPITAL_PROJECTS = (
    "https://maps.ipswich.qld.gov.au/icc/data/Projects_Infrastructure.JSON"
)

# Ipswich library and mobile library sites GeoJSON (data.gov.au CKAN)
URL_LIBRARIES_GEOJSON = (
    "https://data.gov.au/data/dataset/f07db0a8-de52-48c4-a115-9d8a4eca379f/"
    "resource/ef1c895c-ec4f-4e7b-b59b-51d4837eeda9/download/"
    "ipswich-library-locations.geojson"
)

# Queensland public and school holidays
URL_NAGER_HOLIDAYS = "https://date.nager.at/api/v3/PublicHolidays/{year}/AU"
URL_QLD_SCHOOL_HOLIDAYS_ICS = (
    "https://education.qld.gov.au/about/Documents/qld-school-holidays.ics"
)
QLD_COUNTY_CODE = "AU-QLD"

# Manual waste configuration choices
WEEKDAY_OPTIONS: tuple[str, ...] = (
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
)
RECYCLE_WEEK_OPTIONS: tuple[str, ...] = ("WEEK 1", "WEEK 2")
