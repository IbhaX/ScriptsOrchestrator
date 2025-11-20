from celery.schedules import crontab
from app.workers.celery_app import celery_app
from app.workers.tasks import evaluate_and_dispatch

celery_app.conf.beat_schedule = {
    "dispatch-cron-scripts": {
        "task": "app.workers.tasks.evaluate_and_dispatch",
        "schedule": 60.0,  # every 60 seconds
    },
}
