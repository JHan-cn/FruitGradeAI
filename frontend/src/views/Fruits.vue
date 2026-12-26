<template>
  <el-card shadow="never">
    <div class="toolbar">
      <el-input v-model="keyword" placeholder="品种名称 / 编码" clearable style="width: 200px" @keyup.enter="load" />
      <el-select v-model="categoryId" placeholder="全部类别" clearable style="width: 150px" @change="load">
        <el-option v-for="c in categories" :key="c.id" :label="c.category_name" :value="c.id" />
      </el-select>
      <el-button type="primary" @click="load">查询</el-button>
      <el-button v-if="store.isAdmin" type="success" @click="openCreate">新增品种</el-button>
    </div>

    <el-table :data="rows" v-loading="loading" size="small">
      <el-table-column prop="fruit_code" label="编码" width="110" />
      <el-table-column prop="fruit_name" label="品种名称" width="120" />
      <el-table-column prop="category_name" label="类别" width="110" />
      <el-table-column label="模型别名" min-width="180">
        <template #default="{ row }">
          <el-tag v-for="alias in row.aliases || []" :key="alias" size="small" style="margin-right: 4px">
            {{ alias }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '启用' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column v-if="store.isAdmin" label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑品种' : '新增品种'" width="520px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="编码" required>
          <el-input v-model="form.fruit_code" :disabled="editing" placeholder="如 APPLE" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="form.fruit_name" placeholder="如 苹果" />
        </el-form-item>
        <el-form-item label="类别">
          <el-select v-model="form.category_id" style="width: 100%" clearable>
            <el-option v-for="c in categories" :key="c.id" :label="c.category_name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="模型别名">
          <el-select v-model="form.aliases" multiple filterable allow-create default-first-option style="width: 100%">
            <el-option v-for="a in ['apple', 'orange', 'banana', 'pear']" :key="a" :label="a" :value="a" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="form.description" type="textarea" :rows="3" />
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
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import { useUserStore } from '../stores/user'

const store = useUserStore()
const rows = ref([])
const categories = ref([])
const keyword = ref('')
const categoryId = ref(null)
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const editing = ref(false)
const editingId = ref(null)

const form = reactive({
  fruit_code: '',
  fruit_name: '',
  category_id: null,
  aliases: [],
  description: '',
  status: 1
})

async function load() {
  loading.value = true
  try {
    const res = await api.listFruits({
      page: 1,
      page_size: 100,
      keyword: keyword.value || undefined,
      category_id: categoryId.value || undefined
    })
    rows.value = res.data?.items || []
  } finally {
    loading.value = false
  }
}

function resetForm() {
  Object.assign(form, { fruit_code: '', fruit_name: '', category_id: null, aliases: [], description: '', status: 1 })
}

function openCreate() {
  editing.value = false
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEdit(row) {
  editing.value = true
  editingId.value = row.id
  Object.assign(form, {
    fruit_code: row.fruit_code,
    fruit_name: row.fruit_name,
    category_id: row.category_id,
    aliases: [...(row.aliases || [])],
    description: row.description || '',
    status: row.status
  })
  dialogVisible.value = true
}

async function save() {
  if (!form.fruit_code || !form.fruit_name) {
    ElMessage.warning('编码与名称必填')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await api.updateFruit(editingId.value, {
        fruit_name: form.fruit_name,
        category_id: form.category_id,
        aliases: form.aliases,
        description: form.description,
        status: form.status
      })
    } else {
      await api.createFruit({
        fruit_code: form.fruit_code,
        fruit_name: form.fruit_name,
        category_id: form.category_id,
        aliases: form.aliases,
        description: form.description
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
  await ElMessageBox.confirm(`删除品种「${row.fruit_name}」会同时删除其分级规则，确定？`, '删除确认', { type: 'warning' })
  await api.deleteFruit(row.id)
  ElMessage.success('已删除')
  load()
}

onMounted(async () => {
  const res = await api.listCategories()
  categories.value = res.data || []
  load()
})
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}
</style>