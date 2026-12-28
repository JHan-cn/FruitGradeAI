<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="keyword" placeholder="用户名 / 姓名" clearable style="width: 200px" @keyup.enter="load(1)" />
      <el-button type="primary" @click="load(1)">查询</el-button>
      <el-button type="success" @click="openCreate">新增用户</el-button>
    </div>

    <el-table :data="rows" v-loading="loading" size="small">
      <el-table-column prop="username" label="用户名" width="130" />
      <el-table-column prop="real_name" label="姓名" width="120" />
      <el-table-column prop="email" label="邮箱" min-width="180" />
      <el-table-column label="角色" min-width="160">
        <template #default="{ row }">
          <el-tag v-for="role in row.roles || []" :key="role" size="small" style="margin-right: 4px">
            {{ roleName(role) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="130">
        <template #default="{ row }">
          <el-tag size="small" :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '启用' : '禁用' }}</el-tag>
          <el-tag v-if="row.must_change_password" size="small" type="warning" style="margin-left: 4px">待改密</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="最近登录" min-width="160">
        <template #default="{ row }">{{ formatTime(row.last_login_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="warning" @click="openReset(row)">重置密码</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      style="margin-top: 14px; justify-content: flex-end"
      layout="total, prev, pager, next"
      :total="total"
      :page-size="pageSize"
      :current-page="page"
      @current-change="load"
    />

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑用户' : '新增用户'" width="480px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="用户名" required>
          <el-input v-model="form.username" :disabled="editing" />
        </el-form-item>
        <el-form-item v-if="!editing" label="密码" required>
          <el-input v-model="form.password" type="password" show-password />
        </el-form-item>
        <el-form-item label="姓名">
          <el-input v-model="form.real_name" />
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="form.email" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role_codes" multiple style="width: 100%">
            <el-option v-for="r in roles" :key="r.role_code" :label="r.role_name" :value="r.role_code" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="editing" label="状态">
          <el-switch v-model="form.status" :active-value="1" :inactive-value="0" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resetVisible" title="重置密码" width="440px">
      <el-form label-width="86px">
        <el-form-item label="目标账号">
          <span>{{ resetTarget?.username }}<span v-if="resetTarget?.real_name">（{{ resetTarget.real_name }}）</span></span>
        </el-form-item>
        <el-form-item label="新密码" required>
          <el-input v-model="resetForm.new_password" type="password" show-password placeholder="8-64 位，需同时包含字母和数字" />
        </el-form-item>
        <el-form-item label="确认密码" required>
          <el-input v-model="resetForm.confirm" type="password" show-password @keyup.enter="doReset" />
        </el-form-item>
      </el-form>
      <div class="reset-tip">重置后该账号原密码立即失效，且下次登录后需先修改密码；操作会写入审计日志。</div>
      <template #footer>
        <el-button @click="resetVisible = false">取消</el-button>
        <el-button type="primary" :loading="resetting" @click="doReset">确认重置</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'

const rows = ref([])
const roles = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const keyword = ref('')
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editing = ref(false)
const editingId = ref(null)

const resetVisible = ref(false)
const resetting = ref(false)
const resetTarget = ref(null)
const resetForm = reactive({ new_password: '', confirm: '' })

const form = reactive({
  username: '',
  password: '',
  real_name: '',
  email: '',
  role_codes: ['OPERATOR'],
  status: 1
})

// 与后端 schemas.check_password_strength 保持一致
function passwordStrong(value) {
  return /^(?=.*[A-Za-z])(?=.*\d)\S{8,64}$/.test(value || '')
}

function roleName(code) {
  return { SUPER_ADMIN: '超级管理员', ADMIN: '系统管理员', OPERATOR: '检测操作员', ANALYST: '数据分析员' }[code] || code
}
function formatTime(value) {
  return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load(targetPage = page.value) {
  page.value = targetPage
  loading.value = true
  try {
    const res = await api.listUsers({
      page: page.value,
      page_size: pageSize.value,
      keyword: keyword.value || undefined
    })
    rows.value = res.data?.items || []
    total.value = res.data?.total || 0
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = false
  editingId.value = null
  Object.assign(form, { username: '', password: '', real_name: '', email: '', role_codes: ['OPERATOR'], status: 1 })
  dialogVisible.value = true
}

function openEdit(row) {
  editing.value = true
  editingId.value = row.id
  Object.assign(form, {
    username: row.username,
    password: '',
    real_name: row.real_name || '',
    email: row.email || '',
    role_codes: [...(row.roles || [])],
    status: row.status
  })
  dialogVisible.value = true
}

async function save() {
  saving.value = true
  try {
    if (editing.value) {
      await api.updateUser(editingId.value, {
        real_name: form.real_name,
        email: form.email,
        status: form.status,
        role_codes: form.role_codes
      })
    } else {
      if (!form.username) {
        ElMessage.warning('用户名必填')
        return
      }
      if (!passwordStrong(form.password)) {
        ElMessage.warning('密码需 8-64 位，且同时包含字母和数字，不能含空格')
        return
      }
      await api.createUser({
        username: form.username,
        password: form.password,
        real_name: form.real_name,
        email: form.email,
        role_codes: form.role_codes
      })
    }
    ElMessage.success('已保存')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`删除用户「${row.username}」？`, '删除确认', { type: 'warning' })
  await api.deleteUser(row.id)
  ElMessage.success('已删除')
  load()
}

function openReset(row) {
  resetTarget.value = row
  Object.assign(resetForm, { new_password: '', confirm: '' })
  resetVisible.value = true
}

async function doReset() {
  if (!passwordStrong(resetForm.new_password)) {
    ElMessage.warning('密码需 8-64 位，且同时包含字母和数字，不能含空格')
    return
  }
  if (resetForm.new_password !== resetForm.confirm) {
    ElMessage.warning('两次输入的密码不一致')
    return
  }
  await ElMessageBox.confirm(`确认将「${resetTarget.value.username}」的密码重置为新密码？`, '重置确认', {
    type: 'warning'
  })
  resetting.value = true
  try {
    await api.resetUserPassword(resetTarget.value.id, { new_password: resetForm.new_password })
    ElMessage.success('密码已重置，该用户下次登录后需先修改密码')
    resetVisible.value = false
    load()
  } catch (e) {
    /* 错误提示由拦截器处理 */
  } finally {
    resetting.value = false
  }
}

onMounted(async () => {
  const res = await api.listRoles()
  roles.value = res.data || []
  load(1)
})
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}
.reset-tip {
  margin: -4px 0 0 86px;
  font-size: 12px;
  line-height: 1.5;
  color: #8a9aa8;
}
</style>