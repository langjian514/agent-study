<template>
  <div class="app-container">
    <el-container>
      <!-- 侧边栏 -->
      <el-aside width="240px" class="sidebar">
        <div class="logo">
          <h1>Agentic RAG</h1>
          <p>智能问答系统</p>
        </div>
        
        <el-menu
          :default-active="activeMenu"
          router
          class="sidebar-menu"
        >
          <el-menu-item index="/">
            <el-icon><ChatDotRound /></el-icon>
            <span>智能问答</span>
          </el-menu-item>
          
          <el-menu-item index="/documents">
            <el-icon><Document /></el-icon>
            <span>文档管理</span>
          </el-menu-item>
          
          <el-menu-item index="/stats">
            <el-icon><DataAnalysis /></el-icon>
            <span>系统统计</span>
          </el-menu-item>
        </el-menu>
      </el-aside>
      
      <!-- 主内容区 -->
      <el-main class="main-content">
        <router-view />
      </el-main>
    </el-container>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const activeMenu = computed(() => route.path)
</script>

<style lang="scss" scoped>
.app-container {
  height: 100vh;
  
  .el-container {
    height: 100%;
  }
  
  .sidebar {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    
    .logo {
      padding: 30px 20px;
      text-align: center;
      
      h1 {
        font-size: 24px;
        margin: 0;
        font-weight: bold;
      }
      
      p {
        font-size: 12px;
        margin-top: 5px;
        opacity: 0.8;
      }
    }
    
    .sidebar-menu {
      background: transparent;
      border: none;
      
      .el-menu-item {
        color: white;
        
        &:hover {
          background: rgba(255, 255, 255, 0.1);
        }
        
        &.is-active {
          background: rgba(255, 255, 255, 0.2);
        }
      }
    }
  }
  
  .main-content {
    background: #f5f7fa;
    padding: 20px;
  }
}
</style>