import { createRouter, createWebHashHistory } from 'vue-router'
import { useUserStore } from '../stores/user'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { public: true } },
  {
    path: '/change-password',
    name: 'change-password',
    component: () => import('../views/ChangePassword.vue'),
    meta: { title: '修改密码' }
  },
  {
    path: '/',
    component: () => import('../layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', component: () => import('../views/Dashboard.vue'), meta: { title: '仪表盘' } },
      { path: 'detect', name: 'detect', component: () => import('../views/Detect.vue'), meta: { title: '智能检测' } },
      { path: 'records', name: 'records', component: () => import('../views/Records.vue'), meta: { title: '检测记录' } },
      { path: 'records/:id', name: 'record-detail', component: () => import('../views/Detail.vue'), meta: { title: '检测详情' } },
      { path: 'logs', name: 'logs', component: () => import('../views/Logs.vue'), meta: { title: '操作日志' } },
      { path: 'fruits', name: 'fruits', component: () => import('../views/Fruits.vue'), meta: { title: '水果品种' } },
      { path: 'rules', name: 'rules', component: () => import('../views/Rules.vue'), meta: { title: '分级规则' } },
      { path: 'models', name: 'models', component: () => import('../views/Models.vue'), meta: { title: '模型管理' } },
      { path: 'users', name: 'users', component: () => import('../views/Users.vue'), meta: { title: '用户管理' } }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' }
]

const router = createRouter({
  history: createWebHashHistory(),
  routes
})

// 登录校验 + “必须改密”账号拦截：未改密前只允许停留在修改密码页
router.beforeEach(async (to) => {
  const token = localStorage.getItem('token')
  if (!to.meta.public && !token) return { path: '/login' }
  if (!token) return true
  if (to.path === '/login') return { path: '/dashboard' }

  const store = useUserStore()
  if (!store.user) {
    try {
      await store.fetchMe()
    } catch (e) {
      /* 401 等由请求拦截器处理 */
      return true
    }
  }
  if (store.mustChangePassword && to.path !== '/change-password') {
    return { path: '/change-password' }
  }
  return true
})

export default router