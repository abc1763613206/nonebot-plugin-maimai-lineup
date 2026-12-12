# data_init.py - 数据初始化模块

import asyncio

import httpx
from nonebot import get_driver, logger
from pymongo import UpdateOne

from .common import plugin_config
from .models import AliasModel, MongoManager


def fetch_wahlap():
    """从华立服务器获取机厅列表，但只存入原始数据表"""
    arcade_url = plugin_config.maimai_lineup_wahlap_api_url
    timeout = plugin_config.maimai_lineup_wahlap_timeout
    try:
        res = httpx.get(arcade_url, timeout=timeout)
        res.raise_for_status()
        arcade_list = res.json()

        # 转换为适合存储的格式
        arcade_data = {}
        for arcade in arcade_list:
            arcade_id = arcade.pop("placeId")
            arcade_data[arcade_id] = {
                "machineCount": arcade.get("machineCount", 0),
                "arcadeName": arcade.get("arcadeName", ""),
                "province": arcade.get("province", ""),
                "address": arcade.get("address", ""),
                # 不包含任何排卡相关的数据
            }

        # 保存到华立原始数据表
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()  # 确保连接可用

        # 批量更新或插入（比逐条 update_one 更快）
        operations = [
            UpdateOne({"_id": arcade_id}, {"$set": data}, upsert=True)
            for arcade_id, data in arcade_data.items()
        ]
        if operations:
            mongo.db.wahlap_arcades.bulk_write(operations, ordered=False)

        logger.info(f"从华立服务器获取机厅列表成功，原始机厅数量：{len(arcade_data)}")
        return arcade_data
    except Exception as e:
        logger.error(f"从华立服务器获取机厅列表失败: {e}")
        return None


def init_data():
    """初始化数据"""
    try:
        # 确保 MongoDB 连接已建立
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        AliasModel.cleanup_invalid_arcade_refs()

        if plugin_config.maimai_lineup_sync_wahlap_on_startup:
            logger.info("从华立服务器获取机厅数据")
            arcade_data = fetch_wahlap()
            if arcade_data:
                logger.success(
                    f"成功从华立服务器获取并保存了 {len(arcade_data)} 个原始机厅记录"
                )
            else:
                logger.error("从华立服务器获取机厅数据失败")
        else:
            logger.info("已跳过启动时自动拉取华立机厅数据")

        logger.success("初始化机厅数据成功")
    except Exception as e:
        logger.error(f"初始化数据失败: {e}")


# 注册 driver hooks
driver = get_driver()


@driver.on_startup
async def _():
    await asyncio.to_thread(init_data)


@driver.on_shutdown
async def _():
    try:
        mongo = MongoManager.get_instance()
        mongo.close()
    except Exception as e:
        logger.error(f"关闭 MongoDB 连接时出错: {e}")
