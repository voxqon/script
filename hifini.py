#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cron: 17 8 * * *
new Env('HiFiNi');

青龙面板：只需订阅本文件，无需 sendNotify.py。
环境变量：HIFINI_LOGIN=域名|用户名|密码，多账号用 & 分隔。
依赖：curl_cffi（推荐）或 requests。
"""

import argparse
from dataclasses import dataclass
import hashlib
import http.cookiejar
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import sys
import time
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

try:
    from curl_cffi import requests as curl_requests
    from curl_cffi.const import CurlHttpVersion
    from curl_cffi.requests import BrowserType

    HAS_CURL_CFFI = True
except ImportError:
    curl_requests = None
    CurlHttpVersion = None
    BrowserType = None
    HAS_CURL_CFFI = False

try:
    import requests
except ImportError:
    requests = None


# 优先使用现代桌面端 Chrome TLS/HTTP2 指纹，自动适配 curl_cffi 支持的版本。
PREFERRED_CURL_TARGETS = (
    "chrome",
    "chrome136",
    "chrome133a",
    "chrome131",
    "chrome124",
    "chrome120",
    "chrome116",
    "chrome110",
    "chrome107",
)

# 未安装 curl_cffi 时，requests 使用的 UA 与 Client Hints 保持一致。
FALLBACK_PROFILES = (
    {
        "name": "win_chrome136",
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
        ),
        "sec_ch_ua": '"Chromium";v="136", "Google Chrome";v="136", "Not.A/Brand";v="99"',
        "platform": '"Windows"',
    },
    {
        "name": "mac_chrome136",
        "user_agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
        ),
        "sec_ch_ua": '"Chromium";v="136", "Google Chrome";v="136", "Not.A/Brand";v="99"',
        "platform": '"macOS"',
    },
    {
        "name": "win_chrome134",
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
        ),
        "sec_ch_ua": '"Chromium";v="134", "Google Chrome";v="134", "Not:A-Brand";v="24"',
        "platform": '"Windows"',
    },
    {
        "name": "mac_chrome134",
        "user_agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
        ),
        "sec_ch_ua": '"Chromium";v="134", "Google Chrome";v="134", "Not:A-Brand";v="24"',
        "platform": '"macOS"',
    },
)

ACCEPT_LANGUAGES = (
    "zh-CN,zh;q=0.9,en;q=0.8",
    "zh-CN,zh;q=0.9",
    "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
)

NAVIGATE_ACCEPT = (
    "text/html,application/xhtml+xml,application/xml;q=0.9,"
    "image/avif,image/webp,image/apng,*/*;q=0.8,"
    "application/signed-exchange;v=b3;q=0.7"
)

SAFE_LOGIN_HIDDEN_NAMES = {
    "csrf",
    "csrf_token",
    "_csrf",
    "token",
    "_token",
    "formhash",
    "referer",
}


@dataclass(frozen=True)
class Account:
    domain: str
    username: str
    password: str
    proxy: Optional[str] = None


@dataclass(frozen=True)
class BrowserProfile:
    impersonate: Optional[str]
    user_agent: str
    sec_ch_ua: str
    platform: str
    accept_language: str
    label: str


@dataclass(frozen=True)
class RunConfig:
    min_delay: int
    max_delay: int
    account_delay_min: int
    account_delay_max: int
    browse_min: int
    browse_max: int
    max_retries: int
    request_timeout: int
    cookie_dir: Path
    global_proxy: Optional[str]
    verify_ssl: bool
    impersonate_override: Optional[str]
    no_delay: bool
    no_cache: bool
    notify: bool
    strict_exit: bool
    dry_run: bool


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def load_notify_module(path: Path) -> Optional[Any]:
    """从指定路径加载通知模块，不依赖 Python 包名或当前工作目录。"""
    try:
        spec = importlib.util.spec_from_file_location("hifini_qinglong_notify", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module if callable(getattr(module, "send", None)) else None
    except Exception as exc:
        log(f"加载通知模块 {path} 失败: {exc}")
        return None


def send_notification(title: str, content: str) -> bool:
    """优先使用青龙系统通知，单文件运行时不强制依赖 sendNotify.py。"""
    ql_dir = Path(os.getenv("QL_DIR", "").strip() or "/ql")
    script_dir = Path(__file__).resolve().parent
    candidates = [
        ql_dir / "data" / "scripts" / "notify.py",
        ql_dir / "scripts" / "notify.py",
        script_dir / "notify.py",
        script_dir / "sendNotify.py",
    ]
    seen: set[str] = set()
    for path in candidates:
        key = str(path).lower() if os.name == "nt" else str(path)
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        module = load_notify_module(path)
        if module is None:
            continue
        try:
            module.send(title, content)
            log(f"已调用通知模块: {path.name}")
            return True
        except Exception as exc:
            log(f"通知模块 {path.name} 推送失败: {exc}")
    log("未找到可用通知模块；签到结果已输出到任务日志")
    return False


def _env_int(name: str, default: int, min_value: int = 0) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return max(min_value, int(raw.strip()))
    except ValueError:
        log(f"环境变量 {name}={raw!r} 无效，使用默认值 {default}")
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    val = raw.strip().lower()
    if val in ("1", "true", "yes", "on"):
        return True
    if val in ("0", "false", "no", "off"):
        return False
    log(f"环境变量 {name}={raw!r} 无效，使用默认值 {default}")
    return default


def _default_cookie_dir() -> Path:
    """青龙下放到 data/config，订阅更新和重建脚本目录不会清除 Cookie。"""
    ql_dir = os.getenv("QL_DIR", "").strip()
    if ql_dir:
        return Path(ql_dir) / "data" / "config" / "hifini_cookies"
    if Path("/ql/data").is_dir():
        return Path("/ql/data/config/hifini_cookies")
    return Path(__file__).resolve().parent / ".session_cache"


def load_config(argv: Optional[list[str]] = None) -> RunConfig:
    parser = argparse.ArgumentParser(description="HiFiNi 青龙面板自动签到脚本")
    parser.add_argument("--no-delay", action="store_true", help="跳过启动随机延迟并缩短账号间隔")
    parser.add_argument("--no-cache", action="store_true", help="忽略本地缓存 Cookie，执行全新登录")
    parser.add_argument("--dry-run", action="store_true", help="仅检查配置与指纹画像，不发起网络请求")
    args = parser.parse_args(argv)

    min_delay = _env_int("HIFINI_MIN_DELAY", 15, 0)
    max_delay = _env_int("HIFINI_MAX_DELAY", 180, 0)
    if max_delay < min_delay:
        min_delay, max_delay = max_delay, min_delay

    acc_min = _env_int("HIFINI_ACCOUNT_DELAY_MIN", 15, 0)
    acc_max = _env_int("HIFINI_ACCOUNT_DELAY_MAX", 45, 0)
    if acc_max < acc_min:
        acc_min, acc_max = acc_max, acc_min

    browse_min = _env_int("HIFINI_BROWSE_MIN", 1, 0)
    browse_max = _env_int("HIFINI_BROWSE_MAX", 2, 0)
    if browse_max < browse_min:
        browse_min, browse_max = browse_max, browse_min

    cookie_dir_env = os.getenv("HIFINI_COOKIE_DIR", "").strip()
    cookie_dir = Path(cookie_dir_env).expanduser() if cookie_dir_env else _default_cookie_dir()

    global_proxy = os.getenv("HIFINI_PROXY", "").strip() or None
    impersonate_override = os.getenv("HIFINI_IMPERSONATE", "").strip() or None

    return RunConfig(
        min_delay=min_delay,
        max_delay=max_delay,
        account_delay_min=acc_min,
        account_delay_max=acc_max,
        browse_min=browse_min,
        browse_max=browse_max,
        max_retries=_env_int("HIFINI_MAX_RETRIES", 4, 1),
        request_timeout=_env_int("HIFINI_TIMEOUT", 25, 5),
        cookie_dir=cookie_dir,
        global_proxy=global_proxy,
        verify_ssl=_env_bool("HIFINI_VERIFY_SSL", True),
        impersonate_override=impersonate_override,
        no_delay=args.no_delay or _env_bool("HIFINI_NO_DELAY", False),
        no_cache=args.no_cache or _env_bool("HIFINI_NO_CACHE", False),
        notify=_env_bool("HIFINI_NOTIFY", True),
        strict_exit=_env_bool("HIFINI_STRICT_EXIT", True),
        dry_run=args.dry_run,
    )


def normalize_domain(raw_domain: str) -> str:
    value = raw_domain.strip()
    if "://" in value:
        parsed = urlparse(value)
        value = parsed.netloc or parsed.path
    if not value or any(char in value for char in "/?#@"):
        raise ValueError(f"站点域名格式无效: {value or '<empty>'}")
    return value.rstrip(".")


def mask_username(username: str) -> str:
    if "@" in username:
        local, domain_part = username.split("@", 1)
        prefix = local[:2] if len(local) > 3 else local[:1]
        return f"{prefix}***@{domain_part}"
    if len(username) <= 2:
        return username[0] + "*"
    if len(username) <= 5:
        return username[0] + "***" + username[-1]
    return username[:2] + "***" + username[-2:]


def mask_proxy(proxy_url: Optional[str]) -> str:
    if not proxy_url:
        return "直连"
    parsed = urlparse(proxy_url)
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}"


def parse_accounts(raw_login_env: str) -> list[Account]:
    """保留密码中的竖线，仅识别最后一项是否为代理地址。"""
    accounts: list[Account] = []
    for index, entry in enumerate(re.split(r"[&\n]", raw_login_env), start=1):
        item = entry.strip()
        if not item:
            continue
        parts = item.split("|")
        if len(parts) < 3:
            raise ValueError(f"第 {index} 个账号格式错误，应为 域名|用户名|密码[|代理]")
        domain = normalize_domain(parts[0])
        username = parts[1].strip()
        proxy: Optional[str] = None
        if len(parts) >= 4 and re.match(r"^(https?|socks[45]h?)://", parts[-1].strip(), re.I):
            proxy = parts[-1].strip()
            password = "|".join(parts[2:-1])
        else:
            password = "|".join(parts[2:])
        if not domain or not username or not password:
            raise ValueError(f"第 {index} 个账号信息不完整，域名/用户名/密码不能为空")
        accounts.append(Account(domain=domain, username=username, password=password, proxy=proxy))
    return accounts


def human_delay(min_sec: float, max_sec: float, mode_sec: Optional[float] = None, label: Optional[str] = None) -> float:
    """使用偏态三角分布模拟人类反应与阅读耗时。"""
    if max_sec <= 0:
        return 0.0
    low = max(0.0, min_sec)
    high = max(low, max_sec)
    if high == low:
        wait = low
    else:
        mode = low + (high - low) * 0.35 if mode_sec is None else min(high, max(low, mode_sec))
        wait = random.triangular(low, high, mode)
    if label:
        log(f"{label}（等待 {wait:.1f}s）")
    time.sleep(wait)
    return wait


def retry_backoff(attempt: int, base: float = 12.0, cap: float = 90.0) -> float:
    delay = min(cap, base * (2 ** attempt)) * random.uniform(0.75, 1.35)
    log(f"等待 {delay:.1f}s 后重试...")
    time.sleep(delay)
    return delay


def _supported_curl_targets() -> list[str]:
    if not HAS_CURL_CFFI:
        return []
    available: set[str] = set()
    if BrowserType is not None:
        try:
            available = {str(item.value) for item in BrowserType}
        except (TypeError, AttributeError):
            pass
    targets = [target for target in PREFERRED_CURL_TARGETS if target in available]
    return targets or ["chrome"]


def select_browser_profile(account: Account, impersonate_override: Optional[str] = None) -> BrowserProfile:
    """为每个账号生成稳定一致的浏览器指纹画像，避免跨天切换 OS/内核版本。"""
    seed = hashlib.sha256(f"{account.domain}|{account.username}".encode("utf-8")).digest()
    lang = ACCEPT_LANGUAGES[seed[1] % len(ACCEPT_LANGUAGES)]

    if HAS_CURL_CFFI:
        targets = _supported_curl_targets()
        target = impersonate_override or targets[seed[0] % len(targets)]
        return BrowserProfile(
            impersonate=target,
            user_agent="",
            sec_ch_ua="",
            platform="",
            accept_language=lang,
            label=f"curl_cffi:{target}",
        )

    profile = FALLBACK_PROFILES[seed[0] % len(FALLBACK_PROFILES)]
    return BrowserProfile(
        impersonate=None,
        user_agent=str(profile["user_agent"]),
        sec_ch_ua=str(profile["sec_ch_ua"]),
        platform=str(profile["platform"]),
        accept_language=lang,
        label=f"requests:{profile['name']}",
    )


def _get_cookie_jar(session: Any) -> Any:
    return getattr(session.cookies, "jar", session.cookies)


class CookieStore:
    """持久化账号 Cookie（兼容 requests 与 curl_cffi），减少重复登录。"""

    def __init__(self, cookie_dir: Path, account: Account) -> None:
        key = hashlib.sha256(f"{account.domain}|{account.username}".encode("utf-8")).hexdigest()[:24]
        self.path = cookie_dir / f"{key}.json"

    def load(self, session: Any) -> int:
        if not self.path.exists():
            return 0
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return 0
        except Exception as exc:
            log(f"读取 Cookie 缓存失败，将重新登录: {exc}")
            return 0

        jar = _get_cookie_jar(session)
        now = time.time()
        loaded = 0
        for item in raw:
            if not isinstance(item, dict):
                continue
            expires = item.get("expires")
            if expires is not None and expires <= now:
                continue
            try:
                domain = str(item["domain"])
                cookie = http.cookiejar.Cookie(
                    version=int(item.get("version", 0)),
                    name=str(item["name"]),
                    value=str(item["value"]),
                    port=None,
                    port_specified=False,
                    domain=domain,
                    domain_specified=bool(item.get("domain_specified", bool(domain))),
                    domain_initial_dot=domain.startswith("."),
                    path=str(item.get("path", "/")),
                    path_specified=bool(item.get("path_specified", True)),
                    secure=bool(item.get("secure", False)),
                    expires=int(expires) if expires is not None else None,
                    discard=bool(item.get("discard", expires is None)),
                    comment=None,
                    comment_url=None,
                    rest=item.get("rest") or {},
                    rfc2109=False,
                )
                jar.set_cookie(cookie)
                loaded += 1
            except (KeyError, TypeError, ValueError):
                continue
        return loaded

    def save(self, session: Any) -> None:
        jar = _get_cookie_jar(session)
        now = time.time()
        records = []
        for cookie in jar:
            if cookie.expires is not None and cookie.expires <= now:
                continue
            records.append(
                {
                    "version": cookie.version,
                    "name": cookie.name,
                    "value": cookie.value,
                    "domain": cookie.domain,
                    "domain_specified": cookie.domain_specified,
                    "path": cookie.path,
                    "path_specified": cookie.path_specified,
                    "secure": cookie.secure,
                    "expires": cookie.expires,
                    "discard": cookie.discard,
                    "rest": getattr(cookie, "_rest", {}),
                }
            )
        temp_path = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                os.chmod(temp_path, 0o600)
            except OSError:
                pass
            os.replace(temp_path, self.path)
        except Exception as exc:
            log(f"保存 Cookie 缓存失败（不影响本次签到）: {exc}")
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    def clear(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass


class HumanHttpClient:
    """封装带浏览器 TLS/HTTP2 指纹与上下文请求头的 HTTP 会话。"""

    def __init__(self, account: Account, profile: BrowserProfile, config: RunConfig) -> None:
        self.domain = account.domain
        scheme = os.getenv("HIFINI_SCHEME", "https").strip().lower()
        if scheme not in ("http", "https"):
            scheme = "https"
        self.base_url = f"{scheme}://{self.domain}"
        self.profile = profile
        self.verify_ssl = config.verify_ssl
        self.proxy = account.proxy or config.global_proxy
        self.timeout = config.request_timeout
        self.current_url: Optional[str] = None
        self.max_retries = config.max_retries
        self.using_curl_cffi = HAS_CURL_CFFI

        if self.using_curl_cffi:
            self.session = self._create_curl_session(profile)
        else:
            if not self.verify_ssl and hasattr(requests, "packages"):
                try:
                    requests.packages.urllib3.disable_warnings()
                except Exception:
                    pass
            self.session = requests.Session()
            self.session.headers.clear()
            self._has_brotli = bool(
                importlib.util.find_spec("brotli") or importlib.util.find_spec("brotlicffi")
            )

    def _create_curl_session(self, profile: BrowserProfile) -> Any:
        candidates = [profile.impersonate] if profile.impersonate else []
        for fallback in PREFERRED_CURL_TARGETS:
            if fallback not in candidates:
                candidates.append(fallback)
        last_error: Optional[Exception] = None
        for target in candidates:
            try:
                return curl_requests.Session(impersonate=target, default_headers=True)
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"初始化 curl_cffi 会话失败: {last_error}")

    def _proxies_arg(self) -> Optional[dict[str, str]]:
        if not self.proxy:
            return None
        return {"http": self.proxy, "https": self.proxy}

    def _request(self, method: str, url: str, kwargs: dict[str, Any]) -> Any:
        """站点会重置 HTTP/2 流，保留 TLS 浏览器指纹并统一使用 HTTP/1.1。"""
        if self.using_curl_cffi:
            kwargs = {**kwargs, "http_version": CurlHttpVersion.V1_1}
        return self.session.request(method, url, **kwargs)

    def _build_navigate_headers(self, referer: Optional[str]) -> dict[str, Optional[str]]:
        site = "same-origin" if referer else "none"
        if self.using_curl_cffi:
            headers: dict[str, Optional[str]] = {
                "Accept-Language": self.profile.accept_language,
                "Sec-Fetch-Site": site,
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-User": "?1",
                "Sec-Fetch-Dest": "document",
                "Upgrade-Insecure-Requests": "1",
            }
            if referer:
                headers["Referer"] = referer
            return headers

        enc = "gzip, deflate, br" if self._has_brotli else "gzip, deflate"
        headers = {
            "Connection": "keep-alive",
            "sec-ch-ua": self.profile.sec_ch_ua,
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": self.profile.platform,
            "Upgrade-Insecure-Requests": "1",
            "User-Agent": self.profile.user_agent,
            "Accept": NAVIGATE_ACCEPT,
            "Sec-Fetch-Site": site,
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-User": "?1",
            "Sec-Fetch-Dest": "document",
        }
        if referer:
            headers["Referer"] = referer
        headers["Accept-Encoding"] = enc
        headers["Accept-Language"] = self.profile.accept_language
        return headers

    def _build_xhr_headers(self, referer: str, has_form_body: bool) -> dict[str, Optional[str]]:
        if self.using_curl_cffi:
            headers: dict[str, Optional[str]] = {
                "Accept": "text/plain, */*; q=0.01",
                "Accept-Language": self.profile.accept_language,
                "Origin": self.base_url,
                "Referer": referer,
                "Sec-Fetch-Site": "same-origin",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-User": None,
                "Upgrade-Insecure-Requests": None,
                "X-Requested-With": "XMLHttpRequest",
            }
            if has_form_body:
                headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            return headers

        enc = "gzip, deflate, br" if self._has_brotli else "gzip, deflate"
        headers = {
            "Connection": "keep-alive",
            "sec-ch-ua": self.profile.sec_ch_ua,
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": self.profile.platform,
            "User-Agent": self.profile.user_agent,
            "Accept": "text/plain, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": self.base_url,
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Dest": "empty",
            "Referer": referer,
            "Accept-Encoding": enc,
            "Accept-Language": self.profile.accept_language,
        }
        if has_form_body:
            headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        return headers

    def _decode_response(self, resp: Any) -> str:
        if not self.using_curl_cffi:
            encoding = (resp.encoding or "").upper()
            if not encoding or encoding == "ISO-8859-1":
                resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def _build_url(self, path_or_url: str) -> str:
        if path_or_url.startswith(("http://", "https://")):
            return path_or_url
        return urljoin(f"{self.base_url}/", path_or_url.lstrip("/"))

    def navigate(self, path_or_url: str, referer: Optional[str] = None, timeout: Optional[int] = None) -> tuple[Any, str]:
        url = self._build_url(path_or_url)
        kwargs: dict[str, Any] = {
            "headers": self._build_navigate_headers(referer),
            "timeout": timeout or self.timeout,
            "verify": self.verify_ssl,
            "allow_redirects": True,
        }
        proxies = self._proxies_arg()
        if proxies:
            kwargs["proxies"] = proxies
        resp = self._request("GET", url, kwargs)
        text = self._decode_response(resp)
        self.current_url = str(getattr(resp, "url", None) or url)
        return resp, text

    def xhr_post(
        self,
        path_or_url: str,
        data: Optional[dict[str, str]] = None,
        referer: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> tuple[Any, str]:
        url = self._build_url(path_or_url)
        ref = referer or self.current_url or f"{self.base_url}/"
        kwargs: dict[str, Any] = {
            "headers": self._build_xhr_headers(ref, has_form_body=bool(data)),
            "timeout": timeout or self.timeout,
            "verify": self.verify_ssl,
            "allow_redirects": True,
        }
        if data:
            kwargs["data"] = data
        proxies = self._proxies_arg()
        if proxies:
            kwargs["proxies"] = proxies
        resp = self._request("POST", url, kwargs)
        return resp, self._decode_response(resp)

    def close(self) -> None:
        try:
            self.session.close()
        except Exception:
            pass


def detect_anti_bot_block(status_code: int, text: str, headers: Optional[Any] = None) -> Optional[str]:
    lower_text = (text or "").lower()
    if headers:
        cf_mitigated = headers.get("cf-mitigated") or headers.get("CF-Mitigated")
        if cf_mitigated and "challenge" in str(cf_mitigated).lower():
            return f"触发 Cloudflare 人机验证（HTTP {status_code}）"
    if any(
        marker in lower_text
        for marker in (
            "just a moment...",
            "attention required! | cloudflare",
            "cf-challenge",
            "challenge-platform",
            "verify you are human",
        )
    ):
        return f"触发 Cloudflare 人机验证（HTTP {status_code}）"
    if "宝塔防火墙" in (text or "") or "安全验证" in (text or ""):
        return f"触发站点安全防火墙验证（HTTP {status_code}）"
    if status_code == 429:
        return "HTTP 429 请求频率受限"
    if status_code == 403:
        return "HTTP 403 访问被拒绝（可能触发 WAF/风控）"
    return None


def is_transient_server_error(status_code: int, text: str) -> bool:
    if status_code in (502, 503, 504):
        return True
    return "503 Service Temporarily" in text or "502 Bad Gateway" in text


def detect_login_state(html: str) -> str:
    """判断当前页面是否为已登录状态，避免仅因用户名是邮箱而误判。"""
    if not html:
        return "unknown"
    if (
        "user-logout.htm" in html
        or "退出登录" in html
        or re.search(r'href=["\']/?my(?:-[a-z0-9_-]+)?\.htm["\']', html, re.I)
        or re.search(r"\bvar\s+uid\s*=\s*['\"]?[1-9]\d*['\"]?", html)
    ):
        return "logged_in"

    if "user-login.htm" in html or "请登录后再" in html or "登录后查看" in html:
        return "logged_out"

    return "unknown"


def detect_login_captcha(html: str) -> Optional[str]:
    lower = html.lower()
    if any(k in lower for k in ("cf-turnstile", "geetest", "hcaptcha", "recaptcha")):
        return "登录页存在人机验证码（Turnstile/滑块）"
    if re.search(r'name=["\'](?:vcode|verify|captcha)["\']', lower):
        return "登录页存在图形验证码"
    return None


def extract_login_hidden_fields(html: str) -> dict[str, str]:
    form_match = re.search(r"<form\b[^>]*user-login[^>]*>(.*?)</form>", html, re.I | re.S)
    scope = form_match.group(1) if form_match else html
    fields: dict[str, str] = {}
    for tag in re.findall(r"<input\b[^>]*>", scope, re.I):
        if not re.search(r'type=["\']?hidden["\']?', tag, re.I):
            continue
        name_m = re.search(r'name=["\']([^"\']+)["\']', tag, re.I)
        val_m = re.search(r'value=["\']([^"\']*)["\']', tag, re.I)
        if not name_m:
            continue
        name = name_m.group(1).strip()
        if name.lower() in SAFE_LOGIN_HIDDEN_NAMES or form_match is not None:
            if name not in ("email", "password"):
                fields[name] = val_m.group(1) if val_m else ""
    return fields


def extract_browse_links(html: str) -> list[str]:
    """从页面提取可自然浏览的板块或帖子链接（仅保留前部热门链接）。"""
    matches = re.findall(
        r'href=["\']/?(\??(?:thread|forum)-\d+(?:-\d+)*\.htm)["\']',
        html or "",
        re.I,
    )
    seen: set[str] = set()
    links: list[str] = []
    for raw in matches:
        clean = raw.lstrip("/")
        if clean not in seen:
            seen.add(clean)
            links.append(clean)
            if len(links) >= 18:
                break
    return links


def extract_sign_token(html: str) -> Optional[str]:
    for pattern in (
        r'var\s+sign\s*=\s*["\']([0-9a-zA-Z_-]+)["\']',
        r'["\']sign["\']\s*:\s*["\']([0-9a-zA-Z_-]+)["\']',
    ):
        match = re.search(pattern, html or "")
        if match:
            return match.group(1)
    return None


def parse_api_response(text: str) -> tuple[Optional[str], str]:
    stripped = (text or "").strip()
    if stripped.startswith("{"):
        try:
            payload = json.loads(stripped)
            if isinstance(payload, dict):
                code = payload.get("code")
                msg = payload.get("message")
                code_str = str(code) if code is not None else None
                msg_str = str(msg) if msg is not None else stripped
                return code_str, msg_str
        except (ValueError, TypeError):
            pass
    return None, stripped


def perform_login(
    client: HumanHttpClient,
    account: Account,
    cookie_store: CookieStore,
    fast_mode: bool = False,
) -> tuple[bool, str]:
    """模拟人类打开登录页、输入密码并跳回首页的完整登录流程。"""
    home_url = f"{client.base_url}/"
    human_delay(0.5 if fast_mode else 1.5, 1.0 if fast_mode else 3.8, label="准备点击登录")
    login_page_resp: Any = None
    login_page_html = ""

    for attempt in range(client.max_retries):
        try:
            login_page_resp, login_page_html = client.navigate("user-login.htm", referer=home_url)
            if is_transient_server_error(login_page_resp.status_code, login_page_html):
                log(f"登录页暂时异常（HTTP {login_page_resp.status_code}）")
                if attempt + 1 < client.max_retries:
                    retry_backoff(attempt)
                    continue
                return False, f"登录页持续异常（HTTP {login_page_resp.status_code}）"
            break
        except Exception as exc:
            log(f"访问登录页异常（第 {attempt + 1} 次）: {exc}")
            if attempt + 1 < client.max_retries:
                retry_backoff(attempt)
                continue
            return False, f"访问登录页失败: {exc}"

    block_reason = detect_anti_bot_block(
        login_page_resp.status_code, login_page_html, getattr(login_page_resp, "headers", None)
    )
    if block_reason:
        return False, block_reason

    captcha_reason = detect_login_captcha(login_page_html)
    if captcha_reason:
        return False, captcha_reason

    hidden_fields = extract_login_hidden_fields(login_page_html)
    password_md5 = hashlib.md5(account.password.encode("utf-8")).hexdigest()
    form_data = {**hidden_fields, "email": account.username, "password": password_md5}

    human_delay(0.8 if fast_mode else 2.8, 1.6 if fast_mode else 6.8, label="模拟输入账号密码")

    try:
        login_resp, login_text = client.xhr_post(
            "user-login.htm",
            data=form_data,
            referer=f"{client.base_url}/user-login.htm",
        )
    except Exception as exc:
        return False, f"提交登录请求异常: {exc}"

    block_reason = detect_anti_bot_block(
        login_resp.status_code, login_text, getattr(login_resp, "headers", None)
    )
    if block_reason:
        return False, block_reason

    code, message = parse_api_response(login_text)
    if "登录成功" in message or "登录成功" in login_text or code == "0":
        log("登录成功，等待跳转首页")
        human_delay(0.4 if fast_mode else 1.0, 0.9 if fast_mode else 2.4)
        try:
            _, refreshed_home = client.navigate("", referer=f"{client.base_url}/user-login.htm")
            cookie_store.save(client.session)
            return True, refreshed_home
        except Exception:
            cookie_store.save(client.session)
            return True, ""

    return False, f"登录失败: {message or login_text[:200]}"


def browse_naturally(
    client: HumanHttpClient,
    link_pool: list[str],
    count: int,
    fast_mode: bool = False,
    visited: Optional[set[str]] = None,
) -> list[str]:
    """随机访问若干首页帖子/板块链接，模拟人类正常浏览轨迹。"""
    if count <= 0 or not link_pool:
        return link_pool

    pool = list(link_pool)
    if visited is None:
        visited = set()
    for _ in range(count):
        candidates = [link for link in pool if link not in visited]
        if not candidates:
            break
        target = random.choice(candidates[:12])
        visited.add(target)
        human_delay(0.5 if fast_mode else 1.5, 1.0 if fast_mode else 4.0)
        log(f"模拟浏览页面: /{target}")
        try:
            resp, html = client.navigate(target, referer=client.current_url or f"{client.base_url}/")
            if resp.status_code == 200:
                more_links = extract_browse_links(html)
                for link in more_links:
                    if link not in pool and len(pool) < 30:
                        pool.append(link)
                human_delay(0.8 if fast_mode else 2.5, 1.5 if fast_mode else 6.5)
        except Exception as exc:
            log(f"浏览页面 /{target} 跳过: {exc}")
    return pool


def execute_sign_in(
    client: HumanHttpClient,
    account: Account,
    cookie_store: CookieStore,
    home_html: str,
    config: RunConfig,
) -> tuple[bool, str]:
    """先访问签到页面获取上下文与动态 sign（如有），再拟人化提交签到。"""
    fast_mode = config.no_delay
    auth_retried = False
    sign_token = extract_sign_token(home_html)

    for attempt in range(config.max_retries):
        human_delay(0.4 if fast_mode else 1.2, 0.9 if fast_mode else 3.2)

        sign_referer = f"{client.base_url}/"
        try:
            sign_get_resp, sign_get_html = client.navigate(
                "sg_sign.htm",
                referer=client.current_url or f"{client.base_url}/",
            )
            block_reason = detect_anti_bot_block(
                sign_get_resp.status_code, sign_get_html, getattr(sign_get_resp, "headers", None)
            )
            if block_reason:
                return False, block_reason

            if is_transient_server_error(sign_get_resp.status_code, sign_get_html):
                log(f"第 {attempt + 1} 次访问签到页遇到服务器临时异常（HTTP {sign_get_resp.status_code}）")
                if attempt + 1 < config.max_retries:
                    retry_backoff(attempt)
                    continue
                return False, f"服务器持续异常（HTTP {sign_get_resp.status_code}）"

            final_url = getattr(sign_get_resp, "url", "") or ""
            if (
                "user-login.htm" in final_url
                or "请登录后再签到" in sign_get_html
                or (
                    sign_get_resp.status_code == 200
                    and detect_login_state(sign_get_html) == "logged_out"
                )
            ):
                if not auth_retried:
                    log("签到页提示未登录，清除缓存 Cookie 后重新登录...")
                    cookie_store.clear()
                    ok, login_res = perform_login(client, account, cookie_store, fast_mode=fast_mode)
                    if not ok:
                        return False, login_res
                    auth_retried = True
                    continue
                return False, "Cookie 失效且重新登录后仍提示未登录"

            if sign_get_resp.status_code == 200:
                sign_referer = f"{client.base_url}/sg_sign.htm"
                page_sign = extract_sign_token(sign_get_html)
                if page_sign:
                    sign_token = page_sign
        except Exception as exc:
            log(f"访问签到页异常（第 {attempt + 1} 次）: {exc}")
            if attempt + 1 < config.max_retries:
                retry_backoff(attempt)
                continue
            return False, f"访问签到页失败: {exc}"

        human_delay(0.5 if fast_mode else 1.2, 1.0 if fast_mode else 3.2)

        post_data = {"sign": sign_token} if sign_token else None
        try:
            rsp, rsp_text = client.xhr_post("sg_sign.htm", data=post_data, referer=sign_referer)
        except Exception as exc:
            log(f"第 {attempt + 1} 次签到请求异常: {exc}")
            if attempt + 1 < config.max_retries:
                retry_backoff(attempt)
                continue
            return False, f"签到请求失败: {exc}"

        block_reason = detect_anti_bot_block(rsp.status_code, rsp_text, getattr(rsp, "headers", None))
        if block_reason:
            return False, block_reason

        code, message = parse_api_response(rsp_text)
        combined = f"{message} {rsp_text}"
        log(f"第 {attempt + 1} 次签到响应: {message or rsp_text[:120]}")

        if any(k in combined for k in ("今天已经签过", "今日已签", "已经签到")):
            return True, message or "今天已经签过啦！（不再重复签到）"

        if "请登录后再签到" in combined or "请先登录" in combined:
            if not auth_retried:
                log("接口提示请登录后再签到，清除旧 Cookie 并尝试重新登录...")
                cookie_store.clear()
                ok, login_res = perform_login(client, account, cookie_store, fast_mode=fast_mode)
                if not ok:
                    return False, login_res
                auth_retried = True
                continue
            return False, "Cookie 无效，重新登录后仍提示请登录"

        if "操作存在风险" in combined:
            return False, f"触发站点风险提示（{message or '操作存在风险'}），已停止重试以免触发封禁"

        if "成功" in combined or code == "0":
            return True, message or "签到成功"

        if is_transient_server_error(rsp.status_code, rsp_text):
            if attempt + 1 < config.max_retries:
                retry_backoff(attempt)
                continue
            return False, f"服务器持续返回 {rsp.status_code}"

        if attempt + 1 < config.max_retries:
            retry_backoff(attempt)
            continue
        return False, f"未知响应: {message or rsp_text[:200]}"

    return False, "达到最大重试次数，签到失败"


def process_account(account: Account, config: RunConfig) -> tuple[bool, str]:
    masked = mask_username(account.username)
    profile = select_browser_profile(account, config.impersonate_override)
    log(
        f"开始处理账户 {account.domain} ({masked}) | 画像={profile.label} | 代理={mask_proxy(account.proxy or config.global_proxy)}"
    )

    if config.dry_run:
        return True, f"[dry-run] 配置与画像检查通过：{profile.label}"

    cookie_store = CookieStore(config.cookie_dir, account)
    client = HumanHttpClient(account, profile, config)
    fast_mode = config.no_delay

    try:
        loaded = 0
        if not config.no_cache:
            loaded = cookie_store.load(client.session)
            if loaded > 0:
                log(f"已加载缓存 Cookie（{loaded} 条），验证会话状态...")

        home_resp: Any = None
        home_html = ""
        for attempt in range(config.max_retries):
            try:
                home_resp, home_html = client.navigate("")
                block_reason = detect_anti_bot_block(
                    home_resp.status_code, home_html, getattr(home_resp, "headers", None)
                )
                if block_reason:
                    return False, block_reason
                if is_transient_server_error(home_resp.status_code, home_html):
                    if attempt + 1 < config.max_retries:
                        log(f"首页暂时异常（HTTP {home_resp.status_code}）")
                        retry_backoff(attempt)
                        continue
                    return False, f"首页持续异常（HTTP {home_resp.status_code}）"
                break
            except Exception as exc:
                log(f"访问首页异常（第 {attempt + 1} 次）: {exc}")
                if attempt + 1 < config.max_retries:
                    retry_backoff(attempt)
                    continue
                return False, f"访问首页失败: {exc}"

        login_state = detect_login_state(home_html)
        if login_state == "logged_in" or (login_state == "unknown" and loaded > 0):
            log("本地 Cookie 仍有效，免密保持登录状态")
        else:
            log("当前未登录（或 Cookie 已过期），执行模拟登录...")
            ok, login_result = perform_login(client, account, cookie_store, fast_mode=fast_mode)
            if not ok:
                return False, login_result
            if login_result:
                home_html = login_result

        browse_total = random.randint(config.browse_min, config.browse_max) if config.browse_max > 0 else 0
        pre_browse = 1 if browse_total >= 1 else 0
        post_browse = browse_total - pre_browse

        links = extract_browse_links(home_html)
        visited_links: set[str] = set()
        if pre_browse > 0 and links:
            links = browse_naturally(client, links, pre_browse, fast_mode=fast_mode, visited=visited_links)

        sign_ok, sign_msg = execute_sign_in(client, account, cookie_store, home_html, config)

        if sign_ok and post_browse > 0 and links:
            browse_naturally(client, links, post_browse, fast_mode=fast_mode, visited=visited_links)

        cookie_store.save(client.session)
        return sign_ok, sign_msg
    except Exception as exc:
        return False, f"执行异常: {exc}"
    finally:
        client.close()


def main(argv: Optional[list[str]] = None) -> int:
    try:
        config = load_config(argv)
    except SystemExit as exc:
        return int(exc.code or 0)

    if not HAS_CURL_CFFI and requests is None:
        log("缺少 HTTP 依赖，请在青龙 Python3 依赖中安装 curl_cffi（或 requests）")
        return 2

    raw_login = os.getenv("HIFINI_LOGIN", "").strip()
    if not raw_login:
        log("请设置 HIFINI_LOGIN 环境变量（格式：域名|用户名|密码，多账号用 & 分隔）")
        return 2

    try:
        accounts = parse_accounts(raw_login)
    except ValueError as exc:
        log(str(exc))
        return 2

    if not accounts:
        log("HIFINI_LOGIN 中未解析到有效账号")
        return 2

    log(f"共读取 {len(accounts)} 个账号 | Cookie 目录: {config.cookie_dir}")
    if not HAS_CURL_CFFI:
        log("提示：未检测到 curl_cffi，已降级为 requests；建议在青龙安装 curl_cffi")

    if not config.dry_run and not config.no_delay and config.max_delay > 0:
        human_delay(
            config.min_delay,
            config.max_delay,
            label="启动随机延迟中（HIFINI_NO_DELAY=true 可跳过）",
        )

    execution_list = list(accounts)
    if len(execution_list) > 1:
        random.shuffle(execution_list)

    results: list[tuple[Account, bool, str]] = []
    for idx, account in enumerate(execution_list):
        if idx > 0 and not config.dry_run:
            if config.no_delay:
                human_delay(0.3, 0.8, label="切换下一账号")
            elif config.account_delay_max > 0:
                human_delay(
                    config.account_delay_min,
                    config.account_delay_max,
                    label="模拟切换账号间隔",
                )

        ok, msg = process_account(account, config)
        results.append((account, ok, msg))
        log(f"账户 {account.domain} ({mask_username(account.username)}) {'成功' if ok else '失败'}: {msg}")

    report_lines = [
        f"{'✅' if ok else '❌'} {account.domain} ({mask_username(account.username)}): {msg}"
        for account, ok, msg in results
    ]
    success_count = sum(1 for _, ok, _ in results if ok)
    summary = (
        f"共 {len(results)} 个账号，成功 {success_count} 个，失败 {len(results) - success_count} 个\n"
        + "\n".join(report_lines)
    )
    log(f"任务结束：成功 {success_count}/{len(results)}")

    if not config.dry_run and config.notify:
        send_notification(f"HiFiNi 签到 {success_count}/{len(results)}", summary)

    if config.dry_run or not config.strict_exit:
        return 0
    return 0 if success_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
