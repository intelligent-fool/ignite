"""
IGNITE Background Job Manager

Provides async job execution with status tracking and email notifications.
Jobs run in background threads so the UI remains responsive.
"""

import threading
import queue
import uuid
import time
import json
import os
import smtplib
import logging
from datetime import datetime
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass, field, asdict
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from enum import Enum

logger = logging.getLogger('IGNITE.JobManager')

# Job storage directory
JOB_OUTPUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    '..', 'job_outputs'
)


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobType(Enum):
    GICI_DEBUG = "gici_debug"
    PRECHECKS = "prechecks"
    FACTORY_IMAGE = "factory_image"
    CTO_CONFIG = "cto_config"
    FULL_WORKFLOW = "full_workflow"


@dataclass
class Job:
    """Represents a background job"""
    id: str
    job_type: str
    status: str = JobStatus.PENDING.value
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    progress: int = 0
    message: str = ""
    input_params: Dict[str, Any] = field(default_factory=dict)
    result: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    notify_email: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EmailConfig:
    """Email notification configuration"""
    smtp_server: str = "smtp.nokia.com"
    smtp_port: int = 25
    use_tls: bool = False
    username: Optional[str] = None
    password: Optional[str] = None
    from_address: str = "ignite-noreply@nokia.com"
    
    @classmethod
    def from_dict(cls, data: dict) -> 'EmailConfig':
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


class JobManager:
    """
    Manages background job execution with threading.
    
    Features:
    - Async job submission
    - Status tracking
    - Progress updates
    - Email notifications on completion
    - Job history persistence
    """
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self._initialized = True
        self.jobs: Dict[str, Job] = {}
        self.job_queue = queue.Queue()
        self.max_workers = 3
        self.workers: List[threading.Thread] = []
        self.running = True
        self.email_config = EmailConfig()
        
        # Ensure output directory exists
        os.makedirs(JOB_OUTPUT_DIR, exist_ok=True)
        
        # Load persisted jobs
        self._load_jobs()
        
        # Start worker threads
        self._start_workers()
        
        logger.info(f"JobManager initialized with {self.max_workers} workers")
    
    def _start_workers(self):
        """Start background worker threads"""
        for i in range(self.max_workers):
            worker = threading.Thread(target=self._worker_loop, daemon=True, name=f"JobWorker-{i}")
            worker.start()
            self.workers.append(worker)
    
    def _worker_loop(self):
        """Worker thread main loop"""
        while self.running:
            try:
                # Get job from queue with timeout
                job_id, func, args, kwargs = self.job_queue.get(timeout=1)
                
                job = self.jobs.get(job_id)
                if not job or job.status == JobStatus.CANCELLED.value:
                    continue
                
                # Execute job
                self._execute_job(job, func, args, kwargs)
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.exception(f"Worker error: {e}")
    
    def _execute_job(self, job: Job, func: Callable, args: tuple, kwargs: dict):
        """Execute a single job"""
        job.status = JobStatus.RUNNING.value
        job.started_at = datetime.now().isoformat()
        job.message = "Job started"
        self._save_job(job)
        
        try:
            # Execute the job function
            result = func(*args, **kwargs, job=job)
            
            job.status = JobStatus.COMPLETED.value
            job.completed_at = datetime.now().isoformat()
            job.result = result if isinstance(result, dict) else {'data': result}
            job.progress = 100
            job.message = "Job completed successfully"
            
        except Exception as e:
            logger.exception(f"Job {job.id} failed: {e}")
            job.status = JobStatus.FAILED.value
            job.completed_at = datetime.now().isoformat()
            job.error = str(e)
            job.message = f"Job failed: {str(e)}"
        
        finally:
            self._save_job(job)
            
            # Send email notification if configured
            if job.notify_email:
                self._send_notification(job)
    
    def submit_job(
        self,
        job_type: JobType,
        func: Callable,
        args: tuple = (),
        kwargs: dict = None,
        input_params: dict = None,
        notify_email: str = None
    ) -> Job:
        """
        Submit a new background job
        
        Args:
            job_type: Type of job (for categorization)
            func: Function to execute
            args: Positional arguments for func
            kwargs: Keyword arguments for func
            input_params: Input parameters (for display/logging)
            notify_email: Email to notify on completion
            
        Returns:
            Job object with assigned ID
        """
        kwargs = kwargs or {}
        
        job = Job(
            id=str(uuid.uuid4())[:8],
            job_type=job_type.value,
            input_params=input_params or {},
            notify_email=notify_email
        )
        
        self.jobs[job.id] = job
        self._save_job(job)
        
        # Add to queue
        self.job_queue.put((job.id, func, args, kwargs))
        
        logger.info(f"Job {job.id} submitted: {job_type.value}")
        return job
    
    def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID"""
        return self.jobs.get(job_id)
    
    def get_all_jobs(self, limit: int = 50) -> List[Job]:
        """Get all jobs, most recent first"""
        jobs = list(self.jobs.values())
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return jobs[:limit]
    
    def get_jobs_by_type(self, job_type: JobType) -> List[Job]:
        """Get jobs filtered by type"""
        return [j for j in self.jobs.values() if j.job_type == job_type.value]
    
    def get_running_jobs(self) -> List[Job]:
        """Get currently running jobs"""
        return [j for j in self.jobs.values() if j.status == JobStatus.RUNNING.value]
    
    def cancel_job(self, job_id: str) -> bool:
        """Cancel a pending job"""
        job = self.jobs.get(job_id)
        if not job:
            return False
        
        if job.status == JobStatus.PENDING.value:
            job.status = JobStatus.CANCELLED.value
            job.completed_at = datetime.now().isoformat()
            job.message = "Job cancelled by user"
            self._save_job(job)
            return True
        
        return False
    
    def update_progress(self, job_id: str, progress: int, message: str = None):
        """Update job progress (called from within job function)"""
        job = self.jobs.get(job_id)
        if job:
            job.progress = min(100, max(0, progress))
            if message:
                job.message = message
            self._save_job(job)
    
    def configure_email(self, config: dict):
        """Configure email settings"""
        self.email_config = EmailConfig.from_dict(config)
        logger.info(f"Email configured: {self.email_config.smtp_server}")
    
    def _send_notification(self, job: Job):
        """Send email notification for completed job"""
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = f"[IGNITE] Job {job.id} - {job.status.upper()}"
            msg['From'] = self.email_config.from_address
            msg['To'] = job.notify_email
            
            # Plain text version
            text = f"""
IGNITE Job Notification
=======================

Job ID: {job.id}
Type: {job.job_type}
Status: {job.status.upper()}
Started: {job.started_at}
Completed: {job.completed_at}

Message: {job.message}

Input Parameters:
{json.dumps(job.input_params, indent=2)}

{'Error: ' + job.error if job.error else ''}

---
This is an automated notification from IGNITE.
            """
            
            # HTML version
            status_color = "#27AE60" if job.status == "completed" else "#E74C3C"
            html = f"""
<html>
<head>
<style>
    body {{ font-family: Arial, sans-serif; }}
    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
    .header {{ background: #FF6B35; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
    .content {{ background: #f5f5f5; padding: 20px; border-radius: 0 0 8px 8px; }}
    .status {{ display: inline-block; padding: 5px 15px; border-radius: 4px; color: white; background: {status_color}; }}
    .section {{ background: white; padding: 15px; margin: 10px 0; border-radius: 4px; }}
    pre {{ background: #2C3E50; color: #ECF0F1; padding: 10px; border-radius: 4px; overflow-x: auto; }}
</style>
</head>
<body>
<div class="container">
    <div class="header">
        <h1>IGNITE Job Notification</h1>
    </div>
    <div class="content">
        <div class="section">
            <h3>Job Details</h3>
            <p><strong>Job ID:</strong> {job.id}</p>
            <p><strong>Type:</strong> {job.job_type}</p>
            <p><strong>Status:</strong> <span class="status">{job.status.upper()}</span></p>
            <p><strong>Started:</strong> {job.started_at}</p>
            <p><strong>Completed:</strong> {job.completed_at}</p>
        </div>
        <div class="section">
            <h3>Message</h3>
            <p>{job.message}</p>
        </div>
        <div class="section">
            <h3>Input Parameters</h3>
            <pre>{json.dumps(job.input_params, indent=2)}</pre>
        </div>
        {'<div class="section"><h3>Error</h3><pre>' + job.error + '</pre></div>' if job.error else ''}
        {'<div class="section"><h3>Result Summary</h3><pre>' + json.dumps(job.result, indent=2)[:2000] + '</pre></div>' if job.result else ''}
    </div>
</div>
</body>
</html>
            """
            
            msg.attach(MIMEText(text, 'plain'))
            msg.attach(MIMEText(html, 'html'))
            
            # Send email
            with smtplib.SMTP(self.email_config.smtp_server, self.email_config.smtp_port) as server:
                if self.email_config.use_tls:
                    server.starttls()
                if self.email_config.username and self.email_config.password:
                    server.login(self.email_config.username, self.email_config.password)
                server.send_message(msg)
            
            logger.info(f"Notification sent for job {job.id} to {job.notify_email}")
            
        except Exception as e:
            logger.error(f"Failed to send notification for job {job.id}: {e}")
    
    def _save_job(self, job: Job):
        """Persist job to disk"""
        filepath = os.path.join(JOB_OUTPUT_DIR, f"job_{job.id}.json")
        try:
            with open(filepath, 'w') as f:
                json.dump(job.to_dict(), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save job {job.id}: {e}")
    
    def _load_jobs(self):
        """Load persisted jobs from disk"""
        try:
            for filename in os.listdir(JOB_OUTPUT_DIR):
                if filename.startswith('job_') and filename.endswith('.json'):
                    filepath = os.path.join(JOB_OUTPUT_DIR, filename)
                    with open(filepath, 'r') as f:
                        data = json.load(f)
                        job = Job(**data)
                        # Don't re-queue old running jobs
                        if job.status == JobStatus.RUNNING.value:
                            job.status = JobStatus.FAILED.value
                            job.error = "Job interrupted by restart"
                        self.jobs[job.id] = job
            
            logger.info(f"Loaded {len(self.jobs)} jobs from disk")
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.error(f"Failed to load jobs: {e}")
    
    def shutdown(self):
        """Gracefully shutdown job manager"""
        self.running = False
        for worker in self.workers:
            worker.join(timeout=5)
        logger.info("JobManager shutdown complete")


# Singleton instance
job_manager = JobManager()


# Convenience functions
def submit_gici_debug_job(func, params: dict, notify_email: str = None) -> Job:
    """Submit a GICI debug job"""
    return job_manager.submit_job(
        job_type=JobType.GICI_DEBUG,
        func=func,
        kwargs=params,
        input_params=params,
        notify_email=notify_email
    )


def submit_prechecks_job(func, params: dict, notify_email: str = None) -> Job:
    """Submit a prechecks job"""
    return job_manager.submit_job(
        job_type=JobType.PRECHECKS,
        func=func,
        kwargs=params,
        input_params=params,
        notify_email=notify_email
    )


def submit_workflow_job(func, params: dict, notify_email: str = None) -> Job:
    """Submit a full workflow job"""
    return job_manager.submit_job(
        job_type=JobType.FULL_WORKFLOW,
        func=func,
        kwargs=params,
        input_params=params,
        notify_email=notify_email
    )
