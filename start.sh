#!/bin/bash

# 项目启动脚本

echo "======================================"
echo "  Agentic RAG 智能问答系统"
echo "======================================"
echo ""

# 检查.env文件
if [ ! -f ".env" ]; then
    echo "警告: .env文件不存在，正在从.env.example创建..."
    cp .env.example .env
    echo "请编辑.env文件，填入必要的配置（特别是API密钥）"
    echo ""
fi

# 选择启动方式
echo "请选择启动方式:"
echo "1) Docker部署（推荐）"
echo "2) 本地开发（后端）"
echo "3) 本地开发（前端）"
echo "4) 本地开发（前后端）"
echo ""
read -p "请输入选项 (1-4): " choice

case $choice in
    1)
        echo "启动Docker服务..."
        docker-compose up -d
        echo ""
        echo "服务启动成功！"
        echo "后端API: http://localhost:8000"
        echo "API文档: http://localhost:8000/docs"
        echo "前端界面: http://localhost:80"
        echo ""
        echo "查看日志: docker-compose logs -f"
        ;;
    2)
        echo "启动后端开发服务器..."
        cd backend
        pip install -r requirements.txt
        uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
        ;;
    3)
        echo "启动前端开发服务器..."
        cd frontend
        npm install
        npm run dev
        ;;
    4)
        echo "启动前后端开发服务器..."
        echo "后端服务将在后台启动..."
        cd backend
        pip install -r requirements.txt
        uvicorn app.main:app --host 0.0.0.0 --port 8000 &
        cd ..
        
        echo "前端服务即将启动..."
        cd frontend
        npm install
        npm run dev
        ;;
    *)
        echo "无效选项"
        ;;
esac