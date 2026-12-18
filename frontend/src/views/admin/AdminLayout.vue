<template>
  <div class="admin-layout">
    <!-- 左侧导航 -->
    <aside class="side">
      <div class="side-brand">
        <svg viewBox="0 0 64 64" width="30" height="30" aria-hidden="true">
          <polygon points="32,5 53,18 55,42 32,59 9,42 11,18" fill="none" stroke="#7fe3ff" stroke-width="3" />
          <polygon points="32,17 44,24 45,39 32,48 19,39 20,24" fill="#46c8ff" opacity="0.9" />
        </svg>
        <div>
          <strong>尼罗河展厅</strong>
          <span>馆长控制台</span>
        </div>
      </div>

      <el-menu :default-active="activeMenu" router class="side-menu">
        <el-menu-item index="/admin/dashboard">
          <el-icon><DataBoard /></el-icon>
          <span>数据概览</span>
        </el-menu-item>
        <el-menu-item index="/admin/artifacts">
          <el-icon><Collection /></el-icon>
          <span>文物管理</span>
        </el-menu-item>
        <el-menu-item index="/admin/audios">
          <el-icon><Headset /></el-icon>
          <span>语音资源</span>
        </el-menu-item>
        <el-menu-item index="/admin/users">
          <el-icon><UserFilled /></el-icon>
          <span>用户管理</span>
        </el-menu-item>
      </el-menu>

      <div class="side-foot">
        <div class="me">
          <span class="avatar">{{ avatarText }}</span>
          <div class="me-text">
            <strong>{{ auth.user?.nickname || auth.user?.username }}</strong>
            <span>@{{ auth.user?.username }} · 管理员</span>
          </div>
        </div>
        <el-button class="side-btn" type="primary" plain @click="router.push('/exhibition')">
          <el-icon><Monitor /></el-icon><span>进入 3D 展厅</span>
        </el-button>
        <el-button class="side-btn" text @click="onLogout">
          <el-icon><SwitchButton /></el-icon><span>退出登录</span>
        </el-button>
      </div>
    </aside>

    <!-- 右侧内容 -->
    <div class="main">
      <header class="topbar">
        <div>
          <p class="eyebrow">{{ crumb }}</p>
          <h1>{{ pageTitle }}</h1>
        </div>
        <div class="top-actions">
          <span class="live-dot"></span>
          <span class="text-faint">展厅实时生效 · 保存后刷新展厅即可看到变化</span>
        </div>
      </header>
      <div class="content">
        <router-view :key="route.fullPath" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/** 管理后台外壳：左侧导航 + 顶部标题 + 内容出口 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Collection, DataBoard, Headset, Monitor, SwitchButton, UserFilled } from '@element-plus/icons-vue'
import { useAuthStore } from '../../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const SECTIONS = [
  { path: '/admin/dashboard', title: '数据概览', crumb: 'DASHBOARD' },
  { path: '/admin/artifacts', title: '文物管理', crumb: 'ARTIFACTS' },
  { path: '/admin/audios', title: '语音资源', crumb: 'AUDIO LIBRARY' },
  { path: '/admin/users', title: '用户管理', crumb: 'USERS' },
]

const activeMenu = computed(() => {
  const found = SECTIONS.find((s) => route.path === s.path || route.path.startsWith(s.path + '/'))
  return found?.path ?? '/admin/dashboard'
})

const pageTitle = computed(() => {
  const metaTitle = (route.meta.title as string | undefined) || ''
  if (route.name === 'admin-artifact-new') return '新增文物'
  if (route.name === 'admin-artifact-edit') return '编辑文物'
  const found = SECTIONS.find((s) => s.path === activeMenu.value)
  return found?.title ?? metaTitle.split(' · ')[0] ?? '控制台'
})

const crumb = computed(() => {
  if (route.name === 'admin-artifact-new') return 'ARTIFACTS / NEW'
  if (route.name === 'admin-artifact-edit') return 'ARTIFACTS / EDIT'
  const found = SECTIONS.find((s) => s.path === activeMenu.value)
  return found?.crumb ?? 'CONSOLE'
})

const avatarText = computed(() => {
  const name = auth.user?.nickname || auth.user?.username || '馆'
  return name.slice(0, 1).toUpperCase()
})

async function onLogout() {
  try {
    await ElMessageBox.confirm('确定退出管理后台吗？', '退出登录', {
      confirmButtonText: '退出',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  auth.clear()
  ElMessage.success('已退出登录')
  await router.replace('/login')
}
</script>

<style scoped>
.admin-layout {
  height: 100%;
  display: flex;
  background:
    radial-gradient(900px 520px at 85% -10%, rgba(31, 86, 168, 0.22), transparent 60%),
    linear-gradient(160deg, #050a15 0%, #04070f 60%, #050b16 100%);
}

/* ---------------- 侧栏 ---------------- */
.side {
  flex: none;
  width: 228px;
  display: flex;
  flex-direction: column;
  padding: 20px 14px 16px;
  background: rgba(6, 13, 26, 0.82);
  border-right: 1px solid var(--srh-border);
  backdrop-filter: blur(12px);
}
.side-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 8px 18px;
  border-bottom: 1px solid rgba(96, 170, 255, 0.12);
  margin-bottom: 12px;
}
.side-brand div {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
}
.side-brand strong {
  font-size: 16px;
  letter-spacing: 0.12em;
}
.side-brand span {
  font-size: 11px;
  color: var(--srh-text-3);
  letter-spacing: 0.14em;
}
.side-menu {
  flex: 1;
  border-right: 0;
  background: transparent;
  --el-menu-item-height: 44px;
  --el-menu-item-font-size: 14px;
  --el-menu-bg-color: transparent;
  --el-menu-hover-bg-color: rgba(70, 200, 255, 0.08);
  --el-menu-active-color: #6fd6ff;
}
.side-menu :deep(.el-menu-item) {
  border-radius: 10px;
  margin-bottom: 4px;
  color: var(--srh-text-2);
}
.side-menu :deep(.el-menu-item.is-active) {
  background: linear-gradient(90deg, rgba(70, 200, 255, 0.18), rgba(70, 200, 255, 0.04));
  box-shadow: inset 2px 0 0 var(--srh-accent);
  color: #dff4ff;
  font-weight: 600;
}
.side-foot {
  display: grid;
  gap: 8px;
  padding-top: 12px;
  border-top: 1px solid rgba(96, 170, 255, 0.12);
}
.me {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  border-radius: 12px;
  background: rgba(16, 32, 58, 0.5);
  border: 1px solid var(--srh-border);
}
.avatar {
  flex: none;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  color: #04121f;
  background: linear-gradient(140deg, #8fe6ff, #2f8fe6);
  box-shadow: 0 0 14px rgba(70, 200, 255, 0.35);
}
.me-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.35;
}
.me-text strong {
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.me-text span {
  font-size: 11px;
  color: var(--srh-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.side-btn {
  width: 100%;
  margin-left: 0 !important;
}

/* ---------------- 主区域 ---------------- */
.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.topbar {
  flex: none;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  padding: 22px 28px 14px;
  border-bottom: 1px solid rgba(96, 170, 255, 0.1);
}
.topbar h1 {
  margin: 4px 0 0;
  font-size: 24px;
  font-weight: 650;
  letter-spacing: 0.04em;
}
.top-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  white-space: nowrap;
}
.live-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--srh-success);
  box-shadow: 0 0 8px var(--srh-success);
  animation: srh-pulse 2.2s ease-in-out infinite;
}
.content {
  flex: 1;
  overflow: auto;
  padding: 20px 28px 36px;
}

@media (max-width: 900px) {
  .side {
    width: 64px;
    padding: 14px 8px;
  }
  .side-brand div,
  .side-menu :deep(.el-menu-item span),
  .me-text,
  .side-btn span,
  .top-actions {
    display: none;
  }
  .side-brand {
    justify-content: center;
    padding: 4px 0 12px;
  }
  .side-menu :deep(.el-menu-item) {
    justify-content: center;
    padding: 0 !important;
  }
  .me {
    justify-content: center;
    padding: 6px 0;
  }
  .side-foot .el-button {
    padding-left: 0;
    padding-right: 0;
  }
  .topbar {
    padding: 16px 16px 10px;
  }
  .content {
    padding: 14px 16px 28px;
  }
}
</style>
