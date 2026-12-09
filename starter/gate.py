from math import comb

# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from harness.contracts import TraceRow, is_hash
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    hash_fields = ("base_hash", "cand_hash", "evaluator_hash", "budget_hash", "lock_hash")
    if not isinstance(lock, dict) or not all(is_hash(lock.get(field)) for field in hash_fields):
        raise EvidenceError("Khóa thiếu checksum hợp lệ")
    tasks = lock.get("tasks")
    if not isinstance(tasks, dict) or not tasks or any(not isinstance(key, str) or not key for key in tasks):
        raise EvidenceError("Khóa thiếu danh sách tác vụ val hợp lệ")

    positions = {task_id: i for i, task_id in enumerate(sorted(tasks))}
    run_settings = None
    branches = (("v0", base, lock["base_hash"]), ("v1", cand, lock["cand_hash"]))
    for branch, (version, rows, config_hash) in enumerate(branches):
        if not isinstance(rows, list) or len(rows) != len(tasks):
            raise EvidenceError(f"Số tác vụ {version} không khớp khóa")

        seen = set()
        for line_number, row in enumerate(rows, start=1):
            try:
                trace = TraceRow.from_dict(row)
            except (TypeError, ValueError, KeyError) as exc:
                raise EvidenceError(f"Trace {version} dòng {line_number} sai định dạng") from exc

            task_id = trace.task_id
            if not isinstance(task_id, str) or task_id not in tasks or task_id in seen:
                raise EvidenceError(f"Trace {version} dòng {line_number} có ID tác vụ thừa hoặc trùng")
            seen.add(task_id)
            if trace.split != "val" or trace.version != version:
                raise EvidenceError(f"Sai split hoặc phiên bản ở tác vụ {task_id} của {version}")

            task = tasks[task_id]
            if (not isinstance(task, dict) or trace.task_hash != task.get("sha256")
                    or trace.protected is not task.get("protected")
                    or not isinstance(trace.family, str) or not trace.family or trace.family != task.get("family")):
                raise EvidenceError(f"Metadata ở tác vụ {task_id} của {version} khác khóa")
            if (trace.config_hash != config_hash or trace.evaluator_hash != lock["evaluator_hash"]
                    or trace.budget_hash != lock["budget_hash"] or trace.lock_hash != lock["lock_hash"]):
                raise EvidenceError(f"Checksum ở tác vụ {task_id} của {version} khác khóa")

            call_ids = trace.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or not all(isinstance(call_id, str) and call_id for call_id in call_ids)
                    or len(set(call_ids)) != len(call_ids)):
                raise EvidenceError(f"Danh sách call_ids sai ở tác vụ {task_id} của {version}")

            if not all(isinstance(value, str) and value for value in (trace.model, trace.run_id)):
                raise EvidenceError(f"Thiếu model hoặc run_id ở tác vụ {task_id} của {version}")
            settings = (trace.mode, trace.model, trace.seed, trace.run_id)
            if run_settings is None:
                run_settings = settings
            elif settings != run_settings:
                raise EvidenceError(f"Mode, model, seed hoặc run_id không nhất quán ở tác vụ {task_id} của {version}")

            position = positions[task_id]
            expected_order = 2 * position + (position + branch) % 2
            if type(trace.pair_order) is not int or trace.pair_order != expected_order:
                raise EvidenceError(f"Thứ tự ghép cặp sai ở tác vụ {task_id} của {version}")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    after_by_id = {row["task_id"]: row["passed"] for row in cand}
    cells = {(True, True): "n11", (False, True): "b", (True, False): "c", (False, False): "n00"}
    counts = dict.fromkeys(cells.values(), 0)
    protected_broken = 0
    flips = []
    for row in sorted(base, key=lambda item: item["task_id"]):
        task_id = row["task_id"]
        cell = cells[row["passed"], after_by_id[task_id]]
        counts[cell] += 1
        if cell in ("b", "c"):
            is_protected = task_id in protected
            flips.append({"task_id": task_id, "family": row["family"], "direction": cell, "protected": is_protected})
            if cell == "c" and is_protected:
                protected_broken += 1
    return {**counts, "c_protected": protected_broken, "flips": flips}


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if any(type(value) is not int or value < 0 for value in (b, c)):
        raise ValueError("McNemar cần b và c là số nguyên không âm")
    disagreements = b + c
    tail = sum(comb(disagreements, i) for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail / (1 << disagreements))


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    gain = stats["b"] - stats["c"]
    minimum = prereg["min_net_gain"]
    reasons = []
    if gain < minimum:
        reasons.append(f"Mức tăng ròng b − c là {gain}, dưới ngưỡng {minimum}")

    limits = (
        ("c", "max_broken", "Số tác vụ hồi quy", ""),
        ("c_protected", "max_protected_broken", "Số tác vụ protected hồi quy", ""),
        ("critical", "max_critical", "Số lỗi nghiêm trọng", ""),
        ("token_increase_pct", "max_token_increase_pct", "Mức tăng token", "%"),
    )
    for metric, threshold, label, unit in limits:
        value, maximum = stats[metric], prereg[threshold]
        if value > maximum:
            reasons.append(f"{label} là {value}{unit}, vượt ngưỡng {maximum}{unit}")
    if prereg["require_significance"] and stats["p_value"] > prereg["alpha"]:
        reasons.append(f"p-value là {stats['p_value']}, vượt ngưỡng alpha {prereg['alpha']}")
    return ("REJECT", reasons) if reasons else ("ACCEPT", reasons)
