<template>
  <div class="chat-view">
    <div class="chat-container card">
      <div class="chat-header">
        <h2>智能问答</h2>
        <p>基于软件工程文档的智能问答系统</p>
      </div>

      <div class="messages-container" ref="messagesRef">
        <div v-if="messages.length === 0" class="empty-state">
          <el-icon :size="60"><ChatDotRound /></el-icon>
          <p>开始提问吧</p>
        </div>

        <div v-for="(msg, index) in messages" :key="index" class="message">
          <div class="message-header">
            <el-avatar :size="32" :class="msg.role">
              {{ msg.role === 'user' ? 'U' : 'AI' }}
            </el-avatar>
            <span class="name">
              {{ msg.role === 'user' ? '用户' : '智能助手' }}
              <span class="time">{{ formatTime(msg.timestamp) }}</span>
            </span>
          </div>

          <div class="message-content" :class="msg.role">
            <div class="markdown-body" v-html="renderMarkdown(msg.content)"></div>

            <div v-if="msg.metrics" class="metrics">
              <el-tag size="small">检索: {{ msg.metrics.retrieval_time }}ms</el-tag>
              <el-tag size="small">重排: {{ msg.metrics.rerank_time }}ms</el-tag>
              <el-tag size="small">生成: {{ msg.metrics.generation_time }}ms</el-tag>
              <el-tag size="small" type="success">总计: {{ msg.metrics.total_time }}ms</el-tag>
            </div>
          </div>
        </div>

        <div v-if="loading" class="message loading-message">
          <div class="message-header">
            <el-avatar :size="32" class="assistant">AI</el-avatar>
            <span class="name">智能助手</span>
          </div>
          <div class="message-content assistant">
            <el-icon class="is-loading"><Loading /></el-icon>
            <span>正在思考...</span>
          </div>
        </div>
      </div>

      <div class="input-container">
        <el-input
          v-model="query"
          placeholder="输入您的问题..."
          :disabled="loading"
          @keyup.enter="handleSubmit"
        >
          <template #append>
            <el-button
              type="primary"
              :loading="loading"
              @click="handleSubmit"
            >
              发送
            </el-button>
          </template>
        </el-input>

        <div class="input-options">
          <el-checkbox v-model="useStream">流式输出</el-checkbox>
          <el-input-number
            v-model="topK"
            :min="1"
            :max="10"
            size="small"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import axios from 'axios'
import MarkdownIt from 'markdown-it'
import { chatApi } from '@/api'

const md = new MarkdownIt()
const messagesRef = ref(null)
const messages = ref([])
const query = ref('')
const loading = ref(false)
const useStream = ref(true)
const topK = ref(5)
const abortController = ref(null)

// 组件是否仍然挂载的标记，防止卸载后继续更新状态
let isMounted = true

const sessionId = ref(localStorage.getItem('chat_session_id') || generateSessionId())

function generateSessionId() {
  const id = 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9)
  localStorage.setItem('chat_session_id', id)
  return id
}

async function loadHistory() {
  try {
    const res = await axios.get(chatApi.history(sessionId.value).url, { params: { limit: 20 } })
    const history = res.data.history
    if (history && history.length > 0) {
      messages.value = []
      history.reverse().forEach(log => {
        messages.value.push({ role: 'user', content: log.query, timestamp: log.created_at })
        messages.value.push({ role: 'assistant', content: log.answer, metrics: { total_time: log.total_time }, timestamp: log.created_at })
      })
    }
  } catch (e) { /* ignore */ }
}

const renderMarkdown = (content) => {
  return md.render(content)
}

const formatTime = (timestamp) => {
  const date = new Date(timestamp)
  return date.toLocaleTimeString()
}

const scrollToBottom = () => {
  if (messagesRef.value) {
    messagesRef.value.scrollTop = messagesRef.value.scrollHeight
  }
}

const handleSubmit = async () => {
  if (!query.value.trim()) {
    ElMessage.warning('请输入问题')
    return
  }

  const userMsg = {
    role: 'user',
    content: query.value,
    timestamp: new Date()
  }
  messages.value.push(userMsg)

  loading.value = true

  await nextTick()
  scrollToBottom()

  try {
    if (useStream.value) {
      await handleStreamQuery()
    } else {
      await handleNormalQuery()
    }
  } catch (error) {
    if (!isMounted) return
    if (error.name === 'AbortError') return
    ElMessage.error('查询失败: ' + error.message)
  }

  if (!isMounted) return
  query.value = ''
  loading.value = false
  scrollToBottom()
}

const handleNormalQuery = async () => {
  const response = await axios({
    ...chatApi.query({
      query: query.value,
      session_id: sessionId.value,
      stream: false,
      top_k: topK.value
    })
  })

  if (!isMounted) return

  const data = response.data

  messages.value.push({
    role: 'assistant',
    content: data.answer,
    metrics: {
      retrieval_time: data.retrieval_time,
      rerank_time: data.rerank_time,
      generation_time: data.generation_time,
      total_time: data.total_time
    },
    timestamp: new Date()
  })
}

const handleStreamQuery = async () => {
  const assistantMsg = {
    role: 'assistant',
    content: '',
    timestamp: new Date()
  }
  messages.value.push(assistantMsg)

  abortController.value = new AbortController()
  const { signal } = abortController.value

  const response = await fetch('/api/v1/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal,
    body: JSON.stringify({
      query: query.value,
      session_id: sessionId.value,
      stream: true,
      top_k: topK.value
    })
  })

  const reader = response.body.getReader()
  const decoder = new TextDecoder()

  while (true) {
    if (!isMounted) break
    const { done, value } = await reader.read()
    if (done) break

    const text = decoder.decode(value)
    const lines = text.split('\n')

    for (const line of lines) {
      if (!line.startsWith('data: ')) continue
      if (!isMounted) break
      try {
        const data = JSON.parse(line.slice(6))
        if (data.type === 'answer') {
          assistantMsg.content += data.data
          scrollToBottom()
        } else if (data.type === 'done') {
          loading.value = false
        }
      } catch (e) { /* ignore parse errors */ }
    }
  }
}

onMounted(() => {
  loadHistory()
})

onUnmounted(() => {
  isMounted = false
  if (abortController.value) {
    abortController.value.abort()
    abortController.value = null
  }
})
</script>

<style lang="scss" scoped>
.chat-view {
  height: 100%;

  .chat-container {
    height: 100%;
    display: flex;
    flex-direction: column;

    .chat-header {
      padding-bottom: 20px;
      border-bottom: 1px solid #eee;

      h2 {
        margin-bottom: 5px;
      }

      p {
        color: #999;
        font-size: 14px;
      }
    }

    .messages-container {
      flex: 1;
      overflow-y: auto;
      padding: 20px 0;

      .empty-state {
        text-align: center;
        padding: 60px 0;
        color: #999;

        p {
          margin-top: 20px;
        }
      }

      .message {
        margin-bottom: 20px;

        .message-header {
          display: flex;
          align-items: center;
          gap: 10px;
          margin-bottom: 8px;

          .name {
            font-size: 14px;
            font-weight: 600;
            color: #333;

            .time {
              font-weight: 400;
              font-size: 12px;
              color: #999;
              margin-left: 8px;
            }
          }
        }
      }

      .loading-message {
        opacity: 0.7;
      }

      .message-content {
        padding: 0 0 0 42px;

        .metrics {
          margin-top: 10px;

          .el-tag {
            margin-right: 5px;
          }
        }
      }
    }

    .input-container {
      padding-top: 20px;
      border-top: 1px solid #eee;

      .input-options {
        display: flex;
        align-items: center;
        gap: 20px;
        margin-top: 10px;
      }
    }
  }

  .el-avatar {
    &.user {
      background: #1976d2;
      color: white;
    }

    &.assistant {
      background: #4caf50;
      color: white;
    }
  }
}
</style>
