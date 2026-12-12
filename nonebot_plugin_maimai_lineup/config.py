from typing import Dict, List, Optional
from pydantic import BaseModel, Field

DEFAULT_POINT_CONFIG: Dict[str, int] = {
    "person_update": 5,
    "lookup": 1,
    "batch_lookup": 2,
    "alias_add": 10,
    "alias_delete": 0,
    "rollback": 3,
    "search": 1,
    "rollback_target": -20,
    "rate_limit_triggered": -30,
}


class Config(BaseModel):
    """Maimai Lineup 插件配置"""

    # === MongoDB 配置 ===
    maimai_lineup_mongo_uri: str = "mongodb://127.0.0.1:27017/maimai_lineup"
    maimai_lineup_mongo_db: str = "maimai_lineup"
    maimai_lineup_mongo_appname: str = "maimai_lineup"
    maimai_lineup_mongo_server_selection_timeout_ms: int = 10000
    maimai_lineup_mongo_connect_timeout_ms: int = 5000
    maimai_lineup_mongo_socket_timeout_ms: int = 60000
    maimai_lineup_mongo_max_pool_size: int = 100
    maimai_lineup_mongo_min_pool_size: int = 20
    maimai_lineup_mongo_max_idle_time_ms: int = 600000
    maimai_lineup_mongo_wait_queue_timeout_ms: int = 10000
    maimai_lineup_mongo_heartbeat_frequency_ms: int = 10000

    # === 权限与命令配置 ===
    maimai_lineup_superusers: List[str] = Field(default_factory=list)
    maimai_lineup_command_group: str = "maiarc"
    maimai_lineup_enable_rauthman: bool = False
    maimai_lineup_rauthman_service_name: str = "Maimai排卡"

    # === 时区与展示文案 ===
    maimai_lineup_timezone: str = "Asia/Shanghai"
    maimai_lineup_help_link: str = ""
    maimai_lineup_feed_link: str = ""
    maimai_lineup_custom_hints: List[str] = Field(default_factory=list)
    maimai_lineup_contact_info: str = "机器人管理员"

    # === 华立数据源配置 ===
    maimai_lineup_wahlap_api_url: str = "http://wc.wahlap.net/maidx/rest/location"
    maimai_lineup_wahlap_location_url: str = (
        "https://wc.wahlap.net/maidx/location/index.html"
    )
    maimai_lineup_wahlap_timeout: float = 10.0
    maimai_lineup_sync_wahlap_on_startup: bool = True

    # === 排卡业务与限频风控 ===
    maimai_lineup_max_diff: int = 30
    maimai_lineup_max_note_length: int = 50
    maimai_lineup_rate_limit_count: int = 15
    maimai_lineup_rate_limit_window: int = 60
    maimai_lineup_rate_limit_ban_hours: float = 0.25
    maimai_lineup_ban_notify_limit: int = 2
    maimai_lineup_ban_notify_window: int = 60
    maimai_lineup_search_page_size: int = 20
    maimai_lineup_leaderboard_limit: int = 20

    # === 定时任务配置 ===
    maimai_lineup_enable_daily_clear: bool = True
    maimai_lineup_daily_clear_hour: int = 4
    maimai_lineup_daily_clear_minute: int = 0

    # === 外部数据源插件配置 ===
    maimai_lineup_enable_external_sources: bool = False
    maimai_lineup_external_source_plugins: List[str] = Field(default_factory=list)

    # === 操作日志配置 ===
    maimai_lineup_enable_operation_log: bool = True
    maimai_lineup_operation_log_retention_days: Optional[int] = None

    # === 积分配置（支持局部覆盖默认项） ===
    maimai_lineup_point_config: Dict[str, int] = Field(
        default_factory=lambda: dict(DEFAULT_POINT_CONFIG)
    )

    # === 年度报告查询配置 ===
    maimai_lineup_annual_report_year: Optional[int] = None
    maimai_lineup_annual_report_llm_header: str = "🤖 AI 点评（仅供娱乐）："
