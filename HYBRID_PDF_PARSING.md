# 复杂 PDF 混合解析方案（规则 / 本地 OCR / 多模态 VLM 三级路由）

> 适用场景：RAG 知识库摄入复杂 PDF（多栏、表格、公式、图表、扫描件、混合排版）。
> 目标：在**保证解析质量**的前提下，**把昂贵的 VLM 调用占比压到最低**，控制成本。

---

## 1. 背景与问题

传统 PDF 解析（如 `pdfplumber.extract_text()`）只做"文字抽取"，遇到以下情况会严重丢失结构：

- **多栏 / 浮动图注**：文字顺序错乱，RAG 切片后语义断裂。
- **表格**：纯文本抽取丢失行列关系，表格内容无法被准确检索。
- **数学公式 / 图表**：直接丢失或变成乱码。
- **扫描件（无文本层）**：`extract_text()` 返回空。

而"每页都上多模态 VLM"虽然质量高，但**成本与延迟不可接受**（VLM 按图计费、速度慢、可能幻觉）。

核心矛盾：**质量 vs 成本**。解法是用路由把"贵的方法"只用在"真正需要"的页面上。

---

## 2. 业界先进做法概览

| 路线 | 代表 | 优点 | 局限 |
|------|------|------|------|
| 传统解析 | pdfplumber / PyMuPDF / pdfminer | 零成本、快 | 复杂布局失效 |
| 布局检测 + OCR 流水线 | LayoutLMv3 / PaddleOCR / Table Transformer | 结构化好 | 模块多、误差累积 |
| 端到端文档理解 | Nougat / GOT-OCR 2.0 / Donut | 公式/表格强 | 泛化有限、部署重 |
| 工程化开源 | **MinerU**、Marker、Docling、LlamaParse、Unstructured | 开箱即用 | 仍可能漏复杂图 |
| 多模态 LLM 直读 | GPT-4V / Qwen-VL / GLM-4V | 理解力最强 | 贵、慢、可能幻觉 |

**结论**：单一方案都有短板，生产环境普遍采用**混合解析 + 页面级路由**。

---

## 3. 本方案：三级混合路由

```
L0  规则解析（pdfplumber 文本 + 表格）         ← 绝大多数页停在这里（零额外成本）
        │ 质量校验不通过
        ▼
L1  本地 OCR（渲染整页 + PaddleOCR/Tesseract）  ← 扫描件兜底
        │ 仍不达标 / 视觉复杂页
        ▼
L2  多模态 VLM（页面渲染图 → Markdown）         ← 仅复杂页，占比通常 < 15%
```

- **页面级路由**：只对判定为复杂的单页调用 VLM，其余页走规则。
- **质量回退（fallback）**：规则解析后做校验，不达标才升级；VLM/OCR 失败再回退规则，保证不丢页。

---

## 4. 如何判断「简单页 / 复杂页」

解析前即可廉价获得以下特征（用 `pdfplumber` 的块坐标，几乎零成本）：

| 特征 | 简单页信号 | 复杂页信号 |
|------|-----------|-----------|
| 文本层 | 有可提取文本 | 无文本层 → 扫描件，必须 OCR/VLM |
| 图片面积占比 | 文字为主 | 图片/图表占比高（默认 > 0.30） |
| 表格线数量 | 少 | 多（默认 > 20 条 rects+lines） |
| 规则解析质量 | 文本连贯、表格已还原 | 乱序 / 大量空白 / 有表格线却未提取出表格 |

决策逻辑（`classify_page`）：

1. 无文本层 → 扫描件：优先 **VLM**，否则 **OCR**。
2. 图片占比高 或 表格线多 → 视觉复杂页：优先 **VLM**，否则 **RULE**。
3. 其余 → **RULE**。

---

## 5. 质量校验（决定是否升级的关键）

规则解析后，用 `validate` 检查，低于阈值才路由到下一档（`_rule_quality_ok`）：

- 检测到表格线（>10）却未提取出任何 `|` 表格 → 表格丢失 → 升级。
- 存在文本层但提取文本严重不足（< 文本层字符数的 30%）→ 可能乱序/漏提 → 升级。

更稳的做法是**对比校验**：把 L0 与 L1 轻量结果做一致性比对，差异大才上 L2（本实现已包含规则失败自动升级 L2 的逻辑）。

---

## 6. 成本控制技巧

1. **页面级而非文档级路由**：仅复杂单页调用 VLM。
2. **图片降采样**：VLM 只吃整页渲染图（默认 150 DPI），不传超清原图。
3. **本地兜底**：扫描件优先本地 OCR，避免所有扫描页都走 VLM。
4. **失败回退**：VLM/OCR 异常时回退规则，不浪费重试成本。
5. **可观测**：每文档记录 `rule/ocr/vlm` 页数及 `vlm_call_ratio`，写入 `doc.meta_data`，便于成本看板与评测分来源统计。

---

## 7. 项目实现说明

### 7.1 核心模块

`backend/app/core/rag/pdf_hybrid_parser.py`

- `PageFeatures`：页面特征数据类。
- `classify_page(feats)`：路由决策。
- `parse_page_rule / parse_page_ocr / parse_page_vlm`：三级解析实现。
- `parse_pdf_hybrid(file_path) -> HybridParseResult`：主入口，返回合并 Markdown + 每页结果 + 统计。

### 7.2 配置项（`backend/app/config/settings.py`）

| 配置 | 默认 | 说明 |
|------|------|------|
| `HYBRID_PDF_ENABLED` | `True` | 总开关，关闭则 PDF 走旧纯文本抽取 |
| `PDF_VLM_ENABLED` | `False` | 是否对复杂页调用 VLM（需配多模态模型） |
| `PDF_VLM_MODEL` | `openai/qwen-vl-max` | 经 LiteLLM 可达的多模态模型 |
| `PDF_VLM_DPI` | `150` | VLM 渲染分辨率 |
| `PDF_VLM_MAX_TOKENS` | `2000` | VLM 输出上限 |
| `PDF_COMPLEX_IMAGE_RATIO` | `0.30` | 图片面积占比阈值 |
| `PDF_COMPLEX_TABLE_LINES` | `20` | 表格线数量阈值 |
| `PDF_OCR_DPI` | `200` | 扫描件 OCR 渲染分辨率 |
| `PDF_RULE_BACKEND` | `pdfplumber` | L0 规则后端：`pdfplumber`（默认轻量）或 `mineru`（高质量端到端，需 `pip install mineru`） |
| `PDF_MINERU_TIMEOUT` | `600` | MinerU 整文档解析超时（秒） |

### 7.3 接入点

`backend/app/tasks/document_tasks.py` 的 `process_document`：

- PDF 且 `HYBRID_PDF_ENABLED=True` 时，调用 `parse_pdf_hybrid`（经 `asyncio.to_thread` 避免阻塞）。
- 解析统计写入 `doc.meta_data["hybrid_parse"]`，`doc.page_count` 同步更新。
- 关闭开关时回退原 `parse_document` 的 PDF 分支，向后兼容。

### 7.4 依赖

`requirements.txt` 新增 `PyMuPDF>=1.24.0`（页面渲染）。其余复用现有 `pdfplumber`、OCR 处理器、`litellm`。

### 7.5 切换 L0 规则后端为 MinerU

默认 `PDF_RULE_BACKEND=pdfplumber`（轻量、逐页路由）。若希望用 MinerU 的端到端高质量解析作为 L0：

1. 安装：`pip install mineru`（首次运行会下载模型权重，建议有 GPU）。
2. 在 `.env` 设置：
   ```
   PDF_RULE_BACKEND=mineru
   PDF_MINERU_TIMEOUT=600
   ```
3. 行为：MinerU 整文档解析一次得到高质量 Markdown，全部页标记 `rule(mineru)`；
   若 MinerU 不可用或解析失败，自动回退 `pdfplumber` 逐页流程（含 OCR/VLM 升级）。

> 注意：MinerU 是整文档解析，不走"页级路由"，因此 `vlm_call_ratio` 通常为 0；
> 它自身已覆盖公式/表格/OCR，适合作为高质量基线，VLM 仅作极端兜底。

---

## 8. 启用 VLM 的步骤

1. 安装依赖：`pip install PyMuPDF`（已在 requirements 中）。
2. 在 `.env` 配置多模态模型与密钥（复用 `LITELLM_API_KEY` / `LITELLM_API_BASE`）。
3. 设置：
   ```
   HYBRID_PDF_ENABLED=True
   PDF_VLM_ENABLED=True
   PDF_VLM_MODEL=openai/qwen-vl-max
   ```
4. 上传复杂 PDF，观察日志中的 `混合解析 ... 规则 x / OCR y / VLM z 页` 与 `doc.meta_data.hybrid_parse.vlm_call_ratio`。

---

## 9. 评测建议（结合现有 evaluation 路由）

- 在 `evaluation` 中增加**分来源指标**：按 `meta_data.hybrid_parse` 区分规则页 / VLM 页的还原准确率。
- 重点监控：**表格召回率**、**公式还原准确率**、**VLM 调用占比**三项，作为成本/质量权衡看板。
- 阈值调优：若 `vlm_call_ratio` 偏高，调高 `PDF_COMPLEX_IMAGE_RATIO` / `PDF_COMPLEX_TABLE_LINES`；若复杂页质量差，调低阈值或提高 `PDF_VLM_DPI`。

---

## 10. 后续优化方向

1. **布局检测模型前置**：用轻量 `YOLO`/`DiT` 做区域分类，比面积启发式更准。
2. **表格/图片单独索引**：表格转 Markdown、图片存向量 + caption，做多模态 RAG。
3. **结构感知分块**：按标题层级切 chunk，避免切断表格；chunk metadata 带上 `page` 与 `parse_method`。
4. **缓存**：PDF 哈希 + 页码缓存，重复解析直接命中。
5. **异步队列**：复杂页丢 Celery 异步处理，简单页同步返回，降低主流程延迟。
