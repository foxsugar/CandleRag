-- RAG + Agent 系统 MySQL 初始化脚本
CREATE DATABASE IF NOT EXISTS rag_agent CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE rag_agent;

-- 知识库表

CREATE TABLE IF NOT EXISTS knowledge_bases (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    embedding_model VARCHAR(100) NOT NULL DEFAULT 'bge-m3',
    chunk_strategy JSON,
    chroma_collection VARCHAR(200) NOT NULL,
    vector_dimension INT NOT NULL DEFAULT 1024,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_chroma_collection (chroma_collection),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(200) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    display_name VARCHAR(100),
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    is_superuser TINYINT(1) NOT NULL DEFAULT 0,
    memory_enabled TINYINT(1) NOT NULL DEFAULT 1,
    last_login_at DATETIME(3),
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    UNIQUE INDEX idx_username (username),
    UNIQUE INDEX idx_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS conversations (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    title VARCHAR(200) NOT NULL DEFAULT '新对话',
    kb_id VARCHAR(20),
    agent_config JSON,
    summary TEXT,
    message_count INT NOT NULL DEFAULT 0,
    token_count INT NOT NULL DEFAULT 0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_updated_at (updated_at),
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS messages (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    conversation_id VARCHAR(20) NOT NULL,
    role ENUM('user','assistant','system','tool') NOT NULL,
    content LONGTEXT,
    agent_trace JSON,
    citations JSON,
    tokens_input INT DEFAULT 0,
    tokens_output INT DEFAULT 0,
    latency_ms INT DEFAULT 0,
    model_name VARCHAR(100),
    metadata JSON,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_conversation_id (conversation_id),
    INDEX idx_created_at (created_at),
    FULLTEXT INDEX ft_content (content),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS message_feedback (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    message_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(20),
    rating INT NOT NULL DEFAULT 3,
    category VARCHAR(50),
    comment TEXT,
    meta_data JSON,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_message_id (message_id),
    INDEX idx_user_id (user_id),
    INDEX idx_rating (rating),
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS knowledge_annotations (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(20),
    question VARCHAR(1000) NOT NULL,
    expected_answer TEXT,
    actual_answer TEXT,
    retrieved_chunks JSON,
    relevance_score INT,
    is_approved TINYINT(1),
    notes TEXT,
    meta_data JSON,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_user_id (user_id),
    INDEX idx_is_approved (is_approved),
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS documents (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    file_type VARCHAR(50) NOT NULL,
    file_size BIGINT NOT NULL DEFAULT 0,
    file_path VARCHAR(500),
    status ENUM('pending','processing','indexed','failed') NOT NULL DEFAULT 'pending',
    error_message TEXT,
    chunk_count INT NOT NULL DEFAULT 0,
    page_count INT DEFAULT 0,
    metadata JSON,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_status (status),
    INDEX idx_kb_status (kb_id, status),
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS document_chunks (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    document_id VARCHAR(20) NOT NULL,
    kb_id VARCHAR(20) NOT NULL,
    chunk_index INT NOT NULL,
    content LONGTEXT NOT NULL,
    char_count INT NOT NULL DEFAULT 0,
    chroma_id VARCHAR(255),
    metadata JSON,
    sentence_embeddings JSON,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_document_id (document_id),
    INDEX idx_kb_id (kb_id),
    INDEX idx_chroma_id (chroma_id),
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS agent_configs (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    model_name VARCHAR(100) NOT NULL DEFAULT 'gpt-4o-mini',
    temperature DECIMAL(3,2) NOT NULL DEFAULT 0.7,
    max_retries INT NOT NULL DEFAULT 2,
    tools JSON,
    system_prompt TEXT,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS evaluation_datasets (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    kb_id VARCHAR(20),
    case_count INT NOT NULL DEFAULT 0,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS evaluation_cases (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    dataset_id VARCHAR(20) NOT NULL,
    question TEXT NOT NULL,
    reference TEXT,
    source VARCHAR(20) NOT NULL DEFAULT 'manual',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_dataset_id (dataset_id),
    FOREIGN KEY (dataset_id) REFERENCES evaluation_datasets(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS evaluation_runs (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    dataset_id VARCHAR(20),
    kb_id VARCHAR(20),
    model VARCHAR(100) NOT NULL,
    source VARCHAR(20) NOT NULL DEFAULT 'dataset',
    params JSON,
    status ENUM('pending','running','done','failed') NOT NULL DEFAULT 'pending',
    error_message TEXT,
    metrics_summary JSON,
    sample_size INT NOT NULL DEFAULT 0,
    finished_at DATETIME(3),
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_dataset_id (dataset_id),
    INDEX idx_kb_id (kb_id),
    INDEX idx_status (status),
    FOREIGN KEY (dataset_id) REFERENCES evaluation_datasets(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS evaluation_results (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    run_id VARCHAR(20) NOT NULL,
    case_id VARCHAR(20),
    question TEXT NOT NULL,
    answer TEXT,
    contexts JSON,
    reference TEXT,
    faithfulness FLOAT,
    answer_relevancy FLOAT,
    context_precision FLOAT,
    context_recall FLOAT,
    answer_correctness FLOAT,
    error TEXT,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_run_id (run_id),
    INDEX idx_case_id (case_id),
    FOREIGN KEY (run_id) REFERENCES evaluation_runs(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- A/B 测试框架表（Phase 5: 高级演进）

CREATE TABLE IF NOT EXISTS ab_experiments (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    kb_id VARCHAR(20),
    status ENUM('draft','active','paused','completed') NOT NULL DEFAULT 'draft',
    traffic_allocation INT NOT NULL DEFAULT 100,
    metric VARCHAR(50) NOT NULL DEFAULT 'faithfulness',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ab_variants (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    experiment_id VARCHAR(20) NOT NULL,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    is_control TINYINT(1) NOT NULL DEFAULT 0,
    traffic_weight INT NOT NULL DEFAULT 1,
    config JSON NOT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_experiment_id (experiment_id),
    FOREIGN KEY (experiment_id) REFERENCES ab_experiments(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ab_assignments (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    experiment_id VARCHAR(20) NOT NULL,
    variant_id VARCHAR(20) NOT NULL,
    bucket_key VARCHAR(128) NOT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_experiment_id (experiment_id),
    INDEX idx_variant_id (variant_id),
    INDEX idx_bucket_key (bucket_key),
    FOREIGN KEY (experiment_id) REFERENCES ab_experiments(id) ON DELETE CASCADE,
    FOREIGN KEY (variant_id) REFERENCES ab_variants(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- P2-9 KB 协作：成员表（角色权限）
CREATE TABLE IF NOT EXISTS kb_members (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(20) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'viewer',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_user_id (user_id),
    UNIQUE KEY uq_kb_user (kb_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- P2-9 KB 协作：分享链接表
CREATE TABLE IF NOT EXISTS kb_shares (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    token VARCHAR(64) NOT NULL,
    permission VARCHAR(20) NOT NULL DEFAULT 'view',
    created_by VARCHAR(20) NOT NULL,
    expires_at DATETIME(3),
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    UNIQUE KEY uq_token (token),
    INDEX idx_kb_id (kb_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;




-- 用户长期记忆表（从对话中抽取的事实/偏好，按用户隔离，跨会话沉淀）
-- mem_key：主题键（如 name / occupation），用于同类事实的确定性覆盖（upsert）。
--          为空表示无法归类的事实，按 content 归一化去重。
CREATE TABLE IF NOT EXISTS user_memory (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    user_id VARCHAR(20) NOT NULL,
    mem_type VARCHAR(20) NOT NULL,
    mem_key VARCHAR(50) NULL,
    content TEXT NOT NULL,
    importance FLOAT NOT NULL DEFAULT 0.5,
    source VARCHAR(20) NOT NULL DEFAULT 'extracted',
    hit_count INT NOT NULL DEFAULT 0,
    last_used_at DATETIME(3),
    expires_at DATETIME(3),
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_user_type (user_id, mem_type),
    INDEX idx_user_key (user_id, mem_type, mem_key),
    INDEX idx_user_importance (user_id, importance),
    UNIQUE KEY uq_user_mem_key (user_id, mem_type, mem_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS ab_events (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    experiment_id VARCHAR(20) NOT NULL,
    variant_id VARCHAR(20) NOT NULL,
    event_type VARCHAR(50) NOT NULL DEFAULT 'response',
    message_id VARCHAR(20),
    conversation_id VARCHAR(20),
    latency_ms INT NOT NULL DEFAULT 0,
    tokens_input INT NOT NULL DEFAULT 0,
    tokens_output INT NOT NULL DEFAULT 0,
    score FLOAT,
    event_metadata JSON,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_experiment_id (experiment_id),
    INDEX idx_variant_id (variant_id),
    INDEX idx_message_id (message_id),
    INDEX idx_conversation_id (conversation_id),
    FOREIGN KEY (experiment_id) REFERENCES ab_experiments(id) ON DELETE CASCADE,
    FOREIGN KEY (variant_id) REFERENCES ab_variants(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- P2-9 KB 协作：成员表（角色权限）
CREATE TABLE IF NOT EXISTS kb_members (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(20) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'viewer',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_user_id (user_id),
    UNIQUE KEY uq_kb_user (kb_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- P2-9 KB 协作：分享链接表
CREATE TABLE IF NOT EXISTS kb_shares (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    token VARCHAR(64) NOT NULL,
    permission VARCHAR(20) NOT NULL DEFAULT 'view',
    created_by VARCHAR(20) NOT NULL,
    expires_at DATETIME(3),
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    UNIQUE KEY uq_token (token),
    INDEX idx_kb_id (kb_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- P2-9 KB 协作：成员表（角色权限）
CREATE TABLE IF NOT EXISTS kb_members (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(20) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'viewer',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_kb_id (kb_id),
    INDEX idx_user_id (user_id),
    UNIQUE KEY uq_kb_user (kb_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- P2-9 KB 协作：分享链接表
CREATE TABLE IF NOT EXISTS kb_shares (
    id VARCHAR(20) NOT NULL PRIMARY KEY,
    kb_id VARCHAR(20) NOT NULL,
    token VARCHAR(64) NOT NULL,
    permission VARCHAR(20) NOT NULL DEFAULT 'view',
    created_by VARCHAR(20) NOT NULL,
    expires_at DATETIME(3),
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    UNIQUE KEY uq_token (token),
    INDEX idx_kb_id (kb_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;





