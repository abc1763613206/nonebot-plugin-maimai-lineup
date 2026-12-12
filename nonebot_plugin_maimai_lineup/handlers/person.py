# handlers/person.py - 人数操作功能

import base64
import json
import re
from typing import Any

from nonebot import logger, on_message
from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
from nonebot.matcher import Matcher
from nonebot.params import RegexGroup
from nonebot.rule import to_me
from nonebot_plugin_saa import Text

from ..common import (
    BaseVersion,
    authBase,
    format_cmd,
    format_duration_hours,
    manageBase,
    plugin_config,
    random_hint,
    service_rule,
)
from ..models import AliasModel, ArcadeModel, BanModel, LogModel, UserModel
from ..utils import check_ban_notify_limit, check_rate_limit, check_user_ban_status

# 常量定义
OP_MAP = {
    "+": ["＋", "加", "➕"],
    "-": ["－", "减", "➖"],
    "=": ["设定", "设置", "＝", "🟰"],
}

LOOKUP_SUFFIX = [
    "有多少人",
    "有几人",
    "有几卡",
    "多少人",
    "多少卡",
    "几人",
    "jr",
    "几卡",
    "几",
    "j",
]


def build_arc_rep_identifier(arcade_id: str, user_id: str) -> str:
    """构建 #MAIARCREP 标识符"""
    raw = json.dumps({"a": arcade_id, "u": user_id}, ensure_ascii=True)
    encoded = base64.b64encode(raw.encode("utf-8")).decode("utf-8")
    return f"#MAIARCREP{encoded}"


def parse_arc_rep_identifier(text: str):
    """解析 #MAIARCREP 标识符，返回 (arcade_id, user_id) 或 None"""
    if "#MAIARCREP" not in text:
        return None
    try:
        encoded = text.split("#MAIARCREP")[1].strip()
        match = re.match(r"^([A-Za-z0-9+/=]+)", encoded)
        if not match:
            return None
        decoded = base64.b64decode(match.group(1)).decode("utf-8")
        data = json.loads(decoded)
        arcade_id = data.get("a", "")
        user_id = data.get("u", "")
        if not arcade_id or not user_id:
            return None
        return arcade_id, user_id
    except Exception:
        return None


ARC_REP_HINT = "\n\n回复这条消息可以对卡数进行补充说明（如统计范围），仅更新卡数本人回复有效。"


# 设置机厅人数功能
setArcPerson = authBase.on_regex(
    r"^(.+)?\s?(设置|设定|🟰|＝|=|加|➕|＋|\+|减|➖|－|-)\s?([0-9]+|＋|\+|－|-)(人|卡)?$"
)


@setArcPerson.handle()
async def set_arc_person(
    matcher: Matcher, event: GroupMessageEvent, reg: tuple[Any, ...] = RegexGroup()
):
    logger.info(f"setArcPerson: {reg}")
    group_id = str(event.group_id)

    arc_name = reg[0].strip() if reg[0] else None
    operation = reg[1].strip() if reg[1] else None
    num_str = reg[2].strip() if reg[2] else None

    aliases = AliasModel.get_by_group(group_id)
    if not arc_name or arc_name not in aliases:
        return

    arc_id = aliases[arc_name]

    op = None
    for key, values in OP_MAP.items():
        if operation in values or operation == key:
            op = key
            break

    if not op:
        return

    if not num_str:
        return
    num_str = num_str.replace("＋", "+").replace("－", "-")

    if op == "+" and num_str == "+":
        num = 1
    elif op == "-" and num_str == "-":
        num = 1
    elif num_str.isdigit():
        num = int(num_str)
    else:
        return

    user_id = str(event.sender.user_id)
    scope = str(event.group_id)
    ban_status, ban_msg = check_user_ban_status(user_id, scope)

    if ban_status:
        if not check_ban_notify_limit(user_id):
            return
        ret_msg = (
            ":( 您在当前环境下处于封禁状态，暂时无法更新排卡数。\n"
            "如果您确信您本次上报没有问题，请让群组里的其他人帮您更新 :)\n"
            f"以下是可能对您有用的信息：\n{ban_msg}"
        )
        await Text(ret_msg).finish()

    # 频次限制检查：单用户所有操作
    if not check_rate_limit(user_id):
        ban_hours = plugin_config.maimai_lineup_rate_limit_ban_hours
        try:
            BanModel.ban_user(user_id, scope, ban_hours, "system", "频繁操作")
            UserModel.penalize_rate_limit(user_id)
            UserModel.reset_points(user_id, "因频繁操作被封禁")
            logger.info(
                f"自动封禁用户 {user_id} 在群 {scope}（{ban_hours}小时）：频繁操作"
            )
        except Exception as e:
            logger.error(f"自动封禁失败: {e}")
        duration_text = format_duration_hours(ban_hours)
        await Text(f":( 该账号没有正常登出，请{duration_text}后再试").finish()

    arcade = ArcadeModel.get_by_id(arc_id)
    if not arcade:
        await Text(
            f":( 未找到对应机厅信息，数据库逻辑可能出现了错误，请联系{plugin_config.maimai_lineup_contact_info}"
        ).finish()

    arcade_name = arcade.get("arcadeName", "未知")
    current_count = arcade.get("personCount", 0)
    max_diff = plugin_config.maimai_lineup_max_diff

    if op == "+":
        if num <= 0 or num > max_diff:
            LogModel.log_operation(
                user_id=user_id,
                operation_type="person_update",
                details={"operation": "add", "count": num, "reason": "invalid_count"},
                group_id=group_id,
                arcade_id=arc_id,
                alias=arc_name,
                result="failed",
                error_msg=f"Invalid count: {num}",
            )
            await Text(":( 请勿乱玩 bot！(╯‵□′)╯︵┻━┻").finish()

        result = ArcadeModel.update_person_count(
            arc_id, num, event.sender.nickname, user_id, "添加了"
        )

        if result == "readonly":
            LogModel.log_operation(
                user_id=user_id,
                operation_type="person_update",
                details={
                    "operation": "add",
                    "count": num,
                    "reason": "readonly_rejected",
                },
                group_id=group_id,
                arcade_id=arc_id,
                alias=arc_name,
                result="failed",
                error_msg="Arcade is read-only",
            )
            await Text(f":( {arcade_name} 为只读机厅，无法修改人数").finish()

        LogModel.log_operation(
            user_id=user_id,
            operation_type="person_update",
            details={
                "operation": "add",
                "count": num,
                "previous_count": current_count,
                "arcade_name": arcade_name,
                "nickname": event.sender.nickname,
            },
            group_id=group_id,
            arcade_id=arc_id,
            alias=arc_name,
            result="success" if result else "failed",
        )

        if result:
            UserModel.update_activity(
                user_id=user_id,
                operation_type="person_update",
                nickname=event.sender.nickname,
                group_id=group_id,
                is_valid=True,
            )

        updated_arcade = ArcadeModel.get_by_id(arc_id)
        identifier = build_arc_rep_identifier(arc_id, user_id)
        if updated_arcade:
            new_count = updated_arcade.get("personCount", 0)
            await Text(
                f":) {arcade_name} 人数已增加 {num} 人，当前共有 {new_count} 人{ARC_REP_HINT}{random_hint()}\n{identifier}"
            ).finish()
        else:
            await Text(
                f":) {arcade_name} 人数已增加 {num} 人{ARC_REP_HINT}{random_hint()}\n{identifier}"
            ).finish()

    elif op == "-":
        if num <= 0 or num > max_diff:
            LogModel.log_operation(
                user_id=user_id,
                operation_type="person_update",
                details={
                    "operation": "subtract",
                    "count": num,
                    "reason": "invalid_count",
                },
                group_id=group_id,
                arcade_id=arc_id,
                alias=arc_name,
                result="failed",
                error_msg=f"Invalid count: {num}",
            )
            await Text(":( 请勿乱玩 bot！(╯‵□′)╯︵┻━┻").finish()

        original_num = num
        num = min(num, current_count)

        result = ArcadeModel.update_person_count(
            arc_id, num, event.sender.nickname, user_id, "减少了"
        )

        if result == "readonly":
            LogModel.log_operation(
                user_id=user_id,
                operation_type="person_update",
                details={
                    "operation": "subtract",
                    "count": num,
                    "reason": "readonly_rejected",
                },
                group_id=group_id,
                arcade_id=arc_id,
                alias=arc_name,
                result="failed",
                error_msg="Arcade is read-only",
            )
            await Text(f":( {arcade_name} 为只读机厅，无法修改人数").finish()

        LogModel.log_operation(
            user_id=user_id,
            operation_type="person_update",
            details={
                "operation": "subtract",
                "count": num,
                "original_count": original_num,
                "previous_count": current_count,
                "arcade_name": arcade_name,
                "nickname": event.sender.nickname,
            },
            group_id=group_id,
            arcade_id=arc_id,
            alias=arc_name,
            result="success" if result else "failed",
        )

        if result:
            UserModel.update_activity(
                user_id=user_id,
                operation_type="person_update",
                nickname=event.sender.nickname,
                group_id=group_id,
                is_valid=True,
            )

        updated_arcade = ArcadeModel.get_by_id(arc_id)
        identifier = build_arc_rep_identifier(arc_id, user_id)
        if updated_arcade:
            new_count = updated_arcade.get("personCount", 0)
            await Text(
                f":) {arcade_name} 人数已减少 {num} 人，当前共有 {new_count} 人{ARC_REP_HINT}{random_hint()}\n{identifier}"
            ).finish()
        else:
            await Text(
                f":) {arcade_name} 人数已减少 {num} 人{ARC_REP_HINT}{random_hint()}\n{identifier}"
            ).finish()

    elif op == "=":
        if abs(current_count - num) > max_diff:
            LogModel.log_operation(
                user_id=user_id,
                operation_type="person_update",
                details={
                    "operation": "set",
                    "count": num,
                    "previous_count": current_count,
                    "reason": "diff_too_large",
                },
                group_id=group_id,
                arcade_id=arc_id,
                alias=arc_name,
                result="failed",
                error_msg=f"Diff too large: {abs(current_count - num)}",
            )
            await Text(":( 请勿乱玩 bot！(╯‵□′)╯︵┻━┻").finish()

        result = ArcadeModel.update_person_count(
            arc_id, num, event.sender.nickname, user_id, "设定为"
        )

        if result == "readonly":
            LogModel.log_operation(
                user_id=user_id,
                operation_type="person_update",
                details={
                    "operation": "set",
                    "count": num,
                    "reason": "readonly_rejected",
                },
                group_id=group_id,
                arcade_id=arc_id,
                alias=arc_name,
                result="failed",
                error_msg="Arcade is read-only",
            )
            await Text(f":( {arcade_name} 为只读机厅，无法修改人数").finish()

        LogModel.log_operation(
            user_id=user_id,
            operation_type="person_update",
            details={
                "operation": "set",
                "count": num,
                "previous_count": current_count,
                "arcade_name": arcade_name,
                "nickname": event.sender.nickname,
            },
            group_id=group_id,
            arcade_id=arc_id,
            alias=arc_name,
            result="success" if result else "failed",
        )

        if result:
            UserModel.update_activity(
                user_id=user_id,
                operation_type="person_update",
                nickname=event.sender.nickname,
                group_id=group_id,
                is_valid=True,
            )

        identifier = build_arc_rep_identifier(arc_id, user_id)
        await Text(
            f":) {arcade_name} 人数已设定为 {num} 人{ARC_REP_HINT}{random_hint()}\n{identifier}"
        ).finish()


# 回复补充说明处理
_reply_rule = to_me() & service_rule if service_rule is not None else to_me()
arcRepReply = on_message(rule=_reply_rule, priority=0, block=False)


@arcRepReply.handle()
async def handle_arc_rep_reply(event: GroupMessageEvent):
    """处理用户回复机厅卡数消息的补充说明"""
    if not event.reply:
        return

    try:
        reply_msg = event.reply.message.extract_plain_text()
    except Exception:
        return

    if not reply_msg:
        return

    parsed = parse_arc_rep_identifier(reply_msg)
    if not parsed:
        return

    arcade_id, original_user_id = parsed
    replier_user_id = str(event.sender.user_id)

    if replier_user_id != original_user_id:
        await Text(":( 仅更新卡数本人可以回复补充说明").finish()
        return

    arcade = ArcadeModel.get_by_id(arcade_id)
    if not arcade:
        await Text(":( 未找到对应机厅信息").finish()
        return

    last_operation = arcade.get("lastOperation")
    if not last_operation:
        await Text(":( 该机厅尚无更新记录，无法补充说明").finish()
        return

    last_user_id = str(last_operation.get("user_id", ""))
    if last_user_id != replier_user_id:
        await Text(
            ":( 该机厅已有他人更新卡数，您的补充说明已过期，请重新更新卡数后再补充说明"
        ).finish()
        return

    note = event.message.extract_plain_text().strip()
    note = note.replace("\n", " ").replace("\r", " ")
    if not note:
        ArcadeModel.set_person_note(arcade_id, "")
        await Text(":) 已清除该机厅的卡数补充说明").finish()
        return

    max_note_len = plugin_config.maimai_lineup_max_note_length
    if len(note) > max_note_len:
        await Text(f":( 补充说明内容过长，请控制在{max_note_len}字以内").finish()
        return

    ArcadeModel.set_person_note(arcade_id, note)
    arcade_name = arcade.get("arcadeName", "未知")
    await Text(
        f":) {arcade_name} 的卡数补充说明已更新：{note}\n"
        "你可以回复原来带有行末标识符的消息来进行修改，用空消息直接回复可以清除补充说明"
    ).finish()


# 查询机厅人数功能
getArcPerson = authBase.on_endswith(tuple(LOOKUP_SUFFIX))


@getArcPerson.handle()
async def get_arc_person(matcher: Matcher, event: GroupMessageEvent):
    group_id = str(event.group_id)
    raw_msg = event.raw_message.strip()

    arc_name, suffix = None, None
    for s in LOOKUP_SUFFIX:
        if raw_msg.endswith(s):
            arc_name = raw_msg[: -len(s)].strip()
            suffix = s
            break

    logger.info(f"getArcPerson: {arc_name} {suffix}")

    aliases = AliasModel.get_by_group(group_id)

    if not arc_name or arc_name not in aliases:
        return

    arc_id = aliases[arc_name]
    arcade = ArcadeModel.get_by_id(arc_id)
    if not arcade:
        return

    ArcadeModel.increment_lookup_count(arc_id)

    arcade_name = arcade.get("arcadeName", "未知")
    person_count = arcade.get("personCount", 0)
    lookup_count = arcade.get("lookupCount", 0)
    last_msg = arcade.get("lastMsg", "尚无更新记录")

    LogModel.log_operation(
        user_id=str(event.sender.user_id),
        operation_type="lookup",
        details={
            "arcade_name": arcade_name,
            "person_count": person_count,
            "lookup_count": lookup_count,
        },
        group_id=group_id,
        arcade_id=arc_id,
        alias=arc_name,
        result="success",
    )

    UserModel.update_activity(
        user_id=str(event.sender.user_id),
        operation_type="lookup",
        nickname=event.sender.nickname,
        group_id=group_id,
        is_valid=True,
    )

    is_readonly = arcade.get("isReadOnly", False)
    operation_hints = (
        f"可发送 {arc_name}+1 {arc_name}-1 {arc_name}=2 等维护排卡数量"
        if not is_readonly
        else "该机厅为只读状态，无法修改人数"
    )
    rollback_hints = (
        f"管理员可发送 {arc_name}回滚 进行数据回滚\n" if not is_readonly else ""
    )

    person_note = arcade.get("personNote", "")
    note_str = f"（{person_note}）" if person_note else ""

    await Text(
        f"{arcade_name} 当前人数为 {person_count} 人{note_str}\n"
        f"最近更新：{last_msg}\n"
        f"今日本机厅被单独查询 {lookup_count} 次\n\n"
        f"{operation_hints}\n"
        f"{rollback_hints}发送 {format_cmd('help')} 获取帮助{random_hint()}"
    ).finish()


# 批量查询机厅人数功能
getArcPersonMulti = authBase.on_fullmatch(("jtj", "机厅几人", "机厅几", "几卡"))
getArcPersonMultiCommand = manageBase.command("lookup")


@getArcPersonMulti.handle()
@getArcPersonMultiCommand.handle()
async def get_arc_person_multi(matcher: Matcher, event: GroupMessageEvent):
    group_id = str(event.group_id)

    aliases = AliasModel.get_by_group(group_id)
    if not aliases:
        await Text(":( 本群尚未绑定任何机厅" + random_hint()).finish()

    arcades_map = {}
    for alias, arc_id in aliases.items():
        if arc_id not in arcades_map:
            arcades_map[arc_id] = alias
        else:
            arcades_map[arc_id] += "、" + alias

    arcade_ids = list(arcades_map.keys())
    arcades_data = ArcadeModel.get_by_ids(arcade_ids)

    results = []
    arcade_details = []
    for arc_id, alias in arcades_map.items():
        arcade = arcades_data.get(arc_id)
        if arcade:
            arcade_name = arcade.get("arcadeName", "未知")
            person_count = arcade.get("personCount", 0)
            last_msg = arcade.get("lastMsg", "尚无更新记录")
            is_readonly = arcade.get("isReadOnly", False)
            person_note = arcade.get("personNote", "")

            note_str = f"（{person_note}）" if person_note else ""
            results.append(
                f"{arcade_name}({alias}) 当前人数为 {person_count} 人{note_str}\n最近更新：{last_msg}"
            )
            arcade_details.append(
                {
                    "arcade_name": arcade_name,
                    "alias": alias,
                    "person_count": person_count,
                    "is_readonly": is_readonly,
                }
            )

    LogModel.log_operation(
        user_id=str(event.sender.user_id),
        operation_type="batch_lookup",
        details={"arcade_count": len(arcade_details)},
        group_id=group_id,
        result="success",
    )

    UserModel.update_activity(
        user_id=str(event.sender.user_id),
        operation_type="batch_lookup",
        nickname=event.sender.nickname,
        group_id=group_id,
        is_valid=True,
    )

    await matcher.finish(
        message=Message(
            "本群目前绑定的机厅：\n"
            + "\n\n".join(results)
            + "\n\n当前版本："
            + BaseVersion
            + random_hint("\n")
        )
    )
