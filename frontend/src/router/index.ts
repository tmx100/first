import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '../stores/auth'

export const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: () => {
      try {
        const user = JSON.parse(localStorage.getItem('srh_user') || 'null')
        return user?.role === 'admin' ? '/admin' : '/exhibition'
      } catch {
        return '/exhibition'
      }
    },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
    meta: { title: '登录 · 港通天下', public: true },
  },
  {
    path: '/exhibition',
    name: 'exhibition',
    component: () => import('../views/ExhibitionView.vue'),
    meta: { title: '3D 展厅 · 港通天下', requiresAuth: true },
  },
  {
    path: '/admin',
    component: () => import('../views/admin/AdminLayout.vue'),
    meta: { requiresAuth: true, roles: ['admin'] },
    children: [
      { path: '', redirect: '/admin/dashboard' },
      {
        path: 'dashboard',
        name: 'admin-dashboard',
        component: () => import('../views/admin/DashboardView.vue'),
        meta: { title: '数据概览 · 港通天下控制台', requiresAuth: true, roles: ['admin'] },
      },
      {
        path: 'artifacts',
        name: 'admin-artifacts',
        component: () => import('../views/admin/ArtifactsView.vue'),
        meta: { title: '文物管理 · 港通天下控制台', requiresAuth: true, roles: ['admin'] },
      },
      {
        path: 'artifacts/new',
        name: 'admin-artifact-new',
        component: () => import('../views/admin/ArtifactEditView.vue'),
        meta: { title: '新增文物 · 港通天下控制台', requiresAuth: true, roles: ['admin'] },
      },
      {
        path: 'artifacts/:id/edit',
        name: 'admin-artifact-edit',
        component: () => import('../views/admin/ArtifactEditView.vue'),
        props: true,
        meta: { title: '编辑文物 · 港通天下控制台', requiresAuth: true, roles: ['admin'] },
      },
      {
        path: 'audios',
        name: 'admin-audios',
        component: () => import('../views/admin/AudiosView.vue'),
        meta: { title: '语音资源 · 港通天下控制台', requiresAuth: true, roles: ['admin'] },
      },
      {
        path: 'users',
        name: 'admin-users',
        component: () => import('../views/admin/UsersView.vue'),
        meta: { title: '用户管理 · 港通天下控制台', requiresAuth: true, roles: ['admin'] },
      },
    ],
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('../views/ForbiddenView.vue'),
    meta: { title: '无权访问 · 港通天下', public: true },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('../views/NotFoundView.vue'),
    meta: { title: '页面未找到 · 港通天下', public: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

// 全局路由守卫：恢复登录态、校验登录与角色
router.beforeEach(async (to) => {
  const auth = useAuthStore()

  // 有 token 但内存中没有用户信息（例如刷新页面）：回查 /auth/me
  if (auth.token && !auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      auth.clear()
    }
  }

  if (to.meta.title) document.title = to.meta.title as string

  if (to.meta.requiresAuth && !auth.isLoggedIn) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  if (to.path === '/login' && auth.isLoggedIn) {
    return auth.isAdmin ? '/admin' : '/exhibition'
  }

  const roles = to.meta.roles as string[] | undefined
  if (roles && (!auth.user || !roles.includes(auth.user.role))) {
    return { path: '/403' }
  }

  return true
})

export default router
