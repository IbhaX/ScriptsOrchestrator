"""Production-ready Celery Beat configuration and startup script."""

import os
import logging
from app.workers.celery_app import celery_app
from app.config import settings

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def start_beat():
    """Start Celery Beat scheduler with production-ready configuration."""
    # Build beat arguments
    beat_args = [
        'beat',
        '--loglevel=info',
        '--pidfile=/tmp/celerybeat.pid',
        '--schedule=/tmp/celerybeat-schedule',
        '--max-interval=60.0',  # Don't check more often than 60 seconds
    ]
    
    logger.info(f"Starting Celery Beat with args: {beat_args}")
    
    # Start the beat scheduler
    celery_app.worker_main(beat_args)

if __name__ == '__main__':
    logger.info("Starting Celery Beat scheduler")
    
    try:
        start_beat()
    except KeyboardInterrupt:
        logger.info("Beat scheduler stopped by user")
    except Exception as e:
        logger.error(f"Beat scheduler failed to start: {e}")
        raise
