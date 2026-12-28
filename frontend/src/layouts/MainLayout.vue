<template>
  <el-container class="layout">
    <el-aside width="216px" class="aside">
      <div class="logo">
        <span class="emoji">🍎</span>
        <div class="brand">
          <div class="title">智能水果分级分类系统</div>
          <div class="sub">FruitGrade AI</div>
        </div>
      </div>
      <el-menu :default-active="activeMenu" router class="menu">
        <el-menu-item index="/dashboard"><el-icon><Odometer /></el-icon><span>仪表盘</span></el-menu-item>
        <el-menu-item index="/detect"><el-icon><Camera /></el-icon><span>智能检测</span></el-menu-item>
        <el-menu-item index="/records"><el-icon><Tickets /></el-icon><span>检测记录</span></el-menu-item>
        <el-menu-item index="/logs"><el-icon><Document /></el-icon><span>操作日志</span></el-menu-item>
        <el-menu-item index="/fruits"><el-icon><Apple /></el-icon><span>水果品种</span></el-menu-item>
        <el-menu-item index="/rules"><el-icon><SetUp /></el-icon><span>分级规则</span></el-menu-item>
        <el-menu-item index="/models"><el-icon><Cpu /></el-icon><span>模型管理</span></el-menu-item>
        <el-menu-item v-if="store.isAdmin" index="/users"><el-icon><UserFilled /></el-icon><span>用户管理</span></el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="header">
        <div class="page-title">{{ route.meta.title || '' }}</div>
        <div class="right">
          <el-tag v-if="detector" size="small" :type="detector.fallback ? 'warning' : 'success'" effect="plain">
            {{ detector.fallback ? 'OpenCV 传统视觉' : detector.backend }}
          </el-tag>
          <el-dropdown @command="onCommand">
            <span class="user">
              <el-avatar :size="30">{{ (store.displayName || 'U').slice(0, 1) }}</el-avatar>
              <span class="name">{{ store.displayName }}</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>{{ (store.roles || []).join(' / ') }}</el-dropdown-item>
                <el-dropdown-item command="change-password" divided>修改密码</el-dropdown-item>
                <el-dropdown-item command="logout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>
      <el-main class="main">
        <router-view v-slot="{ Component }">
          <!-- 只缓存智能检测页：切到其他页面再回来，已选图片、检测中状态与结果都保留 -->
          <keep-alive :include="['Detect']">
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { api } from '../api'
import { useUserStore } from '../stores/user'

const store = useUserStore()
const route = useRoute()
const router = useRouter()
const detector = ref(null)

const activeMenu = computed(() => route.path)

onMounted(async () => {
  if (!store.user) {
    try {
      await store.fetchMe()
    } catch (e) {
      /* 拦截器已处理 */
    }
  }
  try {
    const res = await api.health()
    detector.value = res.detector || null
  } catch (e) {
    detector.value = null
  }
})

async function onCommand(command) {
  if (command === 'change-password') {
    router.push('/change-password')
    return
  }
  if (command !== 'logout') return
  await ElMessageBox.confirm('确定退出登录？', '提示', { type: 'warning' })
  await store.logout()
  router.push('/login')
}
</script>

<style scoped>
.layout {
  height: 100%;
}
.aside {
  background: #10291a;
  color: #e7f4ea;
  display: flex;
  flex-direction: column;
}
.logo {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 18px 14px 14px;
}
.logo .emoji {
  font-size: 24px;
  line-height: 1;
  flex-shrink: 0;
}
.logo .brand {
  min-width: 0;
}
.logo .title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: 0.5px;
  white-space: nowrap;
}
.logo .sub {
  margin-top: 2px;
  font-size: 11px;
  line-height: 1.2;
  color: #7fb08c;
  letter-spacing: 1.2px;
}
.menu {
  flex: 1;
  border-right: none;
  background: transparent;
  --el-menu-bg-color: transparent;
  --el-menu-text-color: #c8ddcd;
  --el-menu-hover-bg-color: rgba(255, 255, 255, 0.08);
  --el-menu-active-color: #7ee2a8;
}
.menu :deep(.el-menu-item.is-active) {
  background: rgba(126, 226, 168, 0.14);
  border-radius: 8px;
  margin: 0 8px;
}
.header {
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fff;
  border-bottom: 1px solid #eef1f4;
}
.page-title {
  font-size: 16px;
  font-weight: 600;
  color: #1f2d3d;
}
.right {
  display: flex;
  align-items: center;
  gap: 14px;
}
.user {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  color: #33475b;
}
.user .name {
  font-size: 13px;
}
.main {
  padding: 18px;
  overflow-y: auto;
}
</style>