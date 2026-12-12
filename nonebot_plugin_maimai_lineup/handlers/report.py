# handlers/report.py - 年度报告查询

import datetime

from nonebot.adapters.onebot.v11 import GroupMessageEvent, MessageEvent
from nonebot.matcher import Matcher
from nonebot_plugin_saa import Text

from ..common import PLUGIN_TZ, authBase, plugin_config
from ..models import AnnualReportModel


def _get_target_report_year() -> int:
    """获取年度报告查询目标年份"""
    if plugin_config.maimai_lineup_annual_report_year is not None:
        return plugin_config.maimai_lineup_annual_report_year
    return datetime.datetime.now(tz=PLUGIN_TZ).year - 1


def _build_report_reply(year: int, report: dict) -> str:
    """组装年度报告回复文本"""
    msg_parts = [f"📊 {year} 年度"]
    if report.get("report_text"):
        msg_parts.append(report["report_text"].strip())
    if report.get("llm_analysis"):
        header = plugin_config.maimai_lineup_annual_report_llm_header
        if header:
            msg_parts.append(f"\n{header}")
        msg_parts.append(report["llm_analysis"])
    return "\n".join(msg_parts)


# 我的排卡年度报告
my_report = authBase.on_fullmatch(("我的排卡年度报告", "我的年度报告"))


@my_report.handle()
async def handle_my_report(matcher: Matcher, event: MessageEvent):
    user_id = str(event.user_id)
    year = _get_target_report_year()

    report = AnnualReportModel.get_report("user", user_id, year)
    if not report:
        await Text("(QwQ) 数据样本量似乎不足呢...新的一年要加油哦！").finish()
        return

    await Text(_build_report_reply(year, report)).finish()


# 群组排卡年度报告
group_report = authBase.on_fullmatch(("群组排卡年度报告", "群年度报告"))


@group_report.handle()
async def handle_group_report(matcher: Matcher, event: GroupMessageEvent):
    group_id = str(event.group_id)
    year = _get_target_report_year()

    report = AnnualReportModel.get_report("group", group_id, year)
    if not report:
        await Text("(QwQ) 这里的记录空空如也...新的一年要加油哦！").finish()
        return

    await Text(_build_report_reply(year, report)).finish()
