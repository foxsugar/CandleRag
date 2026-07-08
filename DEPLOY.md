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
              │  (FastAPI)  │   │  (Nuxt 3 SSG) │
              │  port 8000  │   │   port 3000   │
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
                                │   port 8001  │
                                └──────────────┘
```

## 2. 环境要求

### 2.1 服务器要求
- **CPU**: 4 核以上
- **内存**: 8GB 以上（16GB 推荐）
- **磁盘**: 50GB 以上（SSD 推荐）
- **操作系统**: Ubuntu 22.04 / CentOS 8+ / Windows Server 2019+
- **Docker**: 24.0+
- **Docker Compose**: 2.20+

### 2.2 依赖服务
| 服务 | 版本 | 说明 |
|------|------|------|
| MySQL | 8.0+ | 元数据存储 |
| Chroma | 最新 | 向量数据库 |
| Redis | 7+ | 缓存 + Celery Broker |
| MinIO | 最新 | 对象存储（可选） |

## 3. 环境变量配置

创建 `.env` 文件：

```bash
# 数据库
MYSQL_ROOT_PASSWORD=your_secure_password_here
DATABASE_URL=mysql+asyncmy://root:your_secure_password_here@mysql:3306/rag_agent?charset=utf8mb4

# Chroma
CHROMA_HOST=chroma
CHROMA_PORT=8000
CHROMA_PERSIST_DIR=/chroma_data

# Redis
REDIS_URL=redis://redis:6379/0

# MinIO
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin
MINIO_BUCKET=rag-documents

# LLM
LITELLM_API_KEY=sk-your-api-key
LITELLM_API_BASE=https://api.openai.com/v1

# JWT 密钥 (生产环境务必修改为随机字符串)
SECRET_KEY=your-random-secret-key-at-least-32-chars

# Embedding
EMBEDDING_MODEL=bge-m3
EMBEDDING_DIMENSION=1024

# LangFuse (可选)
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=https://cloud.langfuse.com

# 配置
DEBUG=false
CORS_ORIGINS=["https://your-domain.com"]
```

## 4. 一键部署（Docker Compose）

```bash
# 1. 克隆项目
git clone <your-repo-url> /opt/rag-agent
cd /opt/rag-agent

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入真实配置

# 3. 启动所有服务
docker compose up -d

# 4. 查看日志
docker compose logs -f backend
docker compose logs -f frontend

# 5. 执行数据库迁移
docker compose exec backend alembic upgrade head

# 6. 初始化默认管理员账号
docker compose exec backend python -c "
from app.db.session import async_session
from app.db.models.user import User
from app.core.auth import get_password_hash
import asyncio

async def init_admin():
    async with async_session() as db:
        user = User(
            username='admin',
            email='admin@example.com',
            hashed_password=get_password_hash('admin123456'),
            display_name='管理员',
            is_superuser=True,
        )
        db.add(user)
        await db.commit()
        print('Admin user created: admin / admin123456')

asyncio.run(init_admin())
"
```

### 4.1 验证部署

访问以下 URL 验证服务正常运行：

| 服务 | URL |
|------|-----|
| 前端 | http://your-domain.com |
| API 文档 | http://your-domain.com/api/v1/docs |
| 健康检查 | http://your-domain.com/api/v1/health |
| MinIO 控制台 | http://your-domain.com:9001 |
| Chroma | http://your-domain.com:8001 |

## 5. 安全配置

### 5.1 Nginx 反向代理配置

```nginx
upstream backend {
    server backend:8000;
}

upstream frontend {
    server frontend:3000;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;

    # 安全头
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    # API 代理
    location /api/ {
        proxy_pass http://backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE 支持 - 禁用缓冲
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 86400s;
    }

    # 前端代理
    location / {
        proxy_pass http://frontend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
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
# 生成安全的 JWT 密钥
openssl rand -hex 32
```

### 5.3 数据库安全

```sql
-- 创建专用数据库用户（不要在配置文件使用 root）
CREATE USER 'rag_agent'@'%' IDENTIFIED BY 'secure_password';
GRANT ALL PRIVILEGES ON rag_agent.* TO 'rag_agent'@'%';
FLUSH PRIVILEGES;
```

## 6. 性能优化

### 6.1 MySQL 优化

```sql
-- 添加常用查询索引
ALTER TABLE messages ADD INDEX idx_conversation_role (conversation_id, role);
ALTER TABLE documents ADD INDEX idx_kb_status (kb_id, status);
ALTER TABLE message_feedback ADD INDEX idx_message_id (message_id);
ALTER TABLE knowledge_annotations ADD INDEX idx_kb_id (kb_id);
```

### 6.2 Nginx 优化

```nginx
# 在 http 块中配置
client_max_body_size 100M;          # 大文件上传支持
proxy_buffers 8 16k;               # 缓冲配置
proxy_buffer_size 32k;

# Gzip 压缩
gzip on;
gzip_types text/plain application/json text/css application/javascript;
gzip_min_length 1000;
```

### 6.3 后端优化

- **异步处理**: 文档解析通过 Celery 异步处理，不阻塞 API
- **连接池**: 生产环境建议使用 SQLAlchemy 连接池
- **缓存**: 启用 Redis 缓存分析数据（已配置 `CACHE_ENABLED=true`）
- **分页**: 所有列表接口都支持分页

## 7. 监控与日志

### 7.1 LangFuse 追踪

在 `.env` 中配置 LangFuse 密钥即可启用 LLM 调用追踪。

### 7.2 日志收集

```bash
# 查看后端日志
docker compose logs -f --tail=100 backend

# 查看 Worker 日志
docker compose logs -f --tail=100 worker

# 导出日志到文件
docker compose logs backend > backend.log
```

### 7.3 健康检查

```bash
# 基础健康检查
curl https://your-domain.com/api/v1/health

# 预期响应
{"status": "ok", "version": "1.0.0"}
```

## 8. 备份与恢复

### 8.1 数据库备份

```bash
# MySQL 备份
docker exec <mysql_container> mysqldump -u root -p rag_agent > backup_$(date +%Y%m%d).sql

# Chroma 数据备份
tar -czf chroma_backup_$(date +%Y%m%d).tar.gz <chroma_persist_dir>
```

### 8.2 恢复

```bash
# MySQL 恢复
docker exec -i <mysql_container> mysql -u root -p rag_agent < backup_20240101.sql

# Chroma 数据恢复
tar -xzf chroma_backup_20240101.tar.gz -C <chroma_persist_dir>
```

## 9. 常见问题

### Q: 前端页面白屏？
A: 检查 Nginx 配置是否正确，后端是否能正常访问。
```bash
curl http://localhost:8000/api/v1/health
```

### Q: 文档处理失败？
A: 检查 Celery Worker 日志和 Redis 连接。
```bash
docker compose logs worker
```

### Q: 认证报错 401？
A: 检查 JWT 密钥配置是否正确，token 是否过期。
```bash
# 重新登录获取新 token
curl -X POST https://your-domain.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123456"}'
```

### Q: 上传文件大小限制？
A: Nginx 和 FastAPI 默认限制文件大小，修改配置：
- Nginx: `client_max_body_size 100M;`
- FastAPI: 已在代码中配置无限制

## 10. 版本升级

```bash
# 1. 拉取最新代码
git pull origin main

# 2. 重新构建
docker compose build --no-cache backend
docker compose build --no-cache frontend

# 3. 重启服务
docker compose up -d

# 4. 执行数据库迁移
docker compose exec backend alembic upgrade head
```
