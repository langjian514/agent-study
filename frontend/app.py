"""Streamlit 前端主应用"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Optional

import requests
import streamlit as st

# 页面配置
st.set_page_config(
    page_title="企业智能问答知识库",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


# ===== 会话状态初始化 =====
def init_session():
    if "token" not in st.session_state:
        st.session_state.token = None
    if "user" not in st.session_state:
        st.session_state.user = None
    if "page" not in st.session_state:
        st.session_state.page = "问答"


init_session()


# ===== API 工具 =====
def api_request(method: str, path: str, **kwargs):
    headers = kwargs.pop("headers", {})
    if st.session_state.token:
        headers["Authorization"] = f"Bearer {st.session_state.token}"
    url = f"{API_BASE}{path}"
    try:
        resp = requests.request(method, url, headers=headers, timeout=180, **kwargs)
        if resp.status_code == 401:
            st.session_state.token = None
            st.session_state.user = None
            st.rerun()
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("无法连接到后端服务，请确认 API 服务已启动")
        return None
    except Exception as e:
        st.error(f"请求失败: {e}")
        return None


# ===== 页面组件 =====
def login_page():
    st.title("🔐 企业智能问答知识库")
    st.markdown("---")

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.subheader("用户登录")
        with st.form("login_form"):
            username = st.text_input("用户名", placeholder="请输入用户名")
            password = st.text_input("密码", type="password", placeholder="请输入密码")
            submitted = st.form_submit_button("登录", use_container_width=True)

            if submitted:
                if not username or not password:
                    st.error("请输入用户名和密码")
                else:
                    result = api_request("POST", "/api/v1/auth/login", json={
                        "username": username,
                        "password": password,
                    })
                    if result and "access_token" in result:
                        st.session_state.token = result["access_token"]
                        st.session_state.user = result["user"]
                        st.success(f"欢迎回来，{result['user']['display_name']}!")
                        st.rerun()
                    else:
                        st.error("登录失败，请检查用户名和密码")

        st.markdown("---")
        st.caption("默认管理员: admin / admin123")
        st.caption("提示: 没有账号请联系管理员注册")


def sidebar_nav():
    with st.sidebar:
        st.title("📚 知识库系统")

        if st.session_state.user:
            user = st.session_state.user
            st.markdown(f"**当前用户**: {user['display_name']}")
            st.markdown(f"**角色**: {user['role']}")
            st.markdown(f"**部门**: {user['department'] or '全部'}")
            st.markdown("---")

            pages = ["问答", "预检索"]
            if user["role"] in ("admin", "doc_admin"):
                pages.extend(["文档管理", "知识库管理"])

            selected = st.radio("导航", pages, index=pages.index(st.session_state.page))
            st.session_state.page = selected

            st.markdown("---")
            if st.button("退出登录", use_container_width=True):
                st.session_state.token = None
                st.session_state.user = None
                st.rerun()
        else:
            st.session_state.page = "问答"


def qa_page():
    st.title("💡 智能问答")
    st.markdown("与知识库对话，获取基于内部文档的精确答案")

    # 侧栏设置
    with st.sidebar:
        st.markdown("### 检索设置")
        top_k = st.slider("检索文档数", 1, 10, 5)
        enable_cache = st.checkbox("启用缓存", True)

    # 历史记录
    if "qa_history" not in st.session_state:
        st.session_state.qa_history = []

    # 问题输入
    col1, col2 = st.columns([5, 1])
    with col1:
        question = st.text_input(
            "输入您的问题",
            placeholder="例如：公司的年假政策是什么？",
            label_visibility="collapsed",
        )
    with col2:
        ask_btn = st.button("🔍 提问", use_container_width=True, type="primary")

    if ask_btn and question:
        with st.spinner("正在检索知识库并生成答案..."):
            result = api_request("POST", "/api/v1/knowledge/query", json={
                "question": question,
                "top_k": top_k,
            })
            if result:
                st.session_state.qa_history.append({
                    "question": question,
                    "result": result,
                    "time": datetime.now().strftime("%H:%M:%S"),
                })

    # 显示最新回答
    if st.session_state.qa_history:
        latest = st.session_state.qa_history[-1]
        st.markdown("---")
        st.markdown(f"**Q: {latest['question']}**")

        with st.container(border=True):
            st.markdown(latest["result"]["answer"])

        # 来源展示
        if latest["result"].get("sources"):
            st.markdown("#### 📎 参考来源")
            for s in latest["result"]["sources"]:
                with st.expander(f"📄 {s['document_title']} (相关度: {s['score']:.2f})"):
                    st.text(s["content"])

        # 反馈
        col1, col2, _ = st.columns([1, 1, 4])
        with col1:
            if st.button("👍 有用"):
                api_request("POST", f"/api/v1/knowledge/history/0/feedback",
                           json={"feedback": "like"})
                st.toast("感谢反馈!")
        with col2:
            if st.button("👎 无用"):
                api_request("POST", f"/api/v1/knowledge/history/0/feedback",
                           json={"feedback": "dislike"})
                st.toast("感谢反馈!")

    # 历史列表
    if len(st.session_state.qa_history) > 1:
        with st.expander("📜 历史记录"):
            for i, h in enumerate(reversed(st.session_state.qa_history[:-1])):
                st.markdown(f"- **{h['time']}** {h['question']}")

    # 统计信息
    with st.sidebar:
        st.markdown("---")
        stats = api_request("GET", "/api/v1/knowledge/stats")
        if stats:
            st.metric("文档总数", stats.get("total_documents", 0))
            st.metric("已索引文档", stats.get("ready_documents", 0))
            st.metric("问答次数", stats.get("total_queries", 0))


def pre_search_page():
    st.title("🔎 预检索")
    st.markdown("查看问题将匹配到哪些文档片段，不生成 AI 回答")

    question = st.text_area("输入问题或关键词", placeholder="例如：年假制度", height=100)
    top_k = st.slider("返回条数", 1, 20, 10)

    if st.button("检索", type="primary") and question:
        with st.spinner("正在检索..."):
            results = api_request("POST", "/api/v1/knowledge/pre-search", json={
                "question": question,
                "top_k": top_k,
            })
            if results:
                st.success(f"找到 {len(results)} 条相关结果")
                for i, r in enumerate(results, 1):
                    with st.container(border=True):
                        st.markdown(f"**{i}. {r['document_title']}** (相关度: {r['score']:.3f})")
                        st.markdown(r["content"])
                        st.caption(f"文档ID: {r['document_id']} | 章节: {r['chunk_index']}")


def document_management_page():
    st.title("📄 文档管理")
    tab1, tab2 = st.tabs(["文档列表", "上传文档"])

    with tab1:
        st.subheader("已上传文档")
        col1, col2 = st.columns(2)
        with col1:
            status_filter = st.selectbox("状态", ["全部", "ready", "pending", "processing", "failed"])
        with col2:
            search = st.text_input("搜索标题", placeholder="输入关键词搜索")

        params = {}
        if status_filter != "全部":
            params["status"] = status_filter
        if search:
            params["search"] = search

        docs = api_request("GET", "/api/v1/documents", params=params)
        if docs and docs.get("items"):
            st.metric("总计", docs["total"])
            for doc in docs["items"]:
                status_color = {
                    "ready": "🟢",
                    "pending": "🟡",
                    "processing": "🔵",
                    "failed": "🔴",
                }.get(doc["status"], "⚪")
                with st.expander(f"{status_color} {doc['title']} ({doc['file_type'].upper()})"):
                    cols = st.columns([3, 1, 1])
                    cols[0].markdown(f"**文件名**: {doc['filename']}")
                    cols[0].markdown(f"**大小**: {doc['file_size'] / 1024:.1f} KB")
                    cols[0].markdown(f"**切片数**: {doc['chunk_count']}")
                    cols[0].markdown(f"**部门**: {doc['department'] or '全部'}")
                    col1, col2 = cols[1], cols[2]
                    if col1.button("重新处理", key=f"repro_{doc['id']}"):
                        api_request("POST", f"/api/v1/documents/{doc['id']}/reprocess")
                        st.success("重新处理请求已提交")
                        st.rerun()
                    if col2.button("删除", key=f"del_{doc['id']}"):
                        api_request("DELETE", f"/api/v1/documents/{doc['id']}")
                        st.success("文档已删除")
                        st.rerun()
        else:
            st.info("暂无文档，请上传")

    with tab2:
        st.subheader("上传新文档")
        uploaded_file = st.file_uploader(
            "选择文件",
            type=["pdf", "docx", "txt", "md"],
            help="支持 PDF、DOCX、TXT、Markdown 格式",
        )
        if uploaded_file:
            col1, col2 = st.columns(2)
            with col1:
                title = st.text_input("文档标题", value=uploaded_file.name)
            with col2:
                department = st.text_input("所属部门", placeholder="留空表示全部门可见")
            description = st.text_area("描述", placeholder="文档简介（可选）")
            tags = st.text_input("标签", placeholder="用逗号分隔，如: 制度,行政,考勤")

            if st.button("上传并处理", type="primary"):
                files = {"file": (uploaded_file.name, uploaded_file.getvalue())}
                data = {
                    "title": title,
                    "description": description,
                    "tags": tags,
                    "department": department,
                }
                result = api_request("POST", "/api/v1/documents/upload", files=files, data=data)
                if result:
                    st.success(f"文档「{result['title']}」上传成功，正在处理...")
                    st.rerun()


def admin_page():
    st.title("⚙️ 知识库管理")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("系统信息")
        stats = api_request("GET", "/api/v1/knowledge/stats")
        if stats:
            st.metric("总文档数", stats.get("total_documents", 0))
            st.metric("已索引文档", stats.get("ready_documents", 0))
            st.metric("问答历史", stats.get("total_queries", 0))

    with col2:
        st.subheader("系统操作")
        if st.button("初始化数据库", use_container_width=True):
            result = api_request("POST", "/api/v1/admin/init-db")
            if result:
                st.success(result.get("message", "数据库初始化完成"))

        if st.button("检查健康状态", use_container_width=True):
            result = api_request("GET", "/api/v1/admin/health")
            if result:
                st.success(f"系统状态: {result.get('status')}")


# ===== 主布局 =====
if not st.session_state.token:
    login_page()
else:
    sidebar_nav()
    page = st.session_state.page
    if page == "问答":
        qa_page()
    elif page == "预检索":
        pre_search_page()
    elif page == "文档管理":
        document_management_page()
    elif page == "知识库管理":
        admin_page()
