# -*- coding: utf-8 -*-
"""Web 服务的部署配置、结构化日志与健康检查辅助工具。"""
import datetime
import json
import logging
import os
import sys
import uuid


LOGGER_NAME = "vibroacoustic.web"


def env_int(name, default, minimum=None, maximum=None):
    """读取整数环境变量并校验范围；缺省时返回默认值。"""
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return int(default)
    try:
        value = int(str(raw).strip())
    except ValueError:
        raise ValueError("环境变量 %s 必须是整数，当前值为 %r" % (name, raw))
    if minimum is not None and value < int(minimum):
        raise ValueError("环境变量 %s 不能小于 %d" % (name, int(minimum)))
    if maximum is not None and value > int(maximum):
        raise ValueError("环境变量 %s 不能大于 %d" % (name, int(maximum)))
    return value


def utc_now():
    """返回带 Z 后缀的 UTC ISO 时间。"""
    return datetime.datetime.utcnow().isoformat(timespec="milliseconds") + "Z"


def make_request_id(candidate=None):
    """复用合法的上游请求编号，否则生成短随机编号。"""
    text = str(candidate or "").strip()
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
    if text and len(text) <= 64 and all(ch in allowed for ch in text):
        return text
    return uuid.uuid4().hex[:12]


def directory_writable(path):
    """通过实际创建探针文件判断目录是否可写。"""
    if not path or not os.path.isdir(path):
        return False
    probe = os.path.join(
        path, ".vibro_write_probe_%d_%s" % (os.getpid(), uuid.uuid4().hex[:8])
    )
    try:
        with open(probe, "wb") as fh:
            fh.write(b"")
        return True
    except OSError:
        return False
    finally:
        try:
            if os.path.isfile(probe):
                os.remove(probe)
        except OSError:
            pass


class _JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "time": datetime.datetime.utcfromtimestamp(record.created).isoformat(
                timespec="milliseconds"
            ) + "Z",
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        payload.update(getattr(record, "fields", {}) or {})
        return json.dumps(payload, ensure_ascii=False, default=str)


class _TextFormatter(logging.Formatter):
    def format(self, record):
        timestamp = datetime.datetime.fromtimestamp(record.created).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        fields = getattr(record, "fields", {}) or {}
        suffix = ""
        if fields:
            suffix = " " + " ".join(
                "%s=%s" % (
                    key,
                    json.dumps(value, ensure_ascii=False, default=str),
                )
                for key, value in sorted(fields.items())
            )
        return "%s %s %s%s" % (
            timestamp, record.levelname, record.getMessage(), suffix
        )


def configure_logging():
    """按环境变量配置 Web 服务日志，支持 text 与 json 两种格式。"""
    level_name = (os.environ.get("VIBRO_LOG_LEVEL") or "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    log_format = (os.environ.get("VIBRO_LOG_FORMAT") or "text").strip().lower()
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass
    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(level)
    handler.setFormatter(
        _JsonFormatter() if log_format == "json" else _TextFormatter()
    )
    logger.addHandler(handler)
    return logger


def log_event(level, event, **fields):
    """写一条带结构化字段的服务日志。"""
    logger = logging.getLogger(LOGGER_NAME)
    if isinstance(level, int):
        level_value = level
    else:
        level_value = getattr(logging, str(level).upper(), logging.INFO)
    clean_fields = {}
    for key, value in fields.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            clean_fields[str(key)] = value
        else:
            clean_fields[str(key)] = str(value)
    logger.log(level_value, str(event), extra={"fields": clean_fields})
