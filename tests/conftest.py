"""全局测试固件：注入 AstrBot API 桩，使 main.py / emoji.py 可在无宿主环境下导入。"""

from __future__ import annotations

import logging
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import aiohttp
import pytest

from .fakes import FakeAiohttpSession

ROOT = Path(__file__).resolve().parents[1]

COMMANDS: dict[str, object] = {}


class AstrBotConfig(dict):
    """配置对象桩，行为与 dict 一致。"""


class Context:
    def __init__(self, *args, **kwargs):
        pass


class Star:
    def __init__(self, context):
        self.context = context


class Image:
    """astrbot.api.all.Image 桩：支持 emoji.py 使用的 fromBytes 类方法。"""

    def __init__(self, url: str = ""):
        self.url = url

    @classmethod
    def fromBytes(cls, data: bytes):
        obj = cls()
        obj.data = data
        return obj


class Plain:
    """astrbot.api.all.Plain 桩。"""

    def __init__(self, text: str = ""):
        self.text = text


class MessageChain:
    """astrbot.api.all.MessageChain 桩：.chain 为组件列表。"""

    def __init__(self):
        self.chain: list = []


class At:
    """astrbot.api.all.At 桩：parse_target 按 isinstance(comp, At) 识别。"""

    def __init__(self, qq: str | int):
        self.qq = qq


class AstrMessageEvent:
    """astrbot.api.event.AstrMessageEvent 桩。"""

    def __init__(self, message: str = "", segments=None, self_id: str = "999999"):
        self.message_str = message
        self.message_obj = SimpleNamespace(
            message=segments if segments is not None else []
        )
        self.self_id = self_id

    def get_self_id(self):
        return self.self_id

    def plain_result(self, text):
        return {"type": "plain", "data": text}

    async def send(self, chain):
        self.sent = chain


class _Filter:
    command_registry: ClassVar[dict[str, object]] = {}

    @classmethod
    def command(cls, name, aliases=None, **kwargs):
        def decorate(func):
            func._command_name = name
            func._command_aliases = tuple(aliases or ())
            COMMANDS[name] = func
            cls.command_registry[name] = func
            return func

        return decorate


def _install_astrbot_stub() -> None:
    if "astrbot" in sys.modules:
        return

    astrbot = types.ModuleType("astrbot")
    astrbot.__path__ = []
    api = types.ModuleType("astrbot.api")
    api.__path__ = []
    event = types.ModuleType("astrbot.api.event")
    star = types.ModuleType("astrbot.api.star")
    all_mod = types.ModuleType("astrbot.api.all")

    def register(*args, **kwargs):
        def decorate(cls):
            return cls

        return decorate

    api.logger = logging.getLogger("astrbot.test")
    api.AstrBotConfig = AstrBotConfig
    api.MessageChain = MessageChain
    api.Plain = Plain
    api.Image = Image
    api.At = At
    all_mod.register = register
    all_mod.MessageChain = MessageChain
    all_mod.Plain = Plain
    all_mod.Image = Image
    all_mod.At = At
    all_mod.Star = Star
    all_mod.Context = Context
    event.filter = _Filter()
    event.AstrMessageEvent = AstrMessageEvent
    star.Context = Context
    star.Star = Star

    sys.modules.update(
        {
            "astrbot": astrbot,
            "astrbot.api": api,
            "astrbot.api.event": event,
            "astrbot.api.star": star,
            "astrbot.api.all": all_mod,
        }
    )
    # 便于 `from astrbot.api.all import *` 的点号访问
    astrbot.api = api
    api.event = event
    api.star = star
    api.all = all_mod


_install_astrbot_stub()

# main.py 以 `from data.plugins.astrbot_plugin_emoji import emoji` 导入 emoji 模块
# （单数目录名是上游遗留的大小写陷阱），测试环境同样要挂出该路径。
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


@pytest.fixture
def make_event():
    """返回 AstrMessageEvent 桩的工厂。"""
    return lambda message="", segments=None: AstrMessageEvent(message, segments)


@pytest.fixture
def patch_aiohttp(monkeypatch):
    """把 aiohttp.ClientSession 替换为给定的假会话。"""

    def install(session: FakeAiohttpSession):
        monkeypatch.setattr(aiohttp, "ClientSession", lambda *a, **k: session)
        return session

    return install
