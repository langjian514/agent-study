<template>
  <div class="documents-view">
    <!-- 上传区域 -->
    <div class="upload-section card">
      <h3>上传文档</h3>
      <el-upload
        ref="uploadRef"
        :action="uploadUrl"
        :headers="uploadHeaders"
        :on-success="handleUploadSuccess"
        :on-error="handleUploadError"
        :before-upload="beforeUpload"
        :show-file-list="false"
        drag
      >
        <el-icon class="el-icon--upload"><upload-filled /></el-icon>
        <div class="el-upload__text">拖拽文件到此处或 <em>点击上传</em></div>
        <template #tip>
          <div class="el-upload__tip">支持 PDF、DOCX、TXT、MD 格式，最大 10MB</div>
        </template>
      </el-upload>
    </div>

    <!-- 文档列表 -->
    <div class="documents-list card">
      <div class="list-header">
        <h3>文档列表</h3>
        <div class="filters">
          <el-input v-model="searchFilename" placeholder="搜索文件名" clearable @change="loadDocuments" />
          <el-select v-model="filterStatus" placeholder="状态筛选" clearable @change="loadDocuments">
            <el-option label="处理中" value="processing" />
            <el-option label="成功" value="success" />
            <el-option label="失败" value="failed" />
          </el-select>
        </div>
      </div>

      <el-table :data="documents" stripe @row-click="openDetail">
        <el-table-column prop="filename" label="文件名" />
        <el-table-column prop="file_type" label="类型" width="80" />
        <el-table-column prop="file_size" label="大小" width="100">
          <template #default="{ row }">{{ formatFileSize(row.file_size) }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag v-if="row.status === 'processing'" type="warning">
              <el-icon class="is-loading" style="margin-right:4px"><Loading /></el-icon>
              处理中 {{ row.process_percent }}%
            </el-tag>
            <el-tag v-else-if="row.status === 'success'" type="success">成功</el-tag>
            <el-tag v-else-if="row.status === 'failed'" type="danger">失败</el-tag>
            <el-tag v-else type="info">待处理</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="分块数" width="80" />
        <el-table-column prop="created_at" label="上传时间" width="170">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" @click.stop>
          <template #default="{ row }">
            <el-button size="small" @click.stop="openDetail(row)">查看</el-button>
            <el-button size="small" type="danger" @click.stop="deleteDocument(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 顶部进度条（处理中文档） -->
      <div v-if="processingDoc" style="margin-top:12px">
        <div style="display:flex;justify-content:space-between;font-size:12px;color:#666;margin-bottom:4px">
          <span>{{ processingDoc.filename }} — {{ stepLabel(processingDoc.process_step) }}</span>
          <span>{{ processingDoc.process_percent }}%</span>
        </div>
        <el-progress :percentage="processingDoc.process_percent || 0" :stroke-width="6" color="#e6a23c" />
      </div>

      <el-pagination
        v-model:current-page="currentPage"
        v-model:page-size="pageSize"
        :total="total"
        layout="total, prev, pager, next"
        @current-change="loadDocuments"
      />
    </div>

    <!-- 文档详情对话框 -->
    <el-dialog v-model="showDetailDialog" title="文档详情" width="600px" :before-close="closeDetail">
      <!-- 处理中：顶部进度条 -->
      <div v-if="currentDocument.status === 'processing'" style="margin-bottom:16px">
        <el-progress :percentage="currentDocument.process_percent || 0" :stroke-width="8" color="#e6a23c" />
        <p style="text-align:center;color:#e6a23c;margin-top:8px">
          <el-icon class="is-loading"><Loading /></el-icon>
          {{ stepLabel(currentDocument.process_step) }}
        </p>
      </div>

      <!-- 成功：绿色标签 -->
      <div v-if="currentDocument.status === 'success'" style="margin-bottom:16px">
        <el-tag type="success" size="large">
          <el-icon style="margin-right:4px"><CircleCheck /></el-icon>
          处理成功 — {{ currentDocument.chunk_count }} 个分块
        </el-tag>
      </div>

      <!-- 失败：红色标签 + 错误信息 -->
      <div v-if="currentDocument.status === 'failed'" style="margin-bottom:16px">
        <el-tag type="danger" size="large" style="margin-bottom:8px">
          <el-icon style="margin-right:4px"><CircleClose /></el-icon>
          处理失败
        </el-tag>
        <el-alert v-if="currentDocument.fail_msg" :title="currentDocument.fail_msg" type="error" :closable="false" />
        <el-alert v-else title="未知错误" type="error" :closable="false" />
      </div>

      <el-descriptions :column="2" border>
        <el-descriptions-item label="文件名">{{ currentDocument.filename }}</el-descriptions-item>
        <el-descriptions-item label="类型">{{ currentDocument.file_type }}</el-descriptions-item>
        <el-descriptions-item label="大小">{{ formatFileSize(currentDocument.file_size) }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag :type="statusType(currentDocument.status)">{{ currentDocument.status }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="标题">
          <el-input v-model="currentDocument.title" size="small" placeholder="自动回填" />
        </el-descriptions-item>
        <el-descriptions-item label="作者">
          <el-input v-model="currentDocument.author" size="small" placeholder="自动回填" />
        </el-descriptions-item>
        <el-descriptions-item label="分类">
          <el-select v-model="currentDocument.category" size="small" placeholder="选择分类" style="width:100%">
            <el-option label="软件工程" value="软件工程" />
            <el-option label="技术文档" value="技术文档" />
            <el-option label="产品手册" value="产品手册" />
            <el-option label="其他" value="其他" />
          </el-select>
        </el-descriptions-item>
        <el-descriptions-item label="分块数">{{ currentDocument.chunk_count }}</el-descriptions-item>
      </el-descriptions>

      <div v-if="currentDocument.error_message" style="margin-top:12px">
        <el-alert type="error" :closable="false">{{ currentDocument.error_message }}</el-alert>
      </div>

      <!-- 底部按钮 -->
      <template #footer>
        <el-button @click="refreshDetail">刷新状态</el-button>
        <el-button
          v-if="currentDocument.status === 'failed'"
          type="primary"
          :loading="reprocessing"
          @click="reprocessDocument"
        >重新解析</el-button>
        <el-button @click="closeDetail">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'
import { documentApi } from '@/api'

const documents = ref([])
const currentPage = ref(1)
const pageSize = ref(20)
const total = ref(0)
const searchFilename = ref('')
const filterStatus = ref('')
const showDetailDialog = ref(false)
const currentDocument = ref({})
const processingDoc = computed(() => documents.value.find(d => d.status === 'processing'))
const reprocessing = ref(false)

const uploadUrl = '/api/v1/documents/upload'
const uploadHeaders = {}

// 详情轮询
let pollTimer = null

const stepLabel = (step) => {
  const map = {
    validate: '文件校验', extract_meta: '提取元数据',
    extract_text: '文本抽取', chunking: '分块入库',
    pending: '等待中', timeout: '超时',
  }
  return map[step] || step || '-'
}

const statusType = (s) => {
  const map = { success: 'success', processing: 'warning', failed: 'danger', pending: 'info' }
  return map[s] || 'info'
}

// 加载文档列表
const loadDocuments = async () => {
  try {
    const res = await axios({ ...documentApi.list({
      filename: searchFilename.value, status: filterStatus.value,
      limit: pageSize.value, offset: (currentPage.value - 1) * pageSize.value
    })})
    documents.value = res.data.documents
    total.value = res.data.total
  } catch { ElMessage.error('加载文档列表失败') }
}

// 上传前检查
const beforeUpload = (file) => {
  const allowed = ['.pdf', '.docx', '.doc', '.txt', '.md']
  const ext = file.name.substring(file.name.lastIndexOf('.')).toLowerCase()
  if (!allowed.includes(ext)) { ElMessage.error('不支持的文件类型'); return false }
  if (file.size > 10 * 1024 * 1024) { ElMessage.error('文件大小超过10MB'); return false }
  return true
}

const handleUploadSuccess = () => { ElMessage.success('文档上传成功'); loadDocuments() }
const handleUploadError = () => { ElMessage.error('文档上传失败') }

// 打开详情（开始轮询）
const openDetail = async (doc) => {
  showDetailDialog.value = true
  await fetchDetail(doc.id)
  startPolling(doc.id)
}

const fetchDetail = async (id) => {
  try {
    const res = await axios({ ...documentApi.detail(id) })
    currentDocument.value = res.data
  } catch {
    if (!showDetailDialog.value) return
    ElMessage.warning('状态刷新失败，点击手动刷新')
  }
}

const startPolling = (id) => {
  stopPolling()
  pollTimer = setInterval(() => {
    if (!showDetailDialog.value) { stopPolling(); return }
    fetchDetail(id)
  }, 3000)
}

const stopPolling = () => {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

// 关闭详情（停止轮询）
const closeDetail = () => {
  stopPolling()
  showDetailDialog.value = false
}

const refreshDetail = () => {
  if (currentDocument.value.id) fetchDetail(currentDocument.value.id)
}

// 重新解析
const reprocessDocument = async () => {
  if (!currentDocument.value.id) return
  reprocessing.value = true
  try {
    const res = await axios.put(`/api/v1/documents/${currentDocument.value.id}/reprocess`)
    ElMessage.success('重新解析已启动')
    currentDocument.value.status = 'processing'
    currentDocument.value.process_percent = 0
    currentDocument.value.process_step = 'pending'
    currentDocument.value.fail_msg = null
    startPolling(currentDocument.value.id)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '重新解析失败')
  } finally { reprocessing.value = false }
}

// 查看文档（旧兼容）
const viewDocument = async (doc) => { openDetail(doc) }

// 删除文档
const deleteDocument = async (doc) => {
  try {
    await ElMessageBox.confirm('确定要删除该文档吗？', '提示', { type: 'warning' })
    await axios({ ...documentApi.delete(doc.id) })
    ElMessage.success('文档删除成功')
    loadDocuments()
  } catch (e) { if (e !== 'cancel') ElMessage.error('删除文档失败') }
}

const formatFileSize = (size) => {
  if (size < 1024) return size + ' B'
  if (size < 1024 * 1024) return (size / 1024).toFixed(2) + ' KB'
  return (size / (1024 * 1024)).toFixed(2) + ' MB'
}

const formatTime = (time) => new Date(time).toLocaleString()

onMounted(() => { loadDocuments() })
onUnmounted(() => { stopPolling() })
</script>

<style lang="scss" scoped>
.documents-view {
  .upload-section { margin-bottom: 20px; h3 { margin-bottom: 20px } }
  .documents-list {
    .list-header {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px;
      h3 { margin: 0 }
      .filters { display: flex; gap: 10px; .el-input { width: 200px } .el-select { width: 120px } }
    }
    .el-pagination { margin-top: 20px; justify-content: center }
  }
}
</style>
