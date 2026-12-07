"""全局测试固件：直连真实 AstrBot API（源码克隆 + uv 同步），不打桩。

前置条件：CI 的 coverage.yml 会克隆 AstrBot 上游源码并 uv sync，
本模块顶部直接 `import astrbot.api.all`——缺失即收集期报错，
而不是悄悄降级成桩（桩漂移正是这次 CI 报 NameError 的根因）。

保留的唯一「模拟」是 data.plugins 挂载：main.py 按
`data.plugins.astrbot_plugin_emoji`（目录单数，上游遗留大小写陷阱）导入
emoji 模块，真实宿主加载插件时该路径天然存在，测试按此挂出。
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import aiohttp
import pytest

from .fakes import FakeAiohttpSession

ROOT = Path(__file__).resolve().parents[1]

# fail-loud：真实 AstrBot 不在位就宁可收集失败，也不用桩顶替
import astrbot.api.all
import astrbot.api.event  # noqa: F401
from astrbot.api.event import AstrMessageEvent
from astrbot.core.platform.astrbot_message import AstrBotMessage
from astrbot.core.platform.message_type import MessageType
from astrbot.core.platform.platform_metadata import PlatformMetadata

# main.py 以 `from data.plugins.astrbot_plugin_emoji import emoji` 导入 emoji 模块
if ROOT not in sys.path:
    sys.path.insert(0, str(ROOT))
if "data" not in sys.modules:
    data = types.ModuleType("data")
    data.__path__ = []
    plugins = types.ModuleType("data.plugins")
    plugins.__path__ = []
    sys.modules.update({"data": data, "data.plugins": plugins})
import importlib.util

_spec = importlib.util.spec_from_file_location("emoji", ROOT / "emoji.py")
_emoji_module = importlib.util.module_from_spec(_spec)
# 以「包」形态挂出：main.py 需要 data.plugins.astrbot_plugin_emoji.emoji
# （目录名单数是上游遗留大小写陷阱），包内 emoji 属性指向同一模块实例。
_spec.loader.exec_module(_emoji_module)
pkg = types.ModuleType("data.plugins.astrbot_plugin_emoji")
pkg.__path__ = []
pkg.emoji = _emoji_module
sys.modules.update({"emoji": _emoji_module, "data.plugins.astrbot_plugin_emoji": pkg})


def _make_event(
    message: str = "", segments=None, self_id: str = "999999"
) -> AstrMessageEvent:
    """构造真实 AstrMessageEvent：事件契约（message_obj.message / get_self_id）
    由真实实现提供，send 等平台出口方法由用例按需 patch。"""
    message_obj = AstrBotMessage()
    message_obj.type = MessageType.GROUP_MESSAGE
    message_obj.self_id = self_id
    message_obj.message = list(segments) if segments is not None else []
    return AstrMessageEvent(
        message_str=message,
        message_obj=message_obj,
        platform_meta=PlatformMetadata(name="test", description="测试", id="test"),
        session_id="test",
    )


@pytest.fixture
def make_event():
    """返回真实 AstrMessageEvent 的工厂。"""
    return _make_event


@pytest.fixture
def patch_aiohttp(monkeypatch):
    """把 aiohttp.ClientSession 替换为给定的假会话。"""

    def install(session: FakeAiohttpSession):
        monkeypatch.setattr(aiohttp, "ClientSession", lambda *a, **k: session)
        return session

    return install
