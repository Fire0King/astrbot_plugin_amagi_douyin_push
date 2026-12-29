"""AstrBot WebUI 插件页面（抖音登录）的后端接口。

页面文件在 `pages/douyin-login/index.html`，通过 AstrBot 的插件页桥接
（`window.AstrBotPluginPage.apiGet/apiPost`）调用这里的接口：

  GET  page/status          Cookie 状态 + 扫码登录状态
  POST page/login/start     开始一次扫码登录（后台任务，立即返回）
  POST page/login/poll      查询扫码进度（可带 since_version 取最新二维码）
  POST page/login/cancel    取消当前扫码登录
  POST page/cookie/save     手动粘贴 Cookie 保存并生效

路由在 AstrBot 中注册为 `/<插件名>/page/...`，与页面里的 `page/...` 相对路径对应。
"""

from __future__ import annotations

import asyncio
import base64
import time
from pathlib import Path
from typing import Any, Dict, Optional

from astrbot.api import logger

from ..core.douyin_login import DouyinLoginError, DouyinQrLoginClient

PLUGIN_NAME = "astrbot_plugin_amagi_douyin_push"


def _ok(data: Any) -> Dict[str, Any]:
    return {"status": "ok", "success": True, "data": data}


def _err(message: str) -> Dict[str, Any]:
    return {"status": "error", "success": False, "message": message, "data": {}}


class DouyinWebConsole:
    """WebUI 插件页的登录会话管理器。"""

    def __init__(self, plugin):
        self.plugin = plugin
        self.client: Optional[DouyinQrLoginClient] = None
        self.task: Optional[asyncio.Task] = None
        self.state = "idle"          # idle/starting/waiting/scanned/confirmed/failed/expired/cancelled
        self.message = ""
        self.qr_data_url = ""
        self.qr_version = 0
        self.started_at = 0.0
        self.finished_at = 0.0
        self.second_verification = False

    # ---------------- 路由注册 ----------------

    def register_routes(self) -> None:
        register = getattr(self.plugin.context, "register_web_api", None)
        if not callable(register):
            logger.warning("当前 AstrBot 不支持 register_web_api，无法注册抖音登录面板")
            return
        prefix = f"/{PLUGIN_NAME}/page"
        routes = [
            ("/status", self.api_status, ["GET"], "抖音推送: Cookie 与登录状态"),
            ("/login/start", self.api_login_start, ["POST"], "抖音推送: 开始扫码登录"),
            ("/login/poll", self.api_login_poll, ["POST"], "抖音推送: 查询扫码登录进度"),
            ("/login/cancel", self.api_login_cancel, ["POST"], "抖音推送: 取消扫码登录"),
            ("/cookie/save", self.api_cookie_save, ["POST"], "抖音推送: 保存手动粘贴的 Cookie"),
        ]
        for path, handler, methods, desc in routes:
            register(f"{prefix}{path}", handler, methods, desc)

    # ---------------- 请求辅助 ----------------

    @staticmethod
    async def _body() -> Dict[str, Any]:
        try:
            from astrbot.api.web import request as plugin_request

            data = await plugin_request.json(default=None)
            return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    # ---------------- 状态 ----------------

    def _login_running(self) -> bool:
        return bool(self.task and not self.task.done())

    def _status_payload(self) -> Dict[str, Any]:
        return {
            "cookie": self.plugin.cookie_status(),
            "login": {
                "state": self.state,
                "message": self.message,
                "running": self._login_running(),
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "second_verification": self.second_verification,
                "qr_version": self.qr_version,
            },
        }

    async def api_status(self):
        return _ok(self._status_payload())

    # ---------------- 扫码登录 ----------------

    async def api_login_start(self):
        body = await self._body()
        try:
            timeout = int(body.get("timeout_secs") or 180)
        except (TypeError, ValueError):
            timeout = 180
        timeout = max(60, min(600, timeout))
        if self._login_running():
            return _ok(self._status_payload())

        await self._cancel_login()  # 清掉上一次残留的浏览器
        self.client = DouyinQrLoginClient(timeout_secs=timeout)
        self.state = "starting"
        self.message = "正在打开抖音登录页并生成二维码（约需 20~100 秒）…"
        self.qr_data_url = ""
        self.qr_version += 1   # 让页面知道旧的二维码已作废
        self.started_at = time.time()
        self.finished_at = 0.0
        self.second_verification = False
        self.task = asyncio.create_task(self._run_session(self.client, timeout))
        try:
            # 扫码期间暂停订阅检查/推送，给无头浏览器让出 CPU（小内存服务器很吃紧）
            self.plugin.listener.pause(timeout + 180)
        except Exception:  # noqa: BLE001
            pass
        logger.info("WebUI 扫码登录: 已启动")
        return _ok(self._status_payload())

    async def api_login_poll(self):
        body = await self._body()
        try:
            since = int(body.get("since_version") or 0)
        except (TypeError, ValueError):
            since = 0
        payload = self._status_payload()
        login = payload["login"]
        if self.qr_data_url and self.qr_version != since:
            login["qr_data_url"] = self.qr_data_url
        return _ok(payload)

    async def api_login_cancel(self):
        await self._cancel_login()
        try:
            self.plugin.listener.resume()
        except Exception:  # noqa: BLE001
            pass
        return _ok(self._status_payload())

    async def api_cookie_save(self):
        body = await self._body()
        raw = str(body.get("cookie") or "").strip()
        if not raw:
            return _err("请粘贴 Cookie")
        cookie = raw
        if cookie.lower().startswith("cookie:"):
            cookie = cookie.split(":", 1)[1].strip()
        if "sessionid=" not in cookie:
            return _err("Cookie 里没有 sessionid（可能复制不完整）")
        try:
            info = await self.plugin._complete_dy_login(cookie, source="manual_cookie")
        except Exception as e:  # noqa: BLE001
            logger.error(f"WebUI 保存手动 Cookie 失败: {e}")
            return _err(f"保存失败: {e}")
        if not info.get("ok"):
            return _err(info.get("error") or "保存失败")
        return _ok({
            "message": "已保存并生效",
            **info,
            "cookie_status": self._status_payload(),
        })

    # ---------------- 内部：会话任务 ----------------

    async def _run_session(self, client: DouyinQrLoginClient, timeout: int) -> None:
        try:
            qr = await client.start()
            self.qr_data_url = self._image_data_url(qr.image_path)
            self.qr_version += 1
            self.state = "waiting"
            self.message = "请用抖音 App 扫描二维码，并在手机上点「确认登录」"
            self.started_at = time.time()
            deadline = self.started_at + timeout
            scanned = False
            errors = 0
            ticks = 0
            while time.time() < deadline:
                try:
                    result = await client.poll()
                except Exception as e:  # noqa: BLE001
                    errors += 1
                    self.message = f"读取登录状态异常（{errors}/5）: {e}"
                    if errors >= 5:
                        self.state = "failed"
                        self.message = f"浏览器异常: {e}"
                        self.finished_at = time.time()
                        return
                    await asyncio.sleep(2)
                    continue

                if result.is_done:
                    self.state = "confirmed"
                    self.message = "扫码成功，正在保存凭据并重启桥接…"
                    logger.info("WebUI 扫码登录: 扫码成功，开始保存凭据")
                    info = await self.plugin._complete_dy_login(result.cookie, source="qr_login")
                    if info.get("ok"):
                        parts = ["登录成功"]
                        if info.get("nickname"):
                            parts.append(f"账号: {info['nickname']}")
                        parts.append("桥接已重启" if info.get("bridge_ok") else "桥接重启失败")
                        if info.get("verified"):
                            parts.append(str(info["verified"]))
                        self.message = "；".join(parts)
                    else:
                        self.state = "failed"
                        self.message = f"保存失败: {info.get('error') or '未知错误'}"
                    self.finished_at = time.time()
                    return

                if result.state == "error":
                    errors += 1
                    if errors >= 5:
                        self.state = "failed"
                        self.message = f"浏览器异常: {result.message}"
                        self.finished_at = time.time()
                        return
                else:
                    errors = 0

                # 检测抖音二次安全验证（只会出现在后台无头浏览器里，无法自动完成）
                if not self.second_verification:
                    try:
                        events = " ".join(client.recent_events(12)).lower()
                        if "second_verification" in events:
                            self.second_verification = True
                            self.message = (
                                "⚠️ 抖音要求二次安全验证（只在后台浏览器弹出，"
                                "手机上无法完成）。可改用下方「手动粘贴 Cookie」"
                            )
                    except Exception:  # noqa: BLE001
                        pass

                try:
                    page_state = await client.page_state()
                except Exception:  # noqa: BLE001
                    page_state = "unknown"
                if page_state == "scanned" and not scanned:
                    scanned = True
                    self.state = "scanned"
                    self.message = "已扫码，请在手机上点「确认登录」"

                if ticks % 2 == 0:
                    try:
                        new_path = await client.refresh_qr()
                    except Exception:  # noqa: BLE001
                        new_path = None
                    if new_path:
                        data_url = self._image_data_url(new_path)
                        if data_url:
                            self.qr_data_url = data_url
                            self.qr_version += 1
                        scanned = False
                        if self.state == "scanned":
                            self.state = "waiting"
                        self.message = "二维码已刷新，请扫描最新一张"
                ticks += 1
                await asyncio.sleep(2)

            self.state = "expired"
            self.message = "等待扫码/确认已超时，请重新点击开始"
            self.finished_at = time.time()
            logger.info("WebUI 扫码登录: 已超时")
        except asyncio.CancelledError:
            self.state = "cancelled"
            self.message = "已取消"
            self.finished_at = time.time()
            raise
        except DouyinLoginError as e:
            logger.error(f"WebUI 扫码登录失败: {e}")
            self.state = "failed"
            self.message = str(e)
            self.finished_at = time.time()
        except Exception as e:  # noqa: BLE001
            logger.error(f"WebUI 扫码登录异常: {e}")
            self.state = "failed"
            self.message = str(e) or type(e).__name__
            self.finished_at = time.time()
        finally:
            try:
                self.plugin.listener.resume()
            except Exception:  # noqa: BLE001
                pass
            try:
                await asyncio.shield(client.close())
            except Exception:  # noqa: BLE001
                pass
            if self.client is client:
                self.client = None

    # ---------------- 内部：清理 ----------------

    @staticmethod
    def _image_data_url(path: str) -> str:
        try:
            raw = Path(path).read_bytes()
            return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
        except Exception:  # noqa: BLE001
            return ""

    async def _cancel_login(self) -> None:
        task = self.task
        self.task = None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: B014
                pass
        client = self.client
        self.client = None
        if client is not None:
            try:
                await client.close()
            except Exception:  # noqa: BLE001
                pass
        self.qr_data_url = ""

    async def close(self) -> None:
        """插件卸载时调用。"""
        await self._cancel_login()
