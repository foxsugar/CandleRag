"""Celery 应用定义"""
from celery import Celery

from app.config.settings import settings

celery_app = Celery(
    "rag_agent",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

# 显式导入任务模块以完成注册。
# 任务文件名为 *_task(s).py（非 tasks.py），autodiscover 无法自动发现；
# 放在文件末尾（celery_app 已定义）可避免与任务模块的循环导入。
# 只要以 -A app.tasks.celery_app 启动 worker，本处 import 即会注册所有任务。
from app.tasks import evaluation_task, document_tasks  # noqa: E402,F401
