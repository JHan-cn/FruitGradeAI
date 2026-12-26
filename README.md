# 水果智能分级分类系统（FruitGradeAI）

基于 **FastAPI + Vue 3 + PyTorch/ONNX + OpenCV + PostgreSQL** 的水果图像识别、分类与品质分级系统，按《水果智能分级分类系统设计文档 V1.0》实现，采用 **uv Workspace 三包结构 + 前后端分离 + 独立 AI 推理模块**。

当前版本可直接本地启动：后端启动时若连不上 PostgreSQL 会自动回退 SQLite，因此**建库前后都能运行**。

---

## 1. 目录结构

```
FruitGradeAI/
├── backend/                  # FastAPI 后端（模块化单体）
│   └── src/backend/
│       ├── main.py           # 应用入口、CORS、异常处理、静态托管
│       ├── config.py         # 配置（.env）
│       ├── db.py             # 引擎/会话/PG-SQLite 回退/初始化
│       ├── models.py         # 13 张表 ORM
│       ├── schemas.py        # 请求/响应模型
│       ├── security.py       # bcrypt + JWT + RBAC 依赖
│       ├── storage.py        # 本地 / MinIO 存储抽象
│       ├── api/              # auth/users/fruits/images/detection/grading/models/statistics
│       ├── services/         # seed 种子数据、task_runner 任务执行
│       └── workers/          # Celery（可选）
├── ai_engine/                # 独立 AI 推理模块
│   └── src/ai_engine/
│       ├── detector.py       # YOLO / OpenCV 双后端，自动降级
│       ├── feature_extractor.py  # 颜色/圆度/纹理/尺寸/成熟度
│       ├── defect_detector.py    # 暗斑与褐变检测
│       ├── classifier.py     # 可选 ResNet18 品种分类
│       ├── grading_engine.py # 加权评分 + 分档
│       ├── pipeline.py       # 全流程编排 + 标注图绘制
│       └── vlm.py            # 阿里百炼 Qwen-VL 兜底（可选）
├── common/                   # 枚举/常量/异常/统一响应
├── frontend/                 # Vue 3 + Vite + Element Plus + ECharts
│   └── src/
│       ├── components/CameraCapture.vue  # 手机/电脑摄像头拍照（getUserMedia）
│       └── views/            # 登录、仪表盘、智能检测、记录、详情、品种、规则、模型、用户
├── sql/schema.sql            # PostgreSQL 建表语句（13 表 + 索引 + 种子数据）
├── scripts/                  # smoke_test / train / export_onnx
├── deploy/                   # docker-compose 与 Dockerfile
├── model_weights/            # 模型权重目录（yolo11n.pt 等）
└── data/                     # SQLite 库、上传图片、日志（运行时生成）
```

---

## 2. 快速开始

### 2.1 环境要求

- Python **3.12**（`requires-python >=3.12,<3.14`，已用 `uv python install 3.12` 固定）
- [uv](https://docs.astral.sh/uv/)（依赖管理）
- Node.js 18+（前端）
- 可选：PostgreSQL 13+、Redis、MinIO

### 2.2 安装与配置

```bash
cd D:/PythonCode/AAA-AI-Projects/FruitGradeAI

# 1) 安装全部依赖（Python 后端 + AI 引擎 + 前端无依赖）
uv sync --all-packages --all-extras

# 2) 复制环境变量
cp .env.example .env
#   按需修改 DATABASE_URL / DETECTOR_BACKEND / DASHSCOPE_API_KEY
```

### 2.3 数据库（两种方式，二选一）

**方式 A：PostgreSQL（推荐，与设计文档一致）**

```bash
createdb -U postgres fruit_grade
psql -U postgres -d fruit_grade -f sql/schema.sql
```

然后 `.env` 中确认：

```ini
DATABASE_URL=postgresql+psycopg://postgres:你的密码@localhost:5432/fruit_grade
```

**方式 B：零依赖（SQLite 自动回退）**

不建库、不改配置直接启动即可。启动日志出现：

```
PostgreSQL 连接失败（...），已回退 SQLite：sqlite:///./data/fruitgrade.db
```

建好 PG 后改 `.env` 的 `DATABASE_URL` 并重启，即切换为 PG（表结构需先执行 `sql/schema.sql`）。

> `.env` 中 `ALLOW_SQLITE_FALLBACK=true` 控制该行为，生产环境建议改为 `false`，让配置错误直接暴露。

### 2.4 启动后端

```bash
# 项目根目录
uv run --package backend uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

- 接口文档：http://localhost:8000/api/docs
- 健康检查：http://localhost:8000/api/v1/health（返回数据库方言、检测后端、存储类型）
- 默认账号：`admin / Admin@123`（超级管理员）、`operator / Operator@123`（检测操作员）

### 2.5 启动前端

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 ，已代理 /api 与 /static 到 8000
# 生产构建：npm run build，产物在 frontend/dist
```

后端会自动托管 `frontend/dist`（访问 http://localhost:8000/app/），也可用 Nginx 独立部署。

### 2.6 冒烟测试

```bash
# 后端启动后
uv run python scripts/smoke_test.py
```

覆盖：健康检查 → 登录 → 一键检测（合成测试图）→ 品种/规则/模型/统计接口。

---

## 3. AI 推理说明

### 3.1 检测后端选择（`DETECTOR_BACKEND`）

| 值 | 行为 |
| --- | --- |
| `auto`（默认） | 有 `ultralytics` 且 `model_weights/yolo11n.pt` 存在 → **YOLO**；否则回退 **OpenCV** |
| `yolo` | 强制 YOLO（加载失败直接报错） |
| `opencv` | 强制传统视觉（HSV 分割 + 轮廓几何，零训练） |
| `vlm` | 调用阿里百炼 Qwen-VL 做检测（需 `DASHSCOPE_API_KEY`） |

除上面单选的后端之外，还有一层**VLM 模型兜底**（`VLM_FALLBACK=true`，默认开启）：主检测器（YOLO/OpenCV）一个水果都没检出时，自动调用 VLM 补识别品种，避免结果直接变成「未知水果」。未配置 `DASHSCOPE_API_KEY` 时这层兜底自动跳过，只在 `/api/v1/health` 的 `detector.warnings` 里提示。

### 3.2 关于“模型是否现成”

- **COCO 预训练 YOLO 可直接用**：COCO 80 类中包含 `apple / orange / banana`，无需训练即可检出这三种水果；但**不能区分品种与等级**。
- **等级判定不是模型输出，而是规则引擎打分**：外观（颜色均匀度、圆度）× 30% + 尺寸 × 25% + 成熟度 × 25% + 缺陷 × 20%，≥90 特级 / ≥80 一级 / ≥70 二级 / <70 三级。
- **要识别更多品种、提升精度必须自训练**：`scripts/train.py` 提供 YOLO 微调与 ResNet18 品种分类微调入口，数据放 `datasets/`，训练产物放 `model_weights/`。

### 3.3 放置 YOLO 权重

```bash
# 若 ultralytics 自动下载失败（GitHub 证书/网络问题），手动下载后放到该目录
model_weights/yolo11n.pt
```

放置后重启后端，`/api/v1/health` 的 `detector.backend` 会变为 `yolo`。

### 3.4 阿里百炼 VLM 兜底（可选）

```ini
# 主检测器未检出水果时，用 VLM 补识别品种（默认开启）
VLM_FALLBACK=true
DASHSCOPE_API_KEY=sk-xxxx
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
VLM_MODEL=qwen3-vl-plus
VLM_TIMEOUT=30
```

两种用法：

- `VLM_FALLBACK=true`（推荐）：主检测器**没检出目标**、或**最高置信度低于 `VLM_FALLBACK_MIN_CONF`**（默认 0.75）时才调用 VLM 复核，主检测器有把握时零额外开销。COCO 权重认不出的品种（西瓜、梨、芒果等）、以及被误判成 apple/orange/banana 的低置信度目标，都靠这一层纠正（设为 0 表示只有完全没检出目标才兜底，设为 1 表示每次都复核）。
- `VLM_ENABLED=true` + `DETECTOR_BACKEND=vlm`：完全用 VLM 代替目标检测，每次检测都走多模态调用。

可识别品种清单由 `shared.constants.DEFAULT_FRUITS` 生成（即「水果品种」里的 44 条），新增品种无需改代码。`/api/v1/health` 里 `detector.combo` 显示 `yolo+vlm` 表示兜底已挂上；命中兜底时检测结果的 `backend` 为 `yolo+vlm`，`warnings` 会注明「主检测器未检出水果，已由 VLM 兜底识别」。

注意：`VLM_MODEL` 必须是**视觉理解**模型（`qwen3-vl-plus` / `qwen-vl-max` 等）。填成 `qwen-image-*` 这类文生图模型会直接报 400 `Either 'text' or 'image' must be provided`。

说明：Qwen-VL 可零训练做品种识别与外观描述，但**无法给出可量化的尺寸/等级阈值**，等级仍由本地规则引擎打分，因此只作为兜底与演示，不替代本地检测模型。

### 3.5 尺寸标定（可选）

设置 `PX_PER_MM`（每毫米像素数）后，结果会输出 `estimated_diameter_mm`，尺寸评分改按毫米区间判断；未标定时按目标区域面积占比评分。

---

## 4. 手机摄像头识别

前端「智能检测 → 摄像头拍照」使用 `getUserMedia`：

- 必须 **HTTPS 或 localhost**，手机通过 `http://192.168.x.x` 访问会被浏览器拒绝（`NotAllowedError`/`SecurityError`），此时页面自动降级为「使用系统相机拍照」（`<input capture="environment">`）。
- 拍照后前端会把长边压到 1280 再上传（JPEG 0.9），调用 `POST /api/v1/detection/quick-detect` 同步返回结果。
- 本地演示可用自签证书或 `cloudflared tunnel --url http://localhost:5173` 获得 HTTPS 地址。

---

## 5. 接口清单（`/api/v1`）

| 模块 | 接口 |
| --- | --- |
| 认证 | `POST /auth/login`、`POST /auth/logout`、`GET /auth/me`、`POST /auth/change-password` |
| 用户 | `GET/POST /users`、`PUT/DELETE /users/{id}`、`GET /users/roles` |
| 品种 | `GET/POST /fruits`、`PUT/DELETE /fruits/{id}`、`GET /fruits/categories` |
| 图片 | `POST /images/upload`、`GET /images`、`GET/DELETE /images/{id}` |
| 检测 | `POST /detection/tasks`、`GET /detection/tasks`、`GET /detection/tasks/{id}`、`GET /detection/tasks/{id}/results`、`POST /detection/tasks/{id}/retry`、`DELETE /detection/tasks/{id}`、`POST /detection/quick-detect` |
| 规则 | `GET/POST /grading/rules`、`PUT/DELETE /grading/rules/{id}`、`POST /grading/evaluate` |
| 模型 | `GET/POST /models`、`PUT/DELETE /models/{id}`、`POST /models/{id}/activate` |
| 统计 | `GET /statistics/overview`、`GET /statistics/daily`、`GET /statistics/grades` |
| 系统 | `GET /health` |

统一响应：`{"code":200,"message":"success","data":...}`。

---

## 6. 可选组件

### 6.1 Celery + Redis（异步队列）

```ini
CELERY_ENABLED=true
REDIS_URL=redis://localhost:6379/0
```

```bash
uv run --package backend celery -A backend.workers.celery_app.celery_app worker -l info -P solo
```

`CELERY_ENABLED=false` 时检测任务在进程内后台线程执行，单机演示无需 Redis。

### 6.2 MinIO / S3 对象存储

```ini
STORAGE_BACKEND=minio
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=fruit-images
```

初始化失败会自动回退本地存储并在日志告警。

### 6.3 Docker Compose

见 `deploy/docker-compose.yml`（PostgreSQL + Redis + MinIO），起好中间件后按 2.4 启动应用即可。

---

## 7. 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `No module named 'cv2'` / `backend` | 依赖未装齐：用 `uv sync --all-packages --all-extras`；不要只执行 `uv sync --all-extras` |
| `NOT NULL constraint failed: sys_role.id` | SQLite 下 BigInteger 主键不自增；已用 `BigInteger().with_variant(Integer,"sqlite")` 修复，若见过旧库请删除 `data/fruitgrade.db` 重启 |
| 启动即回退 SQLite | PG 未启动/密码错/库不存在；看日志首行提示，建库后改 `DATABASE_URL` 重启 |
| `detector.backend = opencv` | 未安装 ultralytics 或缺少 `yolo11n.pt`；`uv sync --all-extras` 后放置权重 |
| 手机打不开摄像头 | 必须是 HTTPS；或使用页面降级按钮调系统相机 |
| 上传图片 422 | 格式仅支持 JPG/PNG/WEBP，单张 ≤10MB |
| 检测把相邻水果合成一个框 | OpenCV 后端形态学闭运算粘连；调 `ai_engine/detector.py` 的 `kernel` 或改用 YOLO |

---

## 8. 数据库表

`sql/schema.sql` 共 13 张表：`sys_user`、`sys_role`、`sys_permission`、`sys_user_role`、`fruit_category`、`fruit_info`、`fruit_grade_rule`、`image_record`、`detection_task`、`detection_result`、`ai_model`、`model_inference_log`、`operation_log`。

种子数据包含 4 个角色、2 个默认账号、8 条权限、5 个类别、4 个品种、4 条默认分级规则、3 条模型记录。

---

## 9. 后续可做的增强

1. 用 `datasets/` 中的自有产线图微调 YOLO（`scripts/train.py`），提升品种与等级精度。
2. 训练 ResNet18 品种分类权重，放 `model_weights/fruit_cls.pt` + `.labels.json`，`classifier.py` 会自动加载。
3. 接入 MinIO + Celery + PostgreSQL，切生产形态。
4. 批量图片检测（`task_type=batch_grading`）与报表导出。