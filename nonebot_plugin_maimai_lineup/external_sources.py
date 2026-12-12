# external_sources.py - 外部数据源插件加载与执行模块

import hashlib
import importlib
import importlib.metadata
import importlib.util
import inspect
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Type, Union

from nonebot import logger

from .models import ArcadeModel

ENTRY_POINT_GROUP = "nonebot_plugin_maimai_lineup.external_sources"
_VALID_OPERATIONS = ("set", "add", "subtract")


@dataclass
class ExternalSourceResult:
    """外部数据源单条机厅人数更新结果"""

    arcade_id: str
    count: int
    source: str = ""
    operation_type: str = "set"
    update_desc: Optional[str] = None
    extra_info: Optional[str] = None


class BaseExternalSource(ABC):
    """外部数据源插件基类"""

    id: str = ""
    name: str = ""
    interval_minutes: int = 10
    cron: Optional[str] = None

    @abstractmethod
    async def fetch(
        self,
    ) -> Union[None, ExternalSourceResult, Sequence[ExternalSourceResult]]:
        """拉取外部机厅排卡数据并返回更新结果"""
        raise NotImplementedError


_pending_registrations: List[Union[BaseExternalSource, Type[BaseExternalSource]]] = []
_loaded_sources: Dict[str, BaseExternalSource] = {}


def register_external_source(
    source_or_cls: Union[BaseExternalSource, Type[BaseExternalSource]]
):
    """装饰器或函数：显式注册外部数据源类或实例"""
    _pending_registrations.append(source_or_cls)
    return source_or_cls


def get_loaded_external_sources() -> Dict[str, BaseExternalSource]:
    """返回当前已加载的外部数据源映射（以 id 为键）"""
    return dict(_loaded_sources)


def _instantiate_source(
    item: Union[BaseExternalSource, Type[BaseExternalSource]], origin: str
) -> Optional[BaseExternalSource]:
    """实例化并归一化外部数据源对象"""
    try:
        instance = item() if inspect.isclass(item) else item
    except Exception as e:
        logger.error(f"实例化外部数据源失败 ({origin}): {e}")
        return None

    if not isinstance(instance, BaseExternalSource):
        logger.warning(f"忽略无效外部数据源对象 ({origin}): {type(instance).__name__}")
        return None

    source_id = str(getattr(instance, "id", "") or "").strip()
    if not source_id:
        source_id = instance.__class__.__name__.lower()
        instance.id = source_id

    source_name = str(getattr(instance, "name", "") or "").strip()
    if not source_name:
        instance.name = source_id

    cron_expr = getattr(instance, "cron", None)
    if not cron_expr:
        interval = getattr(instance, "interval_minutes", 10)
        if not isinstance(interval, int) or interval <= 0:
            logger.warning(
                f"外部数据源 {source_id} 的 interval_minutes={interval} 无效，已回退为 10 分钟"
            )
            instance.interval_minutes = 10

    return instance


def _collect_from_module(mod, origin: str) -> List[BaseExternalSource]:
    """按优先级从已加载模块中提取外部数据源实例"""
    raw_items: List[Union[BaseExternalSource, Type[BaseExternalSource]]] = []

    if _pending_registrations:
        raw_items.extend(_pending_registrations)
        _pending_registrations.clear()

    if not raw_items and hasattr(mod, "get_sources") and callable(mod.get_sources):
        try:
            returned = mod.get_sources()
            if returned is not None:
                raw_items.extend(
                    returned if isinstance(returned, (list, tuple, set)) else [returned]
                )
        except Exception as e:
            logger.error(f"调用外部数据源插件 {origin}.get_sources() 失败: {e}")

    if not raw_items and hasattr(mod, "SOURCES"):
        sources_attr = getattr(mod, "SOURCES")
        if isinstance(sources_attr, (list, tuple, set)):
            raw_items.extend(sources_attr)
        elif sources_attr is not None:
            raw_items.append(sources_attr)

    if not raw_items:
        for _, obj in inspect.getmembers(mod, inspect.isclass):
            if (
                issubclass(obj, BaseExternalSource)
                and obj is not BaseExternalSource
                and not inspect.isabstract(obj)
                and obj.__module__ == mod.__name__
            ):
                raw_items.append(obj)

    instances: List[BaseExternalSource] = []
    for item in raw_items:
        inst = _instantiate_source(item, origin)
        if inst is not None:
            instances.append(inst)
    return instances


def _load_module_from_file(file_path: Path):
    """从单个 .py 文件加载模块"""
    digest = hashlib.md5(str(file_path.resolve()).encode("utf-8")).hexdigest()[:8]
    module_name = f"maimai_lineup_ext_{file_path.stem}_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法创建模块加载规范: {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _iter_entry_points(group: str):
    """兼容 Python 3.9 与 3.10+ 的 entry_points 查询"""
    eps = importlib.metadata.entry_points()
    if hasattr(eps, "select"):
        return list(eps.select(group=group))
    return list(eps.get(group, []))


def load_external_sources(
    plugin_specs: Sequence[str], include_entry_points: bool = True
) -> List[BaseExternalSource]:
    """
    加载配置的外部数据源插件，支持：
    1. Python 模块路径（如 my_pkg.my_source）
    2. 单个 .py 文件路径
    3. 包含多个 .py 文件的目录路径
    4. 已安装包的 entry_points（分组：nonebot_plugin_maimai_lineup.external_sources）
    """
    _loaded_sources.clear()
    _pending_registrations.clear()

    def _register_instances(instances: List[BaseExternalSource], origin: str):
        for inst in instances:
            if inst.id in _loaded_sources:
                logger.warning(
                    f"发现重复的外部数据源 ID '{inst.id}'（来源：{origin}），将忽略重复项"
                )
                continue
            _loaded_sources[inst.id] = inst
            logger.info(f"已加载外部数据源：{inst.name} ({inst.id})，来源：{origin}")

    for raw_spec in plugin_specs:
        spec_str = str(raw_spec).strip()
        if not spec_str:
            continue

        target_path = Path(spec_str).expanduser()

        if target_path.is_dir():
            py_files = sorted(
                p
                for p in target_path.iterdir()
                if p.is_file() and p.suffix == ".py" and not p.name.startswith("_")
            )
            for py_file in py_files:
                _pending_registrations.clear()
                try:
                    mod = _load_module_from_file(py_file)
                    _register_instances(
                        _collect_from_module(mod, str(py_file)), str(py_file)
                    )
                except Exception as e:
                    logger.error(f"加载外部数据源文件失败 ({py_file}): {e}")
                finally:
                    _pending_registrations.clear()
        elif target_path.is_file() or spec_str.endswith(".py"):
            _pending_registrations.clear()
            try:
                if not target_path.is_file():
                    raise FileNotFoundError(f"文件不存在: {target_path}")
                mod = _load_module_from_file(target_path)
                _register_instances(
                    _collect_from_module(mod, str(target_path)), str(target_path)
                )
            except Exception as e:
                logger.error(f"加载外部数据源文件失败 ({spec_str}): {e}")
            finally:
                _pending_registrations.clear()
        else:
            _pending_registrations.clear()
            try:
                mod = importlib.import_module(spec_str)
                _register_instances(_collect_from_module(mod, spec_str), spec_str)
            except Exception as e:
                logger.error(f"导入外部数据源模块失败 ({spec_str}): {e}")
            finally:
                _pending_registrations.clear()

    if include_entry_points:
        try:
            entry_points = _iter_entry_points(ENTRY_POINT_GROUP)
        except Exception as e:
            logger.error(f"扫描外部数据源 entry_points 失败: {e}")
            entry_points = []

        for ep in entry_points:
            _pending_registrations.clear()
            origin = f"entry_point:{ep.name}"
            try:
                loaded = ep.load()
                if inspect.ismodule(loaded):
                    instances = _collect_from_module(loaded, origin)
                elif callable(loaded) and not inspect.isclass(loaded):
                    res = loaded()
                    items = (
                        list(res)
                        if isinstance(res, (list, tuple, set))
                        else ([] if res is None else [res])
                    )
                    instances = [
                        inst
                        for inst in (_instantiate_source(x, origin) for x in items)
                        if inst is not None
                    ]
                else:
                    inst = _instantiate_source(loaded, origin)
                    instances = [inst] if inst is not None else []
                _register_instances(instances, origin)
            except Exception as e:
                logger.error(f"加载外部数据源 entry_point '{ep.name}' 失败: {e}")
            finally:
                _pending_registrations.clear()

    return list(_loaded_sources.values())


async def run_external_source(source: BaseExternalSource) -> Dict[str, int]:
    """执行单个外部数据源拉取并更新机厅人数"""
    summary = {"success": 0, "failed": 0, "skipped": 0}
    try:
        raw_results = await source.fetch()
    except Exception as e:
        logger.error(f"外部数据源 {source.name} ({source.id}) 拉取失败: {e}")
        return summary

    if raw_results is None:
        return summary

    results = (
        list(raw_results)
        if isinstance(raw_results, (list, tuple))
        else [raw_results]
    )

    for item in results:
        if not isinstance(item, ExternalSourceResult):
            logger.warning(
                f"外部数据源 {source.id} 返回了无效结果类型: {type(item).__name__}"
            )
            summary["skipped"] += 1
            continue

        if item.operation_type not in _VALID_OPERATIONS:
            logger.warning(
                f"外部数据源 {source.id} 返回了不支持的操作类型: {item.operation_type}"
            )
            summary["skipped"] += 1
            continue

        if item.count < 0:
            logger.warning(
                f"外部数据源 {source.id} 对机厅 {item.arcade_id} 返回了负数人数: {item.count}"
            )
            summary["skipped"] += 1
            continue

        arcade = ArcadeModel.get_by_id(item.arcade_id)
        if not arcade:
            logger.warning(
                f"外部数据源 {source.id} 跳过更新：机厅 {item.arcade_id} 尚未初始化或不存在"
            )
            summary["skipped"] += 1
            continue

        source_label = item.source or source.name or source.id or "外部数据源"
        ok = ArcadeModel.force_update_person_count(
            arcade_id=item.arcade_id,
            count=item.count,
            source=source_label,
            operation_type=item.operation_type,
            update_desc=item.update_desc,
            extra_info=item.extra_info,
        )
        if ok:
            summary["success"] += 1
        else:
            summary["failed"] += 1

    return summary
