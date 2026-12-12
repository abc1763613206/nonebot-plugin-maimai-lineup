# handlers/admin.py - 管理员命令

from nonebot import logger
from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.exception import MatcherException
from nonebot.matcher import Matcher
from nonebot.params import ArgStr, CommandArg
from nonebot_plugin_saa import Text

from ..common import (
    BaseVersion,
    format_cmd,
    is_superuser,
    manageBase,
    plugin_config,
)
from ..models import AliasModel, ArcadeModel, LogModel
from ..scheduler_tasks import list_scheduled_tasks, pause_task, resume_task

# 帮助命令
getHelpCommand = manageBase.command("help")


@getHelpCommand.handle()
async def get_help(matcher: Matcher, event: GroupMessageEvent):
    help_link = plugin_config.maimai_lineup_help_link
    if help_link:
        msg = (
            f"当前版本：{BaseVersion}\n"
            f"您可以在使用帮助页面查看详细说明：{help_link}"
        )
    else:
        msg = (
            f"当前版本：{BaseVersion}\n"
            f"常用指令：\n"
            f"- 查询排卡：<别名>几 / <别名>几人 / jtj / {format_cmd('lookup')}\n"
            f"- 更新排卡：<别名>+1 / <别名>-1 / <别名>=人数\n"
            f"- 搜索机厅：{format_cmd('search')} 关键词\n"
            f"- 绑定别名：{format_cmd('add')} 机厅ID 别名（群管理）\n"
            f"- 取消别名：{format_cmd('del')} 别名（群管理）\n"
            f"- 数据回滚：<别名>回滚 或 {format_cmd('rollback')} 别名（群管理）\n"
            f"- 积分排行：{format_cmd('mypoints')} / {format_cmd('leaderboard')}\n"
            "项目仓库：https://github.com/abc1763613206/nonebot-plugin-maimai-lineup"
        )
    await getHelpCommand.finish(message=Message(msg))


# 发送公告命令
sendAnnounce = manageBase.command("sendannounce")


@sendAnnounce.handle()
async def send_announcement(
    matcher: Matcher, bot: Bot, event: Event, args: Message = CommandArg()
):
    uid = event.get_user_id()
    if not is_superuser(uid):
        return

    if msg := args.extract_plain_text():
        fin_msg = "【这是由机器人管理群发的公告】\n\n" + msg
        groups = []

        group_ids = AliasModel.get_all_groups()

        for gid in group_ids:
            try:
                gid_int = int(gid)
                ginfo = await bot.get_group_info(group_id=gid_int)
                await bot.send_group_msg(group_id=gid_int, message=Message(fin_msg))
                groups.append(
                    f"{ginfo['group_name']}({gid}) ({ginfo['member_count']}/{ginfo['max_member_count']})"
                )
            except MatcherException:
                raise
            except Exception as e:
                groups.append(f"[ERROR] {gid} {str(e)}")

        await sendAnnounce.finish(":) 已发送公告到如下群组：\n\n" + "\n".join(groups))
    else:
        await sendAnnounce.finish(":( 请输入公告内容")


# 人工清空所有机台人数命令
clearArcPersonManual = manageBase.command("clearall")


@clearArcPersonManual.handle()
async def clear_arc_person_manual(matcher: Matcher, event: Event):
    user_id = event.get_user_id()
    if not is_superuser(user_id):
        await Text("权限不足，仅超级用户可以执行此操作！").finish()

    try:
        result = ArcadeModel.clear_daily_counts()
        if result:
            await Text(":) 已成功清空所有机台人数！").finish()
        else:
            await Text(":( 清空所有机台人数失败，请查看日志！").finish()
    except MatcherException:
        raise
    except Exception as e:
        logger.error(f"人工清空机台人数时发生错误: {e}")
        await Text(f":( 在清空机台人数时发生了未被捕捉的错误：{str(e)}").finish()


# 单个机厅清空人数功能（仅限 superuser）
clearArcPersonSingle = manageBase.command("clearone", aliases={"清空机厅"})


@clearArcPersonSingle.handle()
async def clear_arc_person_single(
    matcher: Matcher, event: Event, args: Message = CommandArg()
):
    user_id = event.get_user_id()
    if not is_superuser(user_id):
        return

    alias = args.extract_plain_text().strip()
    if not alias:
        await Text(":( 请输入要清空的机厅别名！").finish()
    group_id_value = getattr(event, "group_id", None)
    if group_id_value is None:
        await Text(":( 该命令仅限群聊使用").finish()
    group_id = str(group_id_value)
    aliases = AliasModel.get_by_group(group_id)
    if not aliases or alias not in aliases:
        await Text(":( 未找到对应别名，请检查后重试！").finish()
    arc_id = aliases[alias]

    try:
        result = ArcadeModel.clear_person_count(arc_id)
        if result:
            await Text(f":) {alias}（ID {arc_id}）人数已清空！").finish()
        else:
            await Text(f":( 清空 {alias} 人数失败，请查看日志！").finish()
    except MatcherException:
        raise
    except Exception as e:
        logger.error(f"清空单个机厅人数失败: {e}")
        await Text(f":( 在清空 {alias} 人数时发生错误：{e}").finish()


# 强制更新机厅人数命令（无视只读状态）
forceUpdateArc = manageBase.command("forceupdate", aliases={"强制更新"})


@forceUpdateArc.handle()
async def force_update_pre(
    matcher: Matcher, event: Event, args: Message = CommandArg()
):
    user_id = event.get_user_id()
    if not is_superuser(user_id):
        await Text("权限不足，仅超级用户可以强制更新机厅数据！").finish()
    if args.extract_plain_text():
        matcher.set_arg("force_args", args)


@forceUpdateArc.got(
    "force_args",
    prompt="请按照格式发送：机厅ID 人数 操作类型(set/add/subtract) [额外信息]\n例如：12345 10 set 来自某API\n注意：此操作会无视只读状态",
)
async def force_update(
    matcher: Matcher, event: Event, force_args: str = ArgStr()
):
    user_id = event.get_user_id()
    if not is_superuser(user_id):
        await Text("权限不足，仅超级用户可以强制更新机厅数据！").finish()

    force_args = force_args.strip()
    args_list = force_args.split(" ")

    if len(args_list) < 3:
        await Text(":( 参数不足，请按照格式发送").finish()

    try:
        arc_id = args_list[0]
        count = int(args_list[1])
        operation_type = args_list[2].lower()
        extra_info = " ".join(args_list[3:]) if len(args_list) > 3 else None

        if operation_type not in ["set", "add", "subtract"]:
            await Text(":( 操作类型必须为 set、add 或 subtract").finish()

        if count < 0:
            await Text(":( 人数不能为负数").finish()

        arcade = ArcadeModel.get_by_id(arc_id)
        if not arcade:
            await Text(f":( 未找到机厅 ID：{arc_id}").finish()

        arcade_name = arcade.get("arcadeName", "未知")
        is_readonly = arcade.get("isReadOnly", False)
        current_count = arcade.get("personCount", 0)

        result = ArcadeModel.force_update_person_count(
            arc_id,
            count,
            source="管理员强制更新",
            operation_type=operation_type,
            extra_info=extra_info,
        )

        LogModel.log_operation(
            user_id=str(user_id),
            operation_type="force_update",
            details={
                "arcade_name": arcade_name,
                "operation_type": operation_type,
                "count": count,
                "previous_count": current_count,
                "extra_info": extra_info,
                "is_readonly": is_readonly,
                "source": "管理员强制更新",
            },
            group_id=(
                str(getattr(event, "group_id"))
                if getattr(event, "group_id", None) is not None
                else None
            ),
            arcade_id=arc_id,
            result="success" if result else "failed",
        )

        if result:
            updated_arcade = ArcadeModel.get_by_id(arc_id)
            if updated_arcade:
                new_count = updated_arcade.get("personCount", 0)
                operation_text = {
                    "set": f"设定为 {count} 人",
                    "add": f"增加 {count} 人",
                    "subtract": f"减少 {count} 人",
                }[operation_type]

                await forceUpdateArc.finish(
                    f":) 强制更新成功！\n{arcade_name} 人数已{operation_text}，当前共有 {new_count} 人"
                )
            else:
                await forceUpdateArc.finish(f":) {arcade_name} 强制更新成功！")
        else:
            await forceUpdateArc.finish(f":( {arcade_name} 强制更新失败，请查看日志！")

    except ValueError:
        await Text(":( 人数必须为整数").finish()
    except MatcherException:
        raise
    except Exception as e:
        logger.error(f"强制更新机厅数据时发生错误: {e}")
        await Text(f":( 强制更新时发生了未被捕捉的错误：{str(e)}").finish()


# 设置机厅只读状态命令
setReadOnly = manageBase.command("setreadonly", aliases={"设置只读"})


@setReadOnly.handle()
async def set_readonly_pre(
    matcher: Matcher, event: GroupMessageEvent, args: Message = CommandArg()
):
    if not is_superuser(event.sender.user_id):
        await Text("权限不足，仅超级管理员支持设置机厅只读状态！").finish()
    if args.extract_plain_text():
        matcher.set_arg("readonly_args", args)


@setReadOnly.got(
    "readonly_args",
    prompt="请按照格式发送：机厅别名 只读状态(true或false)\n例如：某机厅 true",
)
async def set_readonly(
    matcher: Matcher, event: GroupMessageEvent, readonly_args: str = ArgStr()
):
    if not is_superuser(event.sender.user_id):
        await Text("权限不足，仅超级管理员支持设置机厅只读状态！").finish()

    readonly_args = readonly_args.strip()
    group_id = str(event.group_id)

    if " " not in readonly_args:
        await Text(":( 请按照格式发送消息！").finish()

    try:
        alias, status_str = readonly_args.split(" ", 1)
        status_str = status_str.strip().lower()

        if status_str not in ["true", "false"]:
            await Text(":( 只读状态必须为 true 或 false").finish()

        is_readonly = status_str == "true"

        aliases = AliasModel.get_by_group(group_id)
        if not aliases:
            await Text(":( 本群数据尚未初始化").finish()
        if alias not in aliases:
            await Text(":( 未找到对应别名").finish()

        arc_id = aliases[alias]
        arcade = ArcadeModel.get_by_id(arc_id)
        if not arcade:
            await Text(":( 未找到对应机厅信息").finish()

        result = ArcadeModel.set_readonly_status(arc_id, is_readonly)

        arcade_name = arcade.get("arcadeName", "未知")
        status_text = "只读" if is_readonly else "可写"

        LogModel.log_operation(
            user_id=str(event.sender.user_id),
            operation_type="set_readonly",
            details={
                "alias": alias,
                "arcade_name": arcade_name,
                "is_readonly": is_readonly,
                "status_text": status_text,
            },
            group_id=group_id,
            arcade_id=arc_id,
            alias=alias,
            result="success" if result else "failed",
        )

        if result:
            await setReadOnly.finish(f":) {arcade_name} 已设置为{status_text}状态")
        else:
            await setReadOnly.finish(f":( 设置 {arcade_name} 状态失败，请查看日志！")

    except MatcherException:
        raise
    except Exception as e:
        logger.error(e)
        await Text(":( 在设置机厅只读状态时发生了未被捕捉的错误，请查看日志！").finish()


# 定时任务管理命令
taskManager = manageBase.command("tasks", aliases={"任务管理"})


@taskManager.handle()
async def task_manager_pre(
    matcher: Matcher, event: Event, args: Message = CommandArg()
):
    user_id = event.get_user_id()
    if not is_superuser(user_id):
        await Text("权限不足，仅超级用户可以管理定时任务！").finish()
    if args.extract_plain_text():
        matcher.set_arg("task_args", args)


@taskManager.got(
    "task_args",
    prompt="请选择操作：\nlist - 列出所有任务\npause [任务ID] - 暂停任务\nresume [任务ID] - 恢复任务\n例如：list",
)
async def task_manager(
    matcher: Matcher, event: Event, task_args: str = ArgStr()
):
    user_id = event.get_user_id()
    if not is_superuser(user_id):
        await Text("权限不足，仅超级用户可以管理定时任务！").finish()

    task_tokens = task_args.strip().split()
    if not task_tokens:
        await Text(":( 请输入有效的操作命令").finish()

    operation = task_tokens[0].lower()

    try:
        if operation == "list":
            tasks = list_scheduled_tasks()
            if not tasks:
                await taskManager.finish(":( 当前没有运行的相关定时任务")

            task_info = []
            for task in tasks:
                next_run = (
                    task["next_run"].strftime("%Y-%m-%d %H:%M:%S")
                    if task["next_run"]
                    else "未计划"
                )
                task_info.append(
                    f"ID: {task['id']}\n下次运行: {next_run}\n触发器: {task['trigger']}"
                )

            result = "当前定时任务列表：\n\n" + "\n\n".join(task_info)
            await taskManager.finish(result)

        elif operation == "pause":
            if len(task_tokens) < 2:
                await Text(":( 请指定要暂停的任务ID").finish()

            task_id = task_tokens[1]
            success = pause_task(task_id)
            if success:
                await taskManager.finish(f":) 已暂停任务：{task_id}")
            else:
                await taskManager.finish(f":( 暂停任务失败：{task_id}")

        elif operation == "resume":
            if len(task_tokens) < 2:
                await Text(":( 请指定要恢复的任务ID").finish()

            task_id = task_tokens[1]
            success = resume_task(task_id)
            if success:
                await taskManager.finish(f":) 已恢复任务：{task_id}")
            else:
                await taskManager.finish(f":( 恢复任务失败：{task_id}")

        else:
            await Text(":( 未知操作，支持的操作：list, pause, resume").finish()

    except MatcherException:
        raise
    except Exception as e:
        logger.error(f"定时任务管理操作失败: {e}")
        await Text(f":( 操作失败：{str(e)}").finish()
