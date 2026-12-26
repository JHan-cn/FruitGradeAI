"""分级规则接口：规则查询/维护与手动试算。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import FruitGradeRule, FruitInfo, User
from backend.schemas import RuleEvaluateRequest, RuleOut, RuleUpsert
from backend.security import get_current_user, require_roles
from shared.exceptions import BizError, NotFoundError
from shared.schemas import ok

router = APIRouter(prefix="/grading", tags=["分级规则"])


def _rule_dict(db: Session, rule: FruitGradeRule) -> dict:
    item = RuleOut.model_validate(rule).model_dump()
    fruit = db.get(FruitInfo, rule.fruit_id)
    item["fruit_code"] = fruit.fruit_code if fruit else None
    item["fruit_name"] = fruit.fruit_name if fruit else None
    return item


@router.get("/rules", summary="规则列表")
def list_rules(
    fruit_id: int | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = select(FruitGradeRule)
    if fruit_id:
        stmt = stmt.where(FruitGradeRule.fruit_id == fruit_id)
    rows = db.scalars(stmt.order_by(FruitGradeRule.fruit_id, FruitGradeRule.version)).all()
    return ok([_rule_dict(db, r) for r in rows])


@router.post("/rules", summary="新增/覆盖规则（按品种+版本唯一）")
def upsert_rule(
    payload: RuleUpsert,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    if db.get(FruitInfo, payload.fruit_id) is None:
        raise NotFoundError("品种不存在")
    weight_sum = sum(float(v) for v in payload.weights.values())
    if abs(weight_sum - 1.0) > 0.001:
        raise BizError(f"权重之和必须为 1，当前为 {weight_sum:.3f}")

    rule = db.scalar(
        select(FruitGradeRule).where(
            FruitGradeRule.fruit_id == payload.fruit_id, FruitGradeRule.version == payload.version
        )
    )
    if rule is None:
        rule = FruitGradeRule(fruit_id=payload.fruit_id, version=payload.version)
        db.add(rule)
    rule.rule_name = payload.rule_name
    rule.weights = payload.weights
    rule.thresholds = payload.thresholds
    rule.size_range = payload.size_range
    rule.is_default = payload.is_default
    if payload.is_default:
        db.query(FruitGradeRule).filter(
            FruitGradeRule.fruit_id == payload.fruit_id, FruitGradeRule.id != rule.id
        ).update({"is_default": 0})
    db.commit()
    db.refresh(rule)
    return ok(_rule_dict(db, rule), "规则已保存")


@router.put("/rules/{rule_id}", summary="更新规则")
def update_rule(
    rule_id: int,
    payload: RuleUpsert,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    rule = db.get(FruitGradeRule, rule_id)
    if rule is None:
        raise NotFoundError("规则不存在")
    weight_sum = sum(float(v) for v in payload.weights.values())
    if abs(weight_sum - 1.0) > 0.001:
        raise BizError(f"权重之和必须为 1，当前为 {weight_sum:.3f}")
    rule.rule_name = payload.rule_name
    rule.weights = payload.weights
    rule.thresholds = payload.thresholds
    rule.size_range = payload.size_range
    rule.is_default = payload.is_default
    db.commit()
    return ok(_rule_dict(db, rule), "更新成功")


@router.delete("/rules/{rule_id}", summary="删除规则")
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    rule = db.get(FruitGradeRule, rule_id)
    if rule is None:
        raise NotFoundError("规则不存在")
    db.delete(rule)
    db.commit()
    return ok(None, "已删除")


@router.post("/evaluate", summary="按给定特征试算等级（用于调阈值）")
def evaluate(payload: RuleEvaluateRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from ai_engine import DefectInfo, FruitFeatures, GradingEngine, GradeRule

    rule_config = None
    if payload.rule_id:
        rule = db.get(FruitGradeRule, payload.rule_id)
        if rule is None:
            raise NotFoundError("规则不存在")
        rule_config = {
            "name": rule.rule_name,
            "version": rule.version,
            "weights": rule.weights,
            "thresholds": rule.thresholds,
            "size_range": rule.size_range,
        }

    features = FruitFeatures(
        color_uniformity=payload.color_uniformity,
        roundness=payload.roundness,
        aspect_ratio=payload.aspect_ratio,
        area_px=payload.area_px,
        estimated_diameter_mm=payload.estimated_diameter_mm,
        maturity_score=payload.maturity_score,
    )
    defect = DefectInfo(
        defect_ratio=payload.defect_ratio,
        defect_score=max(0.0, 100.0 - payload.defect_ratio * 400.0),
    )
    result = GradingEngine().evaluate(
        features,
        defect,
        GradeRule.from_config(rule_config or {}),
        image_area_px=payload.image_area_px,
    )
    return ok(result.to_dict(), "试算完成")