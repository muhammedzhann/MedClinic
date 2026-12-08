import os
import secrets
from datetime import time, timezone, timedelta

DB_NAME = 'medclinic_db'
DB_CONFIG = {
    'host': os.getenv('MEDCLINIC_DB_HOST', 'localhost'),
    'port': int(os.getenv('MEDCLINIC_DB_PORT', '3306')),
    'user': os.getenv('MEDCLINIC_DB_USER', 'root'),
    'password': os.getenv('MEDCLINIC_DB_PASSWORD', ''),
    'charset': 'utf8mb4',
    'connect_timeout': 5,
    'init_command': "SET time_zone = '+05:00'",
}
SECRET_KEY = os.getenv('MEDCLINIC_SECRET_KEY') or secrets.token_hex(32)
CLINIC_TIMEZONE = timezone(timedelta(hours=5))
WEB_PORT = int(os.getenv('MEDCLINIC_PORT', '8000'))
DEMO_BOOKING_TIME = os.getenv('MEDCLINIC_DEMO_BOOKING_TIME')
if DEMO_BOOKING_TIME:
    DEMO_BOOKING_TIME = time.fromisoformat(DEMO_BOOKING_TIME)
