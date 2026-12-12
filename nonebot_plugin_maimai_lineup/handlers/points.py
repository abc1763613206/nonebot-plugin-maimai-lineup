# handlers/points.py - 积分系统功能

from nonebot.adapters import Event
from nonebot.matcher import Matcher
from nonebot_plugin_saa import Text

from ..common import format_cmd, manageBase, plugin_config
from ..models import UserModel

# 查询我的积分命令
getMyPoints = manageBase.command("mypoints", aliases={"我的积分", "积分"})


@getMyPoints.handle()
async def get_my_points(matcher: Matcher, event: Event):
    user_id = str(event.get_user_id())
    user_stats = UserModel.get_user_stats(user_id)

    if not user_stats:
        await Text(":) 您还没有任何操作记录，快去更新排卡吧！").finish()

    points = user_stats.get("points", 0)
    total_ops = user_stats.get("total_operations", 0)
    rank = UserModel.get_user_rank(user_id)
    nickname = user_stats.get("nickname", "未知")

    op_counts = user_stats.get("operation_counts", {})
    person_updates = op_counts.get("person_update", 0)
    lookups = op_counts.get("lookup", 0) + op_counts.get("batch_lookup", 0)

    rank_text = f"第 {rank} 名" if rank else "暂无排名"

    msg = (
        f"📊 您的积分信息\n"
        f"━━━━━━━━━━━━━━\n"
        f"昵称：{nickname}\n"
        f"积分：{points} 分\n"
        f"排名：{rank_text}\n"
        f"━━━━━━━━━━━━━━\n"
        f"总操作次数：{total_ops}\n"
        f"更新排卡：{person_updates} 次\n"
        f"查询机厅：{lookups} 次"
    )

    await Text(msg).finish()


# 积分排行榜命令
getLeaderboard = manageBase.command("leaderboard", aliases={"排行榜", "积分榜"})


@getLeaderboard.handle()
async def get_leaderboard(matcher: Matcher, event: Event):
    limit = plugin_config.maimai_lineup_leaderboard_limit
    leaderboard = UserModel.get_leaderboard(limit=limit)

    if not leaderboard:
        await Text(":( 暂无积分记录").finish()

    lines = [f"🏆 积分排行榜 TOP{limit}", "━━━━━━━━━━━━━━"]

    for i, user in enumerate(leaderboard, 1):
        user_id = user.get("_id", "---")
        nickname = user.get("nickname", "匿名用户")
        points = user.get("points", 0)

        if i == 1:
            prefix = "🥇"
        elif i == 2:
            prefix = "🥈"
        elif i == 3:
            prefix = "🥉"
        else:
            prefix = f"{i}."

        if len(user_id) > 4:
            masked_id = user_id[:2] + "***" + user_id[-2:]
        else:
            masked_id = user_id

        lines.append(f"{prefix} {nickname}({masked_id}) - {points}分")

    lines.append("━━━━━━━━━━━━━━")
    lines.append(f"发送 {format_cmd('mypoints')} 查看自己的积分")

    await Text("\n".join(lines)).finish()
