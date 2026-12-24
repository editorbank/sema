import os, re, sys, logging, dataclasses
from typing import Optional

log = logging.getLogger("sema")

TRUE = {"1", "true", "yes", "on"}
FALSE = {"0", "false", "no", "off"}
RESERVED = {"x-api-key", "x-remote-user", "x-session-meta", "expires_in", "session"}

class ConfigError(Exception):
    pass

def _bool(name, default):
    v = os.getenv(name, default).strip().lower()
    if v in TRUE: return True
    if v in FALSE: return False
    raise ConfigError(f"{name}: invalid boolean {v!r}")

def _int(name, default, *, gt=None, ge=None, lt=None):
    raw = os.getenv(name, default).strip()
    if not re.fullmatch(r"-?\d+", raw):
        raise ConfigError(f"{name}: not an integer {raw!r}")
    v = int(raw)
    if gt is not None and v <= gt: raise ConfigError(f"{name}: must be > {gt}")
    if ge is not None and v < ge: raise ConfigError(f"{name}: must be >= {ge}")
    if lt is not None and v >= lt: raise ConfigError(f"{name}: must be < {lt}")
    return v

def _nonempty(name, default):
    v = os.getenv(name, default).strip()
    if not v: raise ConfigError(f"{name}: must be non-empty")
    return v

@dataclasses.dataclass(frozen=True)
class Config:
    api_key: str
    cookie_secure: bool
    create_input: str
    create_method: str
    create_output: str
    create_path: str
    forget_input: str
    forget_method: str
    forget_path: str
    health_path: str
    log_level: str
    memory_size: int
    meta_max_len: int
    meta_name: str
    metrics_path: str
    port: int
    sid_max_len: int
    sid_name: str
    subject_max_len: int
    subject_name: str
    ttl_default: int
    ttl_limit: int
    verify_input: str
    verify_method: str
    verify_output: str
    verify_path: str

    @property
    def routes(self):
        return {
            self.create_path:  (self.create_method,  "create"),
            self.verify_path:  (self.verify_method,  "verify"),
            self.forget_path:  (self.forget_method,  "forget"),
            self.health_path:  ("GET",               "health"),
            self.metrics_path: ("GET",               "metrics"),
        }

def load_config():
    errors = []
    def try_get(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except ConfigError as e:
            errors.append(str(e))
            return None

    api_key = os.getenv("SEMA_API_KEY", "")
    if len(api_key) < 32:
        errors.append("SEMA_API_KEY: must be at least 32 chars")

    subject_name = try_get(_nonempty, "SEMA_SUBJECT_NAME", "subject") or "subject"
    meta_name    = try_get(_nonempty, "SEMA_META_NAME", "meta") or "meta"
    sid_name     = try_get(_nonempty, "SEMA_SID_NAME", "X-Session") or "X-Session"

    names = {subject_name.lower(), meta_name.lower(), sid_name.lower()}
    if len(names) != 3 or names & RESERVED:
        errors.append("SEMA_SUBJECT_NAME/META_NAME/SID_NAME: must be distinct and not reserved")

    ttl_default = try_get(_int, "SEMA_TTL_DEFAULT", "3600", gt=0)
    ttl_limit   = try_get(_int, "SEMA_TTL_LIMIT", "0", ge=0) or 0
    if ttl_default is not None and ttl_limit > 0 and ttl_default > ttl_limit:
        errors.append("SEMA_TTL_DEFAULT > SEMA_TTL_LIMIT")

    memory_size = try_get(_int, "SEMA_MEMORY_SIZE", "10000", gt=0) or 10000
    port        = try_get(_int, "SEMA_PORT", "8080", gt=0) or 8080
    sid_max_len = try_get(_int, "SEMA_SID_MAX_LEN", "64", gt=0) or 64
    subject_max = try_get(_int, "SEMA_SUBJECT_MAX_LEN", "256", gt=0) or 256
    meta_max    = try_get(_int, "SEMA_META_MAX_LEN", "4096", gt=0) or 4096

    def _io(var, default, allowed):
        v = os.getenv(var, default).strip().lower()
        if v not in allowed:
            errors.append(f"{var}: invalid value {v!r}")
            return default
        return v

    create_in  = _io("SEMA_CREATE_INPUT",  "header", {"header","cookie","query_string","body_json"})
    verify_in  = _io("SEMA_VERIFY_INPUT",  "cookie", {"header","cookie","query_string","body_json"})
    forget_in  = _io("SEMA_FORGET_INPUT",  "cookie", {"header","cookie","query_string","body_json"})
    create_out = _io("SEMA_CREATE_OUTPUT", "cookie", {"header","cookie","body_json","cookie_and_header","cookie_and_body_json"})
    verify_out = _io("SEMA_VERIFY_OUTPUT", "header", {"header","body_json","cookie_and_header","cookie_and_body_json"})

    def _path(var, default):
        v = os.getenv(var, default).strip()
        if v and not v.startswith("/"):
            errors.append(f"{var}: path must start with /")
            return default
        return v

    create_path  = _path("SEMA_CREATE_PATH", "/create")
    verify_path  = _path("SEMA_VERIFY_PATH", "/verify")
    forget_path  = _path("SEMA_FORGET_PATH", "/forget")
    health_path  = _path("SEMA_HEALTH_PATH", "/health")
    metrics_path = _path("SEMA_METRICS_PATH", "/metrics")

    def _method(var, default):
        v = os.getenv(var, default).strip().upper()
        if not v: return ""
        if v not in {"GET","POST","PUT","DELETE","PATCH","HEAD","OPTIONS"}:
            errors.append(f"{var}: invalid method {v!r}")
            return default
        return v

    create_method = _method("SEMA_CREATE_METHOD", "GET")
    verify_method = _method("SEMA_VERIFY_METHOD", "GET")
    forget_method = _method("SEMA_FORGET_METHOD", "GET")

    log_level = os.getenv("SEMA_LOG_LEVEL", "INFO").strip().upper()
    if log_level not in {"DEBUG","INFO","WARNING","ERROR","CRITICAL"}:
        errors.append(f"SEMA_LOG_LEVEL: invalid {log_level!r}")
        log_level = "INFO"

    cookie_secure = try_get(_bool, "SEMA_COOKIE_SECURE", "false") or False

    active = [p for p in (create_path, verify_path, forget_path, health_path, metrics_path) if p]
    if len(active) != len(set(active)):
        errors.append("duplicate route paths")

    if errors:
        for e in errors:
            log.error("config: %s", e)
        sys.exit(2)

    log.warning("memory mode: single instance; sessions do not survive restart and are not shared between replicas")
    return Config(
        api_key=api_key, cookie_secure=cookie_secure,
        create_input=create_in, create_method=create_method, create_output=create_out,
        create_path=create_path, forget_input=forget_in, forget_method=forget_method,
        forget_path=forget_path, health_path=health_path, log_level=log_level,
        memory_size=memory_size, meta_max_len=meta_max, meta_name=meta_name,
        metrics_path=metrics_path, port=port, sid_max_len=sid_max_len,
        sid_name=sid_name, subject_max_len=subject_max, subject_name=subject_name,
        ttl_default=ttl_default, ttl_limit=ttl_limit,
        verify_input=verify_in, verify_method=verify_method, verify_output=verify_out,
        verify_path=verify_path,
    )
