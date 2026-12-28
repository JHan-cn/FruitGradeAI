-- =====================================================================
-- 水果智能分级分类系统 数据库建表脚本（PostgreSQL 13+）
-- 对应设计文档 5.2 数据表设计：13 张表
-- 使用方式：
--   1) CREATE DATABASE fruit_grade ENCODING 'UTF8' TEMPLATE template0;
--   2) \c fruit_grade
--   3) \i sql/schema.sql
-- 脚本可重复执行（CREATE IF NOT EXISTS + ON CONFLICT DO NOTHING）。
-- =====================================================================

SET client_encoding = 'UTF8';

-- ---------------------------------------------------------------------
-- 1. 系统用户表 sys_user
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sys_user (
    id              BIGSERIAL PRIMARY KEY,
    username        VARCHAR(50)  NOT NULL UNIQUE,
    password_hash   VARCHAR(100) NOT NULL,
    real_name       VARCHAR(50),
    email           VARCHAR(100),
    phone           VARCHAR(20),
    status          SMALLINT     NOT NULL DEFAULT 1,          -- 1 启用 0 禁用
    must_change_password SMALLINT NOT NULL DEFAULT 0,         -- 1=首次登录/管理员重置后必须先改密
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);
COMMENT ON TABLE sys_user IS '系统用户';
COMMENT ON COLUMN sys_user.status IS '1 启用，0 禁用';
COMMENT ON COLUMN sys_user.must_change_password IS '1=下次使用前必须先修改密码';
-- 已有库升级：ALTER TABLE sys_user ADD COLUMN IF NOT EXISTS must_change_password SMALLINT NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_sys_user_status ON sys_user (status);

-- ---------------------------------------------------------------------
-- 2. 角色表 sys_role
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sys_role (
    id          BIGSERIAL PRIMARY KEY,
    role_code   VARCHAR(32)  NOT NULL UNIQUE,                 -- SUPER_ADMIN/ADMIN/OPERATOR/ANALYST
    role_name   VARCHAR(50)  NOT NULL,
    description VARCHAR(200),
    status      SMALLINT     NOT NULL DEFAULT 1,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
COMMENT ON TABLE sys_role IS '角色（RBAC）';

-- ---------------------------------------------------------------------
-- 3. 权限表 sys_permission
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sys_permission (
    id         BIGSERIAL PRIMARY KEY,
    perm_code  VARCHAR(64)  NOT NULL UNIQUE,                  -- 如 detection:create
    perm_name  VARCHAR(50)  NOT NULL,
    perm_type  VARCHAR(16)  NOT NULL DEFAULT 'api',           -- menu / api
    parent_id  BIGINT,
    path       VARCHAR(128),
    sort       INT          NOT NULL DEFAULT 0,
    status     SMALLINT     NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_sys_permission_type CHECK (perm_type IN ('menu', 'api')),
    CONSTRAINT fk_sys_permission_parent FOREIGN KEY (parent_id) REFERENCES sys_permission (id) ON DELETE SET NULL
);
COMMENT ON TABLE sys_permission IS '菜单与接口权限';

-- ---------------------------------------------------------------------
-- 4. 用户角色关联表 sys_user_role
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sys_user_role (
    user_id BIGINT NOT NULL,
    role_id BIGINT NOT NULL,
    PRIMARY KEY (user_id, role_id),
    CONSTRAINT fk_sys_user_role_user FOREIGN KEY (user_id) REFERENCES sys_user (id) ON DELETE CASCADE,
    CONSTRAINT fk_sys_user_role_role FOREIGN KEY (role_id) REFERENCES sys_role (id) ON DELETE CASCADE
);
COMMENT ON TABLE sys_user_role IS '用户-角色关联';

-- ---------------------------------------------------------------------
-- 5. 水果类别表 fruit_category
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fruit_category (
    id            BIGSERIAL PRIMARY KEY,
    category_code VARCHAR(32) NOT NULL UNIQUE,
    category_name VARCHAR(50) NOT NULL,
    sort          INT         NOT NULL DEFAULT 0,
    status        SMALLINT    NOT NULL DEFAULT 1,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE fruit_category IS '水果类别（仁果类/柑橘类等）';

-- ---------------------------------------------------------------------
-- 6. 水果基础信息表 fruit_info
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fruit_info (
    id              BIGSERIAL PRIMARY KEY,
    fruit_code      VARCHAR(32) NOT NULL UNIQUE,               -- APPLE/ORANGE/BANANA/PEAR
    fruit_name      VARCHAR(50) NOT NULL,
    category_id     BIGINT,
    aliases         JSONB       NOT NULL DEFAULT '[]'::jsonb,  -- 模型类别别名，如 ["apple"]
    description     VARCHAR(500),
    sample_image_url VARCHAR(500),
    status          SMALLINT    NOT NULL DEFAULT 1,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_fruit_info_category FOREIGN KEY (category_id) REFERENCES fruit_category (id) ON DELETE SET NULL
);
COMMENT ON TABLE fruit_info IS '水果品种基础信息';
COMMENT ON COLUMN fruit_info.aliases IS '检测模型类别别名（JSONB 数组），用于类别到品种的映射';

CREATE INDEX IF NOT EXISTS idx_fruit_info_category ON fruit_info (category_id);

-- ---------------------------------------------------------------------
-- 7. 分级规则表 fruit_grade_rule
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fruit_grade_rule (
    id          BIGSERIAL PRIMARY KEY,
    fruit_id    BIGINT       NOT NULL,
    rule_name   VARCHAR(64)  NOT NULL,
    version     VARCHAR(16)  NOT NULL DEFAULT 'v1',
    weights     JSONB        NOT NULL DEFAULT '{"appearance":0.30,"size":0.25,"maturity":0.25,"defect":0.20}'::jsonb,
    thresholds  JSONB        NOT NULL DEFAULT '[]'::jsonb,
    size_range  JSONB        NOT NULL DEFAULT '{}'::jsonb,
    is_default  SMALLINT     NOT NULL DEFAULT 0,
    status      SMALLINT     NOT NULL DEFAULT 1,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_fruit_grade_rule_version UNIQUE (fruit_id, version),
    CONSTRAINT fk_fruit_grade_rule_fruit FOREIGN KEY (fruit_id) REFERENCES fruit_info (id) ON DELETE CASCADE
);
COMMENT ON TABLE fruit_grade_rule IS '分级规则（权重 + 分档阈值 + 尺寸区间）';
COMMENT ON COLUMN fruit_grade_rule.weights IS '四项权重：appearance/size/maturity/defect，合计为 1';
COMMENT ON COLUMN fruit_grade_rule.thresholds IS '[{"grade":"特级","min_score":90},...] 按分数从高到低匹配';

CREATE INDEX IF NOT EXISTS idx_fruit_grade_rule_fruit ON fruit_grade_rule (fruit_id);

-- ---------------------------------------------------------------------
-- 8. 图片记录表 image_record
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS image_record (
    id             BIGSERIAL PRIMARY KEY,
    image_no       VARCHAR(32)  NOT NULL UNIQUE,
    original_name  VARCHAR(255) NOT NULL,
    storage_backend VARCHAR(16) NOT NULL DEFAULT 'local',     -- local / minio
    storage_path   TEXT         NOT NULL,                     -- 对象键或本地相对路径
    url            TEXT,                                      -- 访问地址（本地为 /static/uploads/...）
    file_size      BIGINT       NOT NULL DEFAULT 0,
    mime_type      VARCHAR(50)  NOT NULL,
    width          INT,
    height         INT,
    md5            CHAR(32),
    source         VARCHAR(16)  NOT NULL DEFAULT 'upload',    -- upload / camera
    upload_user_id BIGINT,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT fk_image_record_user FOREIGN KEY (upload_user_id) REFERENCES sys_user (id) ON DELETE SET NULL
);
COMMENT ON TABLE image_record IS '上传/采集的图片元数据';
COMMENT ON COLUMN image_record.source IS 'upload=文件上传，camera=摄像头采集';

CREATE INDEX IF NOT EXISTS idx_image_record_user ON image_record (upload_user_id);
CREATE INDEX IF NOT EXISTS idx_image_record_created ON image_record (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_image_record_md5 ON image_record (md5);

-- ---------------------------------------------------------------------
-- 9. 检测任务表 detection_task
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS detection_task (
    id            BIGSERIAL PRIMARY KEY,
    task_no       VARCHAR(32)  NOT NULL UNIQUE,               -- DET202612230001
    task_type     VARCHAR(32)  NOT NULL DEFAULT 'fruit_grading',
    image_id      BIGINT       NOT NULL,
    fruit_id      BIGINT,
    rule_id       BIGINT,
    user_id       BIGINT,
    detector      VARCHAR(16)  NOT NULL DEFAULT 'auto',        -- auto/yolo/vlm/opencv
    status        VARCHAR(16)  NOT NULL DEFAULT 'PENDING',    -- PENDING/PROCESSING/SUCCESS/FAILED/SKIPPED/CANCELLED
    progress      SMALLINT     NOT NULL DEFAULT 0,
    priority      SMALLINT     NOT NULL DEFAULT 5,
    error_message TEXT,
    started_at    TIMESTAMPTZ,
    finished_at   TIMESTAMPTZ,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_detection_task_detector CHECK (detector IN ('auto','yolo','vlm','opencv')),
    CONSTRAINT ck_detection_task_status CHECK (status IN ('PENDING','PROCESSING','SUCCESS','FAILED','SKIPPED','CANCELLED')),
    CONSTRAINT fk_detection_task_image FOREIGN KEY (image_id) REFERENCES image_record (id) ON DELETE CASCADE,
    CONSTRAINT fk_detection_task_fruit FOREIGN KEY (fruit_id) REFERENCES fruit_info (id) ON DELETE SET NULL,
    CONSTRAINT fk_detection_task_rule FOREIGN KEY (rule_id) REFERENCES fruit_grade_rule (id) ON DELETE SET NULL,
    CONSTRAINT fk_detection_task_user FOREIGN KEY (user_id) REFERENCES sys_user (id) ON DELETE SET NULL
);
COMMENT ON TABLE detection_task IS '检测任务（异步任务主表）';
COMMENT ON COLUMN detection_task.status IS 'PENDING 排队 / PROCESSING 处理中 / SUCCESS 成功 / FAILED 失败 / CANCELLED 已取消';

CREATE INDEX IF NOT EXISTS idx_detection_task_status ON detection_task (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_detection_task_user ON detection_task (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_detection_task_image ON detection_task (image_id);

-- ---------------------------------------------------------------------
-- 10. 检测结果表 detection_result
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS detection_result (
    id                  BIGSERIAL PRIMARY KEY,
    task_id             BIGINT       NOT NULL,
    fruit_index         SMALLINT     NOT NULL DEFAULT 0,
    bbox                JSONB        NOT NULL DEFAULT '[]'::jsonb,
    fruit_code          VARCHAR(32),
    fruit_name          VARCHAR(50),
    confidence          NUMERIC(5,4),
    grade               VARCHAR(8),
    score               NUMERIC(5,2),
    features            JSONB        NOT NULL DEFAULT '{}'::jsonb,
    defect_info         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    grading_detail      JSONB        NOT NULL DEFAULT '{}'::jsonb,
    model_id            BIGINT,
    rule_id             BIGINT,
    annotated_image_url VARCHAR(500),
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT fk_detection_result_task FOREIGN KEY (task_id) REFERENCES detection_task (id) ON DELETE CASCADE,
    CONSTRAINT fk_detection_result_rule FOREIGN KEY (rule_id) REFERENCES fruit_grade_rule (id) ON DELETE SET NULL
);
COMMENT ON TABLE detection_result IS '单个水果的检测与分级结果（一个任务多行）';
COMMENT ON COLUMN detection_result.bbox IS '像素坐标 [x1,y1,x2,y2]';
COMMENT ON COLUMN detection_result.features IS '外观/尺寸/成熟度/纹理等特征快照';

CREATE INDEX IF NOT EXISTS idx_detection_result_task ON detection_result (task_id);
CREATE INDEX IF NOT EXISTS idx_detection_result_grade ON detection_result (grade);

-- ---------------------------------------------------------------------
-- 11. AI 模型表 ai_model
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ai_model (
    id          BIGSERIAL PRIMARY KEY,
    model_name  VARCHAR(64)  NOT NULL,
    model_type  VARCHAR(20)  NOT NULL DEFAULT 'detection',    -- detection/classification/defect/vlm
    framework   VARCHAR(32)  NOT NULL DEFAULT 'pytorch',      -- pytorch/onnx/opencv/api
    version     VARCHAR(32)  NOT NULL DEFAULT 'v1',
    file_path   VARCHAR(255),
    backend     VARCHAR(32),                                  -- yolo/opencv/vlm
    metrics     JSONB        NOT NULL DEFAULT '{}'::jsonb,    -- mAP/Accuracy 等
    is_active   SMALLINT     NOT NULL DEFAULT 0,
    status      SMALLINT     NOT NULL DEFAULT 1,
    description VARCHAR(500),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_ai_model_type CHECK (model_type IN ('detection','classification','defect','vlm'))
);
COMMENT ON TABLE ai_model IS 'AI 模型版本管理';

CREATE INDEX IF NOT EXISTS idx_ai_model_active ON ai_model (model_type, is_active);

-- ---------------------------------------------------------------------
-- 12. 模型推理日志表 model_inference_log
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_inference_log (
    id             BIGSERIAL PRIMARY KEY,
    model_id       BIGINT,
    task_id        BIGINT,
    input_ref      VARCHAR(255),
    output_summary JSONB       NOT NULL DEFAULT '{}'::jsonb,
    cost_ms        INT         NOT NULL DEFAULT 0,
    success        SMALLINT    NOT NULL DEFAULT 1,
    error_message  TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_model_inference_log_model FOREIGN KEY (model_id) REFERENCES ai_model (id) ON DELETE SET NULL,
    CONSTRAINT fk_model_inference_log_task FOREIGN KEY (task_id) REFERENCES detection_task (id) ON DELETE CASCADE
);
COMMENT ON TABLE model_inference_log IS '推理调用日志（耗时、成功率统计）';

CREATE INDEX IF NOT EXISTS idx_model_inference_log_task ON model_inference_log (task_id);
CREATE INDEX IF NOT EXISTS idx_model_inference_log_created ON model_inference_log (created_at DESC);

-- ---------------------------------------------------------------------
-- 13. 操作日志表 operation_log
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS operation_log (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT,
    module      VARCHAR(32),
    action      VARCHAR(64),
    method      VARCHAR(8),
    path        VARCHAR(255),
    ip          VARCHAR(64),
    params      JSONB        NOT NULL DEFAULT '{}'::jsonb,
    status_code INT,
    cost_ms     INT          NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT fk_operation_log_user FOREIGN KEY (user_id) REFERENCES sys_user (id) ON DELETE SET NULL
);
COMMENT ON TABLE operation_log IS '关键操作审计日志';

CREATE INDEX IF NOT EXISTS idx_operation_log_user ON operation_log (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_operation_log_created ON operation_log (created_at DESC);

-- =====================================================================
-- 初始化数据
-- =====================================================================

-- 角色
INSERT INTO sys_role (role_code, role_name, description) VALUES
  ('SUPER_ADMIN', '超级管理员', '拥有全部权限'),
  ('ADMIN',       '系统管理员', '用户/品种/模型/规则管理'),
  ('OPERATOR',    '检测操作员', '上传图片、发起检测'),
  ('ANALYST',     '数据分析员', '查看统计与导出报表')
ON CONFLICT (role_code) DO NOTHING;

-- 默认账号：admin / Admin@123，operator / Operator@123（bcrypt 10 轮）
INSERT INTO sys_user (username, password_hash, real_name, email, status) VALUES
  ('admin',    '$2b$10$Y5yyAGHsVnZpdKX4/bt1de7TAb/1M4qEAgw.f5VTIyo9.Qg3iU6ra', '系统管理员', 'admin@example.com', 1),
  ('operator', '$2b$10$2yZJsQreA4wxM.OsiKTs5.eTmqFuXFeq.U/.IZ3Z9mUbIlYBBAi9e', '检测操作员', 'operator@example.com', 1)
ON CONFLICT (username) DO NOTHING;

-- 用户角色
INSERT INTO sys_user_role (user_id, role_id)
SELECT u.id, r.id FROM sys_user u, sys_role r
WHERE u.username = 'admin' AND r.role_code = 'SUPER_ADMIN'
ON CONFLICT DO NOTHING;

INSERT INTO sys_user_role (user_id, role_id)
SELECT u.id, r.id FROM sys_user u, sys_role r
WHERE u.username = 'operator' AND r.role_code = 'OPERATOR'
ON CONFLICT DO NOTHING;

-- 权限
INSERT INTO sys_permission (perm_code, perm_name, perm_type, sort) VALUES
  ('dashboard:view',   '查看仪表盘',   'menu', 10),
  ('detection:create', '发起检测',     'api',  20),
  ('detection:view',   '查看检测记录', 'api',  30),
  ('fruit:manage',     '品种管理',     'api',  40),
  ('rule:manage',      '分级规则管理', 'api',  50),
  ('model:manage',     '模型管理',     'api',  60),
  ('user:manage',      '用户管理',     'api',  70),
  ('statistics:view',  '查看统计',     'api',  80)
ON CONFLICT (perm_code) DO NOTHING;

-- 水果类别
INSERT INTO fruit_category (category_code, category_name, sort) VALUES
  ('POME',    '仁果类', 10),
  ('CITRUS',  '柑橘类', 20),
  ('BERRY',   '浆果类', 30),
  ('DRUPE',   '核果类', 40),
  ('MELON',   '瓜果类', 50),
  ('TROPICAL','热带水果', 60)
ON CONFLICT (category_code) DO NOTHING;

-- 水果品种（默认与 COCO 可检测类别对齐，便于零训练冷启动）
INSERT INTO fruit_info (fruit_code, fruit_name, category_id, aliases, description)
SELECT 'APPLE', '苹果', c.id, '["apple","红苹果","青苹果"]'::jsonb, '苹果品质分级，按外观/尺寸/成熟度/缺陷加权打分'
FROM fruit_category c WHERE c.category_code = 'POME'
ON CONFLICT (fruit_code) DO NOTHING;

INSERT INTO fruit_info (fruit_code, fruit_name, category_id, aliases, description)
SELECT 'ORANGE', '橙子', c.id, '["orange","甜橙","脐橙"]'::jsonb, '橙子品质分级'
FROM fruit_category c WHERE c.category_code = 'CITRUS'
ON CONFLICT (fruit_code) DO NOTHING;

INSERT INTO fruit_info (fruit_code, fruit_name, category_id, aliases, description)
SELECT 'BANANA', '香蕉', c.id, '["banana"]'::jsonb, '香蕉成熟度与外观分级'
FROM fruit_category c WHERE c.category_code = 'BERRY'
ON CONFLICT (fruit_code) DO NOTHING;

INSERT INTO fruit_info (fruit_code, fruit_name, category_id, aliases, description)
SELECT 'PEAR', '梨', c.id, '["pear"]'::jsonb, '梨品质分级（需自训练模型支持识别）'
FROM fruit_category c WHERE c.category_code = 'POME'
ON CONFLICT (fruit_code) DO NOTHING;

-- 常规水果扩展品种（40 个，覆盖仁果/柑橘/浆果/核果/瓜果/热带六类）
INSERT INTO fruit_info (fruit_code, fruit_name, category_id, aliases, description)
SELECT v.code, v.name, c.id, v.aliases::jsonb, v.descr
FROM (VALUES
  ('HAWTHORN',     '山楂',   '["hawthorn","山里红"]',           '山楂品质分级',   'POME'),
  ('LOQUAT',       '枇杷',   '["loquat","芦橘"]',               '枇杷品质分级',   'POME'),
  ('TANGERINE',    '橘子',   '["tangerine","砂糖橘","蜜橘"]',   '橘子品质分级',   'CITRUS'),
  ('POMELO',       '柚子',   '["pomelo","文旦","沙田柚"]',      '柚子品质分级',   'CITRUS'),
  ('LEMON',        '柠檬',   '["lemon","黄柠檬"]',              '柠檬品质分级',   'CITRUS'),
  ('GRAPEFRUIT',   '葡萄柚', '["grapefruit","西柚"]',           '葡萄柚品质分级', 'CITRUS'),
  ('KUMQUAT',      '金桔',   '["kumquat","金橘"]',              '金桔品质分级',   'CITRUS'),
  ('GRAPE',        '葡萄',   '["grape","巨峰","提子"]',         '葡萄品质分级',   'BERRY'),
  ('STRAWBERRY',   '草莓',   '["strawberry","红颜"]',           '草莓品质分级',   'BERRY'),
  ('BLUEBERRY',    '蓝莓',   '["blueberry"]',                   '蓝莓品质分级',   'BERRY'),
  ('RASPBERRY',    '树莓',   '["raspberry","覆盆子"]',          '树莓品质分级',   'BERRY'),
  ('MULBERRY',     '桑葚',   '["mulberry","桑果"]',             '桑葚品质分级',   'BERRY'),
  ('KIWI',         '猕猴桃', '["kiwi","奇异果"]',               '猕猴桃品质分级', 'BERRY'),
  ('POMEGRANATE',  '石榴',   '["pomegranate","安石榴"]',        '石榴品质分级',   'BERRY'),
  ('WAXBERRY',     '杨梅',   '["waxberry","树梅"]',             '杨梅品质分级',   'BERRY'),
  ('FIG',          '无花果', '["fig","映日果"]',                '无花果品质分级', 'BERRY'),
  ('PERSIMMON',    '柿子',   '["persimmon","红柿"]',            '柿子品质分级',   'BERRY'),
  ('PEACH',        '桃',     '["peach","水蜜桃"]',              '桃品质分级',     'DRUPE'),
  ('NECTARINE',    '油桃',   '["nectarine","光桃"]',            '油桃品质分级',   'DRUPE'),
  ('PLUM',         '李子',   '["plum","布朗李"]',               '李子品质分级',   'DRUPE'),
  ('APRICOT',      '杏',     '["apricot","杏子"]',              '杏品质分级',     'DRUPE'),
  ('CHERRY',       '樱桃',   '["cherry","车厘子"]',             '樱桃品质分级',   'DRUPE'),
  ('JUJUBE',       '枣',     '["jujube","冬枣","鲜枣"]',        '枣品质分级',     'DRUPE'),
  ('WATERMELON',   '西瓜',   '["watermelon","无籽西瓜"]',       '西瓜品质分级',   'MELON'),
  ('MUSKMELON',    '甜瓜',   '["muskmelon","香瓜"]',            '甜瓜品质分级',   'MELON'),
  ('HAMI_MELON',   '哈密瓜', '["hami melon","网纹瓜"]',         '哈密瓜品质分级', 'MELON'),
  ('MANGO',        '芒果',   '["mango","台农芒"]',              '芒果品质分级',   'TROPICAL'),
  ('PINEAPPLE',    '菠萝',   '["pineapple","凤梨"]',            '菠萝品质分级',   'TROPICAL'),
  ('LYCHEE',       '荔枝',   '["lychee","妃子笑"]',             '荔枝品质分级',   'TROPICAL'),
  ('LONGAN',       '龙眼',   '["longan","桂圆"]',               '龙眼品质分级',   'TROPICAL'),
  ('DRAGON_FRUIT', '火龙果', '["dragon fruit","红心火龙果"]',   '火龙果品质分级', 'TROPICAL'),
  ('DURIAN',       '榴莲',   '["durian","金枕"]',               '榴莲品质分级',   'TROPICAL'),
  ('MANGOSTEEN',   '山竹',   '["mangosteen","莽吉柿"]',         '山竹品质分级',   'TROPICAL'),
  ('PAPAYA',       '木瓜',   '["papaya","番木瓜"]',             '木瓜品质分级',   'TROPICAL'),
  ('COCONUT',      '椰子',   '["coconut","椰青"]',              '椰子品质分级',   'TROPICAL'),
  ('PASSION_FRUIT','百香果', '["passion fruit","鸡蛋果"]',      '百香果品质分级', 'TROPICAL'),
  ('GUAVA',        '番石榴', '["guava","芭乐"]',                '番石榴品质分级', 'TROPICAL'),
  ('JACKFRUIT',    '菠萝蜜', '["jackfruit"]',                   '菠萝蜜品质分级', 'TROPICAL'),
  ('AVOCADO',      '牛油果', '["avocado","鳄梨"]',              '牛油果品质分级', 'TROPICAL'),
  ('STARFRUIT',    '杨桃',   '["starfruit","五敛子"]',          '杨桃品质分级',   'TROPICAL')
) AS v(code, name, aliases, descr, cat_code)
JOIN fruit_category c ON c.category_code = v.cat_code
ON CONFLICT (fruit_code) DO NOTHING;

-- 默认分级规则（每个品种一条，可分档：特级>=90 / 一级>=80 / 二级>=70 / 三级<70）
INSERT INTO fruit_grade_rule (fruit_id, rule_name, version, weights, thresholds, size_range, is_default)
SELECT f.id,
       f.fruit_name || '默认分级规则',
       'v1',
       '{"appearance":0.30,"size":0.25,"maturity":0.25,"defect":0.20}'::jsonb,
       '[{"grade":"特级","min_score":90},{"grade":"一级","min_score":80},{"grade":"二级","min_score":70},{"grade":"三级","min_score":0}]'::jsonb,
       '{"min":65,"max":95}'::jsonb,
       1
FROM fruit_info f
ON CONFLICT (fruit_id, version) DO NOTHING;

-- 默认模型记录（检测/分类/VLM 各一条，前端模型管理可见）
INSERT INTO ai_model (model_name, model_type, framework, version, file_path, backend, metrics, is_active, description)
SELECT 'YOLO11n-COCO', 'detection', 'pytorch', 'v1', './model_weights/yolo11n.pt', 'yolo',
       '{"note":"COCO 预训练，支持 apple/orange/banana，需按品种微调"}'::jsonb, 1,
       '目标检测主模型，未放置权重时自动回退 OpenCV'
WHERE NOT EXISTS (SELECT 1 FROM ai_model WHERE model_name = 'YOLO11n-COCO');

INSERT INTO ai_model (model_name, model_type, framework, version, file_path, backend, metrics, is_active, description)
SELECT 'OpenCV-Traditional', 'detection', 'opencv', 'v1', NULL, 'opencv',
       '{"note":"HSV 分割 + 轮廓几何，零训练可用"}'::jsonb, 0,
       '传统视觉检测降级方案'
WHERE NOT EXISTS (SELECT 1 FROM ai_model WHERE model_name = 'OpenCV-Traditional');

INSERT INTO ai_model (model_name, model_type, framework, version, file_path, backend, metrics, is_active, description)
SELECT 'Qwen3-VL-Plus', 'vlm', 'api', 'v1', NULL, 'vlm',
       '{"provider":"aliyun-bailian"}'::jsonb, 0,
       '阿里百炼多模态兜底（需配置 DASHSCOPE_API_KEY）'
WHERE NOT EXISTS (SELECT 1 FROM ai_model WHERE model_name = 'Qwen3-VL-Plus');

-- =====================================================================
-- 完成。校验：
--   SELECT table_name FROM information_schema.tables
--    WHERE table_schema='public' ORDER BY table_name;
-- =====================================================================