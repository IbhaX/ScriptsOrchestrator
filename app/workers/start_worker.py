"""Production-ready Celery worker configuration and startup script."""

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

def start_worker(queue: str = None, concurrency: int = None):
    """Start Celery worker with production-ready configuration.
    
    Args:
        queue: Specific queue to listen to (optional)
        concurrency: Number of concurrent processes (optional)
    """
    # Set default values
    if not concurrency:
        concurrency = 4  # Default concurrency for production
    
    # Build worker arguments
    worker_args = [
        'worker',
        '--loglevel=info',
        f'--concurrency={concurrency}',
        '--max-tasks-per-child=1000',  # Restart workers after 1000 tasks
        '--time-limit=300',  # Kill tasks after 5 minutes
        '--soft-time-limit=240',  # Soft timeout after 4 minutes
    ]
    
    if queue:
        worker_args.extend(['--queues', queue])
    else:
        # Listen to all configured queues
        queues = ['script_runs', 'scheduler', 'maintenance']
        worker_args.extend(['--queues', ','.join(queues)])
    
    # Add optimization flags
    worker_args.extend([
        '--without-gossip',
        '--without-mingle',
        '--without-heartbeat',
    ])
    
    logger.info(f"Starting Celery worker with args: {worker_args}")
    
    # Start the worker
    celery_app.worker_main(worker_args)

if __name__ == '__main__':
    # Get configuration from environment
    queue = os.getenv('CELERY_WORKER_QUEUE')
    concurrency = int(os.getenv('CELERY_WORKER_CONCURRENCY', '4'))
    
    logger.info(f"Starting worker - Queue: {queue or 'all'}, Concurrency: {concurrency}")
    
    try:
        start_worker(queue, concurrency)
    except KeyboardInterrupt:
        logger.info("Worker stopped by user")
    except Exception as e:
        logger.error(f"Worker failed to start: {e}")
        raise
