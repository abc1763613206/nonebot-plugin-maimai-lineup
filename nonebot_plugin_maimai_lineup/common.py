# common.py - 共享变量、配置与公共辅助函数

import random
from typing import List, Optional, Union

import pytz
from nonebot import CommandGroup, MatcherGroup, get_driver, get_plugin_config, require
from nonebot.adapters.onebot.v11 import GroupMessageEvent

from .config import Config

# 插件配置
plugin_config = get_plugin_config(Config)

# 版本与时区常量
PLUGIN_VERSION = "3.1.2"
BaseVersion = f"v{PLUGIN_VERSION}"
PLUGIN_TZ = pytz.timezone(plugin_config.maimai_lineup_timezone)


def get_hint_pool() -> List[str]:
    """根据配置构建行末提示池，为空时不显示提示行"""
    if plugin_config.maimai_lineup_custom_hints:
        return list(plugin_config.maimai_lineup_custom_hints)

    pool: List[str] = []
    if plugin_config.maimai_lineup_help_link:
        pool.append(f"查看插件使用帮助：{plugin_config.maimai_lineup_help_link}")
    if plugin_config.maimai_lineup_feed_link:
        pool.append(f"欢迎支持插件维护：{plugin_config.maimai_lineup_feed_link}")

    if pool:
        pool.append("")
    return pool


def random_hint(sep: str = "\n\n") -> str:
    """随机返回一条行末提示（含前置换行），无配置或轮换到空消息时返回空字符串"""
    pool = get_hint_pool()
    if not pool:
        return ""
    hint = random.choice(pool)
    return sep + hint if hint else ""


def _pick_command_start() -> str:
    """确定性选取 NoneBot 全局 command_start 前缀"""
    try:
        starts = set(get_driver().config.command_start or set())
    except Exception:
        starts = {"."}

    for preferred in (".", "/"):
        if preferred in starts:
            return preferred

    non_empty = sorted(s for s in starts if s)
    if non_empty:
        return non_empty[0]
    return ""


def _pick_command_sep() -> str:
    """确定性选取 NoneBot 全局 command_sep 分隔符"""
    try:
        seps = set(get_driver().config.command_sep or set())
    except Exception:
        seps = {"."}

    if "." in seps:
        return "."

    non_empty = sorted(s for s in seps if s)
    if non_empty:
        return non_empty[0]
    return "."


def format_cmd(subcmd: str) -> str:
    """按当前配置拼接完整子命令文本，例如 .maiarc.add"""
    prefix = _pick_command_start()
    sep = _pick_command_sep()
    group = plugin_config.maimai_lineup_command_group
    if subcmd:
        return f"{prefix}{group}{sep}{subcmd}"
    return f"{prefix}{group}"


def is_superuser(user_id: Union[str, int]) -> bool:
    """检查用户是否为全局 superuser 或插件配置 superuser"""
    uid = str(user_id)
    plugin_supers = {str(u) for u in plugin_config.maimai_lineup_superusers}
    if uid in plugin_supers:
        return True

    try:
        driver_supers = {str(u) for u in (get_driver().config.superusers or set())}
    except Exception:
        driver_supers = set()
    return uid in driver_supers


def is_group_admin(event: GroupMessageEvent) -> bool:
    """检查群消息发送者是否为群主、群管理员或超级管理员"""
    return event.sender.role in ("owner", "admin") or is_superuser(
        event.sender.user_id
    )


def format_duration_hours(hours: float) -> str:
    """将小时数格式化为易读中文时长"""
    if hours <= 0:
        return "0分钟"
    if hours < 1:
        minutes = round(hours * 60)
        return f"{max(1, minutes)}分钟"
    if float(hours).is_integer():
        return f"{int(hours)}小时"
    return f"{hours:g}小时"


# 可选依赖：nonebot_plugin_rauthman
service_rule: Optional[object] = None
if plugin_config.maimai_lineup_enable_rauthman:
    require("nonebot_plugin_rauthman")
    from nonebot_plugin_rauthman import isInService

    service_rule = isInService(plugin_config.maimai_lineup_rauthman_service_name)

_group_kwargs = {"rule": service_rule} if service_rule is not None else {}

# 创建 matcher 组
authBase = MatcherGroup(**_group_kwargs)
manageBase = CommandGroup(plugin_config.maimai_lineup_command_group, **_group_kwargs)
