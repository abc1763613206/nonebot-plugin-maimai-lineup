"""
定时任务管理模块

此模块集中管理所有与机厅排卡相关的定时任务
"""

from typing import List

from nonebot import logger, require

require("nonebot_plugin_apscheduler")
from nonebot_plugin_apscheduler import scheduler

from .common import PLUGIN_TZ, plugin_config
from .external_sources import (
    BaseExternalSource,
    load_external_sources,
    run_external_source,
)
from .models import ArcadeModel, LogModel


def register_scheduled_tasks():
    """注册所有定时任务"""
    logger.info("开始注册机厅排卡相关定时任务")

    if plugin_config.maimai_lineup_enable_daily_clear:
        register_daily_clear_task()
    else:
        logger.info("已禁用每日自动清空机厅人数定时任务")

    retention_days = plugin_config.maimai_lineup_operation_log_retention_days
    if (
        plugin_config.maimai_lineup_enable_operation_log
        and retention_days is not None
        and retention_days > 0
    ):
        register_log_cleanup_task(retention_days)

    if plugin_config.maimai_lineup_enable_external_sources:
        register_external_source_tasks()

    logger.info("机厅排卡定时任务注册完成")


def register_daily_clear_task():
    """注册每日自动清空人数定时任务"""
    hour = plugin_config.maimai_lineup_daily_clear_hour
    minute = plugin_config.maimai_lineup_daily_clear_minute

    @scheduler.scheduled_job(
        "cron",
        hour=hour,
        minute=minute,
        timezone=PLUGIN_TZ,
        id="clear_arc_person",
        replace_existing=True,
    )
    async def clear_arc_person():
        """每日定时清空机厅人数"""
        try:
            result = ArcadeModel.clear_daily_counts()

            if result:
                logger.info("每日维护清空机厅人数成功")
            else:
                logger.error("每日维护清空机厅人数失败")
        except Exception as e:
            logger.error(f"每日维护清空机厅人数时发生错误: {e}")

    logger.info(f"已注册每日清空人数定时任务（每日 {hour:02d}:{minute:02d} 执行）")


def register_log_cleanup_task(retention_days: int):
    """注册操作日志过期清理定时任务"""
    hour = plugin_config.maimai_lineup_daily_clear_hour
    minute = plugin_config.maimai_lineup_daily_clear_minute

    @scheduler.scheduled_job(
        "cron",
        hour=hour,
        minute=minute,
        timezone=PLUGIN_TZ,
        id="cleanup_operation_logs",
        replace_existing=True,
    )
    async def cleanup_operation_logs():
        """定时清理过期操作日志"""
        try:
            result = LogModel.cleanup_old_logs(days=retention_days)
            if not result:
                logger.warning("定时清理过期操作日志未执行或失败")
        except Exception as e:
            logger.error(f"定时清理过期操作日志时发生错误: {e}")

    logger.info(
        f"已注册操作日志自动清理任务（每日 {hour:02d}:{minute:02d} 清理超过 {retention_days} 天的日志）"
    )


def _make_external_source_job(source: BaseExternalSource):
    """创建与单个外部数据源绑定的异步调度任务"""

    async def _run_source_job():
        summary = await run_external_source(source)
        logger.debug(
            f"外部数据源 {source.name} ({source.id}) 执行完成: "
            f"成功 {summary['success']}，跳过 {summary['skipped']}，失败 {summary['failed']}"
        )

    return _run_source_job


def register_external_source_tasks() -> List[str]:
    """加载并注册配置的外部数据源定时任务"""
    sources = load_external_sources(
        plugin_config.maimai_lineup_external_source_plugins
    )
    if not sources:
        logger.info("已启用外部数据源支持，但未发现可用的数据源插件")
        return []

    registered_ids: List[str] = []
    for source in sources:
        job_id = f"external_source_{source.id}"
        job_func = _make_external_source_job(source)
        try:
            if source.cron:
                cron_kwargs = _parse_cron_expression(source.cron)
                if not cron_kwargs:
                    logger.error(
                        f"外部数据源 {source.id} 的 cron 表达式无效: {source.cron}"
                    )
                    continue
                scheduler.add_job(
                    job_func,
                    "cron",
                    timezone=PLUGIN_TZ,
                    id=job_id,
                    name=f"外部数据源: {source.name}",
                    replace_existing=True,
                    **cron_kwargs,
                )
                logger.info(
                    f"已注册外部数据源定时任务：{job_id}（cron: {source.cron}）"
                )
            else:
                scheduler.add_job(
                    job_func,
                    "interval",
                    minutes=source.interval_minutes,
                    timezone=PLUGIN_TZ,
                    id=job_id,
                    name=f"外部数据源: {source.name}",
                    replace_existing=True,
                )
                logger.info(
                    f"已注册外部数据源定时任务：{job_id}（每 {source.interval_minutes} 分钟执行）"
                )
            registered_ids.append(job_id)
        except Exception as e:
            logger.error(f"注册外部数据源定时任务失败 ({job_id}): {e}")

    return registered_ids


def register_custom_task(
    cron_expression: str, task_id: str, task_func, description: str = ""
):
    """
    注册自定义定时任务

    Args:
        cron_expression: cron表达式
        task_id: 任务唯一ID
        task_func: 任务函数
        description: 任务描述
    """
    try:
        scheduler.add_job(
            task_func,
            "cron",
            timezone=PLUGIN_TZ,
            **_parse_cron_expression(cron_expression),
            id=task_id,
        )
        logger.info(f"已注册自定义定时任务：{task_id} - {description}")
    except Exception as e:
        logger.error(f"注册自定义定时任务失败：{task_id} - {e}")


def _parse_cron_expression(cron_expr: str) -> dict:
    """
    解析cron表达式
    简化版本，支持常用格式
    """
    parts = cron_expr.split()
    if len(parts) >= 5:
        return {
            "minute": parts[0] if parts[0] != "*" else None,
            "hour": parts[1] if parts[1] != "*" else None,
            "day": parts[2] if parts[2] != "*" else None,
            "month": parts[3] if parts[3] != "*" else None,
            "day_of_week": parts[4] if parts[4] != "*" else None,
        }
    return {}


def list_scheduled_tasks():
    """列出所有已注册的排卡相关定时任务"""
    jobs = scheduler.get_jobs()
    task_list = []

    for job in jobs:
        if (
            job.id in ("clear_arc_person", "cleanup_operation_logs")
            or job.id.startswith("external_source_")
            or job.id in task_manager.registered_tasks
        ):
            task_info = {
                "id": job.id,
                "name": job.name or job.id,
                "next_run": job.next_run_time,
                "trigger": str(job.trigger),
            }
            task_list.append(task_info)

    return task_list


def pause_task(task_id: str) -> bool:
    """暂停指定的定时任务"""
    try:
        scheduler.pause_job(task_id)
        logger.info(f"已暂停定时任务：{task_id}")
        return True
    except Exception as e:
        logger.error(f"暂停定时任务失败：{task_id} - {e}")
        return False


def resume_task(task_id: str) -> bool:
    """恢复指定的定时任务"""
    try:
        scheduler.resume_job(task_id)
        logger.info(f"已恢复定时任务：{task_id}")
        return True
    except Exception as e:
        logger.error(f"恢复定时任务失败：{task_id} - {e}")
        return False


def remove_task(task_id: str) -> bool:
    """移除指定的定时任务"""
    try:
        scheduler.remove_job(task_id)
        task_manager.registered_tasks.pop(task_id, None)
        logger.info(f"已移除定时任务：{task_id}")
        return True
    except Exception as e:
        logger.error(f"移除定时任务失败：{task_id} - {e}")
        return False


class TaskManager:
    """任务管理器类"""

    def __init__(self):
        self.registered_tasks = {}

    def register_task(
        self, task_id: str, task_func, trigger_config: dict, description: str = ""
    ):
        """注册任务到管理器"""
        try:
            job = scheduler.add_job(task_func, **trigger_config, id=task_id)

            self.registered_tasks[task_id] = {
                "job": job,
                "description": description,
                "config": trigger_config,
            }

            logger.info(f"任务管理器注册任务成功：{task_id} - {description}")
            return True
        except Exception as e:
            logger.error(f"任务管理器注册任务失败：{task_id} - {e}")
            return False

    def get_task_status(self, task_id: str) -> dict:
        """获取任务状态"""
        if task_id in self.registered_tasks:
            job = self.registered_tasks[task_id]["job"]
            return {
                "id": task_id,
                "next_run": job.next_run_time,
                "trigger": str(job.trigger),
                "description": self.registered_tasks[task_id]["description"],
            }
        return {"error": f"任务 {task_id} 不存在"}


# 创建全局任务管理器实例
task_manager = TaskManager()
