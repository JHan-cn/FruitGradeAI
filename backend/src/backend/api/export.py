"""历史数据导出：按时间区间、品种、等级、操作员筛选后导出 CSV / XLSX。

复核口径与其他统计一致：有复核值的取复核值（reviewed_* 优先）。
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.statistics import build_scope_conditions
from backend.db import get_db
from backend.models import DetectionResult, DetectionTask, FruitGradeRule, ImageRecord, User
from backend.security import require_permission
from shared.exceptions import ValidationError

router = APIRouter(prefix="/export", tags=["数据导出"])

_HEADERS = [
    "任务号",
    "目标序号",
    "图片名",
    "操作员",
    "检测时间",
    "推理后端",
    "品种编码",
    "品种名称",
    "复核后品种编码",
    "复核后品种名称",
    "机器等级",
    "复核后等级",
    "综合得分",
    "置信度",
    "边界框",
    "缺陷占比",
    "规则名称",
    "规则版本",
    "是否已复核",
    "复核人",
    "复核时间",
    "复核原因",
]


def _query_rows(db: Session, cond_t: list, cond_r: list) -> list[tuple]:
    stmt = (
        select(
            DetectionTask.task_no,
            DetectionResult.fruit_index,
            ImageRecord.original_name,
            DetectionTask.user_id,
            User.username,
            User.real_name,
            DetectionResult.created_at,
            DetectionTask.detector,
            DetectionResult.fruit_code,
            DetectionResult.fruit_name,
            DetectionResult.reviewed_fruit_code,
            DetectionResult.reviewed_fruit_name,
            DetectionResult.grade,
            DetectionResult.reviewed_grade,
            DetectionResult.score,
            DetectionResult.confidence,
            DetectionResult.bbox,
            DetectionResult.defect_info,
            FruitGradeRule.rule_name,
            FruitGradeRule.version,
            DetectionResult.reviewed_at,
            DetectionResult.reviewed_by,
            DetectionResult.review_reason,
        )
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .join(ImageRecord, ImageRecord.id == DetectionTask.image_id, isouter=True)
        .join(User, User.id == DetectionTask.user_id, isouter=True)
        .join(FruitGradeRule, DetectionResult.rule_id == FruitGradeRule.id, isouter=True)
        .where(*cond_t, *cond_r)
        .order_by(DetectionResult.created_at.desc(), DetectionResult.id.desc())
    )
    return db.execute(stmt).all()


def _row_values(row) -> list:
    now_ts = datetime.now()
    reviewed = "是" if row[20] else "否"
    bbox = ",".join(str(v) for v in (row[16] or [])) if row[16] else ""
    defect = row[17] or {}
    defect_ratio = defect.get("ratio")
    if defect_ratio is not None:
        defect_ratio = round(float(defect_ratio), 4)
    return [
        row[0] or "",
        row[1],
        row[2] or "",
        row[4] or (row[3] or ""),
        row[6].replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S") if row[6] else "",
        row[7] or "",
        row[8] or "",
        row[9] or "",
        row[10] or "",
        row[11] or "",
        row[12] or "",
        row[13] or "",
        float(row[14]) if row[14] is not None else "",
        float(row[15]) if row[15] is not None else "",
        bbox,
        defect_ratio if defect_ratio is not None else "",
        row[18] or "",
        row[19] or "",
        reviewed,
        row[21] or "",
        row[20].replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S") if row[20] else "",
        row[22] or "",
    ]


def _to_csv(rows) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_HEADERS)
    for row in rows:
        writer.writerow(_row_values(row))
    # utf-8-sig 便于 Excel 直接打开中文不乱码
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _to_xlsx(rows) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # 未安装 openpyxl 时退回 CSV
        raise ValidationError("服务端未安装 openpyxl，请改用 CSV 格式或联系管理员安装依赖") from exc

    wb = Workbook()
    ws = wb.active
    ws.title = "检测结果"
    ws.append(_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(_row_values(row))
    for idx in range(1, len(_HEADERS) + 1):
        ws.column_dimensions[get_column_letter(idx)].width = 16
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@router.get("/results", summary="导出检测结果明细（CSV/XLSX）")
def export_results(
    format: str = Query("csv", pattern="^(csv|xlsx)$", description="导出格式"),
    start_date: date | None = Query(None, description="开始日期"),
    end_date: date | None = Query(None, description="结束日期"),
    fruit_id: int | None = Query(None, description="品种ID"),
    fruit_name: str | None = Query(None, description="品种名称（与 fruit_id 二选一）"),
    grade: str | None = Query(None, description="等级（复核值优先）"),
    user_id: int | None = Query(None, description="操作员ID"),
    rule_version: str | None = Query(None, description="规则版本"),
    reviewed: int | None = Query(None, ge=0, le=1, description="0=未复核 1=已复核"),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("detection:view", "statistics:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, user_id, fruit_id, fruit_name, grade, rule_version
    )
    if reviewed == 1:
        cond_r.append(DetectionResult.reviewed_at.is_not(None))
    elif reviewed == 0:
        cond_r.append(DetectionResult.reviewed_at.is_(None))
    rows = _query_rows(db, cond_t, cond_r)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if format == "xlsx":
        body = _to_xlsx(rows)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    else:
        body = _to_csv(rows)
        media = "text/csv"
        ext = "csv"
    from fastapi.responses import Response

    return Response(
        content=body,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="detection_export_{stamp}.{ext}"'
        },
    )