# handlers/search.py - 搜索机厅功能

from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Message
from nonebot.matcher import Matcher
from nonebot.params import ArgPlainText, CommandArg
from nonebot_plugin_saa import Text

from ..common import format_cmd, manageBase, plugin_config
from ..data_init import fetch_wahlap
from ..models import ArcadeModel, LogModel, MongoManager

# 搜索机厅功能
searchArc = manageBase.command("search", aliases={"搜索机厅"})


@searchArc.handle()
async def search_arc_pre(
    matcher: Matcher, event: Event, args: Message = CommandArg()
):
    if args.extract_plain_text():
        matcher.set_arg("keywords", args)


@searchArc.got(
    "keywords", prompt="请输入要搜索的机厅关键词，支持使用空格隔开同时搜索："
)
async def search_arc(
    matcher: Matcher, event: Event, keywords: str = ArgPlainText()
):
    keywords = keywords.strip().lower()

    if "search_results" in matcher.state:
        if keywords in ["n", "p", "q"] or str(keywords).isdigit():
            await handle_pagination_command(matcher, keywords)
        else:
            await Text(
                ":( 输入出错！这可能是因为您在没有退出搜索翻页状态下输入了其他命令。\n搜索状态已经退出，请您重新发送命令进行其他操作！"
            ).finish()
        return

    search_cmd = format_cmd("search").lower()
    cmd_prefixes = [f"{search_cmd} ", "搜索机厅 ", search_cmd, "搜索机厅"]
    for prefix in cmd_prefixes:
        if keywords.startswith(prefix):
            keywords = keywords[len(prefix) :].strip()

    if len(keywords) < 2:
        await Text(":( 关键词长度过短，请输入至少两个字符").finish()

    kwds = keywords.split(" ")
    results = ArcadeModel.search(kwds)

    LogModel.log_operation(
        user_id=str(event.get_user_id()),
        operation_type="search",
        details={
            "keywords": keywords,
            "keyword_list": kwds,
            "result_count": len(results),
        },
        group_id=(
            str(getattr(event, "group_id"))
            if getattr(event, "group_id", None) is not None
            else None
        ),
        result="success" if results else "no_results",
    )

    if not results:
        location_url = plugin_config.maimai_lineup_wahlap_location_url
        addcustom_cmd = format_cmd("addcustom")
        contact_info = plugin_config.maimai_lineup_contact_info
        await Text(
            ":( 未找到相关机厅\n\n"
            f"目前华立相关的数据全部来源自 {location_url} ，请检查您搜索的机厅是否有在这里注册。\n"
            "如果您坚持要添加一个不在华立列表的自定义机厅（会生成一个带有群组标识的独立代号，并且无法出现在搜索结果内），"
            f"请发送指令 {addcustom_cmd} （这不是添加别名！后面不要带任何参数！）后按照引导进行操作。\n"
            f"如果您确信这是一个错误（比如在华立的列表里找到了机厅并且再三确认自己没有输错关键词），请联系{contact_info}！"
        ).finish()

    page_size = plugin_config.maimai_lineup_search_page_size
    add_cmd = format_cmd("add")

    if len(results) <= page_size:
        formatted_results = []
        for arcade in results:
            formatted_results.append(
                f"{arcade.get('arcadeName', '')}\n"
                f"ID：{arcade.get('_id', '')}\n"
                f"地址：{arcade.get('address', '')}\n"
                f"机台数：{arcade.get('machineCount', 0)}"
            )

        ret = (
            "返回的机厅如下：\n\n"
            + "\n\n".join(formatted_results)
            + f"\n\n如需要在本群添加别名，请使用命令 {add_cmd} ID 别名\n"
            "注意ID应为上面返回的纯数字，别名不能带空格！"
        )
        await Text(ret).finish()
    else:
        matcher.state["search_results"] = results
        matcher.state["page"] = 1
        matcher.state["page_size"] = page_size
        matcher.state["kwds"] = keywords

        await show_search_results(matcher)


async def handle_pagination_command(matcher: Matcher, page_cmd: str):
    """单独处理分页命令"""
    page_cmd = page_cmd.strip().lower()

    results = matcher.state.get("search_results", [])
    current_page = matcher.state.get("page", 1)
    page_size = matcher.state.get("page_size", plugin_config.maimai_lineup_search_page_size)
    total_pages = (len(results) + page_size - 1) // page_size

    if page_cmd == "q":
        await Text(":) 已退出搜索状态").finish()

    elif page_cmd == "n":
        if current_page < total_pages:
            matcher.state["page"] = current_page + 1
            await show_search_results(matcher)
        else:
            await Text(f":( 已经是最后一页了 ({current_page}/{total_pages})").reject()

    elif page_cmd == "p":
        if current_page > 1:
            matcher.state["page"] = current_page - 1
            await show_search_results(matcher)
        else:
            await Text(f":( 已经是第一页了 (1/{total_pages})").reject()

    elif page_cmd.isdigit():
        page_num = int(page_cmd)
        if 1 <= page_num <= total_pages:
            matcher.state["page"] = page_num
            await show_search_results(matcher)
        elif len(results) > 0 and any(
            str(arcade.get("_id", "")) == page_cmd for arcade in results
        ):
            await Text(
                f"如需添加机厅别名，请使用命令:\n{format_cmd('add')} {page_cmd} <别名>\n请替换 <别名> 为你想要的别名"
            ).reject()
        else:
            await Text(f":( 无效的页码，页码范围应为 1-{total_pages}").reject()

    else:
        await Text(
            f":( 无效的命令，请输入:\nn (下一页), p (上一页), q (退出搜索)\n或直接输入页码数字（不需要带括号） (1-{total_pages})"
        ).reject()


@searchArc.got(
    "page_cmd", prompt="输入 n 查看下一页, p 查看上一页, 数字跳转到指定页, q 退出搜索"
)
async def handle_pagination(matcher: Matcher, page_cmd: str = ArgPlainText()):
    if "search_results" not in matcher.state:
        await Text(":( 当前没有可翻页的搜索结果，请重新开始搜索").finish()

    await handle_pagination_command(matcher, page_cmd)


async def show_search_results(matcher: Matcher):
    """显示当前页的搜索结果"""
    results = matcher.state.get("search_results", [])
    current_page = matcher.state.get("page", 1)
    page_size = matcher.state.get("page_size", plugin_config.maimai_lineup_search_page_size)
    keywords = matcher.state.get("kwds", "")

    start_idx = (current_page - 1) * page_size
    end_idx = min(start_idx + page_size, len(results))
    page_results = results[start_idx:end_idx]

    formatted_results = []
    for arcade in page_results:
        formatted_results.append(
            f"{arcade.get('arcadeName', '')}\n"
            f"ID：{arcade.get('_id', '')}\n"
            f"地址：{arcade.get('address', '')}\n"
            f"机台数：{arcade.get('machineCount', 0)}"
        )

    total_pages = (len(results) + page_size - 1) // page_size
    add_cmd = format_cmd("add")

    ret = (
        f'搜索 "{keywords}" 的结果 (第 {current_page}/{total_pages} 页)：\n\n'
        + "\n\n".join(formatted_results)
        + f"\n\n共找到 {len(results)} 个机厅，分为 {total_pages} 页。"
        + "\n输入 n 查看下一页, p 查看上一页, 数字跳转到指定页, q 退出搜索"
        + f"\n\n如需要在本群添加别名，请先发送 q 退出搜索状态，然后发送命令 {add_cmd} ID 别名\n"
        + "注意ID应为上面返回的纯数字，别名不能带空格！"
    )

    await Text(ret).reject()


# 刷新华立数据功能
refreshwahlap = manageBase.command("refreshwahlap", aliases={"刷新华立数据"})


@refreshwahlap.handle()
async def refresh_wahlap(matcher: Matcher, event: Event):
    arcade_data = fetch_wahlap()
    if arcade_data:
        mongo = MongoManager.get_instance()
        wahlap_count = mongo.db.wahlap_arcades.count_documents({})
        await Text(
            f"刷新华立机台数据成功，当前原始机厅数据库中有：{wahlap_count} 个记录"
        ).finish()
    else:
        await Text("刷新华立机台数据失败，将继续返回上次数据").finish()
