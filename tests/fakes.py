"""轻量级异步 HTTP 测试替身，避免单测依赖真实网络。"""

from __future__ import annotations


class FakeAsyncCM:
    """把普通对象包装成 async context manager。"""

    def __init__(self, value):
        self.value = value

    async def __aenter__(self):
        return self.value

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakeResponse:
    """aiohttp 响应对象的测试替身。"""

    def __init__(
        self,
        *,
        status: int = 200,
        text_data: str = "",
        content: bytes = b"",
    ):
        self.status = status
        self._text_data = text_data
        self._content = content

    async def text(self):
        return self._text_data

    async def read(self):
        return self._content


class FakeAiohttpSession:
    """按 URL 映射响应的 aiohttp.ClientSession 替身。"""

    def __init__(self, *, get=None):
        self.get_responses = get or {}
        self.calls: list[tuple[str, str, dict]] = []

    def get(self, url: str, **kwargs):
        self.calls.append(("GET", url, kwargs))
        result = self.get_responses.get(url)
        if isinstance(result, Exception):
            raise result
        return FakeAsyncCM(result if result is not None else FakeResponse(status=404))


# 让假会话可以直接作为 async context manager 使用
async def _session_aenter(self):
    return self


async def _session_aexit(self, exc_type, exc, tb):
    return False


FakeAiohttpSession.__aenter__ = _session_aenter
FakeAiohttpSession.__aexit__ = _session_aexit
