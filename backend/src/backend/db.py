"""数据库连接与会话管理。

优先连接 DATABASE_URL（默认 PostgreSQL）；连接失败且 ALLOW_SQLITE_FALLBACK=true 时
自动回退 SQLite，保证本地无 PG 环境也能直接启动（日志会明确告警）。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

from loguru import logger
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import settings


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_dir(url: str) -> None:
    if url.startswith("sqlite"):
        path = url.split("sqlite:///")[-1]
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)


def _create_pg_engine(url: str) -> Engine:
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        echo=settings.db_echo,
        connect_args={"connect_timeout": 3},
    )
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return engine


def _create_sqlite_engine(url: str) -> Engine:
    _ensure_sqlite_dir(url)
    return create_engine(
        url,
        echo=settings.db_echo,
        connect_args={"check_same_thread": False},
    )


def build_engine() -> tuple[Engine, str]:
    url = settings.database_url
    if url.startswith("sqlite"):
        return _create_sqlite_engine(url), url
    try:
        return _create_pg_engine(url), url
    except Exception as exc:  # 连接失败 / 驱动缺失
        if not settings.allow_sqlite_fallback:
            logger.error("数据库连接失败且未允许回退：{}", exc)
            raise
        fallback = settings.sqlite_fallback_url
        logger.warning(
            "PostgreSQL 连接失败（{}），已回退 SQLite：{}。"
            "建好库后修改 .env 的 DATABASE_URL 并重启即可切回。",
            str(exc)[:160],
            fallback,
        )
        return _create_sqlite_engine(fallback), fallback


engine, active_database_url = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_new_columns(db_session: Session) -> None:
    """轻量迁移：create_all 不会给已有表补列，这里手工追加新增字段。"""
    from sqlalchemy import BigInteger, DateTime, String, Text, inspect

    cols_to_add = {
        "detection_result": [
            ("reviewed_grade", String(8)),
            ("reviewed_fruit_name", String(50)),
            ("reviewed_fruit_code", String(32)),
            ("review_reason", Text()),
            ("reviewed_by", BigInteger()),
            ("reviewed_at", DateTime(timezone=True)),
        ],
    }
    inspector = inspect(engine)
    for table, cols in cols_to_add.items():
        if table not in inspector.get_table_names():
            continue
        existing = {c["name"] for c in inspector.get_columns(table)}
        for name, col_type in cols:
            if name in existing:
                continue
            col_sql = col_type.compile(dialect=engine.dialect)
            db_session.execute(text(f'ALTER TABLE {table} ADD COLUMN "{name}" {col_sql}'))
            logger.info("数据库迁移：detection_result 追加列 {}", name)
    db_session.commit()


def init_db() -> None:
    """建表（幂等）并写入默认种子数据。已有表不会重建。"""
    from backend import models  # noqa: F401  确保模型已注册

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        from backend.services.seed import seed_defaults

        seed_defaults(db)
        _migrate_new_columns(db)
    logger.info("数据库就绪：{}", active_database_url)


def db_info() -> dict:
    return {
        "url": active_database_url,
        "dialect": engine.dialect.name,
        "is_sqlite": engine.dialect.name == "sqlite",
        "cwd": os.getcwd(),
    }