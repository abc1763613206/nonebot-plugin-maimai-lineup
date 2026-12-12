# handlers/rollback.py - 数据回滚功能

from nonebot import logger
from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
from nonebot.matcher import Matcher
from nonebot.params import ArgStr, CommandArg
from nonebot_plugin_saa import Text

from ..common import authBase, format_cmd, is_group_admin, manageBase
from ..models import AliasModel, ArcadeModel, LogModel, UserModel
from ..utils import format_local_dt


async def _perform_rollback(
    event: GroupMessageEvent, alias: str, arc_id: str, mode: str
) -> None:
    """执行数据回滚、记录日志与积分并回复结果"""
    group_id = str(event.group_id)
    arcade = ArcadeModel.get_by_id(arc_id)
    if not arcade:
        await Text(":( 未找到对应机厅信息").finish()
        return

    arcade_name = arcade.get("arcadeName", "未知")
    current_count = arcade.get("personCount", 0)

    last_state_info = ArcadeModel.get_last_state_info(arc_id)
    if not last_state_info:
        await Text(f":( {arcade_name} 没有可回滚的历史状态").finish()
        return

    backup_count = last_state_info.get("personCount", 0)
    backup_time_str = format_local_dt(last_state_info.get("backupTime"))

    success, message = ArcadeModel.rollback_to_last_state(
        arc_id, event.sender.nickname, str(event.sender.user_id)
    )

    LogModel.log_operation(
        user_id=str(event.sender.user_id),
        operation_type="rollback",
        details={
            "arcade_name": arcade_name,
            "previous_count": current_count,
            "backup_count": backup_count,
            "backup_time": backup_time_str,
            "nickname": event.sender.nickname,
            "rollback_message": message,
            "mode": mode,
        },
        group_id=group_id,
        arcade_id=arc_id,
        alias=alias,
        result="success" if success else "failed",
        error_msg=message if not success else None,
    )

    if success:
        UserModel.update_activity(
            user_id=str(event.sender.user_id),
            operation_type="rollback",
            nickname=event.sender.nickname,
            group_id=group_id,
            is_valid=True,
        )

        last_operation = arcade.get("lastOperation")
        if last_operation and last_operation.get("user_id"):
            target_user_id = str(last_operation["user_id"])
            if target_user_id != str(event.sender.user_id):
                UserModel.penalize_rollback_target(target_user_id)

        updated_arcade = ArcadeModel.get_by_id(arc_id)
        if updated_arcade:
            person_count = updated_arcade.get("personCount", 0)
            lookup_count = updated_arcade.get("lookupCount", 0)
            last_msg = updated_arcade.get("lastMsg", "尚无更新记录")
            is_readonly = updated_arcade.get("isReadOnly", False)

            operation_hints = (
                f"可发送 {alias}+1 {alias}-1 {alias}=2 等维护排卡数量"
                if not is_readonly
                else "该机厅为只读状态，无法修改人数"
            )
            rollback_hints = (
                f"管理员可发送 {alias}回滚 进行数据回滚\n" if not is_readonly else ""
            )

            await Text(
                f":) 数据回滚成功！\n\n"
                f"{arcade_name} 当前人数为 {person_count} 人\n"
                f"最近更新：{last_msg}\n"
                f"今日本机厅被单独查询 {lookup_count} 次\n\n"
                f"{operation_hints}\n"
                f"{rollback_hints}发送 {format_cmd('help')} 获取帮助"
            ).finish()
        else:
            await Text(f":) {arcade_name} 数据回滚成功！{message}").finish()
    else:
        await Text(f":( {arcade_name} 数据回滚失败：{message}").finish()


# 回滚机厅数据功能（命令模式）
rollbackArc = manageBase.command("rollback", aliases={"数据回滚"})


@rollbackArc.handle()
async def rollback_arc_pre(
    matcher: Matcher, event: GroupMessageEvent, args: Message = CommandArg()
):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持机厅数据回滚操作！").finish()
    if args.extract_plain_text():
        matcher.set_arg("alias", args)


@rollbackArc.got("alias", prompt="请发送要回滚的机厅别名：")
async def rollback_arc(
    matcher: Matcher, event: GroupMessageEvent, alias: str = ArgStr()
):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持机厅数据回滚操作！").finish()

    alias = alias.strip()
    group_id = str(event.group_id)

    aliases = AliasModel.get_by_group(group_id)
    if not aliases:
        await Text(":( 本群数据尚未初始化").finish()
    if alias not in aliases:
        await Text(":( 未找到对应别名").finish()

    await _perform_rollback(event, alias, aliases[alias], mode="command")


# 回滚机厅数据功能（别名匹配模式）
rollbackArcAlias = authBase.on_endswith(("回滚",))


@rollbackArcAlias.handle()
async def rollback_arc_alias(matcher: Matcher, event: GroupMessageEvent):
    group_id = str(event.group_id)
    raw_msg = event.raw_message.strip()

    alias = raw_msg[:-2].strip()
    logger.info(f"rollbackArcAlias: {alias}")

    aliases = AliasModel.get_by_group(group_id)
    if not alias or alias not in aliases:
        return

    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持机厅数据回滚操作！").finish()

    await _perform_rollback(event, alias, aliases[alias], mode="alias_suffix")
