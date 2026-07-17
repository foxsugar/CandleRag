# 贡献指南

感谢你考虑为 **CandleRag**（RAG + Agent 智能问答系统）做出贡献！本文档说明如何参与。

## 行为准则

参与本项目的所有交流请遵守 [行为准则](CODE_OF_CONDUCT.md)。

## 如何开始

1. **Fork** 本仓库到你的账户。
2. **Clone** 到本地：`git clone <your-fork> && cd CandleRag`。
3. 创建分支：`git checkout -b feat/your-feature`（或 `fix/your-bug`）。

## 开发环境

参见 [docs/install.md](docs/install.md) 搭建本地前后端依赖与基础设施（MySQL / Chroma / Redis / MinIO）。

## 提交规范

- 提交信息建议采用约定式提交（Conventional Commits）：
  - `feat:` 新功能
  - `fix:` 缺陷修复
  - `docs:` 文档
  - `refactor:` 重构
  - `test:` 测试
  - `chore:` 构建/依赖等杂项
- 保持单次提交聚焦、可审阅。

## Pull Request 流程

1. 确保代码通过本地校验：
   - 后端：`cd backend && python -m pytest tests -q`；修改后 `py_compile` 通过。
   - 前端：`cd frontend && npm run build`（确保可构建）。
2. 在 PR 描述中说明**动机、改动点、验证方式**。
3. 关联相关 Issue（如 `Closes #123`）。
4. 等待 Review；可能需要根据反馈修改。

## 问题反馈

- **Bug / 功能请求**：请使用 GitHub Issue，尽量提供复现步骤、环境、日志。
- **安全漏洞**：请按 [SECURITY.md](SECURITY.md) 私下报告，**勿在公开 Issue 披露**。

## 代码风格

- 后端：遵循 PEP 8；类型注解尽量完整。
- 前端：Vue 3 `<script setup>` + TypeScript；保持与现有组件风格一致。
- 文档：新增设计文档请放入 `docs/` 并在 `docs/README.md` 登记。
