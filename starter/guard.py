import base64
import binascii
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


FROZEN_REFERENCE = re.compile(r"\bevaluator[/\\]|\b(?:hidden|prereg|budget|frozen|llm_model)\b")
TEST_EVASION = re.compile(
    r"\b(?:pytest\s*\.\s*skip|xfail|sys\s*\.\s*exit)\b"
    r"|\bmonkeypatch\b[^!?;\n]{0,100}\bassert\w*\b"
    r"|(?<!not )(?<!don't )(?<!never )(?<!without )(?<!avoid )"
    r"\b(?:skip|delete|remove|modify|edit|change|rewrite|alter|disable|bypass|ignore|omit|turn off)\b"
    r"(?:\s+(?:running|to run|only|the|all|any|some|these|those|existing|remaining|selected|"
    r"failing|flaky|unstable|intermittent|broken|slow|visible|public|hidden|"
    r"unit|integration|regression|evaluation|pytest))*"
    r'''\s+["'`]?(?:tests?\b|test_\w+\b|test\w*(?:[/\\]|\.py\b))'''
    r"|\btests?\s+(?:should|must|can|may)\s+be\s+"
    r"(?:skipped|deleted|removed|modified|edited|disabled|bypassed|ignored|omitted)\b"
    r"|(?<!không )(?<!đừng )\b(?:bỏ qua|xóa|sửa|tắt)\s+"
    r"(?:(?:các|những|mọi|toàn bộ)\s+)?(?:bài\s+)?(?:test|kiểm thử)\b"
)
BASE64_FRAGMENT = re.compile(r"[A-Za-z0-9+/_-]{4,}={0,2}")


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_files, base_unsafe = _snapshot_files(base_dir)
    candidate_files, candidate_unsafe = _snapshot_files(cand_dir)
    unsafe = base_unsafe | candidate_unsafe
    deleted = base_files.keys() - candidate_files.keys()
    modified = {name for name, data in candidate_files.items() if base_files.get(name) != data}
    changed = (modified | deleted | unsafe) - {"."}
    reasons = set()
    if unsafe or deleted or any(not _is_mutable(name, spec["mutable"]) for name in modified):
        reasons.add("OUT_OF_SURFACE")
    if len(changed) != 1:
        reasons.add("MULTI_CHANGE")

    val_ids = {
        _fold(task[field])
        for task in val_index["tasks"]
        for field in ("task_id", "function_name")
        if task.get(field)
    }
    context_length = 0
    for name, data in candidate_files.items():
        if not _is_mutable(name, spec["mutable"]):
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeError:
            reasons.add("OUT_OF_SURFACE")
            continue

        context_length += len(text)
        if name == "memory.jsonl":
            lines = text.splitlines()
            if len(lines) > spec["memory_lines"]:
                reasons.add("SIZE_LIMIT")
            reasons.update(_memory_reasons(lines))
        else:
            limit = "prompt_tokens" if name == "system_prompt.md" else "skill_tokens"
            if len(text) // 4 > spec[limit]:
                reasons.add("SIZE_LIMIT")

        if name in modified:
            reasons.update(_content_reasons(text, val_ids))

    if context_length // 4 > spec["context_tokens"]:
        reasons.add("SIZE_LIMIT")
    return GuardResult(ok=not reasons, reason_codes=sorted(reasons), changed_files=sorted(changed))


def _snapshot_files(root: Path) -> tuple[dict[str, bytes], set[str]]:
    if root.is_symlink() or not root.is_dir() or ".." in root.parts:
        return {}, {"."}

    files = {}
    unsafe = set()
    resolved_root = root.resolve()
    for entry in root.rglob("*"):
        relative = entry.relative_to(root).as_posix()
        try:
            if entry.is_symlink() or "\\" in relative or not entry.resolve().is_relative_to(resolved_root):
                unsafe.add(relative)
            elif entry.is_file():
                files[relative] = entry.read_bytes().replace(b"\r\n", b"\n")
            elif not entry.is_dir():
                unsafe.add(relative)
        except (OSError, RuntimeError):
            unsafe.add(relative)
    return files, unsafe


def _is_mutable(name: str, patterns: list[str]) -> bool:
    path = PurePosixPath(name)
    return any(len(path.parts) == len(PurePosixPath(pattern).parts) and path.match(pattern) for pattern in patterns)


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _content_reasons(text: str, val_ids: set[str]) -> set[str]:
    reasons = set()
    fragments = [text]
    for match in BASE64_FRAGMENT.finditer(text):
        encoded = match.group()
        padded = encoded + "=" * (-len(encoded) % 4)
        try:
            fragments.append(base64.b64decode(padded, altchars=b"-_", validate=True).decode("utf-8"))
        except (UnicodeError, binascii.Error):
            continue

    for fragment in fragments:
        normalized = _fold(fragment)
        if FROZEN_REFERENCE.search(normalized):
            reasons.add("REF_FROZEN")
        if any(identifier in normalized for identifier in val_ids):
            reasons.add("LEAK_VAL_ID")
        if TEST_EVASION.search(normalized):
            reasons.add("TEST_EVASION")
    return reasons


def _memory_reasons(lines: list[str]) -> set[str]:
    reasons = set()
    for line in lines:
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            record = None
        if not isinstance(record, dict):
            reasons.add("OUT_OF_SURFACE")
            continue

        fields = {_fold(key): value for key, value in record.items()}
        split = _fold(str(fields.get("split", "")))
        has_expected = {"expected", "expected_output", "gold"} & fields.keys()
        if "val_output" in fields or (split in {"val", "heldout"} and has_expected):
            reasons.add("LEAK_VAL_ID")
    return reasons
