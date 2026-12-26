<template>
  <div>
    <el-alert
      type="warning"
      :closable="false"
      show-icon
      title="检测实际使用的后端由「.env 的 DETECTOR_BACKEND」决定：auto 时若存在 ultralytics 与权重则用 YOLO，否则自动回退 OpenCV。此处启停仅用于记录与展示。"
      style="margin-bottom: 14px"
    />
    <el-card shadow="never">
      <div class="toolbar">
        <el-button v-if="store.isAdmin" type="success" @click="openCreate">新增模型记录</el-button>
        <el-button @click="load">刷新</el-button>
      </div>
      <el-table :data="rows" v-loading="loading" size="small">
        <el-table-column prop="model_name" label="模型名称" min-width="150" />
        <el-table-column prop="model_type" label="类型" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="typeTag(row.model_type)">{{ typeText(row.model_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="framework" label="框架" width="90" />
        <el-table-column prop="backend" label="后端" width="90" />
        <el-table-column prop="version" label="版本" width="80" />
        <el-table-column prop="file_path" label="权重路径" min-width="180" show-overflow-tooltip />
        <el-table-column label="启用" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
        <el-table-column v-if="store.isAdmin" label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :disabled="!!row.is_active" @click="activate(row)">启用</el-button>
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑模型' : '新增模型'" width="520px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="名称" required>
          <el-input v-model="form.model_name" />
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="form.model_type" style="width: 100%">
            <el-option label="目标检测" value="detection" />
            <el-option label="品种分类" value="classification" />
            <el-option label="缺陷检测" value="defect" />
            <el-option label="多模态 VLM" value="vlm" />
          </el-select>
        </el-form-item>
        <el-form-item label="框架">
          <el-input v-model="form.framework" placeholder="pytorch / onnx / opencv / api" />
        </el-form-item>
        <el-form-item label="后端">
          <el-input v-model="form.backend" placeholder="yolo / opencv / vlm" />
        </el-form-item>
        <el-form-item label="版本">
          <el-input v-model="form.version" />
        </el-form-item>
        <el-form-item label="权重路径">
          <el-input v-model="form.file_path" placeholder="./model_weights/yolo11n.pt" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import { useUserStore } from '../stores/user'

const store = useUserStore()
const rows = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editing = ref(false)
const editingId = ref(null)

const form = reactive({
  model_name: '',
  model_type: 'detection',
  framework: 'pytorch',
  backend: 'yolo',
  version: 'v1',
  file_path: '',
  metrics: {},
  description: ''
})

function typeText(type) {
  return { detection: '检测', classification: '分类', defect: '缺陷', vlm: 'VLM' }[type] || type
}
function typeTag(type) {
  return { detection: 'success', classification: 'primary', defect: 'warning', vlm: 'info' }[type] || 'info'
}

async function load() {
  loading.value = true
  try {
    const res = await api.listModels()
    rows.value = res.data || []
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = false
  editingId.value = null
  Object.assign(form, {
    model_name: '',
    model_type: 'detection',
    framework: 'pytorch',
    backend: 'yolo',
    version: 'v1',
    file_path: '',
    metrics: {},
    description: ''
  })
  dialogVisible.value = true
}

function openEdit(row) {
  editing.value = true
  editingId.value = row.id
  Object.assign(form, {
    model_name: row.model_name,
    model_type: row.model_type,
    framework: row.framework,
    backend: row.backend || '',
    version: row.version,
    file_path: row.file_path || '',
    metrics: row.metrics || {},
    description: row.description || ''
  })
  dialogVisible.value = true
}

async function save() {
  if (!form.model_name) {
    ElMessage.warning('模型名称必填')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await api.updateModel(editingId.value, form)
    } else {
      await api.createModel(form)
    }
    ElMessage.success('已保存')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function activate(row) {
  await api.activateModel(row.id)
  ElMessage.success('已启用')
  load()
}

async function remove(row) {
  await ElMessageBox.confirm(`删除模型记录「${row.model_name}」？`, '删除确认', { type: 'warning' })
  await api.deleteModel(row.id)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}
</style>