# 生产部署文档

## 1. 部署架构

```
                        ┌──────────────┐
                        │    Nginx     │
                        │  (反向代理)   │
                        └──────┬───────┘
                      ┌────────┴────────┐
                      ▼                 ▼
              ┌─────────────┐   ┌──────────────┐
              │  Backend    │   │   Frontend    │
              │  (FastAPI)  │   │  (Vue SPA)    │
              │  port 8000  │   │   port 80     │
              └──────┬──────┘   └──────┬───────┘
                     │                 │
                     ▼                 ▼
              ┌─────────────┐   ┌──────────────┐
              │   MySQL     │   │    Redis     │
              │   port 3306 │   │   port 6379  │
              └─────────────┘   └──────┬───────┘
                                       │
                                       ▼
                                ┌──────────────┐
                                │   Chroma     │
                                │   port 8000  │
                                └──────────────┘
                                ┌──────────────┐
                                │   MinIO      │
                                │   port 9000  │
                                └──────────────┘
```

> 注：本仓库 `docker-compose.yml` 将 backend 映射到宿主机 `8001`、frontend 映射到 `3000`、Chroma `8000`、MinIO `9000/9001`、MySQL `3306`、Redis `6379`。

## 2. 环境要求

- **CPU**：4 核以上；**内存**：8GB+（16GB 推荐）；**磁盘**：50GB+（SSD 推荐）
- **Docker**：24.0+；**Docker Compose**：2.20+
- 操作系统：Ubuntu 22.04 / CentOS 8+ / Windows Server 2019+

## 3. 环境变量

复制 `.env.example` 为 `.env` 并填写。关键项：

- `MYSQL_ROOT_PASSWORD`、`DATABASE_URL`（由 compose 自动拼接）
- `LITELLM_API_KEY` / `LITELLM_API_BASE`：LLM 网关
- `EMBEDDING_MODEL`（建议本地 Ollama `bge-m3`）
- `SECRET_KEY`：**生产务必用 `openssl rand -hex 32` 生成随机串**
- `CORS_ORIGINS`：填写前端域名

## 4. 一键部署（Docker Compose）

```bash
git clone https://github.com/<your-org>/CandleRag.git && cd CandleRag
cp .env.example .env
# 编辑 .env

docker compose up -d
docker compose logs -f backend
```

### 数据库建表

应用启动时由 `init_db()` 自动建表/校验（含 `db/init.sql` 表结构与少量幂等 ALTER），**无需手动执行 alembic**。

### 初始化默认管理员

```bash
docker compose exec backend python -c "
from app.db.session import async_session
from app.db.models.user import User
from app.core.auth import get_password_hash
import asyncio

async def init_admin():
    async with async_session() as db:
        db.add(User(
            username='admin', email='admin@example.com',
            hashed_password=get_password_hash('admin123456'),
            display_name='管理员', is_superuser=True,
        ))
        await db.commit()
        print('Admin created: admin / admin123456')

asyncio.run(init_admin())
"
```

### 验证

| 服务 | 地址 |
|------|------|
| 前端 | http://localhost:3000 |
| API 文档 | http://localhost:8001/docs |
| 健康检查 | http://localhost:8001/api/v1/health |
| MinIO 控制台 | http://localhost:9001 |

## 5. 安全配置

### 5.1 Nginx 反向代理

```nginx
upstream backend { server backend:8000; }
upstream frontend { server frontend:80; }

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;

    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    # API 代理（SSE 需关闭缓冲）
    location /api/ {
        proxy_pass http://backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 86400s;
    }

    # 前端
    location / {
        proxy_pass http://frontend;
        proxy_set_header Host $host;
    }
}

server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}
```

### 5.2 JWT 密钥

```bash
openssl rand -hex 32
```

### 5.3 数据库安全

```sql
CREATE USER 'rag_agent'@'%' IDENTIFIED BY 'secure_password';
GRANT ALL PRIVILEGES ON rag_agent.* TO 'rag_agent'@'%';
FLUSH PRIVILEGES;
```

## 6. 性能优化

- **异步处理**：文档解析经 Celery 异步，不阻塞 API。
- **Nginx**：`client_max_body_size 100M;`（大文件上传）、开启 gzip。
- **连接池**：生产建议使用 SQLAlchemy 连接池。
- **缓存**：Redis 缓存分析数据（语义缓存亦可走 Redis）。

## 7. 监控与日志

- **LangFuse**：配置 `LANGFUSE_*` 即启用 LLM 调用追踪。
- **日志**：`docker compose logs -f --tail=100 backend` / `worker`。
- **健康检查**：`curl https://your-domain.com/api/v1/health` → `{"status":"ok",...}`。

## 8. 备份与恢复

```bash
# MySQL
docker exec <mysql> mysqldump -u root -p rag_agent > backup_$(date +%Y%m%d).sql
# Chroma
tar -czf chroma_backup_$(date +%Y%m%d).tar.gz <chroma_persist_dir>
```

恢复时分别导入 SQL 与解压 Chroma 目录。

## 9. 常见问题

- **前端白屏**：检查 Nginx 与后端健康 `curl http://localhost:8001/api/v1/health`。
- **文档处理失败**：查看 `docker compose logs worker` 与 Redis 连接。
- **401 认证失败**：检查 `SECRET_KEY` 与 token 是否过期。
- **上传文件过大**：调大 Nginx `client_max_body_size`。

## 10. 版本升级

```bash
git pull origin main
docker compose build --no-cache backend frontend
docker compose up -d
# 应用启动会自动补齐表结构，无需 alembic
```
