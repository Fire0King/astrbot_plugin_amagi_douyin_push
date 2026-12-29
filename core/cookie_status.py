"""抖音 Cookie 有效期解析与到期提醒状态。

抖音 Web 登录态由 `sessionid` 决定；`sid_guard` 里带签发时间与有效期（秒），
到期后只能重新登录（没有 refresh token 这类无感续期）。这里只负责：
  - 从 Cookie 里解析出过期时间 / 剩余天数 / 登录态阶段；
  - 记住“同一份 Cookie 每个阈值已经提醒过”，避免重复轰炸。
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional


def parse_cookie_pairs(cookie: str) -> Dict[str, str]:
    """把 `k=v; k2=v2` 拆成字典（只做简单拆分，不校验值）。"""
    pairs: Dict[str, str] = {}
    for item in (cookie or "").split(";"):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        key = key.strip()
        if key:
            pairs[key] = value.strip()
    return pairs


def parse_sid_guard(cookie: str) -> Dict[str, int]:
    """解析 `sid_guard`。

    形如 `xxxx%7C<签发时间戳>%7C<有效期秒数>%7C...`。
    返回 {"issued_at", "duration_secs", "expires_at"}；解析不出时为 0。
    """
    pairs = parse_cookie_pairs(cookie)
    raw = urllib.parse.unquote(pairs.get("sid_guard", ""))
    parts = raw.split("|")
    issued_at = 0
    duration = 0
    if len(parts) >= 2 and parts[1].isdigit():
        issued_at = int(parts[1])
    if len(parts) >= 3 and parts[2].isdigit():
        duration = int(parts[2])
    expires_at = issued_at + duration if issued_at and duration else 0
    return {"issued_at": issued_at, "duration_secs": duration, "expires_at": expires_at}


def cookie_signature(cookie: str, status: Dict[str, Any]) -> str:
    """同一份 Cookie 的标识：优先用签发/过期时间，取不到时退回 Cookie 哈希。"""
    issued = int(status.get("issued_at") or 0)
    expires = int(status.get("expires_at") or 0)
    if issued or expires:
        return f"{issued}:{expires}"
    return hashlib.sha256((cookie or "").encode("utf-8")).hexdigest()[:16]


def build_cookie_status(cookie: str, login_required: bool = False,
                        now: Optional[float] = None) -> Dict[str, Any]:
    """汇总 Cookie 状态。

    stage:
      missing        没有 Cookie / 没有 sessionid
      expired        按 sid_guard 已过期
      login_required 接口明确提示未登录（可能还没到 60 天但已失效）
      warning        距过期不足 7 天
      ok             正常
    """
    now = time.time() if now is None else float(now)
    pairs = parse_cookie_pairs(cookie)
    has_cookie = bool((cookie or "").strip())
    has_sessionid = bool(pairs.get("sessionid"))
    guard = parse_sid_guard(cookie)
    expires_at = guard["expires_at"]
    days_left = ((expires_at - now) / 86400.0) if expires_at else None
    expired = bool(expires_at and now >= expires_at)

    if not has_cookie or not has_sessionid:
        stage = "missing"
    elif expired:
        stage = "expired"
    elif login_required:
        stage = "login_required"
    elif days_left is not None:
        stage = "warning" if days_left <= 7 else "ok"
    else:
        stage = "ok"

    return {
        "has_cookie": has_cookie,
        "has_sessionid": has_sessionid,
        "issued_at": guard["issued_at"],
        "duration_secs": guard["duration_secs"],
        "expires_at": expires_at,
        "days_left": round(days_left, 2) if days_left is not None else None,
        "expired": expired,
        "login_required": bool(login_required),
        "stage": stage,
    }


class ReminderStore:
    """到期提醒的持久化状态（同一份 Cookie 每个阈值只提醒一次）。"""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:  # noqa: BLE001
            pass

    # ---------------- 提醒目标 ----------------

    def remind_umo(self) -> str:
        """上次执行扫码登录的会话（用于没有订阅会话时兜底提醒）。"""
        return str(self.data.get("remind_umo") or "")

    def set_remind_umo(self, umo: str) -> None:
        umo = (umo or "").strip()
        if umo and umo != self.data.get("remind_umo"):
            self.data["remind_umo"] = umo
            self._save()

    # ---------------- 提醒阶段 ----------------

    def choose_stage(self, status: Dict[str, Any], cookie: str,
                     warn_days: int = 7) -> Optional[str]:
        """返回本次应提醒的阶段名；无需提醒返回 None。"""
        stage = str(status.get("stage") or "ok")
        sig = cookie_signature(cookie, status)
        if self.data.get("signature") != sig:
            # Cookie 已更换：视为一份新的 Cookie，提醒记录清零
            return self._first_stage(status, warn_days, set())
        notified = set(self.data.get("notified") or [])
        return self._first_stage(status, warn_days, notified)

    @staticmethod
    def _first_stage(status: Dict[str, Any], warn_days: int,
                     notified: set) -> Optional[str]:
        stage = status.get("stage")
        if stage in ("missing", "expired", "login_required"):
            return stage if stage not in notified else None
        days = status.get("days_left")
        if days is None:
            return None
        thresholds = sorted({1, 3, max(1, int(warn_days))})
        for threshold in thresholds:
            name = f"{threshold}d"
            if days <= threshold and name not in notified:
                return name
        return None

    def mark(self, status: Dict[str, Any], cookie: str, stage: str) -> None:
        """记录已提醒（发送成功后调用）。"""
        sig = cookie_signature(cookie, status)
        if self.data.get("signature") != sig:
            self.data["signature"] = sig
            self.data["notified"] = []
        notified = list(self.data.get("notified") or [])
        if stage not in notified:
            notified.append(stage)
        self.data["notified"] = notified
        self.data["last_notified_at"] = int(time.time())
        self.data["last_stage"] = stage
        self._save()
