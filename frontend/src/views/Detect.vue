<template>
  <div class="detect-page">
    <el-row :gutter="16">
      <el-col :xs="24" :md="10">
        <el-card shadow="never" header="图片来源">
          <el-radio-group v-model="mode" size="small" style="margin-bottom: 12px">
            <el-radio-button value="upload">上传图片</el-radio-button>
            <el-radio-button value="camera">摄像头拍照</el-radio-button>
          </el-radio-group>

          <div v-show="mode === 'upload'">
            <label class="dropzone">
              <input type="file" accept="image/jpeg,image/png,image/webp" hidden @change="onPick" />
              <template v-if="!previewUrl">
                <el-icon class="up-icon"><UploadFilled /></el-icon>
                <p>点击选择图片，或将手机拍摄的图片拖入</p>
                <span class="muted">支持 JPG / PNG / WEBP，单张 ≤ 10MB</span>
              </template>
              <img v-else :src="authFileUrl(previewUrl)" class="preview" alt="预览" />
            </label>
          </div>

          <div v-show="mode === 'camera'">
            <CameraCapture v-if="cameraVisible" @captured="onCaptured" />
            <el-button v-else @click="cameraVisible = true">打开摄像头</el-button>
            <img v-if="previewUrl" :src="authFileUrl(previewUrl)" class="preview" style="margin-top: 10px" alt="拍照预览" />
          </div>

          <el-form label-position="top" style="margin-top: 14px">
            <el-row :gutter="10">
              <el-col :span="12">
                <el-form-item label="指定品种（可选）">
                  <el-select v-model="selectedFruit" clearable placeholder="自动识别" style="width: 100%">
                    <el-option v-for="item in fruits" :key="item.id" :label="item.fruit_name" :value="item.id" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="12">
                <el-form-item label="分级规则（可选）">
                  <el-select v-model="selectedRule" clearable placeholder="按品种默认规则" style="width: 100%">
                    <el-option
                      v-for="rule in filteredRules"
                      :key="rule.id"
                      :label="`${rule.rule_name} · ${rule.version}`"
                      :value="rule.id"
                    />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="24" style="margin-top: 2px">
                <el-form-item label="识别模型">
                  <el-select v-model="detector" style="width: 100%">
                    <el-option label="自动 · YOLO + 大模型兜底" value="auto" />
                    <el-option label="仅 YOLO · 快，只认苹果/橙子/香蕉" value="yolo" />
                    <el-option label="仅大模型 · 慢，品种最全" value="vlm" />
                    <el-option label="仅 OpenCV · 最快，粗略" value="opencv" />
                  </el-select>
                </el-form-item>
              </el-col>
            </el-row>
          </el-form>

          <el-button type="primary" size="large" style="width: 100%" :loading="loading" @click="start">
            <el-icon><Aim /></el-icon>开始检测
          </el-button>
          <p class="muted" style="margin-top: 8px">
            检测在后台执行：完成后自动展示目标框、品种、等级、综合得分与四项细分特征；切换页面或刷新都不会中断。
          </p>
        </el-card>
      </el-col>

      <el-col :xs="24" :md="14">
        <el-card shadow="never" header="检测结果">
          <div v-if="!result" class="empty">
            <el-icon class="empty-icon"><DataAnalysis /></el-icon>
            <p>尚未检测。选择图片后点击「开始检测」，或直接用摄像头拍照。</p>
          </div>

          <template v-else>
            <div class="result-head">
              <el-tag :type="statusView.type" effect="dark">{{ statusView.text }}</el-tag>
              <span class="muted">任务号 {{ result.task_no }}</span>
              <span class="muted">目标数 {{ result.results?.length || 0 }}</span>
              <span class="muted">识别模型 {{ detectorText(result.detector) }}</span>
              <span v-if="result.duplicate_image" class="muted">（复用已上传图片）</span>
            </div>

            <div v-if="isRunning" class="running-bar">
              <el-alert :title="runningTip" type="info" :closable="false" class="running-alert" />
              <el-button type="danger" plain size="small" :loading="cancelling" @click="cancelDetection">
                取消检测
              </el-button>
            </div>
            <el-alert
              v-else-if="result.status === 'CANCELLED'"
              title="本次检测已取消：任务记录保留在「检测记录」中并标记为已取消，结果未保存；可重新选择图片再次检测"
              type="info"
              :closable="false"
              style="margin-bottom: 10px"
            />
            <el-alert
              v-else-if="result.status === 'SKIPPED'"
              title="未识别到水果，建议确认图片内容或重新拍摄"
              type="warning"
              :closable="false"
              style="margin-bottom: 10px"
            />
            <div
              v-else-if="proposedFruits.length"
              class="adopt-panel"
              :class="{ 'is-joined': !pendingFruits.length }"
            >
              <div class="adopt-info">
                <div class="adopt-title">
                  <el-icon class="adopt-icon">
                    <MagicStick v-if="pendingFruits.length" />
                    <CircleCheck v-else />
                  </el-icon>
                  <template v-if="pendingFruits.length">
                    <span>大模型推测到库外品种</span>
                    <strong>{{ pendingNames }}</strong>
                    <el-tag type="warning" effect="dark" size="small">未入库</el-tag>
                  </template>
                  <template v-if="joinedFruits.length">
                    <span>{{ pendingFruits.length ? '已在品种库' : '大模型推测的品种已在品种库' }}</span>
                    <strong>{{ joinedNames }}</strong>
                    <el-tag type="success" effect="dark" size="small">已入库</el-tag>
                  </template>
                </div>
                <div class="adopt-tip">
                  <template v-if="pendingFruits.length">
                    采纳后写入品种库并自动生成默认分级规则，本次结果的品种编码会一并回填
                  </template>
                  <template v-else>
                    无需采纳：该品种已在品种库，结果按其默认分级规则评分；如需调整可到「品种管理」「分级规则」修改
                  </template>
                </div>
              </div>
              <el-button
                v-if="store.isAdmin && pendingFruits.length"
                class="adopt-btn"
                type="primary"
                :loading="adopting"
                @click="adopt"
              >
                <el-icon v-if="!adopting" class="adopt-btn-icon"><Plus /></el-icon>
                采纳为新品种
              </el-button>
            </div>
            <el-alert
              v-if="result.error_message"
              :title="result.error_message"
              type="error"
              :closable="false"
              style="margin-bottom: 10px"
            />

            <div class="images">
              <figure v-if="result.image_url">
                <img :src="authFileUrl(result.image_url)" alt="原图" />
                <figcaption>原图</figcaption>
              </figure>
              <figure v-if="annotatedUrl(result)">
                <img :src="annotatedUrl(result)" alt="标注图" />
                <figcaption>分级标注</figcaption>
              </figure>
            </div>

            <el-table v-if="(result.results || []).length" :data="result.results" size="small" style="margin-top: 12px">
              <el-table-column type="index" label="#" width="46" />
              <el-table-column label="品种" min-width="120">
                <template #default="{ row }">
                  <span>{{ row.fruit_name || '未知' }}</span>
                  <el-tag
                    v-if="row.grading_detail?.proposed?.name || (!row.fruit_code && row.fruit_name && row.fruit_name !== '未知水果')"
                    size="small"
                    :type="inLibrary(row.fruit_name) ? 'success' : 'warning'"
                    style="margin-left: 4px"
                  >
                    {{ inLibrary(row.fruit_name) ? '已入库' : '未入库' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="等级" width="86">
                <template #default="{ row }">
                  <el-tag size="small" :type="gradeType(row.grade)">{{ row.grade }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="综合分" width="86">
                <template #default="{ row }">
                  <strong :class="`score grade-${gradeType(row.grade)}`">{{ row.score }}</strong>
                </template>
              </el-table-column>
              <el-table-column label="细则" min-width="180">
                <template #default="{ row }">
                  <span class="detail-line">
                    外观 {{ num(row.grading_detail?.detail?.appearance_score) }} ·
                    尺寸 {{ num(row.grading_detail?.detail?.size_score) }} ·
                    成熟 {{ num(row.grading_detail?.detail?.maturity_score) }} ·
                    缺陷 {{ num(row.grading_detail?.detail?.defect_score) }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="置信度" width="86">
                <template #default="{ row }">{{ Number(row.confidence || 0).toFixed(2) }}</template>
              </el-table-column>
              <el-table-column type="expand">
                <template #default="{ row }">
                  <div class="expand">
                    <el-descriptions :column="3" size="small" border>
                      <el-descriptions-item label="主色">{{ row.features?.color }}</el-descriptions-item>
                      <el-descriptions-item label="颜色均匀度">{{ row.features?.color_uniformity }}</el-descriptions-item>
                      <el-descriptions-item label="圆度">{{ row.features?.roundness }}</el-descriptions-item>
                      <el-descriptions-item label="等效直径(px)">{{ row.features?.equivalent_diameter_px }}</el-descriptions-item>
                      <el-descriptions-item label="成熟度">{{ row.features?.maturity }}</el-descriptions-item>
                      <el-descriptions-item label="纹理熵">{{ row.features?.texture_entropy }}</el-descriptions-item>
                      <el-descriptions-item label="缺陷占比">
                        {{ ((row.defect_info?.defect_ratio || 0) * 100).toFixed(2) }}%
                      </el-descriptions-item>
                      <el-descriptions-item label="缺陷区域数">{{ row.defect_info?.region_count }}</el-descriptions-item>
                      <el-descriptions-item label="BBox">{{ (row.bbox || []).join(', ') }}</el-descriptions-item>
                    </el-descriptions>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </template>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onActivated, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Aim, CircleCheck, DataAnalysis, MagicStick, Plus, UploadFilled } from '@element-plus/icons-vue'
import { api, authFileUrl } from '../api'
import CameraCapture from '../components/CameraCapture.vue'
import { useUserStore } from '../stores/user'

// 组件名供 MainLayout 的 keep-alive include 匹配：切走再回来保留已选图片/检测中状态/结果
defineOptions({ name: 'Detect' })

const mode = ref('upload')
const cameraVisible = ref(false)
const file = ref(null)
const previewUrl = ref('')
const imageId = ref(null)
const taskId = ref(null)
const loading = ref(false)
const adopting = ref(false)
const cancelling = ref(false)
const waitingSeconds = ref(0)
const result = ref(null)
const fruits = ref([])
const rules = ref([])
const selectedFruit = ref(null)
const selectedRule = ref(null)
const detector = ref('auto')
const store = useUserStore()

const STORAGE_KEY = 'fruitgrade.detect'
const RUNNING = ['PENDING', 'PROCESSING']
let pollTimer = null
let tickTimer = null

// 检测中提示：显示已等待秒数；排队与慢推理分别给出说明，避免「一直转圈」的错觉
const runningTip = computed(() => {
  const waited = waitingSeconds.value
  if (result.value?.status === 'PENDING') {
    return `排队中（已等待 ${waited}s）：当前并发推理已满，本任务会按提交顺序自动开始。`
  }
  const base = `正在检测（已等待 ${waited}s）`
  if (waited >= 90) {
    return `${base}：大模型推理较慢，单图可能需要 1–3 分钟。可继续等待，或点右侧「取消检测」后改用「仅 YOLO」重试。`
  }
  if (waited >= 30) {
    return `${base}：目标较多时大模型会更慢，请耐心等待，也可取消后换更快的模型。`
  }
  return `${base}，完成后自动显示结果；可先切换到其它页面，回来仍能看到进度。`
})

const filteredRules = computed(() => {
  if (!selectedFruit.value) return rules.value
  return rules.value.filter((r) => r.fruit_id === selectedFruit.value)
})

const isRunning = computed(() => RUNNING.includes(result.value?.status))
// 本次检测里由大模型推测出名称的结果（含采纳后被回填编码的），用于区分「未入库 / 已入库」
const proposedFruits = computed(() =>
  (result.value?.results || []).filter(
    (f) => f.grading_detail?.proposed?.name || (!f.fruit_code && f.fruit_name && f.fruit_name !== '未知水果')
  )
)
const fruitNameSet = computed(() => new Set(fruits.value.map((f) => f.fruit_name)))
function inLibrary(name) {
  return !!name && fruitNameSet.value.has(name)
}
// 库里还没有的推测品种 → 给出采纳入口；已在库里的 → 只提示已入库
const pendingFruits = computed(() => proposedFruits.value.filter((f) => !inLibrary(f.fruit_name)))
const joinedFruits = computed(() => proposedFruits.value.filter((f) => inLibrary(f.fruit_name)))
const pendingNames = computed(() => [...new Set(pendingFruits.value.map((f) => f.fruit_name))].join('、'))
const joinedNames = computed(() => [...new Set(joinedFruits.value.map((f) => f.fruit_name))].join('、'))
const statusView = computed(
  () =>
    ({
      SUCCESS: { text: '检测完成', type: 'success' },
      SKIPPED: { text: '未检出', type: 'warning' },
      FAILED: { text: '检测失败', type: 'danger' },
      CANCELLED: { text: '已取消', type: 'info' }
    })[result.value?.status] || { text: '检测中', type: 'info' }
)

let optionsLoaded = false
async function loadOptions() {
  try {
    const [fruitRes, ruleRes] = await Promise.all([api.listFruits({ page_size: 100 }), api.listRules()])
    fruits.value = fruitRes.data?.items || []
    rules.value = ruleRes.data || []
    optionsLoaded = true
  } catch (e) {
    /* 拦截器已提示 */
  }
}
onMounted(async () => {
  await loadOptions()
  await restore()
})
// 被 keep-alive 缓存后组件不再重新挂载：返回本页时刷新品种/规则，并确保进行中的任务继续轮询
onActivated(() => {
  if (optionsLoaded) loadOptions()
  if (isRunning.value && !pollTimer) startPolling()
})
onUnmounted(stopPolling)

function num(value) {
  return value === undefined || value === null ? '-' : Number(value).toFixed(1)
}
function gradeType(grade) {
  return { 特级: 'success', 一级: 'primary', 二级: 'warning', 三级: 'danger' }[grade] || 'info'
}
const DETECTOR_LABELS = {
  auto: '自动（YOLO + 大模型兜底）',
  yolo: '仅 YOLO',
  vlm: '仅大模型',
  opencv: '仅 OpenCV'
}
function detectorText(value) {
  return DETECTOR_LABELS[value] || DETECTOR_LABELS.auto
}
function annotatedUrl(task) {
  return authFileUrl(task?.results?.[0]?.annotated_image_url || task?.annotated_image_url || '')
}

function persist() {
  const imageUrl = result.value?.image_url || (previewUrl.value.startsWith('http') ? previewUrl.value : '')
  sessionStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      mode: mode.value,
      imageId: imageId.value,
      imageUrl,
      taskId: taskId.value,
      fruitId: selectedFruit.value,
      ruleId: selectedRule.value,
      detector: detector.value
    })
  )
}
function clearStored() {
  sessionStorage.removeItem(STORAGE_KEY)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  if (tickTimer) {
    clearInterval(tickTimer)
    tickTimer = null
  }
}
// 已等待时长：优先用后端 started_at（真正开始推理的时间），排队阶段回退到创建时间
function updateWaiting() {
  const raw = result.value?.started_at || result.value?.created_at
  const started = raw ? Date.parse(raw) : NaN
  waitingSeconds.value = Number.isNaN(started)
    ? 0
    : Math.max(0, Math.round((Date.now() - started) / 1000))
}
function startPolling() {
  stopPolling()
  updateWaiting()
  tickTimer = setInterval(updateWaiting, 1000)
  pollTimer = setInterval(refreshTask, 2000)
}

async function refreshTask() {
  if (!taskId.value) {
    stopPolling()
    return
  }
  try {
    const res = await api.getTask(taskId.value)
    result.value = res.data
    if (res.data?.image_url) previewUrl.value = res.data.image_url
    if (RUNNING.includes(res.data?.status)) return
    stopPolling()
    loading.value = false
    persist()
    if (res.data.status === 'SUCCESS') {
      ElMessage.success(`检测完成，识别到 ${res.data.results?.length || 0} 个目标`)
    } else if (res.data.status === 'SKIPPED') {
      ElMessage.warning('未识别到水果，已记为未检出')
    } else if (res.data.status === 'CANCELLED') {
      ElMessage.info('本次检测已取消')
    } else if (res.data.status === 'FAILED') {
      ElMessage.error(res.data.error_message || '检测失败')
    }
  } catch (e) {
    stopPolling()
    loading.value = false
  }
}

async function adopt() {
  const id = result.value?.id
  if (!id || !pendingFruits.value.length) return
  // 写入品种库属于不可逆改动，先让用户确认推测结果再执行
  try {
    await ElMessageBox.confirm(
      `将把「${pendingNames.value}」写入品种库，并自动生成该品种的默认分级规则；本次检测结果的品种编码会一并回填。品种编码按模型返回的英文名生成，写入后可在「品种管理」「分级规则」中调整。`,
      '采纳为新品种？',
      {
        confirmButtonText: '确认采纳',
        cancelButtonText: '取消',
        type: 'warning',
        distinguishCancelAndClose: false
      }
    )
  } catch (e) {
    return
  }
  adopting.value = true
  try {
    const res = await api.adoptFruits(id)
    const created = res.data?.created || []
    const skipped = res.data?.skipped || []
    const filled = res.data?.filled || 0
    if (created.length) {
      ElMessage.success(
        `已采纳：${created.map((c) => `${c.name}（${c.code}）`).join('、')}，默认分级规则已生成` +
          (filled ? `，回填 ${filled} 条结果编码` : '')
      )
    } else if (filled) {
      ElMessage.info(`品种已在库，回填 ${filled} 条结果编码`)
    }
    if (skipped.length) ElMessage.info(skipped.map((s) => `${s.name}：${s.reason}`).join('；'))
    // 刷新品种库 + 结果，让提示条立刻切成「已入库」状态
    await loadOptions()
    const latest = await api.getTask(id)
    result.value = latest.data
  } catch (e) {
    /* 拦截器已提示 */
  } finally {
    adopting.value = false
  }
}

// 取消检测：任务状态置为 CANCELLED 并保留记录，可在「检测记录」中按「已取消」查到
async function cancelDetection() {
  const id = taskId.value || result.value?.id
  if (!id) return
  try {
    await ElMessageBox.confirm(
      '取消后本次检测立即停止（已开始的推理不再落库），任务记录会保留并在「检测记录」中标记为已取消。',
      '取消本次检测？',
      { confirmButtonText: '取消检测', cancelButtonText: '继续等待', type: 'warning' }
    )
  } catch (e) {
    return
  }
  cancelling.value = true
  try {
    const res = await api.cancelTask(id)
    result.value = res.data || { ...result.value, status: 'CANCELLED' }
    stopPolling()
    loading.value = false
    persist()
    ElMessage.success('已取消本次检测')
  } catch (e) {
    /* 拦截器已提示 */
  } finally {
    cancelling.value = false
  }
}

async function uploadPicked() {
  if (!file.value) return false
  const form = new FormData()
  form.append('file', file.value)
  form.append('source', mode.value === 'camera' ? 'camera' : 'upload')
  const res = await api.uploadImage(form)
  imageId.value = res.data?.image?.id || null
  if (res.data?.image?.url) previewUrl.value = res.data.image.url
  if (res.data?.duplicate) ElMessage.info('这张图片之前上传过，已复用')
  persist()
  return Boolean(imageId.value)
}

function setFile(picked) {
  file.value = picked
  previewUrl.value = URL.createObjectURL(picked)
  imageId.value = null
  taskId.value = null
  result.value = null
  stopPolling()
  clearStored()
}

async function onPick(event) {
  const picked = event.target.files?.[0]
  if (picked) {
    mode.value = 'upload'
    setFile(picked)
    try {
      await uploadPicked()
    } catch (e) {
      /* 拦截器已提示；点「开始检测」时会再上传一次 */
    }
  }
  event.target.value = ''
}

async function onCaptured(captured) {
  setFile(captured)
  try {
    if (await uploadPicked()) await start()
  } catch (e) {
    /* 拦截器已提示 */
  }
}

async function start() {
  if (loading.value) return
  if (!file.value && !imageId.value) {
    ElMessage.warning('请先选择图片或拍照')
    return
  }
  loading.value = true
  try {
    if (!imageId.value && !(await uploadPicked())) {
      loading.value = false
      return
    }
    const payload = { image_id: imageId.value, detector: detector.value }
    if (selectedFruit.value) payload.fruit_id = selectedFruit.value
    if (selectedRule.value) payload.rule_id = selectedRule.value
    const res = await api.createTask(payload)
    taskId.value = res.data?.id || null
    result.value = res.data
    persist()
    startPolling()
  } catch (e) {
    loading.value = false
  }
}

// 刷新或重新进入本页时，按本地存档恢复上次的图片与任务进度
async function restore() {
  const raw = sessionStorage.getItem(STORAGE_KEY)
  if (!raw) return
  let state = {}
  try {
    state = JSON.parse(raw)
  } catch (e) {
    clearStored()
    return
  }
  if (state.mode) mode.value = state.mode
  if (state.fruitId) selectedFruit.value = state.fruitId
  if (state.ruleId) selectedRule.value = state.ruleId
  if (state.detector) detector.value = state.detector
  imageId.value = state.imageId || null
  if (state.imageUrl) previewUrl.value = state.imageUrl
  if (!state.taskId) return
  taskId.value = state.taskId
  try {
    const res = await api.getTask(state.taskId)
    result.value = res.data
    if (res.data?.image_url) previewUrl.value = res.data.image_url
    if (RUNNING.includes(res.data?.status)) {
      loading.value = true
      startPolling()
    }
  } catch (e) {
    // 任务可能已被删除，清掉过期存档
    clearStored()
    taskId.value = null
  }
}
</script>

<style scoped>
.running-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.running-alert {
  flex: 1;
}
.dropzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 220px;
  border: 1.5px dashed #cbd5e1;
  border-radius: 10px;
  cursor: pointer;
  padding: 14px;
  text-align: center;
  color: #475569;
  transition: border-color 0.2s;
}
.dropzone:hover {
  border-color: #2e9e5b;
}
.up-icon {
  font-size: 34px;
  color: #94a3b8;
}
.preview {
  width: 100%;
  max-height: 300px;
  object-fit: contain;
  border-radius: 8px;
}
.muted {
  color: #94a3b8;
  font-size: 12px;
}
.empty {
  min-height: 300px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #94a3b8;
  gap: 10px;
}
.empty-icon {
  font-size: 42px;
}
.result-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.adopt-panel {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding: 12px 14px;
  margin-bottom: 10px;
  border: 1px solid #f7cf8e;
  border-left: 4px solid #f59e0b;
  border-radius: 10px;
  background: linear-gradient(90deg, #fff8ec 0%, #fffdf7 100%);
}
.adopt-info {
  flex: 1 1 260px;
  min-width: 220px;
}
.adopt-title {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 14px;
  font-weight: 600;
  color: #b45309;
}
.adopt-title strong {
  font-size: 15px;
  color: #92400e;
}
.adopt-icon {
  font-size: 17px;
  color: #f59e0b;
}
.adopt-tip {
  margin-top: 4px;
  font-size: 12px;
  color: #a16207;
}
/* 品种已在库里时切成绿色「已入库」状态 */
.adopt-panel.is-joined {
  border-color: #b7e2c6;
  border-left-color: #2e9e5b;
  background: linear-gradient(90deg, #f1fbf4 0%, #fbfefc 100%);
}
.adopt-panel.is-joined .adopt-title {
  color: #1f7a45;
}
.adopt-panel.is-joined .adopt-title strong {
  color: #166534;
}
.adopt-panel.is-joined .adopt-icon {
  color: #2e9e5b;
}
.adopt-panel.is-joined .adopt-tip {
  color: #3f7d5c;
}
.adopt-btn {
  font-weight: 600;
  font-size: 14px;
  padding: 11px 20px;
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(64, 158, 255, 0.35);
  animation: adopt-pulse 2.4s ease-in-out infinite;
  transition: transform 0.15s;
}
.adopt-btn:hover {
  transform: translateY(-1px);
}
.adopt-btn-icon {
  margin-right: 4px;
}
@keyframes adopt-pulse {
  0%,
  100% {
    box-shadow: 0 4px 12px rgba(64, 158, 255, 0.3);
  }
  50% {
    box-shadow: 0 4px 18px rgba(64, 158, 255, 0.62);
  }
}

.images {
  display: flex;
  gap: 12px;
}
.images figure {
  flex: 1;
  margin: 0;
  text-align: center;
}
.images img {
  width: 100%;
  max-height: 320px;
  object-fit: contain;
  border-radius: 8px;
  background: #f1f5f9;
}
.images figcaption {
  font-size: 12px;
  color: #94a3b8;
  margin-top: 4px;
}
.detail-line {
  font-size: 12px;
  color: #64748b;
}
.expand {
  padding: 6px 10px;
}
.score {
  font-size: 15px;
}
.grade-success {
  color: #16a34a;
}
.grade-primary {
  color: #2563eb;
}
.grade-warning {
  color: #ea580c;
}
.grade-danger {
  color: #dc2626;
}
</style>