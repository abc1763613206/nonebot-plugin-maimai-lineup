# handlers/alias.py - 别名管理功能

import datetime
import time
from typing import Tuple

from nonebot import logger
from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
from nonebot.exception import MatcherException
from nonebot.matcher import Matcher
from nonebot.params import ArgStr, CommandArg
from nonebot_plugin_saa import Text

from ..common import PLUGIN_TZ, authBase, format_cmd, is_group_admin, manageBase
from ..data_init import fetch_wahlap
from ..models import AliasModel, ArcadeModel, LogModel, MongoManager, UserModel
from ..utils import short_hash


def sync_arcade_from_wahlap(id: str) -> Tuple[bool, str]:
    """从华立原始数据同步到用户可见的机厅表"""
    if len(id) < 2:
        return False, ":( 同步华立数据失败：ID长度过短"

    try:
        mongo = MongoManager.get_instance()

        wahlap_arcade = mongo.db.wahlap_arcades.find_one({"_id": id})

        if not wahlap_arcade:
            fetch_wahlap()
            wahlap_arcade = mongo.db.wahlap_arcades.find_one({"_id": id})

            if not wahlap_arcade:
                return (
                    False,
                    f":( 同步华立数据失败：ID不存在，请确保你的ID来自于 {format_cmd('search')} 搜索得到的机厅",
                )

        wahlap_arcade = dict(wahlap_arcade)
        wahlap_arcade.pop("_id", None)

        existing_arcade = ArcadeModel.get_by_id(id)

        if existing_arcade:
            new_arcade = {
                "machineCount": wahlap_arcade.get(
                    "machineCount", existing_arcade.get("machineCount", 0)
                ),
                "arcadeName": wahlap_arcade.get(
                    "arcadeName", existing_arcade.get("arcadeName", "")
                ),
                "province": wahlap_arcade.get(
                    "province", existing_arcade.get("province", "")
                ),
                "address": wahlap_arcade.get(
                    "address", existing_arcade.get("address", "")
                ),
                "personCount": existing_arcade.get("personCount", 0),
                "lookupCount": existing_arcade.get("lookupCount", 0),
                "lastMsg": existing_arcade.get("lastMsg", "系统同步机台信息"),
                "isReadOnly": existing_arcade.get("isReadOnly", False),
            }
        else:
            new_arcade = {
                "machineCount": wahlap_arcade.get("machineCount", 0),
                "arcadeName": wahlap_arcade.get("arcadeName", ""),
                "province": wahlap_arcade.get("province", ""),
                "address": wahlap_arcade.get("address", ""),
                "personCount": 0,
                "lookupCount": 0,
                "lastMsg": "系统初次同步机台信息",
            }

        ArcadeModel.save(id, new_arcade)
        arcade_name = wahlap_arcade.get("arcadeName", "")

        if existing_arcade:
            return (
                True,
                f":) 同步华立数据成功，机厅名称：{arcade_name}，保留了现有人数信息",
            )
        return True, f":) 同步华立数据成功，机厅名称：{arcade_name}"

    except Exception as e:
        logger.error(f"同步华立数据失败: {e}")
        return False, f":( 同步华立数据失败：{str(e)}"


# 添加机厅帮助提示
addHelp = authBase.on_fullmatch("添加机厅")


@addHelp.handle()
async def add_arc_help(event: GroupMessageEvent):
    await Text(
        f"请按如下方式发送消息以绑定机厅别名：\n{format_cmd('add')} 机厅ID 别名\n"
        f"注意ID应为 {format_cmd('search')} 获得的纯数字，别名不能带空格！机台别名仅在群组范围内生效，之后的别名会覆盖先前的别名！"
    ).finish()


# 删除机厅别名帮助提示
delHelp = authBase.on_fullmatch("删除机厅别名")


@delHelp.handle()
async def del_arc_help(event: GroupMessageEvent):
    await Text(f"请发送 {format_cmd('del')} 以进入交互删除机厅别名流程！").finish()


# 添加机厅别名功能
addArc = manageBase.command("add", aliases={"添加机厅"})


@addArc.handle()
async def add_arc_pre(
    matcher: Matcher, event: GroupMessageEvent, args: Message = CommandArg()
):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持添加机厅！").finish()
    if args.extract_plain_text():
        matcher.set_arg("arcade", args)


@addArc.got(
    "arcade",
    prompt=(
        "请继续按如下方式发送消息以绑定机厅别名：\n机厅ID 别名\n"
        "注意ID应为搜索获得的纯数字（或自定义机厅ID），别名不能带空格！机台别名仅在群组范围内生效，之后的别名会覆盖先前的别名！"
    ),
)
async def add_arc(matcher: Matcher, event: GroupMessageEvent, arcade: str = ArgStr()):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持添加机台！").finish()

    arcade = arcade.strip()
    group_id = str(event.group_id)

    if " " not in arcade:
        await Text(":( 请按照格式发送消息！").finish()

    if "[CQ:" in arcade and ("face,id" not in arcade):
        await Text(":( 请不要整除了表情外的其他花活！").finish()

    try:
        arc_id, alias = arcade.split(" ", 1)

        if "." in alias:
            await Text(":( 别名不能包含特殊字符 . ").finish()
        if alias.startswith("$"):
            await Text(":( 别名不能以 $ 开头").finish()

        if arc_id.isdigit():
            sync_status, sync_msg = sync_arcade_from_wahlap(arc_id)
            logger.info(f"addArc: {arc_id} {alias}")
            logger.info(f"addArc: {sync_status} {sync_msg}")

            if sync_status:
                result = AliasModel.set_alias(group_id, alias, arc_id)
                arcade_info = ArcadeModel.get_by_id(arc_id)
                arcade_name = (
                    arcade_info.get("arcadeName", "") if arcade_info else "未知"
                )

                LogModel.log_operation(
                    user_id=str(event.sender.user_id),
                    operation_type="alias_add",
                    details={
                        "alias": alias,
                        "arcade_name": arcade_name,
                        "is_wahlap_sync": True,
                    },
                    group_id=group_id,
                    arcade_id=arc_id,
                    alias=alias,
                    result="success" if result else "failed",
                )

                if result:
                    UserModel.update_activity(
                        user_id=str(event.sender.user_id),
                        operation_type="alias_add",
                        nickname=event.sender.nickname,
                        group_id=group_id,
                        is_valid=True,
                    )

                await addArc.finish(
                    message=Message(
                        f":) 机厅添加成功\n别名：{alias}\n机厅名称：{arcade_name}"
                    )
                )
            else:
                LogModel.log_operation(
                    user_id=str(event.sender.user_id),
                    operation_type="alias_add",
                    details={
                        "alias": alias,
                        "sync_error": sync_msg,
                        "is_wahlap_sync": True,
                    },
                    group_id=group_id,
                    arcade_id=arc_id,
                    alias=alias,
                    result="failed",
                    error_msg=sync_msg,
                )
                await Text(f"在同步数据的时候发生错误：\n{sync_msg}").finish()
        else:
            arcade_info = ArcadeModel.get_by_id(arc_id)
            if not arcade_info:
                await Text(":( 未找到对应机厅，请确保您的自定义ID正确").finish()

            result = AliasModel.set_alias(group_id, alias, arc_id)
            arcade_name = arcade_info.get("arcadeName", "") if arcade_info else "未知"

            LogModel.log_operation(
                user_id=str(event.sender.user_id),
                operation_type="alias_add",
                details={
                    "alias": alias,
                    "arcade_name": arcade_name,
                    "is_wahlap_sync": False,
                    "is_custom": True,
                },
                group_id=group_id,
                arcade_id=arc_id,
                alias=alias,
                result="success" if result else "failed",
            )

            if result:
                UserModel.update_activity(
                    user_id=str(event.sender.user_id),
                    operation_type="alias_add",
                    nickname=event.sender.nickname,
                    group_id=group_id,
                    is_valid=True,
                )

            await addArc.finish(
                f":) 机厅添加成功\n别名：{alias}\n机厅名称：{arcade_name}"
            )
    except MatcherException:
        raise
    except Exception as e:
        logger.error(e)
        await Text(":( 在添加别名时发生了未被捕捉的错误，请查看日志！").finish()


# 删除机厅别名功能
delArc = manageBase.command("del", aliases={"删除别名"})


@delArc.handle()
async def del_arc_pre(
    matcher: Matcher, event: GroupMessageEvent, args: Message = CommandArg()
):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持删除机台别名！").finish()
    if args.extract_plain_text():
        matcher.set_arg("alias", args)


@delArc.got(
    "alias", prompt="请发送你想要删除的别名，注意删除别名并不会删除对应的机厅！"
)
async def del_arc(matcher: Matcher, event: GroupMessageEvent, alias: str = ArgStr()):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持删除机台别名！").finish()

    alias = alias.strip()
    group_id = str(event.group_id)

    aliases = AliasModel.get_by_group(group_id)

    if not aliases:
        await Text(":( 本群数据尚未初始化").finish()

    if alias not in aliases:
        LogModel.log_operation(
            user_id=str(event.sender.user_id),
            operation_type="alias_delete",
            details={"alias": alias, "reason": "alias_not_found"},
            group_id=group_id,
            alias=alias,
            result="failed",
            error_msg="Alias not found",
        )
        await Text(":( 未找到对应别名").finish()

    arc_id = aliases[alias]
    arcade_info = ArcadeModel.get_by_id(arc_id)
    arcade_name = arcade_info.get("arcadeName", "未知") if arcade_info else "未知"

    result = AliasModel.delete_alias(group_id, alias)

    LogModel.log_operation(
        user_id=str(event.sender.user_id),
        operation_type="alias_delete",
        details={"alias": alias, "arcade_name": arcade_name},
        group_id=group_id,
        arcade_id=arc_id,
        alias=alias,
        result="success" if result else "failed",
    )

    if result:
        await delArc.finish(":) 删除别名成功！")
    else:
        await delArc.finish(":( 删除别名失败，请查看日志！")


# 添加自定义机厅命令
addArcCustom = manageBase.command("addcustom")


@addArcCustom.handle()
async def add_custom_arc_pre(
    matcher: Matcher, event: GroupMessageEvent, args: Message = CommandArg()
):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持添加自定义机厅！").finish()
    if args.extract_plain_text():
        matcher.set_arg("arcade", args)


@addArcCustom.got(
    "arcade",
    prompt="请继续按如下格式发送，注意不需要带上括号（尖括号的内容可选）：\n[机厅名称] [机厅地址] <机厅省份> <机台数（纯数字）>",
)
async def add_custom_arc(
    matcher: Matcher, event: GroupMessageEvent, arcade: str = ArgStr()
):
    if not is_group_admin(event):
        await Text("权限不足，仅群主和管理员支持添加自定义机厅！").finish()

    group_id = str(event.group_id)
    user_id = str(event.sender.user_id)
    nickname = event.sender.nickname
    addcustom_cmd = format_cmd("addcustom")
    arcade_text = arcade.strip().replace(f"{addcustom_cmd} ", "").strip()
    arcade_parts = arcade_text.split(" ")

    try:
        if len(arcade_parts) < 2:
            await Text(":( 请按照格式发送！").finish()

        if "[CQ:" in arcade_parts[0] or "[CQ:" in arcade_parts[1]:
            await Text(":( 请按照格式发送！").finish()

        if len(arcade_parts) == 2:
            arcade_parts.append("未知")

        if len(arcade_parts) == 3:
            arcade_parts.append("0")

        if not str(arcade_parts[3]).isdigit():
            await Text(":( 请检查格式，在机台数处填写纯数字！").finish()

        hash_raw = (
            str(arcade_parts[0])
            + str(arcade_parts[1])
            + str(arcade_parts[2])
            + str(arcade_parts[3])
            + str(time.time())
        )
        arc_hash = short_hash(hash_raw)
        new_arc_id = f"c{group_id}_{arc_hash}"

        now_str = datetime.datetime.now(tz=PLUGIN_TZ).strftime("%Y-%m-%d %H:%M:%S")
        arcade_data = {
            "machineCount": int(arcade_parts[3]),
            "arcadeName": arcade_parts[0],
            "address": arcade_parts[1],
            "province": arcade_parts[2],
            "personCount": 0,
            "lookupCount": 0,
            "lastMsg": f"{now_str} 自定义机厅由 {nickname}({user_id}) 添加",
        }

        logger.info(
            f"addArcCustom: {arcade_parts} {new_arc_id} {arc_hash} {group_id} {user_id}"
        )

        ArcadeModel.save(new_arc_id, arcade_data)

        ret_msg = (
            f":) 添加自定义机厅成功！以下是你的信息：\n"
            f"机厅名称：{arcade_parts[0]}\n"
            f"机厅地址：{arcade_parts[1]}\n"
            f"机台数：{arcade_parts[3]}\n"
            f"省份：{arcade_parts[2]}\n"
            f"机厅ID：{new_arc_id}\n\n"
            f"请保存好你的机厅ID，后续请使用 {format_cmd('add')} {new_arc_id} 别名 的形式进行添加！"
        )

        await addArcCustom.finish(ret_msg)
    except MatcherException:
        raise
    except Exception as e:
        logger.error(e)
        await Text(":( 在添加自定义机厅时发生了未被捕捉的错误，请查看日志！").finish()
