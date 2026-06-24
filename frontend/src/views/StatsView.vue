<template>
  <div class="stats-view">
    <div class="stats-grid">
      <!-- 系统状态 -->
      <div class="stat-card card">
        <div class="stat-header">
          <el-icon :size="30"><Monitor /></el-icon>
          <h3>系统状态</h3>
        </div>
        <div class="stat-content">
          <div class="stat-item">
            <span class="label">状态</span>
            <el-tag :type="health.status === 'healthy' ? 'success' : 'warning'">
              {{ health.status }}
            </el-tag>
          </div>
          <div class="stat-item">
            <span class="label">版本</span>
            <span class="value">{{ health.version }}</span>
          </div>
          <div class="services">
            <div class="service-item">
              <span>MySQL</span>
              <el-tag :type="health.services?.mysql ? 'success' : 'danger'" size="small">
                {{ health.services?.mysql ? '正常' : '异常' }}
              </el-tag>
            </div>
            <div class="service-item">
              <span>Milvus</span>
              <el-tag :type="health.services?.milvus ? 'success' : 'danger'" size="small">
                {{ health.services?.milvus ? '正常' : '异常' }}
              </el-tag>
            </div>
            <div class="service-item">
              <span>Redis</span>
              <el-tag :type="health.services?.redis ? 'success' : 'danger'" size="small">
                {{ health.services?.redis ? '正常' : '异常' }}
              </el-tag>
            </div>
          </div>
        </div>
      </div>
      
      <!-- 文档统计 -->
      <div class="stat-card card">
        <div class="stat-header">
          <el-icon :size="30"><Document /></el-icon>
          <h3>文档统计</h3>
        </div>
        <div class="stat-content">
          <div class="stat-number">
            <span class="number">{{ stats.total_documents }}</span>
            <span class="label">文档总数</span>
          </div>
          <div class="stat-number">
            <span class="number">{{ stats.total_chunks }}</span>
            <span class="label">分块总数</span>
          </div>
        </div>
      </div>
      
      <!-- 查询统计 -->
      <div class="stat-card card">
        <div class="stat-header">
          <el-icon :size="30"><ChatDotRound /></el-icon>
          <h3>查询统计</h3>
        </div>
        <div class="stat-content">
          <div class="stat-number">
            <span class="number">{{ stats.total_queries }}</span>
            <span class="label">查询总数</span>
          </div>
          <div class="stat-number">
            <span class="number">{{ stats.vector_count }}</span>
            <span class="label">向量数量</span>
          </div>
        </div>
      </div>
      
      <!-- 性能指标 -->
      <div class="stat-card card">
        <div class="stat-header">
          <el-icon :size="30"><Timer /></el-icon>
          <h3>性能指标</h3>
        </div>
        <div class="stat-content">
          <div class="metric-item">
            <span class="label">平均检索时间</span>
            <span class="value">{{ avgRetrievalTime }} ms</span>
          </div>
          <div class="metric-item">
            <span class="label">平均生成时间</span>
            <span class="value">{{ avgGenerationTime }} ms</span>
          </div>
          <div class="metric-item">
            <span class="label">平均总时间</span>
            <span class="value">{{ avgTotalTime }} ms</span>
          </div>
        </div>
      </div>
    </div>
    
    <!-- 最近查询 -->
    <div class="recent-queries card">
      <h3>最近查询</h3>
      <el-table :data="recentQueries" stripe>
        <el-table-column prop="query" label="查询" />
        <el-table-column prop="total_time" label="耗时(ms)" width="100" />
        <el-table-column prop="feedback" label="反馈" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.feedback === 1" type="success">满意</el-tag>
            <el-tag v-else-if="row.feedback === 0" type="danger">不满意</el-tag>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="180">
          <template #default="{ row }">
            {{ formatTime(row.created_at) }}
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import axios from 'axios'
import { systemApi, chatApi } from '@/api'

const health = ref({})
const stats = ref({})
const recentQueries = ref([])
const avgRetrievalTime = ref(0)
const avgGenerationTime = ref(0)
const avgTotalTime = ref(0)

// 加载健康状态
const loadHealth = async () => {
  try {
    const response = await axios({
      ...systemApi.health()
    })
    health.value = response.data
  } catch (error) {
    ElMessage.error('获取系统状态失败')
  }
}

// 加载统计信息
const loadStats = async () => {
  try {
    const response = await axios({
      ...systemApi.stats()
    })
    stats.value = response.data
    avgRetrievalTime.value = response.data.avg_retrieval_time ?? 0
    avgGenerationTime.value = response.data.avg_generation_time ?? 0
    avgTotalTime.value = response.data.avg_total_time ?? 0
    recentQueries.value = response.data.recent_queries ?? []
  } catch (error) {
    ElMessage.error('获取统计信息失败')
  }
}

// 格式化时间
const formatTime = (time) => {
  return new Date(time).toLocaleString()
}

// 刷新数据
const refresh = async () => {
  await loadHealth()
  await loadStats()
}

onMounted(() => {
  refresh()
})

// 页面卸载时自动清理定时器
const timer = ref(null)
onMounted(() => {
  refresh()
  timer.value = setInterval(refresh, 60000) // 改为60秒刷新一次
})
onUnmounted(() => {
  if (timer.value) clearInterval(timer.value)
})
</script>

<style lang="scss" scoped>
.stats-view {
  .stats-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 20px;
    margin-bottom: 20px;
    
    .stat-card {
      .stat-header {
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 20px;
        
        h3 {
          margin: 0;
        }
      }
      
      .stat-content {
        .stat-item {
          display: flex;
          justify-content: space-between;
          padding: 10px 0;
          
          .label {
            color: #666;
          }
          
          .value {
            font-weight: bold;
          }
        }
        
        .services {
          margin-top: 15px;
          
          .service-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 8px 0;
          }
        }
        
        .stat-number {
          text-align: center;
          padding: 20px;
          
          .number {
            font-size: 32px;
            font-weight: bold;
            color: #1976d2;
          }
          
          .label {
            display: block;
            margin-top: 5px;
            color: #666;
          }
        }
        
        .metric-item {
          display: flex;
          justify-content: space-between;
          padding: 10px 0;
          border-bottom: 1px solid #eee;
          
          &:last-child {
            border-bottom: none;
          }
          
          .value {
            font-weight: bold;
            color: #1976d2;
          }
        }
      }
    }
  }
  
  .recent-queries {
    h3 {
      margin-bottom: 20px;
    }
  }
}
</style>
