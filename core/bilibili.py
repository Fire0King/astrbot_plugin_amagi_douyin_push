"""
B 站数据适配层 —— 获取 B 站数据并统一成插件内部结构。

数据来源优先级:
  1. **直连 B 站接口**(带插件里配置/借用的 B 站 Cookie) —— 默认路径;
  2. amagi 桥接(`/api/bilibili/*`) —— 直连不可用时兜底。

为什么改成直连优先:
  amagi 的 B 站动态请求在本环境会被 B 站风控返回 `-352`
  (同一份 cookie 直连一律 `code=0`, 见 CHANGELOG v1.4.8),
  表现为"检查B站投稿失败"每几分钟一次、几乎一半轮询都失败。

直连的三个接口(与 amagi 的旧路由语义一致):
  动态列表  GET https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space
  直播状态  GET https://api.live.bilibili.com/room/v1/Room/getRoomInfoOld
  用户名片  GET https://api.bilibili.com/x/web-interface/card

支持两种订阅:
  - video   : 投稿视频动态(DYNAMIC_TYPE_AV / MAJOR_TYPE_ARCHIVE)
  - dynamic : 非视频动态(图文 DRAW / 纯文字 WORD / 专栏 ARTICLE / 转发 FORWARD),
              视频动态仍归 video 订阅, 避免同一条被推两遍
直播上下播由 live 订阅负责。
"""

import asyncio
import random
import re
from typing import Any, Dict, List, Optional

from astrbot.api import logger

# 直连用的默认请求头(B 站对 UA/Referer/Origin 敏感)
BILI_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)
BILI_DYNAMIC_URL = "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space"
BILI_LIVE_URL = "https://api.live.bilibili.com/room/v1/Room/getRoomInfoOld"
BILI_CARD_URL = "https://api.bilibili.com/x/web-interface/card"

# ============================================================================
# 直播状态语义 (集中在此处, 便于真机实测后校准)
# ============================================================================
# /xlive/web-room/v1/index/getInfoByUser 一类接口返回:
#   liveStatus:  1 = 直播中, 0 = 未开播   ← 主判据
#   roomStatus:  直播间状态 (实测未开播时也可能为 1, 因此只作兜底)
#   roundStatus: 轮播状态
# 若真机实测与你的账号所见不一致, 只需改下面两个常量。
BILI_LIVE_STATUS_ON = 1
BILI_ROOM_STATUS_ON = 1

# 投稿视频动态
VIDEO_DYNAMIC_TYPE = "DYNAMIC_TYPE_AV"
VIDEO_MAJOR_TYPE = "MAJOR_TYPE_ARCHIVE"

# 非视频类动态 (dynamic 订阅): 图文 / 纯文字 / 专栏 / 转发
DYNAMIC_TYPE_DRAW = "DYNAMIC_TYPE_DRAW"
DYNAMIC_TYPE_WORD = "DYNAMIC_TYPE_WORD"
DYNAMIC_TYPE_ARTICLE = "DYNAMIC_TYPE_ARTICLE"
DYNAMIC_TYPE_FORWARD = "DYNAMIC_TYPE_FORWARD"
SUPPORTED_DYNAMIC_TYPES = (
    DYNAMIC_TYPE_DRAW,
    DYNAMIC_TYPE_WORD,
    DYNAMIC_TYPE_ARTICLE,
    DYNAMIC_TYPE_FORWARD,
)
_DYNAMIC_KIND = {
    DYNAMIC_TYPE_DRAW: "draw",
    DYNAMIC_TYPE_WORD: "word",
    DYNAMIC_TYPE_ARTICLE: "article",
    DYNAMIC_TYPE_FORWARD: "forward",
}

# 用户主页 URL / 纯 UID
_SPACE_URL_RE = re.compile(r"space\.bilibili\.com/(\d+)")
_BARE_UID_RE = re.compile(r"^\d{3,12}$")


def _to_int(value: Any) -> Optional[int]:
    """尽力转 int; 无法转换(含 None/空串/bool)时返回 None"""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _https(url: Any) -> str:
    """B 站封面/链接常回 http:// 或 //, 交给协议端下载前统一升级为 https"""
    text = str(url or "").strip()
    if text.startswith("//"):
        return "https:" + text
    if text.startswith("http://"):
        return "https://" + text[len("http://"):]
    return text


def parse_mid(text: str) -> Optional[str]:
    """
    从文本中提取 B 站用户 UID(mid)。

    支持:
    - https://space.bilibili.com/525972018
    - 525972018 (纯数字 UID)
    """
    text = (text or "").strip()
    url_match = _SPACE_URL_RE.search(text)
    if url_match:
        return url_match.group(1)
    if _BARE_UID_RE.match(text):
        return text
    return None


# ============================================================================
# 动态条目解析
# ============================================================================

def _unwrap(payload: Any) -> Any:
    """拆掉 amagi 的两层信封, 返回 B 站原始响应体"""
    if not isinstance(payload, dict):
        return None
    mid = payload.get("data")
    if isinstance(mid, dict) and "data" in mid:
        return mid.get("data")
    return mid


def get_dynamic_id(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    return str(item.get("id_str") or item.get("id") or "")


def get_dynamic_type(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    return str(item.get("type") or "")


def get_pub_ts(item: Any) -> int:
    """动态发布时间戳(秒); 拿不到返回 0"""
    modules = item.get("modules") if isinstance(item, dict) else None
    author = modules.get("module_author") if isinstance(modules, dict) else None
    if not isinstance(author, dict):
        return 0
    return _to_int(author.get("pub_ts")) or 0


def is_pinned(item: Any) -> bool:
    """是否为置顶动态(module_tag.text == 置顶)"""
    modules = item.get("modules") if isinstance(item, dict) else None
    tag = modules.get("module_tag") if isinstance(modules, dict) else None
    if not isinstance(tag, dict):
        return False
    return str(tag.get("text") or "").strip() == "置顶"


def is_video_dynamic(item: Any) -> bool:
    """是否为「投稿视频」动态"""
    if get_dynamic_type(item) != VIDEO_DYNAMIC_TYPE:
        return False
    major = (item.get("modules") or {}).get("module_dynamic", {}).get("major") or {}
    if not isinstance(major, dict):
        return False
    # major.type 实测为 MAJOR_TYPE_ARCHIVE; 少数版本可能缺该字段, 此时只要 archive 存在即认
    if major.get("type") and major.get("type") != VIDEO_MAJOR_TYPE:
        return False
    return isinstance(major.get("archive"), dict)


def extract_video(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    把一条投稿视频动态归一化成插件内部结构:

      {
        "dynamic_id": str, "bvid": str, "title": str, "desc": str,
        "cover": str(https), "url": str, "duration": str,
        "play": str, "danmaku": str, "pub_ts": int,
        "author": {"mid": str, "name": str, "face": str(https)},
      }
    """
    if not is_video_dynamic(item):
        return None

    major = (item.get("modules") or {}).get("module_dynamic", {}).get("major") or {}
    archive = major.get("archive") or {}
    author = (item.get("modules") or {}).get("module_author") or {}
    stat = archive.get("stat") if isinstance(archive.get("stat"), dict) else {}

    bvid = str(archive.get("bvid") or "")
    if not bvid:
        return None

    return {
        "dynamic_id": get_dynamic_id(item),
        "bvid": bvid,
        "title": str(archive.get("title") or "无标题"),
        "desc": str(archive.get("desc") or ""),
        "cover": _https(archive.get("cover")),
        "url": f"https://www.bilibili.com/video/{bvid}",
        "duration": str(archive.get("duration_text") or ""),
        "play": str(stat.get("play") or "0"),
        "danmaku": str(stat.get("danmaku") or "0"),
        "pub_ts": get_pub_ts(item),
        "pinned": is_pinned(item),
        "author": {
            "mid": str(author.get("mid") or ""),
            "name": str(author.get("name") or ""),
            "face": _https(author.get("face")),
        },
    }


# ============================================================================
# 非视频动态解析 (dynamic 订阅: 图文 / 纯文字 / 专栏 / 转发)
# ============================================================================

def _media_of_dynamic(item: Any) -> Dict[str, Any]:
    """提取一条动态(或其转发原文)的正文 / 标题 / 配图 / 链接。"""
    if not isinstance(item, dict):
        return {"text": "", "title": "", "images": [], "link": "", "major_type": ""}
    modules = item.get("modules") if isinstance(item.get("modules"), dict) else {}
    md = modules.get("module_dynamic") if isinstance(modules.get("module_dynamic"), dict) else {}
    desc = md.get("desc") if isinstance(md.get("desc"), dict) else {}
    text = str(desc.get("text") or "").strip()
    major = md.get("major") if isinstance(md.get("major"), dict) else {}
    major_type = str(major.get("type") or "")
    title = ""
    link = ""
    images: List[str] = []

    # 图文: major.draw.items[].src (实测常为 http://, 统一升级 https)
    draw = major.get("draw") if isinstance(major.get("draw"), dict) else {}
    for pic in (draw.get("items") or []):
        if isinstance(pic, dict):
            src = _https(pic.get("src") or pic.get("url") or "")
            if src:
                images.append(src)

    # 视频动态(用于"转发视频"时展示原视频标题/封面; dynamic 订阅本身不推 AV)
    archive = major.get("archive") if isinstance(major.get("archive"), dict) else {}
    if archive and major_type == "MAJOR_TYPE_ARCHIVE":
        video_title = str(archive.get("title") or "").strip()
        if not title:
            title = video_title
        bvid = str(archive.get("bvid") or "")
        video_desc = str(archive.get("desc") or "").strip()
        extra = video_title + (f"：{video_desc}" if video_desc else "")
        if bvid:
            extra = (extra + f" https://www.bilibili.com/video/{bvid}").strip()
        if extra and not text:
            text = extra
        cover = _https(archive.get("cover") or "")
        if cover:
            images.append(cover)

    # 专栏: major.article = {id, jump_url, title, desc, covers, label}
    article = major.get("article") if isinstance(major.get("article"), dict) else {}
    if article:
        title = str(article.get("title") or "").strip()
        desc_text = str(article.get("desc") or "").strip()
        if desc_text:
            text = f"{text}\n{desc_text}".strip() if text else desc_text
        covers = article.get("covers")
        if isinstance(covers, list):
            for cover in covers:
                if isinstance(cover, str) and cover:
                    images.append(_https(cover))
        link = _https(article.get("jump_url") or "")

    # 新版图文可能用 MAJOR_TYPE_OPUS: {title, summary.text, pics[].url, jump_url}
    opus = major.get("opus") if isinstance(major.get("opus"), dict) else {}
    if opus:
        if not title:
            title = str(opus.get("title") or "").strip()
        summary = opus.get("summary") if isinstance(opus.get("summary"), dict) else {}
        summary_text = str(summary.get("text") or "").strip()
        if summary_text:
            text = f"{text}\n{summary_text}".strip() if text else summary_text
        for pic in (opus.get("pics") or []):
            if isinstance(pic, dict):
                src = _https(pic.get("url") or pic.get("src") or "")
                if src:
                    images.append(src)
        if not link:
            link = _https(opus.get("jump_url") or "")

    images = list(dict.fromkeys(images))[:9]
    return {"text": text, "title": title, "images": images, "link": link,
            "major_type": major_type}


def is_supported_dynamic(item: Any) -> bool:
    """是否为 dynamic 订阅要推送的非视频动态(图文/纯文字/专栏/转发)"""
    if not isinstance(item, dict):
        return False
    return get_dynamic_type(item) in SUPPORTED_DYNAMIC_TYPES


def extract_dynamic(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    把一条非视频动态归一化成插件内部结构:

      {
        "dynamic_id": str, "type": str, "kind": draw|word|article|forward,
        "text": str, "title": str, "images": [https...], "cover": str,
        "url": str, "pub_ts": int, "pinned": bool,
        "author": {"mid","name","face"},
        "forward": None | {"type","author","face","text","title","images","link"},
      }

    转发动态: 正文是转发者的评论, forward 里是原动态的摘要; 转发者自己没配图时
    用原动态的第一张图做封面。
    """
    if not is_supported_dynamic(item):
        return None
    dyn_type = get_dynamic_type(item)
    modules = item.get("modules") if isinstance(item.get("modules"), dict) else {}
    author = modules.get("module_author") if isinstance(modules.get("module_author"), dict) else {}
    media = _media_of_dynamic(item)
    dynamic_id = get_dynamic_id(item)

    forward = None
    if dyn_type == DYNAMIC_TYPE_FORWARD:
        orig = item.get("orig")
        if isinstance(orig, dict):
            orig_modules = orig.get("modules") if isinstance(orig.get("modules"), dict) else {}
            orig_author = orig_modules.get("module_author") if isinstance(orig_modules.get("module_author"), dict) else {}
            orig_media = _media_of_dynamic(orig)
            forward = {
                "type": get_dynamic_type(orig),
                "author": str(orig_author.get("name") or ""),
                "face": _https(orig_author.get("face")),
                "text": orig_media["text"],
                "title": orig_media["title"],
                "images": orig_media["images"],
                "link": orig_media["link"],
            }
            if not media["images"] and orig_media["images"]:
                media["images"] = orig_media["images"]

    if dyn_type == DYNAMIC_TYPE_ARTICLE and media["link"]:
        url = media["link"]
    else:
        url = f"https://t.bilibili.com/{dynamic_id}" if dynamic_id else media["link"]

    return {
        "dynamic_id": dynamic_id,
        "type": dyn_type,
        "kind": _DYNAMIC_KIND.get(dyn_type, "dynamic"),
        "major_type": media["major_type"],
        "text": media["text"],
        "title": media["title"],
        "images": media["images"],
        "cover": media["images"][0] if media["images"] else "",
        "url": url,
        "link": media["link"],
        "pub_ts": get_pub_ts(item),
        "pinned": is_pinned(item),
        "author": {
            "mid": str(author.get("mid") or ""),
            "name": str(author.get("name") or ""),
            "face": _https(author.get("face")),
        },
        "forward": forward,
    }


# ============================================================================
# 请求封装
# ============================================================================

class BiliHttpError(Exception):
    """直连 B 站单次请求失败(可重试)"""


async def _http_once(url: str, params: Dict[str, Any], headers: Dict[str, str],
                     timeout: float = 10.0) -> dict:
    """发起一次请求, 成功返回 B 站 `data` 段, 否则抛 BiliHttpError"""
    import aiohttp

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
        async with session.get(url, params=params, headers=headers) as resp:
            if resp.status != 200:
                raise BiliHttpError(f"HTTP {resp.status}")
            body = await resp.json(content_type=None)
    if not isinstance(body, dict):
        raise BiliHttpError("响应不是 JSON 对象")
    if body.get("code") != 0:
        raise BiliHttpError(f"code={body.get('code')} ({body.get('message')})")
    data = body.get("data")
    if not isinstance(data, dict):
        raise BiliHttpError("响应缺少 data")
    return data


async def _http_json(
    url: str,
    params: Dict[str, Any],
    cookie: str,
    referer: str,
    retries: int = 3,
) -> Optional[dict]:
    """直连 B 站 GET 接口, 返回 B 站响应的 `data` 段(失败返回 None)。

    B 站对同一 IP 的请求会间歇性风控(-352 / -412), 单次失败很常见,
    所以这里带**重试 + 指数退避 + 随机抖动**; 只有全部尝试都失败才返回 None。

    单独抽出来是为了便于单测替换(测试里 monkeypatch `_http_once` 即可)。
    """
    headers = {
        "User-Agent": BILI_UA,
        "Referer": referer,
        "Origin": "https://space.bilibili.com",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if cookie:
        headers["Cookie"] = cookie

    retries = max(1, int(retries))
    last_error = ""
    for attempt in range(retries):
        try:
            return await _http_once(url, params, headers)
        except Exception as e:  # noqa: BLE001
            last_error = f"{type(e).__name__}: {e}"

        if attempt + 1 < retries:
            delay = 1.5 * (attempt + 1) + random.uniform(0, 0.8)
            logger.info(
                f"B 站直连失败({last_error}), {delay:.1f}s 后重试 (第 {attempt + 1} 次失败)"
            )
            await asyncio.sleep(delay)

    logger.warning(f"B 站直连放弃(已重试 {retries} 次): {last_error} | {url}")
    return None


async def _direct_dynamic(mid: str, cookie: str) -> Optional[dict]:
    return await _http_json(
        BILI_DYNAMIC_URL,
        {"host_mid": mid, "offset": "", "platform": "web"},
        cookie,
        f"https://space.bilibili.com/{mid}/dynamic",
    )


async def _direct_live(mid: str, cookie: str) -> Optional[dict]:
    return await _http_json(BILI_LIVE_URL, {"mid": mid}, cookie,
                            f"https://space.bilibili.com/{mid}")


async def _direct_card(mid: str, cookie: str) -> Optional[dict]:
    return await _http_json(BILI_CARD_URL, {"mid": mid}, cookie,
                            f"https://space.bilibili.com/{mid}")


def _cookie_of(amagi: Any) -> str:
    return str(getattr(amagi, "bilibili_cookie", "") or "").strip()


async def get_user_card(amagi, mid: str) -> Optional[dict]:
    """用户名片(card 段): { mid, name, face, fans, sign, ... }"""
    if not mid:
        return None
    body = await _direct_card(mid, _cookie_of(amagi))
    if body is None:
        try:
            payload = await amagi.request(
                "/api/bilibili/fetch_user_profile",
                {"methodType": "userCard", "host_mid": mid},
            )
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"B站直连失败且 amagi 兜底也失败: {e}") from e
        body = _unwrap(payload)
    if not isinstance(body, dict):
        return None
    card = body.get("card")
    if not isinstance(card, dict):
        logger.warning(f"B 站用户名片响应缺少 card 字段 (mid={mid})")
        return None
    return card


async def get_user_dynamics(amagi, mid: str) -> Optional[List[dict]]:
    """用户主页动态列表(新 → 旧); 失败/异常时抛 AmagiError 或返回 None"""
    if not mid:
        return None
    body = await _direct_dynamic(mid, _cookie_of(amagi))
    if body is None:
        try:
            payload = await amagi.request(
                "/api/bilibili/fetch_user_dynamic",
                {"methodType": "userDynamicList", "host_mid": mid},
            )
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"B站直连失败且 amagi 兜底也失败: {e}") from e
        body = _unwrap(payload)
    if not isinstance(body, dict):
        return None
    items = body.get("items")
    if not isinstance(items, list):
        return None
    return items


async def get_user_videos(amagi, mid: str) -> Optional[List[dict]]:
    """用户最新投稿视频列表(仅 DYNAMIC_TYPE_AV, 已归一化)"""
    items = await get_user_dynamics(amagi, mid)
    if items is None:
        return None
    videos: List[dict] = []
    for item in items:
        video = extract_video(item)
        if video:
            videos.append(video)
    return videos


async def get_bili_dynamic_posts(amagi, mid: str) -> Optional[List[dict]]:
    """用户最新非视频动态列表(图文/纯文字/专栏/转发, 已归一化; 视频动态不在此列)"""
    items = await get_user_dynamics(amagi, mid)
    if items is None:
        return None
    posts: List[dict] = []
    for item in items:
        dyn = extract_dynamic(item)
        if dyn:
            posts.append(dyn)
    return posts


async def get_live_snapshot(amagi, mid: str) -> Optional[dict]:
    """
    返回规范化的直播快照:

      {
        "mid": str, "is_live": bool, "status_known": bool,
        "status_source": str,          # 判定所用字段
        "room_id": str, "room_title": str, "cover": str(https),
        "online": int, "raw": {...},   # 原始字段, 便于排查/校准
      }

    判定: liveStatus == 1 视为直播中; liveStatus 缺失时用 roomStatus 兜底;
    两个字段都读不到时 status_known=False —— 调用方应视为「状态未知」并跳过本轮,
    不能当作「未开播」(否则接口偶发缺字段会被误判成下播, 来回刷屏)。
    """
    if not mid:
        return None
    body = await _direct_live(mid, _cookie_of(amagi))
    if body is None:
        try:
            payload = await amagi.request(
                "/api/bilibili/fetch_user_live_status",
                {"methodType": "userLiveStatus", "host_mid": mid},
            )
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"B站直连失败且 amagi 兜底也失败: {e}") from e
        body = _unwrap(payload)
    if not isinstance(body, dict):
        return None

    live_status = _to_int(body.get("liveStatus"))
    room_status = _to_int(body.get("roomStatus"))

    raw_status: Optional[int] = None
    source = ""
    if live_status is not None:
        raw_status, source = live_status, "liveStatus"
    elif room_status is not None:
        raw_status, source = room_status, "roomStatus"

    status_known = raw_status is not None
    if not status_known:
        is_live = False
    elif source == "liveStatus":
        is_live = raw_status == BILI_LIVE_STATUS_ON
    else:
        is_live = raw_status == BILI_ROOM_STATUS_ON

    room_id = body.get("roomid") or body.get("room_id") or ""
    return {
        "mid": mid,
        "is_live": is_live,
        "status_known": status_known,
        "status_source": source,
        "room_id": str(room_id) if room_id else "",
        "room_title": str(body.get("title") or ""),
        "cover": _https(body.get("cover")),
        "online": _to_int(body.get("online")) or 0,
        "url": _https(body.get("url")) or (f"https://live.bilibili.com/{room_id}" if room_id else ""),
        "raw": {
            "liveStatus": body.get("liveStatus"),
            "roomStatus": body.get("roomStatus"),
            "roundStatus": body.get("roundStatus"),
        },
    }
