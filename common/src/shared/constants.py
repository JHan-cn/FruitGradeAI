"""共享常量：分级权重、等级阈值、上传约束、默认品种。"""

# 分级加权评分：S = W1*外观 + W2*尺寸 + W3*成熟度 + W4*缺陷（文档 4.4 示例权重）
DEFAULT_GRADING_WEIGHTS: dict[str, float] = {
    "appearance": 0.30,
    "size": 0.25,
    "maturity": 0.25,
    "defect": 0.20,
}

# 综合得分分档（文档 4.4 示例）
DEFAULT_GRADE_THRESHOLDS: list[dict] = [
    {"grade": "特级", "min_score": 90.0},
    {"grade": "一级", "min_score": 80.0},
    {"grade": "二级", "min_score": 70.0},
    {"grade": "三级", "min_score": 0.0},
]

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE_MB = 10
MAX_IMAGE_SIDE = 1600  # 推理前长边压缩上限

# 默认水果品种（与 COCO 可检测类别对齐，便于零训练冷启动）
DEFAULT_FRUITS = [
    {
        "fruit_code": "APPLE",
        "fruit_name": "苹果",
        "category": "仁果类",
        "aliases": ["apple", "红苹果", "青苹果"],
        "description": "苹果品质分级，示例权重与阈值见分级规则。",
    },
    {
        "fruit_code": "ORANGE",
        "fruit_name": "橙子",
        "category": "柑橘类",
        "aliases": ["orange", "甜橙", "脐橙"],
        "description": "橙子品质分级。",
    },
    {
        "fruit_code": "BANANA",
        "fruit_name": "香蕉",
        "category": "浆果类",
        "aliases": ["banana"],
        "description": "香蕉成熟度与外观分级。",
    },
    {
        "fruit_code": "PEAR",
        "fruit_name": "梨",
        "category": "仁果类",
        "aliases": ["pear"],
        "description": "梨品质分级（需自训练模型支持）。",
    },
    # —— 常规水果扩展品种（与库中数据、sql/schema.sql 保持一致）——
    # 仁果类
    {"fruit_code": "HAWTHORN", "fruit_name": "山楂", "category": "仁果类", "aliases": ["hawthorn", "山里红"], "description": "山楂品质分级"},
    {"fruit_code": "LOQUAT", "fruit_name": "枇杷", "category": "仁果类", "aliases": ["loquat", "芦橘"], "description": "枇杷品质分级"},
    # 柑橘类
    {"fruit_code": "TANGERINE", "fruit_name": "橘子", "category": "柑橘类", "aliases": ["tangerine", "砂糖橘", "蜜橘"], "description": "橘子品质分级"},
    {"fruit_code": "POMELO", "fruit_name": "柚子", "category": "柑橘类", "aliases": ["pomelo", "文旦", "沙田柚"], "description": "柚子品质分级"},
    {"fruit_code": "LEMON", "fruit_name": "柠檬", "category": "柑橘类", "aliases": ["lemon", "黄柠檬"], "description": "柠檬品质分级"},
    {"fruit_code": "GRAPEFRUIT", "fruit_name": "葡萄柚", "category": "柑橘类", "aliases": ["grapefruit", "西柚"], "description": "葡萄柚品质分级"},
    {"fruit_code": "KUMQUAT", "fruit_name": "金桔", "category": "柑橘类", "aliases": ["kumquat", "金橘"], "description": "金桔品质分级"},
    # 浆果类
    {"fruit_code": "GRAPE", "fruit_name": "葡萄", "category": "浆果类", "aliases": ["grape", "巨峰", "提子"], "description": "葡萄品质分级"},
    {"fruit_code": "STRAWBERRY", "fruit_name": "草莓", "category": "浆果类", "aliases": ["strawberry", "红颜"], "description": "草莓品质分级"},
    {"fruit_code": "BLUEBERRY", "fruit_name": "蓝莓", "category": "浆果类", "aliases": ["blueberry"], "description": "蓝莓品质分级"},
    {"fruit_code": "RASPBERRY", "fruit_name": "树莓", "category": "浆果类", "aliases": ["raspberry", "覆盆子"], "description": "树莓品质分级"},
    {"fruit_code": "MULBERRY", "fruit_name": "桑葚", "category": "浆果类", "aliases": ["mulberry", "桑果"], "description": "桑葚品质分级"},
    {"fruit_code": "KIWI", "fruit_name": "猕猴桃", "category": "浆果类", "aliases": ["kiwi", "奇异果"], "description": "猕猴桃品质分级"},
    {"fruit_code": "POMEGRANATE", "fruit_name": "石榴", "category": "浆果类", "aliases": ["pomegranate", "安石榴"], "description": "石榴品质分级"},
    {"fruit_code": "WAXBERRY", "fruit_name": "杨梅", "category": "浆果类", "aliases": ["waxberry", "树梅"], "description": "杨梅品质分级"},
    {"fruit_code": "FIG", "fruit_name": "无花果", "category": "浆果类", "aliases": ["fig", "映日果"], "description": "无花果品质分级"},
    {"fruit_code": "PERSIMMON", "fruit_name": "柿子", "category": "浆果类", "aliases": ["persimmon", "红柿"], "description": "柿子品质分级"},
    # 核果类
    {"fruit_code": "PEACH", "fruit_name": "桃", "category": "核果类", "aliases": ["peach", "水蜜桃"], "description": "桃品质分级"},
    {"fruit_code": "NECTARINE", "fruit_name": "油桃", "category": "核果类", "aliases": ["nectarine", "光桃"], "description": "油桃品质分级"},
    {"fruit_code": "PLUM", "fruit_name": "李子", "category": "核果类", "aliases": ["plum", "布朗李"], "description": "李子品质分级"},
    {"fruit_code": "APRICOT", "fruit_name": "杏", "category": "核果类", "aliases": ["apricot", "杏子"], "description": "杏品质分级"},
    {"fruit_code": "CHERRY", "fruit_name": "樱桃", "category": "核果类", "aliases": ["cherry", "车厘子"], "description": "樱桃品质分级"},
    {"fruit_code": "JUJUBE", "fruit_name": "枣", "category": "核果类", "aliases": ["jujube", "冬枣", "鲜枣"], "description": "枣品质分级"},
    # 瓜果类
    {"fruit_code": "WATERMELON", "fruit_name": "西瓜", "category": "瓜果类", "aliases": ["watermelon", "无籽西瓜"], "description": "西瓜品质分级"},
    {"fruit_code": "MUSKMELON", "fruit_name": "甜瓜", "category": "瓜果类", "aliases": ["muskmelon", "香瓜"], "description": "甜瓜品质分级"},
    {"fruit_code": "HAMI_MELON", "fruit_name": "哈密瓜", "category": "瓜果类", "aliases": ["hami melon", "网纹瓜"], "description": "哈密瓜品质分级"},
    # 热带水果
    {"fruit_code": "MANGO", "fruit_name": "芒果", "category": "热带水果", "aliases": ["mango", "台农芒"], "description": "芒果品质分级"},
    {"fruit_code": "PINEAPPLE", "fruit_name": "菠萝", "category": "热带水果", "aliases": ["pineapple", "凤梨"], "description": "菠萝品质分级"},
    {"fruit_code": "LYCHEE", "fruit_name": "荔枝", "category": "热带水果", "aliases": ["lychee", "妃子笑"], "description": "荔枝品质分级"},
    {"fruit_code": "LONGAN", "fruit_name": "龙眼", "category": "热带水果", "aliases": ["longan", "桂圆"], "description": "龙眼品质分级"},
    {"fruit_code": "DRAGON_FRUIT", "fruit_name": "火龙果", "category": "热带水果", "aliases": ["dragon fruit", "红心火龙果"], "description": "火龙果品质分级"},
    {"fruit_code": "DURIAN", "fruit_name": "榴莲", "category": "热带水果", "aliases": ["durian", "金枕"], "description": "榴莲品质分级"},
    {"fruit_code": "MANGOSTEEN", "fruit_name": "山竹", "category": "热带水果", "aliases": ["mangosteen", "莽吉柿"], "description": "山竹品质分级"},
    {"fruit_code": "PAPAYA", "fruit_name": "木瓜", "category": "热带水果", "aliases": ["papaya", "番木瓜"], "description": "木瓜品质分级"},
    {"fruit_code": "COCONUT", "fruit_name": "椰子", "category": "热带水果", "aliases": ["coconut", "椰青"], "description": "椰子品质分级"},
    {"fruit_code": "PASSION_FRUIT", "fruit_name": "百香果", "category": "热带水果", "aliases": ["passion fruit", "鸡蛋果"], "description": "百香果品质分级"},
    {"fruit_code": "GUAVA", "fruit_name": "番石榴", "category": "热带水果", "aliases": ["guava", "芭乐"], "description": "番石榴品质分级"},
    {"fruit_code": "JACKFRUIT", "fruit_name": "菠萝蜜", "category": "热带水果", "aliases": ["jackfruit"], "description": "菠萝蜜品质分级"},
    {"fruit_code": "AVOCADO", "fruit_name": "牛油果", "category": "热带水果", "aliases": ["avocado", "鳄梨"], "description": "牛油果品质分级"},
    {"fruit_code": "STARFRUIT", "fruit_name": "杨桃", "category": "热带水果", "aliases": ["starfruit", "五敛子"], "description": "杨桃品质分级"},
]

DEFAULT_CATEGORIES = ["仁果类", "柑橘类", "浆果类", "核果类", "瓜果类", "热带水果"]

# 成熟度判定色相区间（OpenCV H 通道 0-179），针对红/橙色系水果
MATURITY_HUE_BANDS = {
    "unripe": (35, 85),    # 偏绿
    "ripe": (0, 25),       # 红/橙
    "overripe": (150, 179) # 偏紫/暗红
}