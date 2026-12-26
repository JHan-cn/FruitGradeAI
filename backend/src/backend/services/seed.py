"""默认种子数据：角色、默认账号、权限、类别、品种、分级规则、模型记录。

与 sql/schema.sql 的初始化数据一致；已在库中存在的记录不会重复插入。
"""

from __future__ import annotations

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    AiModel,
    FruitCategory,
    FruitGradeRule,
    FruitInfo,
    Permission,
    Role,
    User,
    UserRole,
)
from backend.security import hash_password
from shared.constants import DEFAULT_FRUITS, DEFAULT_GRADE_THRESHOLDS, DEFAULT_GRADING_WEIGHTS

ROLES = [
    ("SUPER_ADMIN", "超级管理员", "拥有全部权限"),
    ("ADMIN", "系统管理员", "用户/品种/模型/规则管理"),
    ("OPERATOR", "检测操作员", "上传图片、发起检测"),
    ("ANALYST", "数据分析员", "查看统计与导出报表"),
]

PERMISSIONS = [
    ("dashboard:view", "查看仪表盘", "menu", 10),
    ("detection:create", "发起检测", "api", 20),
    ("detection:view", "查看检测记录", "api", 30),
    ("fruit:manage", "品种管理", "api", 40),
    ("rule:manage", "分级规则管理", "api", 50),
    ("model:manage", "模型管理", "api", 60),
    ("user:manage", "用户管理", "api", 70),
    ("statistics:view", "查看统计", "api", 80),
]

CATEGORIES = [
    ("POME", "仁果类", 10),
    ("CITRUS", "柑橘类", 20),
    ("BERRY", "浆果类", 30),
    ("DRUPE", "核果类", 40),
    ("MELON", "瓜果类", 50),
    ("TROPICAL", "热带水果", 60),
]


def seed_defaults(db: Session) -> None:
    changed = False

    # 角色
    for code, name, desc in ROLES:
        if not db.scalar(select(Role).where(Role.role_code == code)):
            db.add(Role(role_code=code, role_name=name, description=desc))
            changed = True
    db.flush()

    # 默认账号
    if not db.scalar(select(User).where(User.username == "admin")):
        db.add(
            User(
                username="admin",
                password_hash=hash_password("Admin@123"),
                real_name="系统管理员",
                email="admin@example.com",
            )
        )
        changed = True
    if not db.scalar(select(User).where(User.username == "operator")):
        db.add(
            User(
                username="operator",
                password_hash=hash_password("Operator@123"),
                real_name="检测操作员",
                email="operator@example.com",
            )
        )
        changed = True
    db.flush()

    # 用户角色
    def bind(username: str, role_code: str) -> None:
        user = db.scalar(select(User).where(User.username == username))
        role = db.scalar(select(Role).where(Role.role_code == role_code))
        if user and role and not db.scalar(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
        ):
            db.add(UserRole(user_id=user.id, role_id=role.id))

    bind("admin", "SUPER_ADMIN")
    bind("operator", "OPERATOR")

    # 权限
    for code, name, perm_type, sort in PERMISSIONS:
        if not db.scalar(select(Permission).where(Permission.perm_code == code)):
            db.add(Permission(perm_code=code, perm_name=name, perm_type=perm_type, sort=sort))
            changed = True

    # 类别
    for code, name, sort in CATEGORIES:
        if not db.scalar(select(FruitCategory).where(FruitCategory.category_code == code)):
            db.add(FruitCategory(category_code=code, category_name=name, sort=sort))
            changed = True
    db.flush()

    # 品种
    category_map = {c.category_code: c.id for c in db.scalars(select(FruitCategory)).all()}
    code_to_category = {
        "APPLE": "POME",
        "ORANGE": "CITRUS",
        "BANANA": "BERRY",
        "PEAR": "POME",
        # 常规水果扩展品种
        "HAWTHORN": "POME",
        "LOQUAT": "POME",
        "TANGERINE": "CITRUS",
        "POMELO": "CITRUS",
        "LEMON": "CITRUS",
        "GRAPEFRUIT": "CITRUS",
        "KUMQUAT": "CITRUS",
        "GRAPE": "BERRY",
        "STRAWBERRY": "BERRY",
        "BLUEBERRY": "BERRY",
        "RASPBERRY": "BERRY",
        "MULBERRY": "BERRY",
        "KIWI": "BERRY",
        "POMEGRANATE": "BERRY",
        "WAXBERRY": "BERRY",
        "FIG": "BERRY",
        "PERSIMMON": "BERRY",
        "PEACH": "DRUPE",
        "NECTARINE": "DRUPE",
        "PLUM": "DRUPE",
        "APRICOT": "DRUPE",
        "CHERRY": "DRUPE",
        "JUJUBE": "DRUPE",
        "WATERMELON": "MELON",
        "MUSKMELON": "MELON",
        "HAMI_MELON": "MELON",
        "MANGO": "TROPICAL",
        "PINEAPPLE": "TROPICAL",
        "LYCHEE": "TROPICAL",
        "LONGAN": "TROPICAL",
        "DRAGON_FRUIT": "TROPICAL",
        "DURIAN": "TROPICAL",
        "MANGOSTEEN": "TROPICAL",
        "PAPAYA": "TROPICAL",
        "COCONUT": "TROPICAL",
        "PASSION_FRUIT": "TROPICAL",
        "GUAVA": "TROPICAL",
        "JACKFRUIT": "TROPICAL",
        "AVOCADO": "TROPICAL",
        "STARFRUIT": "TROPICAL",
    }
    for item in DEFAULT_FRUITS:
        fruit = db.scalar(select(FruitInfo).where(FruitInfo.fruit_code == item["fruit_code"]))
        if fruit is None:
            db.add(
                FruitInfo(
                    fruit_code=item["fruit_code"],
                    fruit_name=item["fruit_name"],
                    category_id=category_map.get(code_to_category.get(item["fruit_code"], "")),
                    aliases=item.get("aliases", []),
                    description=item.get("description"),
                )
            )
            changed = True
    db.flush()

    # 默认分级规则
    fruits = db.scalars(select(FruitInfo)).all()
    for fruit in fruits:
        exists = db.scalar(
            select(FruitGradeRule).where(
                FruitGradeRule.fruit_id == fruit.id, FruitGradeRule.version == "v1"
            )
        )
        if exists is None:
            db.add(
                FruitGradeRule(
                    fruit_id=fruit.id,
                    rule_name=f"{fruit.fruit_name}默认分级规则",
                    version="v1",
                    weights=dict(DEFAULT_GRADING_WEIGHTS),
                    thresholds=[dict(t) for t in DEFAULT_GRADE_THRESHOLDS],
                    size_range={"min": 65, "max": 95},
                    is_default=1,
                )
            )
            changed = True

    # 模型记录
    default_models = [
        {
            "model_name": "YOLO11n-COCO",
            "model_type": "detection",
            "framework": "pytorch",
            "file_path": "./model_weights/yolo11n.pt",
            "backend": "yolo",
            "is_active": 1,
            "metrics": {"note": "COCO 预训练，支持 apple/orange/banana，需按品种微调"},
            "description": "目标检测主模型，未放置权重时自动回退 OpenCV",
        },
        {
            "model_name": "OpenCV-Traditional",
            "model_type": "detection",
            "framework": "opencv",
            "backend": "opencv",
            "is_active": 0,
            "metrics": {"note": "HSV 分割 + 轮廓几何，零训练可用"},
            "description": "传统视觉检测降级方案",
        },
        {
            "model_name": "Qwen3-VL-Plus",
            "model_type": "vlm",
            "framework": "api",
            "backend": "vlm",
            "is_active": 0,
            "metrics": {"provider": "aliyun-bailian"},
            "description": "阿里百炼多模态兜底（需配置 DASHSCOPE_API_KEY）",
        },
    ]
    for item in default_models:
        if not db.scalar(select(AiModel).where(AiModel.model_name == item["model_name"])):
            db.add(AiModel(**item))
            changed = True

    if changed:
        db.commit()
        logger.info("已写入默认种子数据（角色/账号/权限/品种/规则/模型）")