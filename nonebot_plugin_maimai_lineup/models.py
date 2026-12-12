import datetime
from typing import Any, Dict, List, Optional

import pymongo
import pytz
from nonebot import logger
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from .common import PLUGIN_TZ, plugin_config
from .config import DEFAULT_POINT_CONFIG


class MongoManager:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = MongoManager()
        return cls._instance

    def __init__(self):
        self.config = plugin_config
        self.logger = logger

        # 保存导入的异常类，以便后续使用
        self.ConnectionFailure = ConnectionFailure
        self.ServerSelectionTimeoutError = ServerSelectionTimeoutError

        # 初始化连接
        self._connect()

    def _connect(self):
        """建立MongoDB连接"""
        try:
            conn_str = self.config.maimai_lineup_mongo_uri

            # 连接参数，启用自动重连
            self.client = MongoClient(
                conn_str,
                serverSelectionTimeoutMS=self.config.maimai_lineup_mongo_server_selection_timeout_ms,
                connectTimeoutMS=self.config.maimai_lineup_mongo_connect_timeout_ms,
                socketTimeoutMS=self.config.maimai_lineup_mongo_socket_timeout_ms,
                retryWrites=True,
                retryReads=True,
                maxPoolSize=self.config.maimai_lineup_mongo_max_pool_size,
                minPoolSize=self.config.maimai_lineup_mongo_min_pool_size,
                maxIdleTimeMS=self.config.maimai_lineup_mongo_max_idle_time_ms,
                waitQueueTimeoutMS=self.config.maimai_lineup_mongo_wait_queue_timeout_ms,
                heartbeatFrequencyMS=self.config.maimai_lineup_mongo_heartbeat_frequency_ms,
                appname=self.config.maimai_lineup_mongo_appname,
            )

            # 测试连接
            self.client.admin.command("ping")

            # 获取数据库引用
            self.db = self.client[self.config.maimai_lineup_mongo_db]
            self.logger.success("MongoDB 连接成功")

            # 创建索引，提高查询性能
            self._create_indexes()

        except Exception as e:
            self.logger.error(f"MongoDB 连接失败: {e}")
            self.client = None
            self.db = None

    def _create_indexes(self):
        """创建必要的索引"""
        try:
            # wahlap_arcades 表的索引
            self.db.wahlap_arcades.create_index([("arcadeName", pymongo.ASCENDING)])
            self.db.wahlap_arcades.create_index([("address", pymongo.ASCENDING)])
            self.db.wahlap_arcades.create_index([("province", pymongo.ASCENDING)])

            # arcades 表的索引
            self.db.arcades.create_index("lastUpdateTime")

            # aliases 表的索引
            self.db.aliases.create_index("group_id")

            # bans 表的索引
            self.db.bans.create_index("expire_at")

            # operation_logs 表的索引（仅启用操作日志时创建）
            if self.config.maimai_lineup_enable_operation_log:
                self.db.operation_logs.create_index([("timestamp", pymongo.DESCENDING)])
                self.db.operation_logs.create_index("user_id")
                self.db.operation_logs.create_index("group_id")
                self.db.operation_logs.create_index("arcade_id")
                self.db.operation_logs.create_index("operation_type")
                self.db.operation_logs.create_index(
                    [("user_id", pymongo.ASCENDING), ("timestamp", pymongo.DESCENDING)]
                )
                self.db.operation_logs.create_index(
                    [("group_id", pymongo.ASCENDING), ("timestamp", pymongo.DESCENDING)]
                )

            # users 表的索引
            self.db.users.create_index([("points", pymongo.DESCENDING)])
            self.db.users.create_index("last_active")

            self.logger.info("MongoDB 索引创建完成")
        except Exception as e:
            self.logger.error(f"创建索引时出错: {e}")

    def ensure_connected(self):
        """确保MongoDB连接可用，如果不可用则重连"""
        if self.client is None or self.db is None:
            self.logger.warning("MongoDB 连接不存在，尝试重连...")
            self._connect()
            return

    def get_db(self):
        """获取数据库连接，确保连接存在"""
        if self.db is None:
            self._connect()
        return self.db

    def close(self):
        """关闭MongoDB连接"""
        if self.client:
            try:
                self.client.close()
                self.logger.info("MongoDB 连接已关闭")
            except Exception as e:
                self.logger.error(f"关闭 MongoDB 连接时出错: {e}")
            finally:
                self.client = None
                self.db = None


class ArcadeModel:
    """机厅模型类"""

    @classmethod
    def get_all(cls) -> Dict[str, Dict[str, Any]]:
        """获取所有机厅信息，以ID为键"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()
        db = mongo.db
        arcades = {}
        for arcade in db.arcades.find():
            arcade_id = arcade.pop("_id")
            arcades[arcade_id] = arcade
        return arcades

    @classmethod
    def get_by_id(cls, arcade_id):
        """根据ID获取机厅信息"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            return mongo.db.arcades.find_one({"_id": arcade_id})
        except Exception as e:
            logger.error(f"获取机厅信息时出错: {e}")
            return None

    @classmethod
    def get_by_ids(cls, arcade_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """根据多个ID获取机厅信息"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            cursor = mongo.db.arcades.find({"_id": {"$in": arcade_ids}})
            return {doc["_id"]: doc for doc in cursor}
        except Exception as e:
            logger.error(f"批量获取机厅信息时出错: {e}")
            return {}

    @classmethod
    def save(cls, arcade_id, data):
        """保存机厅信息"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            data["lastUpdateTime"] = datetime.datetime.now(tz=PLUGIN_TZ)
            result = mongo.db.arcades.update_one(
                {"_id": arcade_id}, {"$set": data}, upsert=True
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"保存机厅信息时出错: {e}")
            return False

    @classmethod
    def bulk_save(cls, arcades: Dict[str, Dict[str, Any]]) -> bool:
        """批量保存机厅信息"""
        db = MongoManager.get_instance().db
        operations = []

        for arcade_id, data in arcades.items():
            data["_id"] = arcade_id
            operations.append(
                pymongo.ReplaceOne({"_id": arcade_id}, data, upsert=True)
            )

        if operations:
            result = db.arcades.bulk_write(operations)
            return result.acknowledged
        return True

    @classmethod
    def search(cls, keywords):
        """从华立原始数据中搜索机厅"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            query = {"$and": []}

            for kw in keywords:
                if not kw:
                    continue
                query["$and"].append(
                    {
                        "$or": [
                            {"arcadeName": {"$regex": kw, "$options": "i"}},
                            {"address": {"$regex": kw, "$options": "i"}},
                            {"province": {"$regex": kw, "$options": "i"}},
                        ]
                    }
                )

            if query["$and"]:
                results = list(mongo.db.wahlap_arcades.find(query))
            else:
                results = []
            return results
        except Exception as e:
            logger.error(f"搜索机厅时出错: {e}")
            return []

    @classmethod
    def update_person_count(cls, arcade_id, count, nickname, user_id, operation):
        """更新机厅人数"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            arcade = mongo.db.arcades.find_one({"_id": arcade_id})
            if not arcade:
                return False

            if arcade.get("isReadOnly", False):
                logger.warning(f"尝试更新只读机厅 {arcade_id} 的人数，操作被拒绝")
                return "readonly"

            # 备份当前状态到 last_state（在更新前进行备份）
            cls._backup_current_state(arcade_id, arcade)

            current_count = arcade.get("personCount", 0)
            new_count = current_count

            if operation == "添加了":
                new_count = current_count + count
            elif operation == "减少了":
                new_count = max(0, current_count - count)
            elif operation == "设定为":
                new_count = count

            now = datetime.datetime.now(tz=PLUGIN_TZ)
            now_time = now.strftime("%Y-%m-%d %H:%M:%S")
            last_msg = f"{now_time} {nickname}({user_id}) {operation} {count} 人"

            last_operation = {
                "user_id": user_id,
                "nickname": nickname,
                "operation": operation,
                "count": count,
                "previous_count": current_count,
                "timestamp": now,
            }

            result = mongo.db.arcades.update_one(
                {"_id": arcade_id},
                {
                    "$set": {
                        "personCount": new_count,
                        "lastMsg": last_msg,
                        "lastOperation": last_operation,
                        "lastUpdateTime": now,
                    },
                    "$unset": {
                        "personNote": ""  # 卡数刷新后清除旧的补充说明
                    },
                },
            )

            return result.acknowledged
        except Exception as e:
            logger.error(f"更新机厅人数时出错: {e}")
            return False

    @classmethod
    def set_person_note(cls, arcade_id, note):
        """设置机厅人数补充说明"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            result = mongo.db.arcades.update_one(
                {"_id": arcade_id}, {"$set": {"personNote": note}}
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"设置机厅补充说明时出错: {e}")
            return False

    @classmethod
    def _backup_current_state(cls, arcade_id, arcade_data):
        """备份当前机厅状态到 last_state 字段"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            backup_state = {
                "personCount": arcade_data.get("personCount", 0),
                "lastMsg": arcade_data.get("lastMsg", ""),
                "lastOperation": arcade_data.get("lastOperation"),
                "backupTime": datetime.datetime.now(tz=PLUGIN_TZ),
            }

            result = mongo.db.arcades.update_one(
                {"_id": arcade_id}, {"$set": {"last_state": backup_state}}
            )

            return result.acknowledged
        except Exception as e:
            logger.error(f"备份机厅状态时出错: {e}")
            return False

    @classmethod
    def rollback_to_last_state(cls, arcade_id, operator_nickname, operator_id):
        """回滚机厅到上一个状态"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            arcade = mongo.db.arcades.find_one({"_id": arcade_id})
            if not arcade:
                return False, "未找到对应机厅数据"

            if arcade.get("isReadOnly", False):
                logger.warning(f"尝试回滚只读机厅 {arcade_id}，操作被拒绝")
                return False, "该机厅为只读状态，无法执行回滚操作"

            last_state = arcade.get("last_state")
            if not last_state:
                return False, "该机厅没有可回滚的历史状态"

            backup_person_count = last_state.get("personCount", 0)
            backup_time = last_state.get("backupTime")

            if backup_time:
                if backup_time.tzinfo is None:
                    backup_time = backup_time.replace(tzinfo=pytz.UTC)
                backup_time = backup_time.astimezone(PLUGIN_TZ)
                backup_time_str = backup_time.strftime("%Y-%m-%d %H:%M:%S")
            else:
                backup_time_str = "未知时间"

            now = datetime.datetime.now(tz=PLUGIN_TZ)
            now_time = now.strftime("%Y-%m-%d %H:%M:%S")
            rollback_msg = (
                f"{now_time} {operator_nickname}({operator_id}) "
                f"执行了数据回滚，恢复到 {backup_time_str} 的状态"
            )

            rollback_operation = {
                "user_id": operator_id,
                "nickname": operator_nickname,
                "operation_type": "rollback",
                "count": backup_person_count,
                "previous_count": arcade.get("personCount", 0),
                "timestamp": now,
            }

            result = mongo.db.arcades.update_one(
                {"_id": arcade_id},
                {
                    "$set": {
                        "personCount": backup_person_count,
                        "lastMsg": rollback_msg,
                        "lastOperation": rollback_operation,
                        "lastUpdateTime": now,
                    },
                    "$unset": {"last_state": ""},  # 清除备份状态，防止重复回滚
                },
            )

            if result.acknowledged:
                return True, f"回滚成功！人数已恢复为 {backup_person_count} 人"
            return False, "回滚操作失败"

        except Exception as e:
            logger.error(f"回滚机厅状态时出错: {e}")
            return False, f"回滚时发生错误: {str(e)}"

    @classmethod
    def get_last_state_info(cls, arcade_id):
        """获取机厅的备份状态信息"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            arcade = mongo.db.arcades.find_one({"_id": arcade_id})
            if not arcade:
                return None

            last_state = arcade.get("last_state")
            if not last_state:
                return None

            backup_time = last_state.get("backupTime")
            if backup_time:
                if backup_time.tzinfo is None:
                    backup_time = backup_time.replace(tzinfo=pytz.UTC)
                backup_time = backup_time.astimezone(PLUGIN_TZ)

            return {
                "personCount": last_state.get("personCount", 0),
                "lastMsg": last_state.get("lastMsg", ""),
                "lastOperation": last_state.get("lastOperation"),
                "backupTime": backup_time,
            }
        except Exception as e:
            logger.error(f"获取备份状态信息时出错: {e}")
            return None

    @classmethod
    def increment_lookup_count(cls, arcade_id):
        """增加查询计数"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            result = mongo.db.arcades.update_one(
                {"_id": arcade_id}, {"$inc": {"lookupCount": 1}}
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"增加机厅查询次数时出错: {e}")
            return False

    @classmethod
    def clear_daily_counts(cls):
        """清空每日计数"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            now_str = datetime.datetime.now(tz=PLUGIN_TZ).strftime("%Y-%m-%d %H:%M:%S")
            result = mongo.db.arcades.update_many(
                {"$or": [{"isReadOnly": {"$exists": False}}, {"isReadOnly": False}]},
                {
                    "$set": {
                        "personCount": 0,
                        "lookupCount": 0,
                        "lastMsg": f"{now_str} 每日维护，系统自动清空人数",
                    },
                    "$unset": {
                        "last_state": "",
                        "personNote": "",
                        "lastOperation": "",
                    },
                },
            )

            readonly_result = mongo.db.arcades.update_many(
                {"isReadOnly": True},
                {"$set": {"lookupCount": 0}},
            )

            logger.info(
                f"每日维护：清空了 {result.modified_count} 个普通机厅，"
                f"{readonly_result.modified_count} 个只读机厅仅清空查询计数"
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"清空每日计数时出错: {e}")
            return False

    @classmethod
    def clear_person_count(cls, arcade_id) -> bool:
        """清空指定机厅人数"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()
        try:
            arcade = mongo.db.arcades.find_one({"_id": arcade_id})
            if not arcade:
                return False

            if arcade.get("isReadOnly", False):
                logger.warning(f"尝试清空只读机厅 {arcade_id} 的人数，操作被拒绝")
                return False

            cls._backup_current_state(arcade_id, arcade)

            now_dt = datetime.datetime.now(tz=PLUGIN_TZ)
            now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

            last_operation = {
                "user_id": None,
                "source": "system",
                "operation": "clear",
                "previous_count": arcade.get("personCount", 0),
                "timestamp": now_dt,
            }

            result = mongo.db.arcades.update_one(
                {"_id": arcade_id},
                {
                    "$set": {
                        "personCount": 0,
                        "lastMsg": f"{now_str} 人数被强制清空",
                        "lastOperation": last_operation,
                        "lastUpdateTime": now_dt,
                    },
                    "$unset": {"personNote": ""},
                },
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"清空单个机厅人数时出错: {e}")
            return False

    @classmethod
    def set_readonly_status(cls, arcade_id: str, is_readonly: bool) -> bool:
        """设置机厅只读状态"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            result = mongo.db.arcades.update_one(
                {"_id": arcade_id}, {"$set": {"isReadOnly": is_readonly}}
            )
            if result.acknowledged:
                status_text = "只读" if is_readonly else "可写"
                logger.info(f"机厅 {arcade_id} 状态已设置为{status_text}")
            return result.acknowledged
        except Exception as e:
            logger.error(f"设置机厅只读状态时出错: {e}")
            return False

    @classmethod
    def force_update_person_count(
        cls,
        arcade_id,
        count,
        source="API",
        operation_type="set",
        update_desc=None,
        extra_info=None,
    ):
        """强制更新机厅人数（无视只读状态）"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            arcade = mongo.db.arcades.find_one({"_id": arcade_id})
            if not arcade:
                logger.error(f"强制更新失败：未找到机厅 {arcade_id}")
                return False

            is_readonly = arcade.get("isReadOnly", False)
            cls._backup_current_state(arcade_id, arcade)

            current_count = arcade.get("personCount", 0)
            new_count = current_count

            if operation_type == "add":
                new_count = current_count + count
                operation_desc = f"强制增加了 {count} 人"
            elif operation_type == "subtract":
                new_count = max(0, current_count - count)
                operation_desc = f"强制减少了 {count} 人"
            elif operation_type == "set":
                new_count = count
                operation_desc = f"强制设定为 {count} 人"
            else:
                logger.error(f"不支持的操作类型: {operation_type}")
                return False

            now = datetime.datetime.now(tz=PLUGIN_TZ)
            if update_desc:
                last_msg = update_desc
            else:
                now_time = now.strftime("%Y-%m-%d %H:%M:%S")
                extra_text = f" ({extra_info})" if extra_info else ""
                last_msg = f"{now_time} {source}{operation_desc}{extra_text}"

            last_operation = {
                "user_id": None,
                "source": source,
                "operation_type": operation_type,
                "count": count,
                "previous_count": current_count,
                "extra_info": extra_info,
                "timestamp": now,
            }

            result = mongo.db.arcades.update_one(
                {"_id": arcade_id},
                {
                    "$set": {
                        "personCount": new_count,
                        "lastMsg": last_msg,
                        "lastOperation": last_operation,
                        "lastUpdateTime": now,
                    },
                    "$unset": {"personNote": ""},
                },
            )

            arcade_name = arcade.get("arcadeName", "未知")
            readonly_flag = " [只读机厅]" if is_readonly else ""
            logger.info(
                f"强制更新机厅{readonly_flag} {arcade_name}({arcade_id})："
                f"{current_count} -> {new_count}，来源：{source}"
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"强制更新机厅人数时出错: {e}")
            return False


class AliasModel:
    """机厅别名模型类"""

    @classmethod
    def set_alias(cls, group_id, alias, arcade_id):
        """设置别名"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            result = mongo.db.aliases.update_one(
                {"group_id": group_id},
                {"$set": {f"aliases.{alias}": arcade_id}},
                upsert=True,
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"设置别名时出错: {e}")
            return False

    @classmethod
    def delete_alias(cls, group_id, alias):
        """删除别名"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            result = mongo.db.aliases.update_one(
                {"group_id": group_id}, {"$unset": {f"aliases.{alias}": ""}}
            )
            return result.acknowledged
        except Exception as e:
            logger.error(f"删除别名时出错: {e}")
            return False

    @classmethod
    def get_by_group(cls, group_id):
        """获取群组的所有别名"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            group_data = mongo.db.aliases.find_one({"group_id": group_id})
            return group_data.get("aliases", {}) if group_data else {}
        except Exception as e:
            logger.error(f"获取群组别名时出错: {e}")
            return {}

    @classmethod
    def get_all_groups(cls):
        """获取所有设置了别名的群组"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            return mongo.db.aliases.distinct("group_id")
        except Exception as e:
            logger.error(f"获取所有群组时出错: {e}")
            return []

    @classmethod
    def cleanup_invalid_arcade_refs(cls) -> int:
        """清理指向不存在机厅的别名映射"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            valid_arcade_ids = set(mongo.db.arcades.distinct("_id"))
            removed_count = 0
            affected_groups = 0

            for group_data in mongo.db.aliases.find({}, {"group_id": 1, "aliases": 1}):
                aliases = group_data.get("aliases") or {}
                invalid_aliases = {
                    alias: arcade_id
                    for alias, arcade_id in aliases.items()
                    if arcade_id not in valid_arcade_ids
                }

                if not invalid_aliases:
                    continue

                result = mongo.db.aliases.update_one(
                    {"_id": group_data["_id"]},
                    {"$unset": {f"aliases.{alias}": "" for alias in invalid_aliases}},
                )

                if not result.acknowledged:
                    logger.warning(
                        f"初始化清理无效机厅别名映射未获确认: group_id={group_data.get('group_id')}"
                    )
                    continue

                affected_groups += 1
                removed_count += len(invalid_aliases)

                for alias, arcade_id in invalid_aliases.items():
                    logger.warning(
                        "初始化清理无效机厅别名映射: "
                        f"group_id={group_data.get('group_id')}, "
                        f"alias={alias}, arcade_id={arcade_id}，"
                        "原因：arcades 表中不存在该机厅"
                    )

            if removed_count:
                logger.info(
                    f"机厅别名初始化检查完成，共清理 {affected_groups} 个群组中的 {removed_count} 条无效映射"
                )
            else:
                logger.info("机厅别名初始化检查完成，未发现无效映射")

            return removed_count
        except Exception as e:
            logger.error(f"清理无效机厅别名映射时出错: {e}")
            return 0


class BanModel:
    """用户封禁模型类"""

    @classmethod
    def ban_user(cls, uid, scope, hours, by, reason):
        """封禁用户"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            now = datetime.datetime.now(tz=PLUGIN_TZ)
            expire_time = now + datetime.timedelta(hours=hours)

            ban_data = {
                "_id": f"{uid}_{scope}",
                "user_id": uid,
                "scope": scope,
                "issued_at": now,
                "expire_at": expire_time,
                "by": by,
                "reason": reason,
            }

            result = mongo.db.bans.update_one(
                {"_id": ban_data["_id"]}, {"$set": ban_data}, upsert=True
            )

            return result.acknowledged
        except Exception as e:
            logger.error(f"封禁用户时出错: {e}")
            return False

    @classmethod
    def unban_user(cls, uid, scope):
        """解除用户封禁"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            result = mongo.db.bans.delete_one({"_id": f"{uid}_{scope}"})
            return result.acknowledged
        except Exception as e:
            logger.error(f"解除用户封禁时出错: {e}")
            return False

    @classmethod
    def check_ban_status(cls, uid, scope):
        """检查用户封禁状态"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            now = datetime.datetime.now(tz=PLUGIN_TZ)
            ban_global = mongo.db.bans.find_one(
                {"_id": f"{uid}_all", "expire_at": {"$gt": now}}
            )

            if ban_global:
                return ban_global

            ban_scope = mongo.db.bans.find_one(
                {"_id": f"{uid}_{scope}", "expire_at": {"$gt": now}}
            )

            return ban_scope
        except Exception as e:
            logger.error(f"检查用户封禁状态时出错: {e}")
            return None


class LogModel:
    """用户操作日志模型类"""

    @classmethod
    def log_operation(
        cls,
        user_id: str,
        operation_type: str,
        details: Dict[str, Any],
        group_id: Optional[str] = None,
        arcade_id: Optional[str] = None,
        alias: Optional[str] = None,
        result: str = "success",
        error_msg: Optional[str] = None,
    ) -> bool:
        """记录用户操作日志"""
        if not plugin_config.maimai_lineup_enable_operation_log:
            return False

        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            log_data = {
                "timestamp": datetime.datetime.now(tz=PLUGIN_TZ),
                "user_id": user_id,
                "operation_type": operation_type,
                "details": details,
                "result": result,
            }

            if group_id:
                log_data["group_id"] = group_id
            if arcade_id:
                log_data["arcade_id"] = arcade_id
            if alias:
                log_data["alias"] = alias
            if error_msg:
                log_data["error_msg"] = error_msg

            result_obj = mongo.db.operation_logs.insert_one(log_data)
            return result_obj.acknowledged
        except Exception as e:
            logger.error(f"记录操作日志时出错: {e}")
            return False

    @classmethod
    def get_user_logs(
        cls, user_id: str, limit: int = 50, operation_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取用户操作日志"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            query = {"user_id": user_id}
            if operation_type:
                query["operation_type"] = operation_type

            return list(
                mongo.db.operation_logs.find(query)
                .sort("timestamp", -1)
                .limit(limit)
            )
        except Exception as e:
            logger.error(f"获取用户操作日志时出错: {e}")
            return []

    @classmethod
    def get_arcade_logs(
        cls, arcade_id: str, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """获取机厅操作日志"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            return list(
                mongo.db.operation_logs.find({"arcade_id": arcade_id})
                .sort("timestamp", -1)
                .limit(limit)
            )
        except Exception as e:
            logger.error(f"获取机厅操作日志时出错: {e}")
            return []

    @classmethod
    def get_group_logs(
        cls, group_id: str, limit: int = 50, operation_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取群组操作日志"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            query = {"group_id": group_id}
            if operation_type:
                query["operation_type"] = operation_type

            return list(
                mongo.db.operation_logs.find(query)
                .sort("timestamp", -1)
                .limit(limit)
            )
        except Exception as e:
            logger.error(f"获取群组操作日志时出错: {e}")
            return []

    @classmethod
    def get_statistics(
        cls,
        start_date: Optional[datetime.datetime] = None,
        end_date: Optional[datetime.datetime] = None,
    ) -> Dict[str, Any]:
        """获取操作统计信息"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            time_query = {}
            if start_date:
                time_query["$gte"] = start_date
            if end_date:
                time_query["$lte"] = end_date

            match_stage = {}
            if time_query:
                match_stage["timestamp"] = time_query

            pipeline = []
            if match_stage:
                pipeline.append({"$match": match_stage})

            pipeline.extend(
                [
                    {
                        "$group": {
                            "_id": "$operation_type",
                            "count": {"$sum": 1},
                            "success_count": {
                                "$sum": {
                                    "$cond": [{"$eq": ["$result", "success"]}, 1, 0]
                                }
                            },
                            "failed_count": {
                                "$sum": {
                                    "$cond": [{"$eq": ["$result", "failed"]}, 1, 0]
                                }
                            },
                            "error_count": {
                                "$sum": {
                                    "$cond": [{"$eq": ["$result", "error"]}, 1, 0]
                                }
                            },
                        }
                    },
                    {"$sort": {"count": -1}},
                ]
            )

            stats = list(mongo.db.operation_logs.aggregate(pipeline))

            total_ops = sum(stat["count"] for stat in stats)
            total_success = sum(stat["success_count"] for stat in stats)
            total_failed = sum(stat["failed_count"] for stat in stats)
            total_error = sum(stat["error_count"] for stat in stats)

            return {
                "total_operations": total_ops,
                "total_success": total_success,
                "total_failed": total_failed,
                "total_error": total_error,
                "by_operation_type": stats,
                "success_rate": (total_success / total_ops * 100)
                if total_ops > 0
                else 0,
            }
        except Exception as e:
            logger.error(f"获取操作统计时出错: {e}")
            return {}

    @classmethod
    def get_active_users(
        cls, limit: int = 20, days: int = 7
    ) -> List[Dict[str, Any]]:
        """获取活跃用户统计"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            start_date = datetime.datetime.now(tz=PLUGIN_TZ) - datetime.timedelta(
                days=days
            )

            pipeline = [
                {"$match": {"timestamp": {"$gte": start_date}}},
                {
                    "$group": {
                        "_id": "$user_id",
                        "operation_count": {"$sum": 1},
                        "last_operation": {"$max": "$timestamp"},
                        "operation_types": {"$addToSet": "$operation_type"},
                    }
                },
                {"$sort": {"operation_count": -1}},
                {"$limit": limit},
            ]

            return list(mongo.db.operation_logs.aggregate(pipeline))
        except Exception as e:
            logger.error(f"获取活跃用户统计时出错: {e}")
            return []

    @classmethod
    def cleanup_old_logs(cls, days: int = 30) -> bool:
        """清理旧日志记录"""
        if not plugin_config.maimai_lineup_enable_operation_log:
            return False

        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            cutoff_date = datetime.datetime.now(tz=PLUGIN_TZ) - datetime.timedelta(
                days=days
            )
            result = mongo.db.operation_logs.delete_many(
                {"timestamp": {"$lt": cutoff_date}}
            )
            logger.info(f"清理了 {result.deleted_count} 条过期日志记录")
            return result.acknowledged
        except Exception as e:
            logger.error(f"清理旧日志记录时出错: {e}")
            return False


class UserModel:
    """用户模型类 - 用于记录用户信息和积分系统"""

    DEFAULT_POINT_CONFIG = DEFAULT_POINT_CONFIG

    @classmethod
    def get_point_config(cls) -> Dict[str, int]:
        """获取合并默认配置后的积分规则"""
        merged = dict(cls.DEFAULT_POINT_CONFIG)
        custom = plugin_config.maimai_lineup_point_config
        if custom:
            merged.update(custom)
        return merged

    @classmethod
    def get_or_create(cls, user_id: str) -> Optional[Dict[str, Any]]:
        """获取或创建用户记录"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            user = mongo.db.users.find_one({"_id": user_id})

            if not user:
                now = datetime.datetime.now(tz=PLUGIN_TZ)
                user = {
                    "_id": user_id,
                    "nickname": None,
                    "first_seen": now,
                    "last_active": now,
                    "points": 0,
                    "total_operations": 0,
                    "operation_counts": {},
                    "groups": [],
                    "last_updated": now,
                }
                mongo.db.users.insert_one(user)
                logger.info(f"创建新用户记录: {user_id}")

            return user
        except Exception as e:
            logger.error(f"获取或创建用户时出错: {e}")
            return None

    @classmethod
    def update_activity(
        cls,
        user_id: str,
        operation_type: str,
        nickname: Optional[str] = None,
        group_id: Optional[str] = None,
        is_valid: bool = True,
    ) -> bool:
        """更新用户活动并计算积分"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            now = datetime.datetime.now(tz=PLUGIN_TZ)
            cls.get_or_create(user_id)

            update_ops: Dict[str, Any] = {
                "$set": {
                    "last_active": now,
                    "last_updated": now,
                },
                "$inc": {
                    "total_operations": 1,
                    f"operation_counts.{operation_type}": 1,
                },
            }

            if nickname:
                update_ops["$set"]["nickname"] = nickname

            if group_id:
                update_ops["$addToSet"] = {"groups": group_id}

            point_config = cls.get_point_config()
            if is_valid and operation_type in point_config:
                points = point_config[operation_type]
                if points != 0:
                    update_ops["$inc"]["points"] = points

            result = mongo.db.users.update_one({"_id": user_id}, update_ops)
            return result.acknowledged
        except Exception as e:
            logger.error(f"更新用户活动时出错: {e}")
            return False

    @classmethod
    def add_points(cls, user_id: str, points: int, reason: str = "") -> bool:
        """增加用户积分"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            cls.get_or_create(user_id)

            now = datetime.datetime.now(tz=PLUGIN_TZ)
            result = mongo.db.users.update_one(
                {"_id": user_id},
                {
                    "$inc": {"points": points},
                    "$set": {"last_updated": now},
                },
            )

            if reason:
                logger.info(f"用户 {user_id} 积分变化 {points:+d}，原因：{reason}")

            return result.acknowledged
        except Exception as e:
            logger.error(f"增加用户积分时出错: {e}")
            return False

    @classmethod
    def deduct_points(cls, user_id: str, points: int, reason: str = "") -> bool:
        """扣除用户积分（不会低于0）"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            user = cls.get_or_create(user_id)
            if not user:
                return False

            current_points = user.get("points", 0)
            new_points = max(0, current_points - points)

            now = datetime.datetime.now(tz=PLUGIN_TZ)
            result = mongo.db.users.update_one(
                {"_id": user_id},
                {"$set": {"points": new_points, "last_updated": now}},
            )

            if reason:
                logger.info(f"用户 {user_id} 积分扣除 -{points}，原因：{reason}")

            return result.acknowledged
        except Exception as e:
            logger.error(f"扣除用户积分时出错: {e}")
            return False

    @classmethod
    def reset_points(cls, user_id: str, reason: str = "") -> bool:
        """重置用户积分为0（用于封禁）"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            cls.get_or_create(user_id)

            now = datetime.datetime.now(tz=PLUGIN_TZ)
            result = mongo.db.users.update_one(
                {"_id": user_id},
                {"$set": {"points": 0, "last_updated": now}},
            )

            if reason:
                logger.info(f"用户 {user_id} 积分已清零，原因：{reason}")

            return result.acknowledged
        except Exception as e:
            logger.error(f"重置用户积分时出错: {e}")
            return False

    @classmethod
    def penalize_rate_limit(cls, user_id: str) -> bool:
        """触发频率限制时的惩罚"""
        penalty = cls.get_point_config().get("rate_limit_triggered", -30)
        return cls.add_points(user_id, penalty, "触发频率限制熔断")

    @classmethod
    def penalize_rollback_target(cls, user_id: str) -> bool:
        """被回滚时的惩罚"""
        penalty = cls.get_point_config().get("rollback_target", -20)
        return cls.add_points(user_id, penalty, "数据被回滚")

    @classmethod
    def get_points(cls, user_id: str) -> int:
        """获取用户积分"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            user = mongo.db.users.find_one({"_id": user_id}, {"points": 1})
            return user.get("points", 0) if user else 0
        except Exception as e:
            logger.error(f"获取用户积分时出错: {e}")
            return 0

    @classmethod
    def get_user_stats(cls, user_id: str) -> Optional[Dict[str, Any]]:
        """获取用户完整统计信息"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            return mongo.db.users.find_one({"_id": user_id})
        except Exception as e:
            logger.error(f"获取用户统计时出错: {e}")
            return None

    @classmethod
    def get_leaderboard(cls, limit: int = 20) -> List[Dict[str, Any]]:
        """获取积分排行榜"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            return list(
                mongo.db.users.find(
                    {"points": {"$gt": 0}},
                    {"_id": 1, "nickname": 1, "points": 1, "total_operations": 1},
                )
                .sort("points", -1)
                .limit(limit)
            )
        except Exception as e:
            logger.error(f"获取积分排行榜时出错: {e}")
            return []

    @classmethod
    def get_user_rank(cls, user_id: str) -> Optional[int]:
        """获取用户在排行榜中的排名"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            user = mongo.db.users.find_one({"_id": user_id}, {"points": 1})
            if not user:
                return None

            user_points = user.get("points", 0)
            rank = mongo.db.users.count_documents({"points": {"$gt": user_points}}) + 1
            return rank
        except Exception as e:
            logger.error(f"获取用户排名时出错: {e}")
            return None


class AnnualReportModel:
    """年度报告模型类 - 用于存储和管理年度报告"""

    @classmethod
    def save_report(
        cls,
        report_type: str,
        target_id: str,
        year: int,
        report_text: str,
        llm_analysis: str,
        stats: Dict[str, Any],
        date_range: Dict[str, datetime.datetime],
    ) -> bool:
        """保存年度报告"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            now = datetime.datetime.now(tz=PLUGIN_TZ)
            doc_id = f"{report_type}_{target_id}_{year}"

            report_data = {
                "_id": doc_id,
                "type": report_type,
                "target_id": target_id,
                "year": year,
                "report_text": report_text,
                "llm_analysis": llm_analysis,
                "stats": stats,
                "date_range": {
                    "start": date_range["start"],
                    "end": date_range["end"],
                },
                "generated_at": now,
                "last_updated": now,
            }

            result = mongo.db.annual_reports.replace_one(
                {"_id": doc_id}, report_data, upsert=True
            )

            action = "更新" if result.matched_count > 0 else "创建"
            logger.info(f"{action}年度报告: {doc_id}")

            return result.acknowledged
        except Exception as e:
            logger.error(f"保存年度报告时出错: {e}")
            return False

    @classmethod
    def get_report(
        cls, report_type: str, target_id: str, year: int
    ) -> Optional[Dict[str, Any]]:
        """获取年度报告"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            doc_id = f"{report_type}_{target_id}_{year}"
            return mongo.db.annual_reports.find_one({"_id": doc_id})
        except Exception as e:
            logger.error(f"获取年度报告时出错: {e}")
            return None

    @classmethod
    def report_exists(cls, report_type: str, target_id: str, year: int) -> bool:
        """检查年度报告是否已存在"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            doc_id = f"{report_type}_{target_id}_{year}"
            count = mongo.db.annual_reports.count_documents({"_id": doc_id}, limit=1)
            return count > 0
        except Exception as e:
            logger.error(f"检查年度报告是否存在时出错: {e}")
            return False

    @classmethod
    def get_all_reports(
        cls,
        report_type: Optional[str] = None,
        year: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """获取所有年度报告列表"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            query: Dict[str, Any] = {}
            if report_type:
                query["type"] = report_type
            if year:
                query["year"] = year

            return list(
                mongo.db.annual_reports.find(query)
                .sort("generated_at", -1)
                .limit(limit)
            )
        except Exception as e:
            logger.error(f"获取年度报告列表时出错: {e}")
            return []

    @classmethod
    def delete_report(cls, report_type: str, target_id: str, year: int) -> bool:
        """删除年度报告"""
        mongo = MongoManager.get_instance()
        mongo.ensure_connected()

        try:
            doc_id = f"{report_type}_{target_id}_{year}"
            result = mongo.db.annual_reports.delete_one({"_id": doc_id})

            if result.deleted_count > 0:
                logger.info(f"删除年度报告: {doc_id}")
                return True
            logger.warning(f"未找到年度报告: {doc_id}")
            return False
        except Exception as e:
            logger.error(f"删除年度报告时出错: {e}")
            return False
