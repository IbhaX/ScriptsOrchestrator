"""Production-ready Celery configuration with monitoring and scaling optimizations."""
import logging
from celery import Celery
from app.config import settings
from app.services.loki import LokiService

logger = logging.getLogger(__name__)
loki_service = LokiService()

# Create Celery app with production configuration
celery_app = Celery(
    "script_scheduler",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

# Production-ready Celery configuration
celery_app.conf.update(
    # Serialization
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    result_expires=3600,  # Results expire after 1 hour
    
    # Timezone
    timezone="UTC",
    enable_utc=True,
    
    # Task optimization
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue=settings.CELERY_TASK_DEFAULT_QUEUE,
    task_default_expires=3600,  # Tasks expire after 1 hour
    task_reject_on_worker_lost=True,
    task_ignore_result=False,
    
    # Worker optimization
    worker_max_tasks_per_child=1000,  # Restart workers after 1000 tasks
    worker_disable_rate_limits=False,
    worker_log_color=False,
    
    # Monitoring and visibility
    worker_send_task_events=True,
    task_send_sent_event=True,
    
    # Error handling
    task_default_retry_delay=60,  # Retry after 60 seconds
    task_max_retries=3,
    task_default_retry_policy={
        'max_retries': 3,
        'interval_start': 0,
        'interval_step': 60,
        'interval_max': 300,
    },
    
    # Broker connection settings
    broker_connection_retry_on_startup=True,
    broker_connection_retry=True,
    broker_connection_max_retries=10,
    
    # Result backend settings
    result_backend_transport_options={
        'master_name': 'mymaster',
    },
    
    # Security
    worker_hijack_root_logger=False,
    
    # Performance
    broker_pool_limit=10,  # Connection pool limit
    result_backend_pool_limit=10,
)

# Configure queues for different task types
celery_app.conf.task_routes = {
    'app.workers.tasks.execute_script': {'queue': 'script_runs'},
    'app.workers.tasks.evaluate_and_dispatch': {'queue': 'scheduler'},
    'app.workers.tasks.cleanup_containers': {'queue': 'maintenance'},
}

# Configure queue priorities
celery_app.conf.task_default_priority = 5
celery_app.conf.task_inherit_parent_priority = True

# Configure monitoring signals
from celery.signals import worker_ready, worker_shutdown, task_failure, task_success

@worker_ready.connect
def worker_ready_handler(sender=None, **kwargs):
    """Log when worker becomes ready."""
    worker_name = getattr(sender, 'hostname', 'unknown')
    logger.info(f"Celery worker ready: {sender}")
    loki_service.push_celery_log(
        worker_name=worker_name,
        task_id="startup",
        task_name="worker_ready",
        message=f"Celery worker {worker_name} is ready",
        level="INFO"
    )

@worker_shutdown.connect
def worker_shutdown_handler(sender=None, **kwargs):
    """Log when worker shuts down."""
    worker_name = getattr(sender, 'hostname', 'unknown')
    logger.info(f"Celery worker shutting down: {sender}")
    loki_service.push_celery_log(
        worker_name=worker_name,
        task_id="shutdown",
        task_name="worker_shutdown",
        message=f"Celery worker {worker_name} is shutting down",
        level="INFO"
    )

@task_failure.connect
def task_failure_handler(sender, task_id, exception, traceback, einfo, **kwargs):
    """Log task failures for monitoring."""
    worker_name = getattr(sender, 'hostname', 'unknown')
    logger.error(
        f"Task failed: {sender.name} - ID: {task_id} - Error: {exception} - "
        f"Traceback: {traceback}"
    )
    loki_service.push_celery_log(
        worker_name=worker_name,
        task_id=task_id,
        task_name=sender.name,
        message=f"Task failed: {str(exception)}",
        level="ERROR"
    )
    loki_service.push_error_log(
        component="celery",
        error_type=type(exception).__name__,
        error_message=str(exception),
        task_id=task_id,
        task_name=sender.name,
        worker_name=worker_name
    )

@task_success.connect
def task_success_handler(sender, result, **kwargs):
    """Log task successes for monitoring."""
    worker_name = getattr(sender, 'hostname', 'unknown')
    logger.info(f"Task completed successfully: {sender.name} - Result: {result}")
    loki_service.push_celery_log(
        worker_name=worker_name,
        task_id=kwargs.get('task_id', 'unknown'),
        task_name=sender.name,
        message=f"Task completed successfully: {str(result)[:100]}",
        level="INFO"
    )
