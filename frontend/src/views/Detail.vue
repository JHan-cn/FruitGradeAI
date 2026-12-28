<template>
  <div v-loading="loading">
    <el-page-header @back="$router.back()" style="margin-bottom: 14px">
      <template #content>
        <span>任务详情 {{ task?.task_no }}</span>
      </template>
      <template #extra>
        <el-button v-if="task" type="warning" plain @click="retry">重新检测</el-button>
      </template>
    </el-page-header>

    <el-card v-if="task" shadow="never" style="margin-bottom: 14px">
      <el-descriptions :column="4" size="small" border>
        <el-descriptions-item label="任务号">{{ task.task_no }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag size="small" :type="statusType(task.status)">{{ statusText(task.status) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="目标数">{{ results.length }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ formatTime(task.created_at) }}</el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ formatTime(task.started_at) }}</el-descriptions-item>
        <el-descriptions-item label="完成时间">{{ formatTime(task.finished_at) }}</el-descriptions-item>
        <el-descriptions-item label="推理后端">{{ backendLabel }}</el-descriptions-item>
        <el-descriptions-item label="最高等级">
          <el-tag v-if="topGrade" size="small" :type="gradeType(topGrade)">{{ topGrade }}</el-tag>
          <span v-else>-</span>
        </el-descriptions-item>
      </el-descriptions>
      <el-alert v-if="task.error_message" :title="task.error_message" type="error" :closable="false" style="margin-top: 10px" />
    </el-card>

    <el-card shadow="never" style="margin-bottom: 14px">
      <div class="images">
        <figure v-if="task?.image_url">
          <img :src="authFileUrl(task.image_url)" alt="原图" />
          <figcaption>原图</figcaption>
        </figure>
        <figure v-if="annotated">
          <img :src="authFileUrl(annotated)" alt="标注图" />
          <figcaption>分级标注</figcaption>
        </figure>
      </div>
    </el-card>

    <el-card shadow="never" header="分级结果">
      <el-empty v-if="!results.length" description="暂无结果" />
      <div v-for="(item, index) in results" :key="item.id" class="result-card">
        <div class="result-head">
          <span class="idx">#{{ index + 1 }}</span>
          <span class="fruit">{{ item.fruit_name || '未知' }}</span>
          <el-tag :type="gradeType(item.grade)" effect="dark">{{ item.grade }}</el-tag>
          <span class="score">{{ item.score }}</span>
          <span class="conf">置信度 {{ Number(item.confidence || 0).toFixed(3) }}</span>
          <span class="bbox">bbox {{ (item.bbox || []).join(', ') }}</span>
          <div class="head-actions">
            <el-button link type="warning" size="small" @click="openReview(item)">复核</el-button>
          </div>
        </div>
        <el-alert
          v-if="item.reviewed_at"
          type="success"
          :closable="false"
          class="review-alert"
          title="已人工复核"
        >
          <template #default>
            <div>
              复核结果：
              <el-tag size="small" :type="gradeType(item.reviewed_grade)">{{ item.reviewed_grade || '-' }}</el-tag>
              <span v-if="item.reviewed_fruit_name" style="margin-left: 6px">品种改为 {{ item.reviewed_fruit_name }}</span>
              <span style="margin-left: 10px; color: #64748b">
                复核人：{{ item.reviewed_by_name || '-' }} · {{ formatTime(item.reviewed_at) }}
              </span>
              <div v-if="item.review_reason" style="margin-top: 4px">原因：{{ item.review_reason }}</div>
            </div>
          </template>
        </el-alert>
        <el-row :gutter="12">
          <el-col :xs="24" :md="12">
            <el-descriptions :column="2" size="small" border title="外观与尺寸特征">
              <el-descriptions-item label="主色">{{ item.features?.color }}</el-descriptions-item>
              <el-descriptions-item label="主色相">{{ item.features?.dominant_hue }}</el-descriptions-item>
              <el-descriptions-item label="饱和度均值">{{ item.features?.saturation_mean }}</el-descriptions-item>
              <el-descriptions-item label="明度均值">{{ item.features?.value_mean }}</el-descriptions-item>
              <el-descriptions-item label="颜色均匀度">{{ item.features?.color_uniformity }}</el-descriptions-item>
              <el-descriptions-item label="圆度">{{ item.features?.roundness }}</el-descriptions-item>
              <el-descriptions-item label="长宽比">{{ item.features?.aspect_ratio }}</el-descriptions-item>
              <el-descriptions-item label="等效直径(px)">{{ item.features?.equivalent_diameter_px }}</el-descriptions-item>
              <el-descriptions-item label="估算直径(mm)">{{ item.features?.estimated_diameter_mm ?? '未标定' }}</el-descriptions-item>
              <el-descriptions-item label="成熟度">{{ item.features?.maturity }}</el-descriptions-item>
              <el-descriptions-item label="纹理熵">{{ item.features?.texture_entropy }}</el-descriptions-item>
              <el-descriptions-item label="面积(px)">{{ item.features?.area_px }}</el-descriptions-item>
            </el-descriptions>
          </el-col>
          <el-col :xs="24" :md="12">
            <el-descriptions :column="2" size="small" border title="评分与缺陷">
              <el-descriptions-item label="综合得分">{{ item.score }}</el-descriptions-item>
              <el-descriptions-item label="外观">{{ item.grading_detail?.detail?.appearance_score }}</el-descriptions-item>
              <el-descriptions-item label="尺寸">{{ item.grading_detail?.detail?.size_score }}</el-descriptions-item>
              <el-descriptions-item label="成熟度">{{ item.grading_detail?.detail?.maturity_score }}</el-descriptions-item>
              <el-descriptions-item label="缺陷分">{{ item.grading_detail?.detail?.defect_score }}</el-descriptions-item>
              <el-descriptions-item label="缺陷占比">
                {{ ((item.defect_info?.defect_ratio || 0) * 100).toFixed(2) }}%
              </el-descriptions-item>
              <el-descriptions-item label="缺陷区域数">{{ item.defect_info?.region_count }}</el-descriptions-item>
              <el-descriptions-item label="规则">
                {{ item.grading_detail?.rule_name }} · {{ item.grading_detail?.rule_version }}
              </el-descriptions-item>
            </el-descriptions>
            <div v-if="item.defect_info?.defects?.length" class="defects">
              <div class="defects-title">缺陷区域</div>
              <el-tag v-for="(d, i) in item.defect_info.defects" :key="i" size="small" type="danger" effect="plain">
                {{ d.type }} {{ (d.area_ratio * 100).toFixed(1) }}%
              </el-tag>
            </div>
          </el-col>
        </el-row>
      </div>
    </el-card>
  </div>

  <el-dialog v-model="reviewVisible" title="人工复核 / 纠错" width="480px">
    <el-form :model="reviewForm" label-width="90px">
      <el-form-item label="当前结果">
        <span>
          <el-tag size="small" :type="gradeType(reviewForm._orig_grade)">{{ reviewForm._orig_grade || '-' }}</el-tag>
          <span style="margin-left: 8px">{{ reviewForm._orig_fruit || '-' }}</span>
        </span>
      </el-form-item>
      <el-form-item label="复核等级">
        <el-radio-group v-model="reviewForm.reviewed_grade">
          <el-radio-button v-for="g in gradeOptions" :key="g" :value="g">{{ g }}</el-radio-button>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="复核品种">
        <el-select
          v-model="reviewForm.reviewed_fruit_name"
          filterable
          allow-create
          clearable
          placeholder="选择或输入品种名称"
          style="width: 100%"
        >
          <el-option v-for="f in fruitOptions" :key="f.fruit_code" :label="f.fruit_name" :value="f.fruit_name" />
        </el-select>
      </el-form-item>
      <el-form-item label="复核原因">
        <el-input
          v-model="reviewForm.review_reason"
          type="textarea"
          :rows="3"
          maxlength="500"
          show-word-limit
          placeholder="选填：说明纠错原因，可作为模型标注样本"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="reviewVisible = false">取消</el-button>
      <el-button type="primary" :loading="savingReview" @click="submitReview">保存复核</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api, authFileUrl } from '../api'

const route = useRoute()
const task = ref(null)
const results = ref([])
const loading = ref(false)
const fruitOptions = ref([])
const gradeOptions = ['特级', '一级', '二级', '三级']
const reviewVisible = ref(false)
const savingReview = ref(false)
const reviewForm = ref({
  result_id: null,
  _orig_grade: null,
  _orig_fruit: null,
  reviewed_grade: null,
  reviewed_fruit_name: null,
  review_reason: ''
})

const annotated = computed(() => results.value[0]?.annotated_image_url || task.value?.annotated_image_url || '')
const topGrade = computed(() => results.value[0]?.grade || null)
const backendLabel = computed(() => (task.value?.results?.length ? '见结果' : '-'))

function statusText(value) {
  return { PENDING: '排队中', PROCESSING: '处理中', SUCCESS: '成功', FAILED: '失败', SKIPPED: '未检出', CANCELLED: '已取消' }[value] || value
}
function statusType(value) {
  return { SUCCESS: 'success', FAILED: 'danger', PROCESSING: 'warning', PENDING: 'info', SKIPPED: 'warning', CANCELLED: 'info' }[value] || 'info'
}
function gradeType(grade) {
  return { 特级: 'success', 一级: 'primary', 二级: 'warning', 三级: 'danger' }[grade] || 'info'
}
function formatTime(value) {
  return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '-'
}

async function load() {
  loading.value = true
  try {
    const res = await api.getTask(route.params.id)
    task.value = res.data
    results.value = res.data?.results || []
  } finally {
    loading.value = false
  }
}

function openReview(item) {
  reviewForm.value = {
    result_id: item.id,
    _orig_grade: item.grade,
    _orig_fruit: item.fruit_name,
    reviewed_grade: item.reviewed_grade || item.grade || null,
    reviewed_fruit_name: item.reviewed_fruit_name || null,
    review_reason: item.review_reason || ''
  }
  reviewVisible.value = true
}

async function submitReview() {
  if (!reviewForm.value.reviewed_grade && !reviewForm.value.reviewed_fruit_name) {
    ElMessage.warning('请至少填写复核等级或复核品种')
    return
  }
  savingReview.value = true
  try {
    await api.reviewResult(reviewForm.value.result_id, {
      reviewed_grade: reviewForm.value.reviewed_grade || null,
      reviewed_fruit_name: reviewForm.value.reviewed_fruit_name || null,
      review_reason: reviewForm.value.review_reason || null
    })
    ElMessage.success('复核已保存')
    reviewVisible.value = false
    load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '复核保存失败')
  } finally {
    savingReview.value = false
  }
}

async function loadFruits() {
  try {
    // 后端品种列表 page_size 上限为 200，超出会 422
    const res = await api.listFruits({ page_size: 200 })
    fruitOptions.value = res.data?.items || []
  } catch {
    fruitOptions.value = []
  }
}

async function retry() {
  await api.retryTask(route.params.id)
  ElMessage.success('已重新提交')
  setTimeout(load, 1500)
}

onMounted(() => {
  load()
  loadFruits()
})
</script>

<style scoped>
.images {
  display: flex;
  gap: 14px;
}
.images figure {
  flex: 1;
  margin: 0;
  text-align: center;
}
.images img {
  width: 100%;
  max-height: 380px;
  object-fit: contain;
  border-radius: 8px;
  background: #f1f5f9;
}
.images figcaption {
  font-size: 12px;
  color: #94a3b8;
  margin-top: 4px;
}
.result-card {
  border: 1px solid #eef1f4;
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 12px;
}
.result-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.head-actions {
  margin-left: auto;
}
.review-alert {
  margin-bottom: 10px;
}
.review-alert :deep(.el-alert__content) {
  width: 100%;
}
.idx {
  color: #94a3b8;
  font-size: 12px;
}
.fruit {
  font-weight: 600;
}
.score {
  font-size: 18px;
  font-weight: 700;
  color: #16a34a;
}
.conf,
.bbox {
  font-size: 12px;
  color: #94a3b8;
}
.defects {
  margin-top: 10px;
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.defects-title {
  font-size: 12px;
  color: #64748b;
}
</style>