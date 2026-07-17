# 文档中心

本目录收录 **CandleRag**（RAG + Agent 智能问答系统）的详细设计与运维文档。

| 文档 | 内容 |
|------|------|
| [architecture.md](architecture.md) | 系统架构、数据模型、Agent 工作流、API 设计 |
| [deployment.md](deployment.md) | 生产部署、Nginx 反代、安全配置、备份与排错 |
| [roadmap.md](roadmap.md) | 能力盘点与演进路线（混合检索 / 分块 / Web / Corrective RAG / 协作分享 等） |
| [pdf-parsing.md](pdf-parsing.md) | 复杂 PDF 混合解析（规则 / OCR / VLM 三级路由） |
| [memory.md](memory.md) | 用户长期记忆（抽取、主题键覆盖、冲突消解） |
| [install.md](install.md) | 本地依赖安装（含 Windows 环境） |

> 阅读顺序建议：先读 `architecture.md` 建立整体认知，再按专题深入；部署相关看 `deployment.md`。
