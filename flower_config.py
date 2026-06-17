"""Flower Celery monitoring configuration for DOMIQ platform.

Start with:
    celery -A celery_worker flower --conf=flower_config.py
"""

import os

port = int(os.environ.get("FLOWER_PORT", 5555))
basic_auth = [os.environ.get("FLOWER_BASIC_AUTH", "admin:domiq_flower_2026")]
broker = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
max_tasks = 10000
persistent = True
db = "flower.db"
purge_offline_workers = 60
