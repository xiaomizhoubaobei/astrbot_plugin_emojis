"""冒烟测试：覆盖插件核心契约（配置加载、At 解析、HTTP 回包、命令注册）。

直接跑在真实 AstrBot API 上（conftest 保证 astrbot 可导入，否则收集失败）。
真实契约要点：
- At 是 pydantic 组件，构造用关键字 At(qq=...)；
- Image.fromBytes 返回 file="base64://..." 的组件（不是 .data）；
- 事件 send 是平台出口（persist trace + 上报），用例按需 patch 一层。
"""

from __future__ import annotations

import base64
import json
from unittest.mock import AsyncMock

import emoji


def test_load_api_config_returns_all_commands():
    """api_config.json 是命令清单的唯一事实来源，必须完整加载。"""
    from pathlib import Path

    expected = json.loads(
        (Path(emoji.__file__).parent / "api_config.json").read_text(encoding="utf-8")
    )
    assert emoji.load_api_config() == expected


def test_self_text_corpus_is_populated():
    """自我防御语料非空，且每条都是字符串。"""
    assert len(emoji.self_text) >= 15
    assert all(isinstance(text, str) and text for text in emoji.self_text)


async def test_parse_target_returns_at_qq(make_event, monkeypatch):
    """@到普通用户时返回其 QQ 号（真实 At 组件契约）。"""
    event = make_event(segments=[emoji.At(qq="123456")])
    assert await emoji.parse_target(event) == "123456"


async def test_parse_target_self_defense(make_event, monkeypatch):
    """@到机器人自己时发送卖萌语料并返回 None（不制作表情）。"""
    from astrbot.api.all import At, Plain

    event = make_event(segments=[At(qq="999999")])
    send = AsyncMock()
    monkeypatch.setattr(event, "send", send)
    result = await emoji.parse_target(event)
    assert result is None
    sent = send.await_args.args[0]
    assert len(sent.chain) == 1
    assert isinstance(sent.chain[0], Plain)
    assert sent.chain[0].text in emoji.self_text


async def test_parse_target_without_at_returns_none(make_event, monkeypatch):
    """没有 At 组件时返回 None。"""
    from astrbot.api.all import Plain

    event = make_event(segments=[Plain("你好")])
    assert await emoji.parse_target(event) is None


async def test_fetch_image_returns_image_on_200(patch_aiohttp):
    """HTTP 200 时回 Image 组件（真实契约：file 是 base64:// URI）。"""
    from astrbot.api.all import Image

    from tests.fakes import FakeAiohttpSession, FakeResponse

    URL = emoji.load_api_config()["摸头"]
    png = b"\x89PNG-fake"
    session = patch_aiohttp(FakeAiohttpSession(get={URL: FakeResponse(content=png)}))
    result = await emoji.fetch_image("123456", "摸头")
    assert len(result.chain) == 1
    assert isinstance(result.chain[0], Image)
    assert result.chain[0].file == "base64://" + base64.b64encode(png).decode()
    assert session.calls[0][2]["params"] == {"QQ": "123456"}


async def test_fetch_image_reports_error_status(patch_aiohttp):
    """非 200 时回中文错误提示，不抛异常。"""
    from tests.fakes import FakeAiohttpSession, FakeResponse

    URL = emoji.load_api_config()["摸头"]
    patch_aiohttp(
        FakeAiohttpSession(get={URL: FakeResponse(status=500, text_data="boom")})
    )
    result = await emoji.fetch_image("123456", "摸头")
    assert "500" in result.chain[0].text
    assert "boom" in result.chain[0].text


async def test_fetch_image_unsupported_flag(patch_aiohttp):
    """未知指令时回支持清单提示，不发请求。"""
    from tests.fakes import FakeAiohttpSession

    session = patch_aiohttp(FakeAiohttpSession())
    result = await emoji.fetch_image("123456", "不存在的指令")
    assert "不支持的表情类型" in result.chain[0].text
    assert "摸头" in result.chain[0].text
    assert session.calls == []


async def test_fetch_image_client_error(patch_aiohttp):
    """连接异常时回中文提示，不向上抛。"""
    import aiohttp

    from tests.fakes import FakeAiohttpSession

    URL = emoji.load_api_config()["摸头"]
    patch_aiohttp(FakeAiohttpSession(get={URL: aiohttp.ClientError("conn refused")}))
    result = await emoji.fetch_image("123456", "摸头")
    assert "请求异常" in result.chain[0].text


def test_main_registers_all_commands():
    """main.py 导入即注册全部命令（EMOJI_COMMANDS 与 api_config.json 一致）。

    真实 filter.command 装饰器直接写注册表（插件实例化时才消费），
    导入期断言方法存在即可；解析期行为由上面的 parse_target 用例覆盖。
    """
    import main

    assert len(main.EMOJI_COMMANDS) == 16
    assert hasattr(main.Emojis, "emoji_摸头")
    assert hasattr(main.Emojis, "emoji_感动哭了")
    assert hasattr(main.Emojis, "list_commands")
