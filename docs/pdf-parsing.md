# 复杂 PDF 混合解析方案（规则 / 本地 OCR / 多模态 VLM 三级路由）

> 适用场景：RAG 知识库摄入复杂 PDF（多栏、表格、公式、图表、扫描件、混合排版）。
> 目标：在**保证解析质量**的前提下，**把昂贵的 VLM 调用占比压到最低**，控制成本。

**核心后端**：默认 L0 规则解析使用 `pdfplumber`；可选启用 **[MinerU](https://github.com/opendatalab/MinerU)** 作为高质量 L0 整文档解析后端（`PDF_RULE_BACKEND=mineru`），在公式、表格、版面还原上显著优于纯 pdfplumber，失败自动回退 pdfplumber。详见第 7.4 节。

---

## 1. 背景与问题

传统 PDF 解析（`pdfplumber.extract_text()`）只做文字抽取，遇到以下情况会严重丢失结构：

- **多栏 / 浮动图注**：文字顺序错乱，切片后语义断裂。
- **表格**：纯文本抽取丢失行列关系。
- **数学公式 / 图表**：直接丢失或乱码。
- **扫描件（无文本层）**：`extract_text()` 返回空。

而「每页都上多模态 VLM」质量高但**成本与延迟不可接受**。核心矛盾：**质量 vs 成本**，解法是用路由把「贵的方法」只用在「真正需要」的页面上。

---

## 2. 业界做法概览

| 路线 | 代表 | 优点 | 局限 |
|------|------|------|------|
| 传统解析 | pdfplumber / PyMuPDF | 零成本、快 | 复杂布局失效 |
| 布局检测 + OCR | PaddleOCR / Table Transformer | 结构化好 | 模块多、误差累积 |
| 端到端文档理解 | Nougat / Marker / Docling | 开箱即用 | 仍可能漏复杂图 |
| 多模态 LLM 直读 | GPT-4V / Qwen-VL | 理解力最强 | 贵、慢、可能幻觉 |

结论：生产环境普遍采用**混合解析 + 页面级路由**。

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

- **页面级路由**：只对判定为复杂的单页调用 VLM。
- **质量回退（fallback）**：规则解析后做校验，不达标才升级；VLM/OCR 失败再回退规则，保证不丢页。

---

## 4. 如何判断「简单页 / 复杂页」

解析前即可廉价获得特征（用 `pdfplumber` 块坐标，几乎零成本）：

| 特征 | 简单页信号 | 复杂页信号 |
|------|-----------|-----------|
| 文本层 | 有可提取文本 | 无文本层 → 扫描件 |
| 图片面积占比 | 文字为主 | 图片/图表占比高（默认 > 0.30） |
| 表格线数量 | 少 | 多（默认 > 20 条） |
| 规则解析质量 | 文本连贯、表格已还原 | 乱序 / 大量空白 / 有表格线却未提取出表格 |

决策（`classify_page`）：

1. 无文本层 → 扫描件：优先 **VLM**，否则 **OCR**。
2. 图片占比高 或 表格线多 → 视觉复杂页：优先 **VLM**，否则 **RULE**。
3. 其余 → **RULE**。

---

## 5. 质量校验（决定是否升级的关键）

规则解析后，`validate` 检查，低于阈值才路由到下一档（`_rule_quality_ok`）：

- 检测到表格线（>10）却未提取出任何 `|` 表格 → 表格丢失 → 升级。
- 存在文本层但提取文本严重不足（< 文本层字符数的 30%）→ 可能乱序/漏提 → 升级。

---

## 6. 成本控制技巧

1. **页面级而非文档级路由**：仅复杂单页调用 VLM。
2. **图片降采样**：VLM 只吃整页渲染图（默认 150 DPI）。
3. **本地兜底**：扫描件优先本地 OCR。
4. **失败回退**：VLM/OCR 异常时回退规则。
5. **可观测**：每文档记录 `rule/ocr/vlm` 页数及 `vlm_call_ratio`，写入 `doc.meta_data`。

---

## 7. 项目实现说明

### 7.1 核心模块

`backend/app/core/rag/pdf_hybrid_parser.py`：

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
| `PDF_RULE_BACKEND` | `pdfplumber` | L0 规则后端：`pdfplumber` 或 `mineru` |
| `PDF_MINERU_TIMEOUT` | `600` | MinerU 整文档解析超时（秒） |

### 7.3 接入点

`backend/app/tasks/document_tasks.py` 的 `process_document`：PDF 且 `HYBRID_PDF_ENABLED=True` 时调用 `parse_pdf_hybrid`（经 `asyncio.to_thread` 避免阻塞）。解析统计写入 `doc.meta_data["hybrid_parse"]`。

### 7.4 切换 L0 规则后端为 MinerU

1. `pip install mineru`（首次运行下载模型权重，建议有 GPU）。
2. `.env` 设置 `PDF_RULE_BACKEND=mineru`。
3. 行为：MinerU 整文档解析一次得高质量 Markdown，全部页标记 `rule(mineru)`；不可用则回退 `pdfplumber` 逐页流程。

---

## 8. 启用 VLM 的步骤

1. `pip install PyMuPDF`（已在 requirements 中）。
2. 在 `.env` 配置多模态模型与密钥（复用 `LITELLM_API_KEY` / `LITELLM_API_BASE`）。
3. 设置 `HYBRID_PDF_ENABLED=True` / `PDF_VLM_ENABLED=True` / `PDF_VLM_MODEL=openai/qwen-vl-max`。
4. 上传复杂 PDF，观察日志中的 `混合解析 ... 规则 x / OCR y / VLM z 页` 与 `vlm_call_ratio`。

---

## 9. 评测建议

- 在 evaluation 中增加**分来源指标**：按 `meta_data.hybrid_parse` 区分规则页 / VLM 页的还原准确率。
- 重点监控：**表格召回率**、**公式还原准确率**、**VLM 调用占比**。

## 10. 后续优化方向

1. 布局检测模型前置（YOLO/DiT）替代面积启发式。
2. 表格/图片单独索引，做多模态 RAG。
3. 结构感知分块（按标题层级切 chunk）。
4. PDF 哈希 + 页码缓存。
5. 复杂页丢 Celery 异步处理。
