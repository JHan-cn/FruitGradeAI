"""接口冒烟测试：健康检查 -> 登录 -> 一键检测 -> 统计。

用法（服务已启动）：
    ./.venv/Scripts/python.exe scripts/smoke_test.py [http://127.0.0.1:8000]
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "data" / "test_fruit.jpg"


def main() -> int:
    ok_all = True
    with httpx.Client(base_url=BASE, timeout=120) as client:
        health = client.get("/api/v1/health")
        data = health.json()
        print(f"[health] {health.status_code} status={data.get('status')} "
              f"db={data.get('database', {}).get('dialect')} detector={data.get('detector', {}).get('backend')}")
        ok_all &= health.status_code == 200

        login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "Admin@123"})
        print(f"[login] {login.status_code} {login.json().get('message')}")
        if login.status_code != 200:
            print(login.text[:500])
            return 1
        token = login.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        roles = login.json()["data"].get("roles")
        print(f"[roles] {roles}")

        me = client.get("/api/v1/auth/me", headers=headers)
        print(f"[me] {me.status_code} {me.json().get('data', {}).get('user', {}).get('username')}")
        ok_all &= me.status_code == 200

        if IMAGE.exists():
            with IMAGE.open("rb") as fh:
                resp = client.post(
                    "/api/v1/detection/quick-detect",
                    files={"file": ("test_fruit.jpg", fh, "image/jpeg")},
                    data={"source": "camera"},
                    headers=headers,
                )
            payload = resp.json()
            print(f"[quick-detect] {resp.status_code} {payload.get('message')}")
            task = payload.get("data") or {}
            print(f"  task={task.get('task_no')} status={task.get('status')} "
                  f"count={len(task.get('results') or [])}")
            for item in (task.get("results") or [])[:5]:
                print(f"  - {item.get('fruit_name')} {item.get('grade')} "
                      f"score={item.get('score')} conf={item.get('confidence')} bbox={item.get('bbox')}")
            ok_all &= resp.status_code == 200 and task.get("status") == "SUCCESS"
        else:
            print("[quick-detect] 跳过：缺少 data/test_fruit.jpg")

        for path in ("/api/v1/fruits", "/api/v1/grading/rules", "/api/v1/models", "/api/v1/statistics/overview"):
            resp = client.get(path, headers=headers)
            count = ""
            body = resp.json().get("data")
            if isinstance(body, dict) and "items" in body:
                count = f"items={len(body['items'])} total={body['total']}"
            elif isinstance(body, list):
                count = f"len={len(body)}"
            elif isinstance(body, dict):
                count = f"keys={list(body)[:4]}"
            print(f"[GET {path}] {resp.status_code} {count}")
            ok_all &= resp.status_code == 200

    print("\nRESULT:", "PASS" if ok_all else "FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())