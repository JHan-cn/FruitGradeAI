<template>
  <div class="camera">
    <div class="viewport" :class="{ 'has-error': !!error }">
      <video ref="videoRef" autoplay playsinline muted class="video"></video>
      <div v-if="!error" class="frame">
        <span class="corner tl"></span>
        <span class="corner tr"></span>
        <span class="corner bl"></span>
        <span class="corner br"></span>
        <div class="hint">将水果放入框内，保持 20~30cm 距离</div>
      </div>
      <div v-if="error" class="error-panel">
        <el-icon class="err-icon"><WarningFilled /></el-icon>
        <p>{{ error }}</p>
        <label class="fallback-btn">
          使用系统相机拍照
          <input type="file" accept="image/*" capture="environment" hidden @change="onFallbackPick" />
        </label>
      </div>
    </div>

    <div class="actions">
      <el-button :disabled="!!error" @click="switchCamera">
        <el-icon><RefreshRight /></el-icon>切换镜头
      </el-button>
      <el-button type="primary" :disabled="!!error" :loading="capturing" @click="capture">
        <el-icon><Camera /></el-icon>拍照识别
      </el-button>
      <el-button :disabled="!!error" @click="stop">关闭</el-button>
    </div>
    <p class="https-tip">
      提示：浏览器摄像头需要 HTTPS 或 localhost 环境；手机通过 IP 访问时请改用系统相机按钮。
    </p>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Camera, RefreshRight, WarningFilled } from '@element-plus/icons-vue'

const emit = defineEmits(['captured'])
const videoRef = ref(null)
const error = ref('')
const capturing = ref(false)
const facing = ref('environment')
let stream = null

function mapError(err) {
  const name = err?.name || ''
  if (name === 'NotAllowedError') return '摄像头权限被拒绝，请在浏览器设置中允许访问摄像头'
  if (name === 'NotFoundError') return '未检测到摄像头设备'
  if (name === 'NotReadableError') return '摄像头被其他应用占用，请关闭后重试'
  if (name === 'SecurityError') return '当前页面非 HTTPS，浏览器禁止调用摄像头'
  return `无法访问摄像头：${err?.message || name || '未知错误'}`
}

async function start() {
  stop()
  error.value = ''
  if (!navigator.mediaDevices?.getUserMedia) {
    error.value = '当前浏览器不支持摄像头调用（需 HTTPS 或 localhost）'
    return
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: facing.value }, width: { ideal: 1600 }, height: { ideal: 1200 } },
      audio: false
    })
    if (videoRef.value) {
      videoRef.value.srcObject = stream
      await videoRef.value.play()
    }
  } catch (err) {
    error.value = mapError(err)
  }
}

function stop() {
  if (stream) {
    stream.getTracks().forEach((track) => track.stop())
    stream = null
  }
  if (videoRef.value) videoRef.value.srcObject = null
}

async function switchCamera() {
  facing.value = facing.value === 'environment' ? 'user' : 'environment'
  await start()
}

function capture() {
  const video = videoRef.value
  if (!video || !video.videoWidth) {
    error.value = '画面尚未就绪，请稍候再试'
    return
  }
  capturing.value = true
  try {
    const width = video.videoWidth
    const height = video.videoHeight
    const maxSide = 1280
    const scale = Math.min(1, maxSide / Math.max(width, height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(width * scale)
    canvas.height = Math.round(height * scale)
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          error.value = '拍照失败，请重试'
          return
        }
        const file = new File([blob], `camera_${Date.now()}.jpg`, { type: 'image/jpeg' })
        emit('captured', file)
      },
      'image/jpeg',
      0.9
    )
  } finally {
    capturing.value = false
  }
}

function onFallbackPick(event) {
  const file = event.target.files?.[0]
  if (file) emit('captured', file)
  event.target.value = ''
}

defineExpose({ start, stop })

onMounted(start)
onBeforeUnmount(stop)
</script>

<style scoped>
.camera {
  width: 100%;
}
.viewport {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  background: #0e1f16;
  border-radius: 12px;
  overflow: hidden;
}
.video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.frame {
  position: absolute;
  inset: 8%;
  border: 2px dashed rgba(126, 226, 168, 0.75);
  border-radius: 10px;
  pointer-events: none;
}
.corner {
  position: absolute;
  width: 18px;
  height: 18px;
  border: 3px solid #7ee2a8;
}
.tl {
  left: -2px;
  top: -2px;
  border-right: none;
  border-bottom: none;
}
.tr {
  right: -2px;
  top: -2px;
  border-left: none;
  border-bottom: none;
}
.bl {
  left: -2px;
  bottom: -2px;
  border-right: none;
  border-top: none;
}
.br {
  right: -2px;
  bottom: -2px;
  border-left: none;
  border-top: none;
}
.hint {
  position: absolute;
  left: 50%;
  bottom: 8px;
  transform: translateX(-50%);
  color: rgba(255, 255, 255, 0.85);
  font-size: 12px;
  white-space: nowrap;
  text-shadow: 0 1px 4px rgba(0, 0, 0, 0.6);
}
.actions {
  display: flex;
  gap: 10px;
  justify-content: center;
  margin-top: 12px;
}
.https-tip {
  margin: 10px 2px 0;
  font-size: 12px;
  color: #9aa8b5;
  line-height: 1.5;
}
.error-panel {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #ffd7d7;
  padding: 24px;
  text-align: center;
}
.err-icon {
  font-size: 34px;
  color: #f59e0b;
}
.fallback-btn {
  margin-top: 6px;
  padding: 8px 16px;
  border-radius: 6px;
  background: #7ee2a8;
  color: #10291a;
  font-size: 13px;
  cursor: pointer;
}
</style>