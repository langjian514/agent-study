-- 初始化数据库脚本
-- 创建数据库和表结构

CREATE DATABASE IF NOT EXISTS rag_system 
CHARACTER SET utf8mb4 
COLLATE utf8mb4_unicode_ci;

USE rag_system;

-- 文档表
CREATE TABLE IF NOT EXISTS documents (
    id INT AUTO_INCREMENT PRIMARY KEY,
    filename VARCHAR(255) NOT NULL COMMENT '文件名',
    file_path VARCHAR(512) NOT NULL COMMENT '文件存储路径',
    file_type VARCHAR(50) NOT NULL COMMENT '文件类型',
    file_size INT NOT NULL COMMENT '文件大小(字节)',
    file_hash VARCHAR(64) UNIQUE NOT NULL COMMENT '文件MD5哈希',
    
    title VARCHAR(255) COMMENT '文档标题',
    author VARCHAR(100) COMMENT '作者',
    category VARCHAR(100) COMMENT '分类',
    tags JSON COMMENT '标签列表',
    
    status VARCHAR(20) DEFAULT 'pending' COMMENT '处理状态',
    process_step VARCHAR(50) COMMENT '当前处理步骤: validate/extract_meta/extract_text/chunking',
    process_percent INT DEFAULT 0 COMMENT '处理进度 0-100',
    chunk_count INT DEFAULT 0 COMMENT '分块数量',
    fail_msg TEXT COMMENT '失败原因(详细)',
    error_message TEXT COMMENT '错误信息',
    
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    
    INDEX idx_status (status),
    INDEX idx_file_hash (file_hash),
    INDEX idx_category (category),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='文档表';

-- 文档分块表
CREATE TABLE IF NOT EXISTS document_chunks (
    id INT AUTO_INCREMENT PRIMARY KEY,
    document_id INT NOT NULL COMMENT '文档ID',
    chunk_index INT NOT NULL COMMENT '分块索引',
    content TEXT NOT NULL COMMENT '分块内容',
    content_hash VARCHAR(64) NOT NULL COMMENT '内容哈希',
    
    vector_id VARCHAR(100) COMMENT 'Milvus中的向量ID',
    metadata JSON COMMENT '分块元数据',
    
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
    INDEX idx_document_id (document_id),
    INDEX idx_chunk_index (chunk_index),
    INDEX idx_vector_id (vector_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='文档分块表';

-- 查询日志表
CREATE TABLE IF NOT EXISTS query_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_id VARCHAR(100) NOT NULL COMMENT '会话ID',
    query TEXT NOT NULL COMMENT '用户查询',
    answer TEXT COMMENT '系统回答',
    
    retrieved_docs JSON COMMENT '检索到的文档ID列表',
    reranked_docs JSON COMMENT '重排序后的文档ID列表',
    
    retrieval_time INT COMMENT '检索耗时(毫秒)',
    rerank_time INT COMMENT '重排序耗时(毫秒)',
    generation_time INT COMMENT '生成耗时(毫秒)',
    total_time INT COMMENT '总耗时(毫秒)',
    
    feedback INT COMMENT '用户反馈: 1-满意, 0-不满意',
    
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    
    INDEX idx_session_id (session_id),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='查询日志表';

-- 系统配置表
CREATE TABLE IF NOT EXISTS system_configs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    config_key VARCHAR(100) UNIQUE NOT NULL COMMENT '配置键',
    config_value TEXT COMMENT '配置值',
    description VARCHAR(255) COMMENT '配置说明',
    is_active BOOLEAN DEFAULT TRUE COMMENT '是否启用',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    
    INDEX idx_config_key (config_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统配置表';

-- 插入默认配置
INSERT INTO system_configs (config_key, config_value, description) VALUES
('chunk_size', '512', '文档分块大小'),
('chunk_overlap', '50', '分块重叠大小'),
('retrieval_top_k', '20', '检索返回文档数量'),
('rerank_top_k', '5', '重排序返回文档数量'),
('cache_expire', '3600', '缓存过期时间(秒)')
ON DUPLICATE KEY UPDATE config_value = VALUES(config_value);
