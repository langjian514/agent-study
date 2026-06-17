# 企业智能问答知识库系统

基于 FastAPI + LangChain + LlamaIndex + Milvus 的企业级智能知识库问答系统，
支持多格式文档解析、语义检索、AI 问答、内容溯源和权限管控。

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | Python FastAPI |
| AI 框架 | LangChain, LlamaIndex |
| 向量数据库 | Milvus |
| 嵌入模型 | BAAI/bge-base-zh-v1.5 |
| 重排模型 | BAAI/bge-reranker-v2-m3 |
| 词频检索 | BM25 |
| 大语言模型 | 通义千问 (DashScope) |
| 缓存 | Redis |
| 前端 | Streamlit |
| 数据库 | SQLite (元数据) |

## 核心功能

- **多格式文档解析**: PDF、DOCX、TXT、Markdown
- **智能问答**: 基于 RAG 的语义问答，支持内容溯源
- **混合检索**: 向量检索 + BM25 + BGE-Reranker 三级检索
- **权限管控**: 多级角色（admin/doc_admin/user/viewer）+ 部门隔离
- **内容溯源**: 答案附带原文引用，可追溯到具体文档和段落
- **缓存加速**: Redis 缓存热点问答
- **反馈机制**: 用户可以对答案点赞/点踩

## 快速开始

### 1. 环境准备

```bash
# 创建虚拟环境
python -m venv .venv --copies
.venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 启动基础设施（Docker）

```bash
docker-compose up -d milvus redis
```

### 3. 初始化数据库

```bash
python scripts/init_db.py
```

### 4. 启动后端

```bash
uvicorn app.main:app --reload --port 8000
```

### 5. 启动前端

```bash
streamlit run frontend/app.py --server.port=8501
```

### 6. 访问

- API 文档: http://127.0.0.1:8000/docs
- 前端界面: http://127.0.0.1:8501

## 默认账号

| 角色 | 用户名 | 密码 |
|------|--------|------|
| 管理员 | admin | admin123 |

## 权限体系

| 角色 | 级别 | 权限范围 |
|------|------|----------|
| admin | 100 | 完全控制 |
| doc_admin | 50 | 文档管理 + 问答 |
| user | 10 | 问答 + 查看 |
| viewer | 1 | 仅查看 |

## 项目结构

```
FastAPIProject2/
├── app/                    # 后端应用
│   ├── api/v1/             # API 路由
│   │   ├── auth.py         # 认证
│   │   ├── documents.py    # 文档管理
│   │   ├── knowledge.py    # 知识问答
│   │   └── admin.py        # 管理后台
│   ├── core/               # 核心模块
│   │   ├── security.py     # JWT + 权限
│   │   ├── database.py     # 数据库
│   │   └── deps.py         # 依赖注入
│   ├── models/             # 数据模型
│   ├── schemas/            # 数据校验
│   ├── services/           # 业务服务
│   ├── config.py           # 配置
│   └── main.py             # 应用入口
├── frontend/               # Streamlit 前端
│   └── app.py
├── scripts/
│   └── init_db.py          # 初始化脚本
├── docker-compose.yml
└── README.md
```

## API 接口

### 认证
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/v1/auth/register | 用户注册 |
| POST | /api/v1/auth/login | 用户登录 |
| GET | /api/v1/auth/me | 当前用户信息 |

### 文档
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/v1/documents/upload | 上传文档 |
| GET | /api/v1/documents | 文档列表 |
| GET | /api/v1/documents/{id} | 文档详情 |
| DELETE | /api/v1/documents/{id} | 删除文档 |

### 问答
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/v1/knowledge/query | 智能问答 |
| POST | /api/v1/knowledge/pre-search | 预检索 |
| GET | /api/v1/knowledge/history | 问答历史 |
| GET | /api/v1/knowledge/stats | 统计信息 |

## License

MIT
