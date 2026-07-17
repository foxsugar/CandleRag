cd d:\project\rag_learn\backend
REM Use --pool=solo on Windows: the default prefork(billiard) pool triggers a
REM celery 5.4 fast_trace_task thread-local bug (ValueError: not enough values to unpack).
REM -n sets a unique node name to avoid DuplicateNodenameWarning from multiple workers.
C:\Users\Admin\miniconda3\envs\rag\python.exe -m celery -A app.tasks.celery_app worker --loglevel=info --pool=solo -n memory@%%h
