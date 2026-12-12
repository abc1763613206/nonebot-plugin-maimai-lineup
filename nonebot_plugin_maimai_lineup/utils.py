# utils.py - 工具函数

import collections
import datetime
import hashlib
import time
from typing import Deque, Optional, Tuple

import pytz

from .common import PLUGIN_TZ, plugin_config
from .models import BanModel

_user_rate_map: dict[str, Deque[float]] = {}
_ban_notify_map: dict[str, Deque[float]] = {}


def short_hash(s: str, size: int = 10) -> str:
    """生成短哈希"""
    return hashlib.md5(s.encode()).hexdigest()[:size]


def to_local_dt(dt: datetime.datetime) -> datetime.datetime:
    """将时间转换为插件配置时区（naive datetime 默认按 UTC 处理）"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=pytz.UTC)
    return dt.astimezone(PLUGIN_TZ)


def format_local_dt(dt: Optional[datetime.datetime]) -> str:
    """格式化本地时间为 YYYY-MM-DD HH:MM:SS"""
    if not dt:
        return "未知时间"
    return to_local_dt(dt).strftime("%Y-%m-%d %H:%M:%S")


def check_rate_limit(uid: str) -> bool:
    """
    对单个用户在配置时间窗口内限制最大操作次数。
    返回 True 表示未超限，False 表示超限。
    """
    limit = plugin_config.maimai_lineup_rate_limit_count
    window = plugin_config.maimai_lineup_rate_limit_window
    if limit <= 0 or window <= 0:
        return True

    now = time.time()
    dq = _user_rate_map.setdefault(uid, collections.deque())
    # 清理过期记录
    while dq and now - dq[0] > window:
        dq.popleft()
    if len(dq) >= limit:
        return False
    dq.append(now)
    return True


def check_ban_notify_limit(uid: str) -> bool:
    """
    对单个用户在配置时间窗口内限制封禁提示次数。
    返回 True 表示可以提示，False 表示超限不再提示。
    """
    limit = plugin_config.maimai_lineup_ban_notify_limit
    window = plugin_config.maimai_lineup_ban_notify_window
    if limit <= 0 or window <= 0:
        return False

    now = time.time()
    dq = _ban_notify_map.setdefault(uid, collections.deque())
    # 清理过期记录
    while dq and now - dq[0] > window:
        dq.popleft()
    if len(dq) >= limit:
        return False
    dq.append(now)
    return True


def check_user_ban_status(uid: str, scope: str) -> Tuple[bool, str]:
    """检查用户封禁状态"""
    ban_info = BanModel.check_ban_status(uid, scope)

    if ban_info:
        tm_from_string = format_local_dt(ban_info.get("issued_at"))
        tm_to_string = format_local_dt(ban_info.get("expire_at"))

        by = ban_info.get("by", "未知")
        if by == "system":
            by = "系统封禁"
        reason = ban_info.get("reason", "未提供")

        ban_type = "全局封禁" if ban_info.get("scope") == "all" else "群组内封禁"
        tz_name = plugin_config.maimai_lineup_timezone

        ret_msg = (
            f"封禁类型：{ban_type}\n"
            f"签发人：{by}\n"
            f"生效时间：{tm_from_string} ~ {tm_to_string} ({tz_name})\n"
            f"封禁理由：{reason}"
        )
        return True, ret_msg

    return False, "未查询到封禁状态"
