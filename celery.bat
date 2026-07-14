cd d:\project\rag_learn\backend
C:\Users\Admin\miniconda3\envs\rag\python.exe -m celery -A app.tasks.celery_app worker --loglevel=info
