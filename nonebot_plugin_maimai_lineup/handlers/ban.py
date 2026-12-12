# handlers/ban.py - 封禁管理功能

from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
from nonebot.matcher import Matcher
from nonebot.params import ArgStr, CommandArg
from nonebot_plugin_saa import Text

from ..common import is_group_admin, is_superuser, manageBase
from ..models import BanModel
from ..utils import check_user_ban_status, format_local_dt

# 封禁用户命令
banUser = manageBase.command("banuser")


@banUser.handle()
async def ban_user_pre(matcher: Matcher, event: Event, args: Message = CommandArg()):
    if isinstance(event, GroupMessageEvent):
        if not is_group_admin(event):
            await Text("权限不足，仅群主和管理员支持封禁用户操作！").finish()
    elif not is_superuser(event.get_user_id()):
        await Text("权限不足，仅超级用户可在私聊中使用此命令！").finish()

    if args.extract_plain_text():
        matcher.set_arg("argsfull", args)


@banUser.got(
    "argsfull",
    prompt="请继续按如下格式发送，注意不需要带上中括号：\n[QQ号] [封禁时长（小时为单位，支持小数）] [封禁理由]",
)
async def ban_user(matcher: Matcher, event: Event, argsfull: str = ArgStr()):
    is_group = isinstance(event, GroupMessageEvent)

    if is_group and not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持封禁用户操作！").finish()
    elif not is_group and not is_superuser(event.get_user_id()):
        await Text("权限不足，仅超级用户可在私聊中使用此命令！").finish()

    args = argsfull.strip().split()
    if len(args) < 3:
        await banUser.finish(":( 请按格式发送\n当前状态已经失效，请重新发送命令！")

    uid = str(args[0])
    bantime = args[1]
    reason = " ".join(args[2:])

    if not uid.isdigit():
        await banUser.finish(
            ":( QQ号须为纯数字，请按格式发送\n当前状态已经失效，请重新发送命令！"
        )

    ban_all_scope = False
    if "all" in bantime:
        if is_superuser(event.get_user_id()):
            bantime = bantime.replace("all", "")
            ban_all_scope = True
        else:
            await banUser.finish(
                ":( 仅机器人管理员可在全部群组封禁用户！\n当前状态已经失效，请重新发送命令！"
            )

    try:
        hours = float(bantime)
    except ValueError:
        await banUser.finish(
            ":( 封禁时长须为数字（支持小数），请按格式发送\n当前状态已经失效，请重新发送命令！"
        )

    if is_group:
        scope = "all" if ban_all_scope else str(event.group_id)
    else:
        scope = "all"

    ban_status, ban_msg = check_user_ban_status(uid, scope)
    if ban_status:
        await banUser.finish(
            f":( 用户 {uid} 在该环境下已处于封禁状态，以下是可能有用的信息：\n{ban_msg}\n当前状态已经失效，请重新发送命令！"
        )

    by = str(event.get_user_id())
    result = BanModel.ban_user(uid, scope, hours, by, reason)

    if result:
        ban_info = BanModel.check_ban_status(uid, scope)

        if ban_info:
            tm_from_string = format_local_dt(ban_info.get("issued_at"))
            tm_to_string = format_local_dt(ban_info.get("expire_at"))

            scope_text = "全局" if scope == "all" else f"群 {scope}"
            ret_msg = f"已在{scope_text}封禁用户 {uid} \n于 {tm_from_string} ~ {tm_to_string}\n封禁理由：{reason}"
            await banUser.finish(ret_msg)
        else:
            scope_text = "全局" if scope == "all" else f"群 {scope}"
            await banUser.finish(
                f"已在{scope_text}封禁用户 {uid}，时长 {hours} 小时，但获取详细信息失败"
            )
    else:
        await banUser.finish(f":( 封禁用户 {uid} 失败，请查看日志")


# 解封用户命令
unbanUser = manageBase.command("unbanuser")


@unbanUser.handle()
async def unban_user_pre(matcher: Matcher, event: Event, args: Message = CommandArg()):
    if isinstance(event, GroupMessageEvent):
        if not is_group_admin(event):
            await Text("权限不足，仅群主和管理员支持解封用户操作！").finish()
    elif not is_superuser(event.get_user_id()):
        await Text("权限不足，仅超级用户可在私聊中使用此命令！").finish()

    if args.extract_plain_text():
        matcher.set_arg("argsfull", args)


@unbanUser.got(
    "argsfull",
    prompt="请继续发送你要解封的QQ号！如果是超级用户，可以格式为：QQ号 范围(all或群号)",
)
async def unban_user(matcher: Matcher, event: Event, argsfull: str = ArgStr()):
    is_group = isinstance(event, GroupMessageEvent)

    if is_group and not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持解封用户操作！").finish()
    elif not is_group and not is_superuser(event.get_user_id()):
        await Text("权限不足，仅超级用户可在私聊中使用此命令！").finish()

    args = argsfull.strip().split(" ")
    uid = str(args[0])

    if is_superuser(event.get_user_id()):
        scope = (
            str(args[1])
            if len(args) > 1
            else ("all" if not is_group else str(event.group_id))
        )
    else:
        scope = str(event.group_id) if is_group else "无效范围"

    ban_status, ban_msg = check_user_ban_status(uid, scope)
    if not ban_status:
        scope_text = "全局" if scope == "all" else f"群 {scope}"
        await unbanUser.finish(
            f":( 用户 {uid} 在{scope_text}下未处于封禁状态，以下是可能有用的信息：\n{ban_msg}\n当前状态已经失效，请重新发送命令！"
        )

    result = BanModel.unban_user(uid, scope)

    if result:
        scope_text = "全局" if scope == "all" else f"群 {scope}"
        await unbanUser.finish(
            f":) 已在{scope_text}解封用户 {uid}，如果用户仍然无法操作，那么可能有更高层级的封禁状态！"
        )
    else:
        await unbanUser.finish(f":( 解封用户 {uid} 失败，请查看日志")


# 查询封禁状态命令
banLookup = manageBase.command("banlookup")


@banLookup.handle()
async def ban_lookup(
    matcher: Matcher, event: GroupMessageEvent, args: Message = CommandArg()
):
    scope = str(event.group_id)

    if target_id := args.extract_plain_text():
        _, ban_msg = check_user_ban_status(target_id, scope)
        await banLookup.finish(ban_msg)
    else:
        uid = str(event.sender.user_id)
        _, ban_msg = check_user_ban_status(uid, scope)
        await banLookup.finish(ban_msg)
