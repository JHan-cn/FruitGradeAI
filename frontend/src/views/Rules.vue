<template>
  <div>
    <el-alert
      type="info"
      :closable="false"
      show-icon
      title="综合得分 = 外观×W1 + 尺寸×W2 + 成熟度×W3 + 缺陷×W4，权重之和必须为 1；按分数从高到低匹配等级。"
      style="margin-bottom: 14px"
    />

    <el-row :gutter="14">
      <el-col :xs="24" :md="15">
        <el-card shadow="never" header="规则列表">
          <div v-for="rule in rules" :key="rule.id" class="rule-card">
            <div class="rule-head">
              <strong>{{ rule.fruit_name }} · {{ rule.rule_name }}</strong>
              <el-tag size="small" :type="rule.is_default ? 'success' : 'info'">
                {{ rule.is_default ? '默认' : '备用' }} {{ rule.version }}
              </el-tag>
              <span class="muted">尺寸区间 {{ rule.size_range?.min }}~{{ rule.size_range?.max }} mm</span>
              <el-button v-if="store.isAdmin" link type="primary" @click="openEdit(rule)">编辑</el-button>
            </div>
            <div class="weights">
              <el-tag v-for="(value, key) in rule.weights" :key="key" size="small" effect="plain">
                {{ weightLabel(key) }} {{ (value * 100).toFixed(0) }}%
              </el-tag>
            </div>
            <div class="thresholds">
              <span v-for="t in rule.thresholds" :key="t.grade" class="threshold">
                {{ t.grade }} ≥ {{ t.min_score }}
              </span>
            </div>
          </div>
          <el-empty v-if="!rules.length" description="暂无规则，可在「水果品种」新增品种时自动生成" />
        </el-card>
      </el-col>

      <el-col :xs="24" :md="9">
        <el-card shadow="never" header="规则试算">
          <el-form label-position="top" size="small">
            <el-form-item label="选择规则">
              <el-select v-model="test.rule_id" style="width: 100%" clearable placeholder="默认规则">
                <el-option v-for="r in rules" :key="r.id" :label="`${r.fruit_name} ${r.version}`" :value="r.id" />
              </el-select>
            </el-form-item>
            <el-row :gutter="8">
              <el-col :span="12">
                <el-form-item label="颜色均匀度">
                  <el-input-number v-model="test.color_uniformity" :min="0" :max="100" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="圆度">
                  <el-input-number v-model="test.roundness" :min="0" :max="1" :step="0.05" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="成熟度分">
                  <el-input-number v-model="test.maturity_score" :min="0" :max="100" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="缺陷占比">
                  <el-input-number v-model="test.defect_ratio" :min="0" :max="1" :step="0.01" style="width: 100%" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-button type="primary" style="width: 100%" @click="evaluate">试算</el-button>
          </el-form>

          <div v-if="testResult" class="test-result">
            <div class="big">{{ testResult.grade }} <span>{{ testResult.score }}</span></div>
            <el-descriptions :column="2" size="small" border>
              <el-descriptions-item label="外观">{{ testResult.detail.appearance_score }}</el-descriptions-item>
              <el-descriptions-item label="尺寸">{{ testResult.detail.size_score }}</el-descriptions-item>
              <el-descriptions-item label="成熟度">{{ testResult.detail.maturity_score }}</el-descriptions-item>
              <el-descriptions-item label="缺陷">{{ testResult.detail.defect_score }}</el-descriptions-item>
            </el-descriptions>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="dialogVisible" title="编辑分级规则" width="560px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="规则名称">
          <el-input v-model="form.rule_name" />
        </el-form-item>
        <el-form-item label="权重">
          <div class="weight-editor">
            <div v-for="key in ['appearance', 'size', 'maturity', 'defect']" :key="key" class="weight-row">
              <span>{{ weightLabel(key) }}</span>
              <el-input-number v-model="form.weights[key]" :min="0" :max="1" :step="0.05" size="small" />
            </div>
            <span class="muted">合计 {{ weightSum.toFixed(2) }}</span>
          </div>
        </el-form-item>
        <el-form-item label="分档阈值">
          <div class="threshold-editor">
            <div v-for="(t, i) in form.thresholds" :key="i" class="threshold-row">
              <el-input v-model="t.grade" size="small" style="width: 100px" />
              <span>≥</span>
              <el-input-number v-model="t.min_score" :min="0" :max="100" size="small" />
            </div>
          </div>
        </el-form-item>
        <el-form-item label="尺寸区间">
          <el-input-number v-model="form.size_range.min" :min="0" size="small" /> ~
          <el-input-number v-model="form.size_range.max" :min="0" size="small" /> mm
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
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { useUserStore } from '../stores/user'

const store = useUserStore()
const rules = ref([])
const dialogVisible = ref(false)
const saving = ref(false)
const testResult = ref(null)
const editingId = ref(null)

const test = reactive({
  rule_id: null,
  color_uniformity: 82,
  roundness: 0.9,
  maturity_score: 92,
  defect_ratio: 0.02
})

const form = reactive({
  rule_name: '',
  version: 'v1',
  fruit_id: null,
  weights: { appearance: 0.3, size: 0.25, maturity: 0.25, defect: 0.2 },
  thresholds: [],
  size_range: { min: 65, max: 95 },
  is_default: 1
})

const weightSum = computed(() =>
  ['appearance', 'size', 'maturity', 'defect'].reduce((sum, key) => sum + Number(form.weights[key] || 0), 0)
)

function weightLabel(key) {
  return { appearance: '外观', size: '尺寸', maturity: '成熟度', defect: '缺陷' }[key] || key
}

async function load() {
  const res = await api.listRules()
  rules.value = res.data || []
}

function openEdit(rule) {
  editingId.value = rule.id
  form.rule_name = rule.rule_name
  form.version = rule.version
  form.fruit_id = rule.fruit_id
  form.weights = { ...rule.weights }
  form.thresholds = (rule.thresholds || []).map((t) => ({ ...t }))
  form.size_range = { min: rule.size_range?.min ?? 65, max: rule.size_range?.max ?? 95 }
  form.is_default = rule.is_default
  dialogVisible.value = true
}

async function save() {
  if (Math.abs(weightSum.value - 1) > 0.001) {
    ElMessage.warning(`权重合计必须为 1，当前 ${weightSum.value.toFixed(2)}`)
    return
  }
  saving.value = true
  try {
    await api.updateRule(editingId.value, {
      fruit_id: form.fruit_id,
      rule_name: form.rule_name,
      version: form.version,
      weights: form.weights,
      thresholds: form.thresholds,
      size_range: form.size_range,
      is_default: form.is_default
    })
    ElMessage.success('规则已保存')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function evaluate() {
  const res = await api.evaluateRule({ ...test, area_px: 40000, image_area_px: 640 * 480 })
  testResult.value = res.data
}

onMounted(load)
</script>

<style scoped>
.rule-card {
  border: 1px solid #eef1f4;
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 10px;
}
.rule-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.weights,
.thresholds {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.threshold {
  font-size: 12px;
  color: #475569;
  background: #f8fafc;
  border-radius: 6px;
  padding: 2px 8px;
}
.muted {
  color: #94a3b8;
  font-size: 12px;
}
.test-result {
  margin-top: 12px;
}
.test-result .big {
  font-size: 26px;
  font-weight: 700;
  color: #16a34a;
  margin-bottom: 8px;
}
.test-result .big span {
  font-size: 18px;
  color: #64748b;
  margin-left: 6px;
}
.weight-editor {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.weight-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.threshold-editor {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.threshold-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>