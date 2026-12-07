"""冒烟测试：覆盖插件核心契约（配置加载、At 解析、HTTP 回包、命令注册）。"""

from __future__ import annotations

import json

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


async def test_parse_target_returns_at_qq(make_event):
    """@到普通用户时返回其 QQ 号。"""
    event = make_event(segments=[emoji.At("123456")])
    assert await emoji.parse_target(event) == "123456"


async def test_parse_target_self_defense(make_event):
    """@到机器人自己时发送卖萌语料并返回 None（不制作表情）。"""
    event = make_event(segments=[emoji.At("999999")])
    result = await emoji.parse_target(event)
    assert result is None
    assert event.sent.chain[0].text in emoji.self_text


async def test_parse_target_without_at_returns_none(make_event):
    """没有 At 组件时返回 None。"""
    event = make_event(segments=[emoji.Plain("你好")])
    assert await emoji.parse_target(event) is None


async def test_fetch_image_returns_image_on_200(patch_aiohttp):
    """HTTP 200 时回 Image 组件。"""
    from tests.fakes import FakeAiohttpSession, FakeResponse

    URL = emoji.load_api_config()["摸头"]
    session = patch_aiohttp(
        FakeAiohttpSession(get={URL: FakeResponse(content=b"\x89PNG-fake")})
    )
    result = await emoji.fetch_image("123456", "摸头")
    assert len(result.chain) == 1
    assert result.chain[0].data == b"\x89PNG-fake"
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
    """main.py 导入即注册全部命令（EMOJI_COMMANDS 与 api_config.json 一致）。"""
    import main
    from tests.conftest import COMMANDS

    assert len(main.EMOJI_COMMANDS) == 16
    assert hasattr(main.Emojis, "emoji_摸头")
    assert "表情包" in COMMANDS
    assert "摸头" in COMMANDS
