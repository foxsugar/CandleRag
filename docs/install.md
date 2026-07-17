# 本地依赖安装

适用于在本地（非 Docker）运行前后端，进行开发调试。

## 1. Python 后端依赖

建议使用虚拟环境（conda 或 venv）：

```bash
# conda 环境
conda create -n rag python=3.11 -y
conda activate rag
pip install -r backend/requirements.txt

# 或使用 venv
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

若官方源慢，可加阿里云镜像：

```bash
pip install -r backend/requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
```

## 2. 系统依赖（文档解析必需）

PDF 解析与 OCR 需要系统级库：

```bash
# conda（推荐，跨平台）
conda activate rag
conda install -c conda-forge poppler -y    # PDF 解析
conda install -c conda-forge tesseract -y  # OCR 文字识别（可选）

# 或系统包管理器（Linux）
# sudo apt install -y poppler-utils tesseract-ocr
```

> `python-magic-bin` 在 Windows 下提供 libmagic DLL；Linux/Mac 需改为 `pip install python-magic`。

### 可选：MinerU 高质量解析后端

如需在公式、表格、版面还原上获得更优的 PDF 解析质量，可安装 [MinerU](https://github.com/opendatalab/MinerU) 作为 L0 规则后端：

```bash
pip install mineru
# 首次运行会下载模型权重，建议在有 GPU 的环境执行
```

启用：在 `.env` 设置 `PDF_RULE_BACKEND=mineru`。失败或超时将自动回退默认 pdfplumber 逐页流程。详见 [docs/pdf-parsing.md](pdf-parsing.md)。

## 3. 本地 Embedding（推荐 Ollama）

向量化建议本地跑 `bge-m3`，避免云端成本与延迟：

```bash
# Windows
winget install Ollama.Ollama
ollama pull bge-m3
```

启动 Ollama 后，在 `.env` 中配置 `EMBEDDING_MODEL=bge-m3`（具体端点见 `backend/app/core/rag/embeddings.py`）。

## 4. 前端依赖

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
```

## 5. 基础设施（MySQL / Chroma / Redis / MinIO）

本地开发可仅用 Docker 启动中间件：

```bash
docker compose up -d mysql chroma redis minio
```

后端 `uvicorn app.main:app --reload`，Worker `celery -A app.tasks.celery_app worker --loglevel=info`。

## 6. 测试依赖

```bash
pip install pytest pytest-asyncio
cd backend && python -m pytest tests -q
```
