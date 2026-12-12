# __init__.py - Maimai 排卡插件主入口
# 此文件负责插件元数据定义和子模块加载

from nonebot import logger, require
from nonebot.plugin import PluginMetadata

require("nonebot_plugin_saa")
require("nonebot_plugin_apscheduler")

from .config import Config
from .external_sources import (
    BaseExternalSource,
    ExternalSourceResult,
    register_external_source,
)

__version__ = "3.1.2"
__all__ = [
    "Config",
    "BaseExternalSource",
    "ExternalSourceResult",
    "register_external_source",
]

__plugin_meta__ = PluginMetadata(
    name="Maimai Lineup",
    description="基于 MongoDB 的舞萌 DX 机厅排卡人数统计与管理插件",
    usage=(
        "查询排卡：<别名>几 / <别名>几人 / jtj\n"
        "更新排卡：<别名>+1 / <别名>-1 / <别名>=人数\n"
        "管理命令：.maiarc.search / .maiarc.add / .maiarc.del / .maiarc.help"
    ),
    type="application",
    homepage="https://github.com/abc1763613206/nonebot-plugin-maimai-lineup",
    config=Config,
    supported_adapters={"~onebot.v11"},
)

# 导入数据初始化模块（包含 driver hooks）
from . import data_init

# 导入各处理器模块（导入时会自动注册 NoneBot 命令）
from .handlers import admin  # 管理
from .handlers import alias  # 别名
from .handlers import ban  # 封禁
from .handlers import person  # 个人
from .handlers import points  # 积分
from .handlers import report  # 年度报告
from .handlers import rollback  # 撤销
from .handlers import search  # 搜索

# 导入并注册定时任务
from .scheduler_tasks import register_scheduled_tasks

try:
    register_scheduled_tasks()
except Exception as e:
    logger.error(f"注册定时任务失败: {e}")
