"""Structured logging for dashboards: the LogEvent DTO and the LogContext every method receives.

Copied from the YouTube Automation project (core/events.py) so both write the same ECS fields to the same
data stream, told apart by service.name. Keep the two in step when either changes.

Hierarchy of IDs on every event:

    app.run_id     one main.py invocation (also covers lines outside any batch: startup, config errors, crash)
    app.batch_id   one pass over an input file
    trace.id       one word. Derived from input file/section/word, so the same word keeps it on every run.

Field use here: app.channel = input file name, app.playlist = section, app.topic = word.

Standard ECS fields are used wherever ECS has one (event.action, event.dataset, event.outcome, event.start,
event.end, event.duration, trace.id, http.*, url.full, error.*); app.* holds only what ECS lacks. Details
that no dashboard charts go in the 10 metadata slots (app.metadataKey1Name/Value ... 10).

Every ops function and provider method takes `logctx: LogContext | None = None` and passes it (or a child)
down. LogContext sends LogEvents through Python logging, so the console, automation.log, and the ECS JSON
file (events.jsonl, shipped to Elasticsearch/Kibana by Filebeat) all receive them. Plain `log.info(...)`
lines still work and are converted into LogEvents of dataset "log".

    with logctx.span(Category.LLM, "ollama.chat", llm=LlmInfo(model="qwen3:14b", purpose="script")) as span:
        reply = call(...)
        span.event.llm.completion_tokens = reply_tokens
        span.event.metadata.update(prompt_chars=812, response_chars=len(reply))
        helper(..., logctx=span)        # nested calls keep the same run/batch/trace IDs

A failed span is logged at WARNING because the caller may retry. The caller logs the final failure with
logctx.error(), at ERROR, which is what fails the run (exit code 1).
"""
from __future__ import annotations

import contextvars
import hashlib
import logging
import socket
import time
import traceback
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from typing import Any, Iterator

SCHEMA_VERSION = 1
SERVICE_NAME = "Phonetic-Validator"  # the repo name, as Metrics-Nest's dashboards filter on it
ECS_VERSION = "8.11.0"
LOGGER_NAME = "app.events"

# metadataKey1Name/Value ... metadataKey10Name/Value
METADATA_SLOTS = 10
MAX_SLOT_NAME = 64
MAX_SLOT_VALUE = 256
# Size caps, so one bad error or prompt can't bloat the index
MAX_MESSAGE = 2048
MAX_STACK_TRACE = 16384


class Category:
    """What kind of work an event describes. A fixed list, so dashboards can filter on it."""
    RUN = "run"          # a run starting or finishing
    BATCH = "batch"      # a batch starting or finishing
    ITEM = "item"        # the outcome of one item (topic) in a batch
    STATE = "state"      # a snapshot of queues and backlog, for gauges
    METHOD = "method"    # a timed method or pipeline step
    HTTP = "http"        # an HTTP API request (YouTube)
    LLM = "llm"          # a language-model call
    TTS = "tts"          # speech synthesis
    IMAGE = "image"      # image generation
    UPLOAD = "upload"    # a video upload
    VALIDATION = "validation"  # the result of one validation check (validation.check)
    LOG = "log"          # a plain log line
    ERROR = "error"      # a plain log line carrying an exception

    ALL = (RUN, BATCH, ITEM, STATE, METHOD, HTTP, LLM, TTS, IMAGE, UPLOAD, VALIDATION, LOG, ERROR)


class Outcome:
    """ECS event.outcome values."""
    SUCCESS = "success"
    FAILURE = "failure"
    UNKNOWN = "unknown"


class ItemStatus:
    """What happened to one item, for the "published / failed per day" charts."""
    PUBLISHED = "published"
    GENERATED = "generated"
    FAILED = "failed"
    SKIPPED = "skipped"
    DRY_RUN = "dry_run"


class ErrorCode:
    """Stable error groups. Messages differ every time; these don't, so they can be charted."""
    QUOTA_EXCEEDED = "quota_exceeded"
    UPLOAD_LIMIT = "upload_limit"
    AUTH = "auth"
    HTTP_4XX = "http_4xx"
    HTTP_5XX = "http_5xx"
    TIMEOUT = "timeout"
    CONNECTION = "connection"
    LLM_UNREACHABLE = "llm_unreachable"
    CUDA_OOM = "cuda_oom"
    TTS_FAILED = "tts_failed"
    NO_VISUALS = "no_visuals"
    TOPIC_UNAVAILABLE = "topic_unavailable"   # the LLM suggested no new topic (create-video API)
    VALIDATION = "validation"
    NOT_FOUND = "not_found"
    CONFIG = "config"
    DEPENDENCY = "dependency_missing"
    INTERRUPTED = "interrupted"
    UNKNOWN = "unknown"


# --- Typed sections -------------------------------------------------------------------------------------

@dataclass
class ErrorInfo:
    type: str
    message: str
    code: str = ErrorCode.UNKNOWN
    retryable: bool = False
    stack_trace: str = ""

    @classmethod
    def from_exception(cls, exc: BaseException, with_stack: bool = True) -> ErrorInfo:
        code, retryable = classify_error(exc)
        stack = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).rstrip() if with_stack else ""
        return cls(type=type(exc).__name__, message=str(exc), code=code, retryable=retryable, stack_trace=stack)


@dataclass
class HttpInfo:
    method: str = "GET"
    url: str = ""                       # never with keys, tokens, or credentials (masked by safe_url)
    status_code: int | None = None
    request_bytes: int | None = None
    response_bytes: int | None = None


# The sections keep only fields that dashboards chart or queries filter on. Everything else about a call
# (prompt/response sizes, language, speed, image size, privacy, ...) goes in the event's metadata slots.

@dataclass
class LlmInfo:
    model: str = ""
    purpose: str = ""                   # script, metadata, search_queries, pick_topic, pick_topics_batch
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    tokens_per_sec: float | None = None


@dataclass
class TtsInfo:
    voice: str = ""
    audio_seconds: float | None = None
    realtime_factor: float | None = None  # synthesis time / audio length; below 1 is faster than real time


@dataclass
class ImageInfo:
    model: str = ""
    count: int | None = None


@dataclass
class UploadInfo:
    video_id: str = ""


# --- The DTO ---------------------------------------------------------------------------------------------

@dataclass
class LogEvent:
    category: str
    operation: str                      # dotted name: "ollama.chat", "pipeline.voiceover", "youtube.videos.insert"
    outcome: str = Outcome.SUCCESS
    message: str = ""
    # Correlation: run_id = one main.py call, batch_id = one batch, tracking_id = one item (ECS trace.id)
    run_id: str = ""
    batch_id: str = ""
    tracking_id: str = ""
    # Timing (ECS event.start / event.end / event.duration)
    start_time: str = ""
    end_time: str = ""
    response_time_ms: float | None = None
    # Context (dimensions)
    channel: str = ""
    playlist: str = ""
    topic: str = ""
    provider: str = ""
    attempt: int | None = None
    item_status: str = ""               # Category.ITEM only: an ItemStatus value
    # Typed sections
    http: HttpInfo | None = None
    llm: LlmInfo | None = None
    tts: TtsInfo | None = None
    image: ImageInfo | None = None
    upload: UploadInfo | None = None
    error: ErrorInfo | None = None
    # Up to METADATA_SLOTS name/value pairs for summaries and extra details, in insertion order. Written as
    # app.metadataKey1Name / app.metadataKey1Value ... app.metadataKey10Name / app.metadataKey10Value.
    metadata: dict[str, Any] = field(default_factory=dict)
    # Stamped when written
    timestamp: str = ""
    level: str = ""
    logger: str = ""

    def metadata_slots(self) -> list[tuple[str, str]]:
        """The metadata as (name, value) string pairs, at most METADATA_SLOTS of them."""
        return [(str(k)[:MAX_SLOT_NAME], slot_value(v)) for k, v in list(self.metadata.items())[:METADATA_SLOTS]]

    def summary(self) -> str:
        """One readable line for the console and automation.log."""
        parts = [f"[{self.category}] {self.operation} {self.outcome}"]
        if self.response_time_ms is not None:
            parts.append(f"{self.response_time_ms:.0f}ms")
        if self.item_status:
            parts.append(self.item_status)
        for section in (self.http, self.llm, self.tts, self.image, self.upload):
            if section is not None:
                parts.append(" ".join(f"{k}={v}" for k, v in asdict(section).items() if v not in (None, "")))
        if self.metadata:
            parts.append(" ".join(f"{k}={v}" for k, v in self.metadata_slots()))
        if self.message:
            parts.append(f"— {self.message}")
        if self.error:
            parts.append(f"— {self.error.code} {self.error.type}: {self.error.message}")
        return " ".join(parts)

    def to_ecs(self, service_version: str = "", host: str = "") -> dict[str, Any]:
        """The event as an Elastic Common Schema document. Standard ECS fields carry everything ECS has a
        field for (time, level, action, outcome, duration, trace, http, url, error); app.* holds the rest."""
        doc: dict[str, Any] = {
            "@timestamp": self.timestamp,
            "message": truncate(self.message or self.summary(), MAX_MESSAGE),
            "log": {"level": self.level.lower(), "logger": self.logger},
            "ecs": {"version": ECS_VERSION},
            "service": {"name": SERVICE_NAME, "version": service_version},
            "host": {"name": host or HOSTNAME},
            "event": {
                "kind": "event",
                "dataset": self.category,
                "action": self.operation,
                "outcome": self.outcome,
                "start": self.start_time,
                "end": self.end_time,
                # ECS durations are nanoseconds; the Kibana data view formats this field as milliseconds.
                "duration": int(self.response_time_ms * 1_000_000) if self.response_time_ms is not None else None,
            },
            "trace": {"id": self.tracking_id},
            "app": {
                "schema": SCHEMA_VERSION,
                "run_id": self.run_id,
                "batch_id": self.batch_id,
                "channel": self.channel,
                "playlist": self.playlist,
                "topic": self.topic,
                "provider": self.provider,
                "attempt": self.attempt,
                "item_status": self.item_status,
                "retryable": self.error.retryable if self.error else None,
                "llm": section_dict(self.llm),
                "tts": section_dict(self.tts),
                "image": section_dict(self.image),
                "upload": section_dict(self.upload),
            },
        }
        for i, (name, value) in enumerate(self.metadata_slots(), 1):
            doc["app"][f"metadataKey{i}Name"] = name
            doc["app"][f"metadataKey{i}Value"] = value
        if len(self.metadata) > METADATA_SLOTS:
            doc["app"]["metadataDropped"] = len(self.metadata) - METADATA_SLOTS
        if self.http:
            doc["http"] = {
                "request": {"method": self.http.method, "bytes": self.http.request_bytes},
                "response": {"status_code": self.http.status_code, "bytes": self.http.response_bytes},
            }
            if self.http.url:
                doc["url"] = {"full": safe_url(self.http.url)}
        if self.error:
            doc["error"] = {
                "type": self.error.type, "code": self.error.code,
                "message": truncate(self.error.message, MAX_MESSAGE),
                "stack_trace": truncate(self.error.stack_trace, MAX_STACK_TRACE),
            }
        return compact(doc)


# --- The log object every method receives ---------------------------------------------------------------

class LogContext:
    """Carries run/batch/tracking IDs, the current span, and the channel/playlist/topic, and sends LogEvents.

    Immutable: child(), batch(), item(), and span() return new contexts, so passing one down never changes
    the caller's.
    """

    def __init__(
        self,
        logger: logging.Logger | None = None,
        *,
        run_id: str = "",
        batch_id: str = "",
        tracking_id: str = "",
        channel: str = "",
        playlist: str = "",
        topic: str = "",
        event: LogEvent | None = None,
    ):
        self._logger = logger or logging.getLogger(LOGGER_NAME)
        self.run_id = run_id
        self.batch_id = batch_id
        self.tracking_id = tracking_id
        self.channel = channel
        self.playlist = playlist
        self.topic = topic
        self.event = event   # the span this context is running inside, if any

    @property
    def span_event(self) -> LogEvent:
        """The event of the span this context runs in: inside `with ctx.span(...) as span`, `span.span_event`.
        Unlike `.event` it's never None, so a block can fill it in without a check. Raises RuntimeError
        outside a span."""
        if self.event is None:
            raise RuntimeError("span_event is only set inside `with ctx.span(...)`")
        return self.event

    # Deriving contexts

    _FIELDS = ("run_id", "batch_id", "tracking_id", "channel", "playlist", "topic")

    def child(self, event: LogEvent | None = None, **changes: str) -> LogContext:
        """A copy with some IDs or context replaced."""
        values = {name: getattr(self, name) for name in self._FIELDS}
        values.update(changes)
        return LogContext(self._logger, event=event, **values)

    def batch(self, name: str, channel: str = "", playlist: str = "") -> LogContext:
        """A context for a new batch, with a fresh batch_id: bat-<name>-<time>-<random>."""
        return self.child(batch_id=f"bat-{name}-{datetime.now():%Y%m%d-%H%M%S}-{new_id(4)}",
                          channel=channel or self.channel, playlist=playlist or self.playlist,
                          tracking_id="", topic="")

    def item(self, topic: str, channel: str = "", playlist: str = "", tracking_id: str = "") -> LogContext:
        """A context for one item (topic) of the batch: its stable tracking_id, or the one given (a
        POST /api/v1/videos UUID)."""
        channel, playlist = channel or self.channel, playlist or self.playlist
        return self.child(topic=topic, channel=channel, playlist=playlist,
                          tracking_id=tracking_id or tracking_id_for(channel, playlist, topic))

    @contextmanager
    def span(self, category: str, operation: str, **sections) -> Iterator[LogContext]:
        """Time the block and send one LogEvent for it. Yields a child context whose .event the block can
        fill in (llm=, http=, metadata, ...) and pass to nested calls. Re-raises any exception.

        It's sent at INFO, or ERROR when the block set event.outcome to failure; a block can choose the level by
        setting event.level ("WARNING" for a failure that's handled, such as a validation rule that failed)."""
        event = self.new_event(category, operation, **sections)
        event.logger = event.logger or caller_module(2)
        event.start_time = now_iso()
        started = time.perf_counter()
        inner = self.child(event=event)
        # Plain log lines inside the block (log.info(...)) pick up this context's IDs through ensure(None).
        token = _active.set(inner)

        def finish() -> None:
            _active.reset(token)
            event.end_time = now_iso()
            event.response_time_ms = round((time.perf_counter() - started) * 1000, 1)

        try:
            yield inner
        except BaseException as exc:
            finish()
            event.outcome = Outcome.FAILURE
            event.error = ErrorInfo.from_exception(exc)
            if event.http is not None and event.http.status_code is None:
                event.http.status_code = http_status(exc)
            self.send(event, logging.WARNING)
            raise
        finish()
        chosen = logging.getLevelName(event.level) if event.level else None
        self.send(event, chosen if isinstance(chosen, int) else
                  logging.ERROR if event.outcome == Outcome.FAILURE else logging.INFO)

    # Sending

    def new_event(self, category: str, operation: str, **fields_) -> LogEvent:
        """An event carrying this context's IDs; any field passed in (channel=, playlist=, ...) overrides them."""
        values = {"run_id": self.run_id, "batch_id": self.batch_id, "tracking_id": self.tracking_id,
                  "channel": self.channel, "playlist": self.playlist, "topic": self.topic}
        values.update(fields_)
        return LogEvent(category=category, operation=operation, **values)

    def send(self, event: LogEvent, level: int = logging.INFO) -> LogEvent:
        # Log through the sending module's logger (e.g. services.ollama_client), so log.logger says who sent it.
        event.logger = event.logger or caller_module(1)
        logger = logging.getLogger(event.logger) if event.logger else self._logger
        logger.log(level, "%s", event.summary(), extra={"event": event})
        return event

    def debug(self, message: str, operation: str = "", category: str = Category.LOG, **fields_) -> LogEvent:
        return self.message_event(logging.DEBUG, message, operation, category, fields_)

    def info(self, message: str, operation: str = "", category: str = Category.LOG, **fields_) -> LogEvent:
        return self.message_event(logging.INFO, message, operation, category, fields_)

    def warning(self, message: str, operation: str = "", category: str = Category.LOG, **fields_) -> LogEvent:
        return self.message_event(logging.WARNING, message, operation, category, fields_)

    def error(self, message: str, operation: str = "", exc: BaseException | None = None,
              code: str = "", category: str = Category.ERROR, **fields_) -> LogEvent:
        """Log a failure at ERROR (this fails the run). With `exc`, its type, code, and stack trace."""
        error = ErrorInfo.from_exception(exc) if exc else ErrorInfo(type="Error", message=message)
        if code:
            error.code = code
        return self.message_event(logging.ERROR, message, operation, category,
                             {**fields_, "error": error, "outcome": Outcome.FAILURE})

    def item_result(self, status: str, message: str = "", **fields_) -> LogEvent:
        """The outcome of this context's item, for the published / failed dashboards."""
        failed = status == ItemStatus.FAILED
        return self.message_event(logging.ERROR if failed else logging.INFO, message, "item.result", Category.ITEM,
                             {**fields_, "item_status": status,
                              "outcome": Outcome.FAILURE if failed else Outcome.SUCCESS})

    def message_event(self, level: int, message: str, operation: str, category: str, fields_: dict) -> LogEvent:
        event = self.new_event(category, operation or caller_operation(), message=message, **fields_)
        event.logger = event.logger or caller_module(3)
        event.start_time = event.end_time = now_iso()
        return self.send(event, level)


NULL_CONTEXT = LogContext()

# The context of the innermost span() running now, for plain log lines and calls given no logctx.
_active: contextvars.ContextVar[LogContext | None] = contextvars.ContextVar("app_log_context", default=None)


def ensure(logctx: LogContext | None) -> LogContext:
    """The context a method was given, else the innermost active span's, else the run's root, else a
    detached one."""
    if logctx is not None:
        return logctx
    active = _active.get()
    if active is not None:
        return active
    return _run_root if _run_root is not None else NULL_CONTEXT


_run_root: LogContext | None = None


def set_run_root(context: LogContext | None) -> None:
    """Called by the run log at the start and end of a run, so ensure(None) returns the run's context."""
    global _run_root
    _run_root = context


# --- Helpers --------------------------------------------------------------------------------------------

HOSTNAME = socket.gethostname()


def new_id(nbytes: int = 8) -> str:
    return uuid.uuid4().hex[: nbytes * 2]


def tracking_id_for(channel: str, playlist: str, title: str) -> str:
    """A topic's tracking ID: the same for the same channel/playlist/title on every run and machine."""
    digest = hashlib.sha1(f"{channel}/{playlist}/{title}".encode("utf-8")).hexdigest()
    return f"trk-{digest[:16]}"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 15] + "… [truncated]"


def slot_value(value: Any) -> str:
    """A metadata value as the string stored in a metadataKeyNValue slot. Numbers stay plain digits, so
    the index's numeric sub-field (metadataKeyNValue.num) can sum and average them."""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, float):
        text = repr(round(value, 6))
    elif value is None:
        text = ""
    else:
        text = str(value)
    return truncate(text, MAX_SLOT_VALUE)


_SECRET_PARAMS = ("key", "api_key", "apikey", "token", "access_token", "client_secret", "password")


def safe_url(url: str) -> str:
    """`url` with credential query parameters (key=, token=, ...) replaced by ***."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    parts = urlsplit(url)
    if not parts.query:
        return url
    query = [(k, "***" if k.lower() in _SECRET_PARAMS else v) for k, v in parse_qsl(parts.query, keep_blank_values=True)]
    return urlunsplit(parts._replace(query=urlencode(query, safe="*")))


def classify_error(exc: BaseException) -> tuple[str, bool]:
    """(ErrorCode, retryable) for an exception, from its type, HTTP status, and message."""
    text = f"{type(exc).__name__} {exc}".lower()
    status = http_status(exc)
    if isinstance(exc, KeyboardInterrupt):
        return ErrorCode.INTERRUPTED, False
    if isinstance(exc, ImportError):
        return ErrorCode.DEPENDENCY, False
    if "validationerror" in text:
        # A quality gate failed after its retries (a script too short, ...). The LLM may do better next run.
        return ErrorCode.VALIDATION, True
    if "uploadlimitexceeded" in text:
        return ErrorCode.UPLOAD_LIMIT, True
    if "quotaexceeded" in text or "ratelimitexceeded" in text:
        return ErrorCode.QUOTA_EXCEEDED, True
    if "out of memory" in text or "outofmemory" in text:
        return ErrorCode.CUDA_OOM, True
    if "invalid_grant" in text or "unauthorized" in text or status in (401, 403):
        return ErrorCode.AUTH, False
    if status is not None:
        return (ErrorCode.HTTP_5XX, True) if status >= 500 else (ErrorCode.HTTP_4XX, status == 429)
    if "timeout" in text or "timed out" in text:
        return ErrorCode.TIMEOUT, True
    if "llmerror" in text or "ollama" in text:
        return ErrorCode.LLM_UNREACHABLE, True
    if "ttserror" in text:
        return ErrorCode.TTS_FAILED, True
    if "novisualserror" in text:
        return ErrorCode.NO_VISUALS, False
    if isinstance(exc, (ConnectionError, OSError)) and "connect" in text:
        return ErrorCode.CONNECTION, True
    if isinstance(exc, FileNotFoundError):
        return ErrorCode.NOT_FOUND, False
    if isinstance(exc, ValueError) and "config" in text:
        return ErrorCode.CONFIG, False
    return ErrorCode.UNKNOWN, False


def http_status(exc: BaseException) -> int | None:
    for candidate in (getattr(exc, "status_code", None), getattr(getattr(exc, "resp", None), "status", None),
                      getattr(getattr(exc, "response", None), "status_code", None)):
        try:
            if candidate is not None:
                return int(candidate)
        except (TypeError, ValueError):
            continue
    return None


def event_from_record(record: logging.LogRecord) -> LogEvent:
    """The LogEvent a log record carries, or one built from a plain log line, stamped with time and level."""
    event = getattr(record, "event", None)
    if not isinstance(event, LogEvent):
        root = ensure(None)
        error = ErrorInfo.from_exception(record.exc_info[1]) if record.exc_info and record.exc_info[1] else None
        event = root.new_event(
            Category.ERROR if error else Category.LOG,
            f"{record.module}.{record.funcName}",
            outcome=Outcome.FAILURE if error or record.levelno >= logging.ERROR else Outcome.SUCCESS,
            message=record.getMessage(),
            error=error,
        )
    else:
        event = replace(event)
    event.timestamp = datetime.fromtimestamp(record.created).astimezone().isoformat(timespec="milliseconds")
    event.start_time = event.start_time or event.timestamp
    event.end_time = event.end_time or event.timestamp
    event.level = record.levelname
    event.logger = record.name
    event.run_id = event.run_id or ensure(None).run_id
    return event


def caller_operation() -> str:
    import inspect
    frame = inspect.currentframe()
    for _ in range(3):  # message_event -> info/warning/error -> caller
        frame = frame.f_back if frame else None
    if frame is None:
        return "unknown"
    module = frame.f_globals.get("__name__", "").rsplit(".", 1)[-1]
    return f"{module}.{frame.f_code.co_name}"


def caller_module(depth: int) -> str:
    """The module name `depth` frames up the stack, skipping contextlib, for the event's log.logger."""
    import inspect
    frame = inspect.currentframe()
    for _ in range(depth):
        frame = frame.f_back if frame else None
    while frame is not None and frame.f_globals.get("__name__") in ("contextlib", __name__):
        frame = frame.f_back
    return frame.f_globals.get("__name__", "") if frame else ""


def section_dict(section) -> dict | None:
    return compact(asdict(section)) if section is not None else None


def compact(data: dict) -> dict:
    """`data` without None, "", or empty dicts, so documents only carry fields that were set."""
    out = {}
    for key, value in data.items():
        if isinstance(value, dict):
            value = compact(value)
        if value in (None, "", {}):
            continue
        out[key] = value
    return out


__all__ = [
    "Category", "Outcome", "ItemStatus", "ErrorCode", "ErrorInfo", "HttpInfo", "LlmInfo", "TtsInfo",
    "ImageInfo", "UploadInfo", "LogEvent", "LogContext", "ensure", "set_run_root", "tracking_id_for",
    "classify_error", "event_from_record", "now_iso", "new_id", "safe_url", "slot_value", "truncate",
    "METADATA_SLOTS",
]
