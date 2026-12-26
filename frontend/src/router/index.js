import { createRouter, createWebHashHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('../layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', component: () => import('../views/Dashboard.vue'), meta: { title: '仪表盘' } },
      { path: 'detect', name: 'detect', component: () => import('../views/Detect.vue'), meta: { title: '智能检测' } },
      { path: 'records', name: 'records', component: () => import('../views/Records.vue'), meta: { title: '检测记录' } },
      { path: 'records/:id', name: 'record-detail', component: () => import('../views/Detail.vue'), meta: { title: '检测详情' } },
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

router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!to.meta.public && !token) return { path: '/login' }
  if (to.path === '/login' && token) return { path: '/dashboard' }
  return true
})

export default router