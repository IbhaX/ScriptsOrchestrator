"""Production-ready Flower monitoring service startup script."""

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

def start_flower():
    """Start Flower monitoring service with production-ready configuration."""
    # Build flower arguments
    flower_args = [
        'flower',
        '--broker=' + settings.CELERY_BROKER_URL,
        '--port=5555',
        '--basic_auth=' + os.getenv('FLOWER_BASIC_AUTH', 'admin:admin'),
        '--max_tasks=10000',
        '--max_workers=1000',
        '--format=json',
    ]
    
    # Add security settings for production
    if settings.APP_ENV == 'prod':
        flower_args.extend([
            '--url_prefix=flower',
            '--inspect_timeout=5.0',
        ])
    
    logger.info(f"Starting Flower monitoring with args: {flower_args}")
    
    # Start flower
    celery_app.worker_main(flower_args)

if __name__ == '__main__':
    logger.info("Starting Flower monitoring service")
    
    try:
        start_flower()
    except KeyboardInterrupt:
        logger.info("Flower service stopped by user")
    except Exception as e:
        logger.error(f"Flower service failed to start: {e}")
        raise
