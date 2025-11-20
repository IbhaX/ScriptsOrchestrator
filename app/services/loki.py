"""Enhanced Loki service for comprehensive log aggregation.

Captures all logs from:
- Application logs (FastAPI, Celery workers, Beat)
- Script execution container logs (stdout/stderr)
- System and performance logs
- Security and audit logs
"""

import asyncio
import httpx
import json
import logging
import time
from datetime import datetime, timezone
from typing import List, Optional, AsyncGenerator, Dict, Any
from queue import Queue, Empty
import threading
from app.config import settings
from app.schemas.log import LogEntry
from app.middleware.logging import get_logger

logger = get_logger(__name__)


class LokiLogBuffer:
    """Thread-safe buffer for batching logs before sending to Loki."""
    
    def __init__(self, max_size: int = 1000, flush_interval: int = 10):
        self.max_size = max_size
        self.flush_interval = flush_interval
        self.buffer = Queue()
        self.last_flush = time.time()
        self._lock = threading.Lock()
        self._flush_thread = None
        self._running = False
    
    def start(self):
        """Start the background flush thread."""
        if not self._running:
            self._running = True
            self._flush_thread = threading.Thread(target=self._flush_loop, daemon=True)
            self._flush_thread.start()
            logger.info("Loki log buffer started")
    
    def stop(self):
        """Stop the background flush thread."""
        self._running = False
        if self._flush_thread:
            self._flush_thread.join(timeout=5)
        # Flush remaining logs
        self._flush_buffer()
        logger.info("Loki log buffer stopped")
    
    def add_log(self, labels: dict, timestamp: datetime, message: str):
        """Add a log entry to the buffer."""
        log_entry = {
            "labels": labels,
            "timestamp": timestamp,
            "message": message
        }
        try:
            self.buffer.put_nowait(log_entry)
        except:
            # Buffer full, drop oldest log
            try:
                self.buffer.get_nowait()
                self.buffer.put_nowait(log_entry)
            except:
                logger.warning("Loki log buffer overflow, dropping log entry")
    
    def _flush_loop(self):
        """Background thread that periodically flushes logs to Loki."""
        while self._running:
            try:
                time.sleep(1)
                current_time = time.time()
                
                # Flush if interval reached or buffer is getting full
                if (current_time - self.last_flush >= self.flush_interval or 
                    self.buffer.qsize() >= self.max_size // 2):
                    self._flush_buffer()
                    self.last_flush = current_time
                    
            except Exception as e:
                logger.error(f"Loki flush loop error: {e}")
    
    def _flush_buffer(self):
        """Flush all buffered logs to Loki."""
        if self.buffer.empty():
            return
        
        logs_by_stream = {}
        
        # Collect logs by stream (labels)
        while not self.buffer.empty():
            try:
                log_entry = self.buffer.get_nowait()
                labels_key = json.dumps(log_entry["labels"], sort_keys=True)
                
                if labels_key not in logs_by_stream:
                    logs_by_stream[labels_key] = {
                        "labels": log_entry["labels"],
                        "values": []
                    }
                
                logs_by_stream[labels_key]["values"].append(
                    [int(log_entry["timestamp"].timestamp() * 1e9), log_entry["message"]]
                )
                
            except Empty:
                break
        
        # Send to Loki
        if logs_by_stream:
            self._send_to_loki(logs_by_stream)
    
    def _send_to_loki(self, logs_by_stream: Dict[str, Any]):
        """Send batched logs to Loki."""
        payload = {
            "streams": [
                {
                    "stream": stream_data["labels"],
                    "values": stream_data["values"]
                }
                for stream_data in logs_by_stream.values()
            ]
        }
        
        try:
            with httpx.Client(timeout=settings.LOKI_TIMEOUT) as client:
                resp = client.post(settings.LOKI_PUSH_URL, json=payload)
                resp.raise_for_status()
                logger.debug(f"Sent {len(payload['streams'])} streams to Loki")
        except Exception as e:
            logger.error(f"Failed to send logs to Loki: {e}")
            # In production, you might want to implement a retry mechanism or dead letter queue


class LokiService:
    """Enhanced Loki service for comprehensive log aggregation."""
    
    def __init__(self):
        self.push_url = settings.LOKI_PUSH_URL
        self.query_url = settings.LOKI_QUERY_URL
        self.buffer = LokiLogBuffer(
            max_size=settings.LOKI_BATCH_SIZE,
            flush_interval=10  # Flush every 10 seconds
        )
        # Start the buffer when service is created
        self.buffer.start()
        
        # Default labels for all logs
        self.default_labels = {
            "service": "script-scheduler",
            "environment": settings.APP_ENV.value,
            "version": "1.0.0"
        }
    
    def __del__(self):
        """Cleanup when service is destroyed."""
        if hasattr(self, 'buffer'):
            self.buffer.stop()
    
    def push_logs(self, labels: dict, lines: List[tuple[datetime, str]]):
        """Push logs to Loki (legacy method for compatibility)."""
        for timestamp, message in lines:
            self.push_single_log(labels, timestamp, message)
    
    def push_single_log(self, labels: dict, timestamp: datetime, message: str):
        """Push a single log entry to Loki with buffering."""
        # Merge with default labels
        merged_labels = {**self.default_labels, **labels}
        self.buffer.add_log(merged_labels, timestamp, message)
    
    def push_application_log(self, level: str, message: str, **kwargs):
        """Push application-level log to Loki."""
        labels = {
            "component": "application",
            "level": level,
            **kwargs
        }
        self.push_single_log(labels, datetime.now(timezone.utc), message)
    
    def push_script_log(self, run_id: str, script_id: str, script_name: str, 
                       container_id: str, message: str, stream: str = "stdout"):
        """Push script execution log to Loki."""
        labels = {
            "component": "script-execution",
            "run_id": run_id,
            "script_id": script_id,
            "script_name": script_name,
            "container_id": container_id,
            "stream": stream
        }
        self.push_single_log(labels, datetime.now(timezone.utc), message)
    
    def push_celery_log(self, worker_name: str, task_id: str, task_name: str, 
                       message: str, level: str = "INFO"):
        """Push Celery worker/task log to Loki."""
        labels = {
            "component": "celery",
            "worker_name": worker_name,
            "task_id": task_id,
            "task_name": task_name,
            "level": level
        }
        self.push_single_log(labels, datetime.now(timezone.utc), message)
    
    def push_security_log(self, event_type: str, user_id: str = None, 
                         ip_address: str = None, message: str = ""):
        """Push security event log to Loki."""
        labels = {
            "component": "security",
            "event_type": event_type,
            "user_id": user_id or "anonymous",
            "ip_address": ip_address or "unknown"
        }
        self.push_single_log(labels, datetime.now(timezone.utc), message)
    
    def push_performance_log(self, metric_name: str, value: float, 
                            unit: str = "", **kwargs):
        """Push performance metric log to Loki."""
        labels = {
            "component": "performance",
            "metric_name": metric_name,
            "unit": unit,
            **kwargs
        }
        message = f"{metric_name}={value}{unit}"
        self.push_single_log(labels, datetime.now(timezone.utc), message)
    
    def push_error_log(self, component: str, error_type: str, 
                      error_message: str, **kwargs):
        """Push error log to Loki."""
        labels = {
            "component": component,
            "level": "ERROR",
            "error_type": error_type,
            **kwargs
        }
        self.push_single_log(labels, datetime.now(timezone.utc), error_message)

    def get_logs_for_run(
        self,
        run_id: str,
        from_ts: Optional[datetime] = None,
        to_ts: Optional[datetime] = None,
        limit: int = 1000,
        direction: str = "forward",
    ) -> List[LogEntry]:
        # Build LogQL
        query = f'{{run_id="{run_id}"}}'
        params = {"query": query, "limit": limit}
        if from_ts:
            params["start"] = str(int(from_ts.timestamp()))
        if to_ts:
            params["end"] = str(int(to_ts.timestamp()))
        try:
            with httpx.Client() as client:
                resp = client.get(f"{self.query_url}/query_range", params=params)
                resp.raise_for_status()
                data = resp.json()
                entries = []
                for stream in data.get("data", {}).get("result", []):
                    for ts, line in stream.get("values", []):
                        dt = datetime.fromtimestamp(int(ts) / 1e9, tz=timezone.utc)
                        entries.append(LogEntry(timestamp=dt, stream=stream.get("stream", {}).get("stream", "stdout"), message=line))
                if direction == "backward":
                    entries.reverse()
                return entries
        except Exception as e:
            print(f"Loki query failed: {e}")
            return []

    async def tail_logs_for_run(self, run_id: str) -> AsyncGenerator[LogEntry, None]:
        # Simplified: poll Loki every 2s for new logs
        last_ts = datetime.utcnow()
        while True:
            entries = self.get_logs_for_run(run_id, from_ts=last_ts, limit=100, direction="forward")
            for entry in entries:
                last_ts = entry.timestamp
                yield entry
            await asyncio.sleep(2)
