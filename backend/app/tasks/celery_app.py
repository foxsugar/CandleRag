"""Celery 应用定义"""
from celery import Celery
import celery.app.trace as _celery_trace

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


# ── Windows 兼容补丁 ──
# celery 5.4 在 Windows 上默认启用 fast_trace_task 优化路径，该路径依赖
# 线程局部变量 _localized（在 worker 启动线程中初始化）。由于 Windows 下任务
# 实际执行线程与启动线程不同，_localized 为空，导致
#   ValueError: not enough values to unpack (expected 3, got 0)
# 关闭 fast path，回退到 trace_task_ret（慢路径，不依赖线程局部变量）。
_orig_setup_worker_optimizations = _celery_trace.setup_worker_optimizations


def _setup_worker_optimizations_no_fast(app, hostname=None):
    _orig_setup_worker_optimizations(app, hostname)
    app.use_fast_trace_task = False


_celery_trace.setup_worker_optimizations = _setup_worker_optimizations_no_fast
celery_app.use_fast_trace_task = False

# 显式导入任务模块以完成注册。
# 任务文件名为 *_task(s).py（非 tasks.py），autodiscover 无法自动发现；
# 放在文件末尾（celery_app 已定义）可避免与任务模块的循环导入。
# 只要以 -A app.tasks.celery_app 启动 worker，本处 import 即会注册所有任务。
from app.tasks import evaluation_task, document_tasks, memory_tasks  # noqa: E402,F401
