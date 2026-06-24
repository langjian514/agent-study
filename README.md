# 垂直领域Agentic RAG智能问答系统

## 项目简介

这是一个基于软件工程文档的垂直领域智能问答系统，采用Agentic RAG架构，实现了文档智能检索、重排序和问答生成。

## 技术栈

### 后端
- **核心框架**: Python 3.11 + LangChain + LangGraph
- **Embedding**: BGE-M3（中文场景）
- **向量数据库**: Milvus（生产级）
- **关系数据库**: MySQL（结构化数据）
- **重排序**: BGE-Reranker-v2-m3（本地免费）
- **大模型API**: Qwen（性价比高）
- **后端服务**: FastAPI（异步接口 + 流式输出SSE）
- **缓存**: Redis（热点查询缓存）

### 前端
- **框架**: Vue3 + Vite
- **UI组件**: Element Plus
- **状态管理**: Pinia
- **路由**: Vue Router

### 部署
- **容器化**: Docker + Docker Compose

## 项目结构

```
study/
├── backend/                    # 后端服务
│   ├── app/
│   │   ├── api/               # API路由
│   │   │   ├── routes/        # 具体路由实现
│   │   │   └── deps.py        # 依赖注入
│   │   ├── core/              # 核心模块
│   │   │   ├── embedding.py   # Embedding管理
│   │   │   ├── vectorstore.py # 向量存储
│   │   │   ├── reranker.py    # 重排序
│   │   │   └── cache.py       # Redis缓存
│   │   ├── db/                 # 数据库
│   │   │   ├── mysql.py       # MySQL管理
│   │   │   ├── milvus_db.py   # Milvus管理
│   │   │   └ models.py        # 数据模型
│   │   ├── agents/            # Agent模块
│   │   │   ├── rag_agent.py   # RAG Agent
│   │   │   └ tools.py         # Agent工具
│   │   ├── processors/        # 文档处理
│   │   │   ├── document_processor.py
│   │   │   └ text_splitter.py
│   │   ├── schemas/           # 数据模型
│   │   ├── config.py          # 配置管理
│   │   └ main.py              # FastAPI入口
│   ├── Dockerfile
│   ├── requirements.txt
│   └ init.sql                 # 数据库初始化
├── frontend/                   # Vue3前端
│   ├── src/
│   │   ├── views/             # 页面组件
│   │   ├── components/        # 公共组件
│   │   ├── api/               # API封装
│   │   ├── stores/            # 状态管理
│   │   ├── router/            # 路由配置
│   │   ├── styles/            # 样式文件
│   │   ├── App.vue
│   │   └ main.js
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └ vite.config.js
├── docker-compose.yml          # Docker编排
├── .env.example                # 环境变量示例
```

## 快速开始

### 1. 环境准备

```bash
# 克隆项目（如果是从远程仓库）
git clone <repository-url>
cd study

# 复制环境变量配置
cp .env.example .env

# 编辑.env文件，填入必要的配置
# 特别是：
# - LLM_API_KEY: Qwen API密钥
# - MYSQL_PASSWORD: MySQL密码
```

### 2. Docker部署（推荐）

```bash
# 启动所有服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f backend

# 停止服务
docker-compose down
```

### 3. 本地开发

#### 后端开发

```bash
cd backend

# 安装依赖
pip install -r requirements.txt

# 启动服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### 前端开发

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 构建生产版本
npm run build
```

## API文档

启动后端服务后，访问以下地址查看API文档：

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### 主要API接口

#### 问答接口
- `POST /api/v1/chat` - 普通问答
- `POST /api/v1/chat/stream` - 流式问答（SSE）
- `POST /api/v1/feedback` - 提交反馈
- `GET /api/v1/history/{session_id}` - 获取历史

#### 文档管理
- `POST /api/v1/documents/upload` - 上传文档
- `GET /api/v1/documents/list` - 文档列表
- `GET /api/v1/documents/{id}` - 文档详情
- `DELETE /api/v1/documents/{id}` - 删除文档
- `GET /api/v1/documents/{id}/chunks` - 文档分块

#### 系统接口
- `GET /api/v1/health` - 健康检查
- `GET /api/v1/stats` - 系统统计

## 功能特性

### 1. 智能问答
- 支持普通问答和流式问答
- 自动检索相关文档
- BGE-Reranker重排序提高相关性
- Qwen大模型生成专业回答
- 显示参考文档和性能指标

### 2. 文档管理
- 支持PDF、DOCX、TXT、MD格式
- 自动解析和分块
- 中文优化的分块策略
- 文档元数据管理
- 文档状态跟踪

### 3. 向量检索
- BGE-M3高质量中文向量
- Milvus高性能向量存储
- 支持相似度搜索
- 支持元数据过滤

### 4. 性能优化
- Redis缓存热点查询
- 批量向量生成
- 异步接口处理
- 连接池管理

## 配置说明

### 大模型配置
在 `.env` 文件中配置Qwen API：
```env
LLM_API_KEY=your_qwen_api_key_here
LLM_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL_NAME=qwen-plus
```

获取API密钥：https://dashscope.console.aliyun.com/

### Embedding模型
首次使用时，BGE-M3模型会自动下载到本地缓存。如果有GPU，可以设置：
```env
EMBEDDING_DEVICE=cuda
RERANKER_DEVICE=cuda
```

### 向量数据库
Milvus默认配置：
```env
MILVUS_HOST=localhost
MILVUS_PORT=19530
MILVUS_COLLECTION_NAME=rag_documents
```

## 系统架构

```
用户查询 → FastAPI接口
    ↓
LangGraph Agent编排
    ↓
    ├─ 检索节点：向量检索（Milvus）
    ├─ 重排序节点：BGE-Reranker
    └─ 生成节点：Qwen大模型
    ↓
返回答案 + 参考文档
```

## 开发指南

### 添加新的文档类型
在 `backend/app/processors/document_processor.py` 中添加新的loader。

### 自定义Agent工具
在 `backend/app/agents/tools.py` 中定义新的工具类。

### 扩展API接口
在 `backend/app/api/routes/` 中添加新的路由模块。

## 常见问题

### Q: 模型下载慢怎么办？
A: 可以预先下载模型到本地，然后修改模型路径配置。

### Q: Milvus连接失败？
A: 确保Milvus服务已启动，检查端口19530是否可访问。

### Q: 文档上传失败？
A: 检查文件格式和大小限制，查看后端日志获取详细错误信息。

## 许可证

MIT License

## 联系方式

如有问题或建议，请提交Issue或Pull Request。