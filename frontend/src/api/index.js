import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api/v1',
  timeout: 180000
})

http.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body.code === 'number' && body.code !== 200) {
      ElMessage.error(body.message || '请求失败')
      return Promise.reject(new Error(body.message || '请求失败'))
    }
    return body
  },
  (error) => {
    const status = error.response?.status
    const message = error.response?.data?.message || error.message || '网络异常'
    if (status === 401) {
      localStorage.removeItem('token')
      if (!location.hash.includes('/login')) location.hash = '#/login'
    }
    ElMessage.error(message)
    return Promise.reject(error)
  }
)

/**
 * 给站内上传文件 URL 拼接登录令牌：后端 /static/uploads 已改为鉴权下载，
 * 而浏览器 <img> 无法携带 Authorization 请求头，只能通过查询参数传 token。
 * 外部完整 URL（如历史对象存储直链）、blob:、data: 保持原样。
 */
export function authFileUrl(url) {
  if (!url) return ''
  if (/^(https?:)?\/\//i.test(url) || url.startsWith('blob:') || url.startsWith('data:')) return url
  const token = localStorage.getItem('token')
  if (!token) return url
  const sep = url.includes('?') ? '&' : '?'
  return `${url}${sep}token=${encodeURIComponent(token)}`
}

export const api = {
  // 认证
  login: (data) => http.post('/auth/login', data),
  logout: () => http.post('/auth/logout'),
  me: () => http.get('/auth/me'),
  changePassword: (data) => http.post('/auth/change-password', data),

  // 用户
  listUsers: (params) => http.get('/users', { params }),
  createUser: (data) => http.post('/users', data),
  updateUser: (id, data) => http.put(`/users/${id}`, data),
  deleteUser: (id) => http.delete(`/users/${id}`),
  resetUserPassword: (id, data) => http.post(`/users/${id}/reset-password`, data),
  listRoles: () => http.get('/users/roles'),

  // 品种
  listFruits: (params) => http.get('/fruits', { params }),
  listCategories: () => http.get('/fruits/categories'),
  createFruit: (data) => http.post('/fruits', data),
  updateFruit: (id, data) => http.put(`/fruits/${id}`, data),
  deleteFruit: (id) => http.delete(`/fruits/${id}`),

  // 图片
  uploadImage: (formData, onProgress) =>
    http.post('/images/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: onProgress
    }),
  listImages: (params) => http.get('/images', { params }),
  getImage: (id) => http.get(`/images/${id}`),
  deleteImage: (id) => http.delete(`/images/${id}`),

  // 检测
  createTask: (data) => http.post('/detection/tasks', data),
  listTasks: (params) => http.get('/detection/tasks', { params }),
  getTask: (id) => http.get(`/detection/tasks/${id}`),
  retryTask: (id) => http.post(`/detection/tasks/${id}/retry`),
  cancelTask: (id) => http.post(`/detection/tasks/${id}/cancel`),
  adoptFruits: (id) => http.post(`/detection/tasks/${id}/adopt`),
  deleteTask: (id) => http.delete(`/detection/tasks/${id}`),
  quickDetect: (formData) =>
    http.post('/detection/quick-detect', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }),
  reviewResult: (id, data) => http.post(`/detection/results/${id}/review`, data),

  // 规则
  listRules: (params) => http.get('/grading/rules', { params }),
  saveRule: (data) => http.post('/grading/rules', data),
  updateRule: (id, data) => http.put(`/grading/rules/${id}`, data),
  deleteRule: (id) => http.delete(`/grading/rules/${id}`),
  evaluateRule: (data) => http.post('/grading/evaluate', data),

  // 模型
  listModels: () => http.get('/models'),
  createModel: (data) => http.post('/models', data),
  updateModel: (id, data) => http.put(`/models/${id}`, data),
  deleteModel: (id) => http.delete(`/models/${id}`),
  activateModel: (id) => http.post(`/models/${id}/activate`),

  // 统计
  overview: (params) => http.get('/statistics/overview', { params }),
  daily: (params) => http.get('/statistics/daily', { params }),
  grades: (params) => http.get('/statistics/grades', { params }),
  statFruits: (params) => http.get('/statistics/fruits', { params }),
  statOperators: (params) => http.get('/statistics/operators', { params }),
  statRules: (params) => http.get('/statistics/rules', { params }),

  // 导出（blob 下载）
  exportResults: (params) => http.get('/export/results', { params, responseType: 'blob' }),

  // 日志
  operationLogs: (params) => http.get('/logs/operations', { params }),
  inferenceLogs: (params) => http.get('/logs/inference', { params }),
  resultLogs: (params) => http.get('/logs/results', { params }),

  health: () => http.get('/health')
}

export default http