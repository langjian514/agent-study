// API配置
const API_BASE_URL = '/api/v1'

// 问答API
export const chatApi = {
  // 普通问答
  query: (data) => ({
    url: `${API_BASE_URL}/chat`,
    method: 'POST',
    data
  }),
  
  // 流式问答
  queryStream: (query) => `${API_BASE_URL}/chat/stream?query=${encodeURIComponent(query)}`,
  
  // 提交反馈
  feedback: (data) => ({
    url: `${API_BASE_URL}/feedback`,
    method: 'POST',
    data
  }),
  
  // 获取历史
  history: (sessionId) => ({
    url: `${API_BASE_URL}/history/${sessionId}`,
    method: 'GET'
  })
}

// 文档API
export const documentApi = {
  // 上传文档
  upload: () => ({
    url: `${API_BASE_URL}/documents/upload`,
    method: 'POST'
  }),
  
  // 文档列表
  list: (params) => ({
    url: `${API_BASE_URL}/documents/list`,
    method: 'GET',
    params
  }),
  
  // 文档详情
  detail: (id) => ({
    url: `${API_BASE_URL}/documents/${id}`,
    method: 'GET'
  }),
  
  // 删除文档
  delete: (id) => ({
    url: `${API_BASE_URL}/documents/${id}`,
    method: 'DELETE'
  }),
  
  // 文档分块
  chunks: (id) => ({
    url: `${API_BASE_URL}/documents/${id}/chunks`,
    method: 'GET'
  })
}

// 系统API
export const systemApi = {
  // 健康检查
  health: () => ({
    url: `${API_BASE_URL}/health`,
    method: 'GET'
  }),
  
  // 系统统计
  stats: () => ({
    url: `${API_BASE_URL}/stats`,
    method: 'GET'
  })
}
