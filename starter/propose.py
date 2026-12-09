from dataclasses import asdict
from pathlib import Path
from shutil import copytree, rmtree

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.contracts import atomic_text, canonical, tree_hash
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if any(cluster.get("split") != "dev" for cluster in clusters):
        raise ValueError("Proposer chỉ nhận các cụm dev")

    event_fields = ("suite", "passed", "attempt", "failed_tags")
    cards = []
    for cluster in clusters[:max(0, min(3, max_cards))]:
        events = []
        for item in cluster["evidence"]:
            if item.get("split") != "dev":
                continue
            event = item["event"]
            events.append({field: event[field] for field in event_fields if field in event})
        cards.append({"key": cluster["key"], "count": len(cluster["task_ids"]), "events": events})

    config_dir = Path(config_dir)
    skills = config_dir / "skills"
    if config_dir.is_symlink() or skills.is_symlink():
        raise ValueError("Snapshot cấu hình chứa liên kết")
    paths = [config_dir / "system_prompt.md", *sorted(skills.glob("*.md")), config_dir / "memory.jsonl"]
    config = {}
    for path in paths:
        if path.is_symlink():
            raise ValueError("Snapshot cấu hình chứa liên kết")
        if path.is_file():
            config[path.relative_to(config_dir).as_posix()] = path.read_text(encoding="utf-8")

    return [
        {"role": "system", "content": (
            "Use the dev failure cards and the current configuration to propose a single change. "
            "Return one JSON object with change_type, target_file, content, target_cluster, hypothesis, "
            "predicted_delta_pp and predicted_token_change_pct. Use finite numbers for both predictions. "
            "Use edit_prompt for a replacement system_prompt.md, add_skill for a new skills/*.md file, "
            "or add_memory for one to five JSON object lines to append to memory.jsonl."
        )},
        {"role": "user", "content": canonical({"split": "dev", "cards": cards, "config": config})},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    proposal = parse_proposal(canonical(asdict(proposal)))
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    if out_dir.exists() or out_dir.is_symlink() or out_dir.resolve().is_relative_to(base_dir.resolve()):
        raise ValueError("Đường dẫn ứng viên đã tồn tại hoặc nằm trong snapshot gốc")
    tree_hash(base_dir)

    base_target = base_dir / proposal.target_file
    if proposal.change_type == "add_skill" and base_target.exists():
        raise ValueError("Skill đã tồn tại")
    before = base_target.read_text(encoding="utf-8") if base_target.exists() else ""
    after = proposal.content.replace("\r\n", "\n")
    if proposal.change_type == "add_memory":
        separator = "\n" if before and not before.endswith("\n") else ""
        after = before + separator + after.strip() + "\n"
    if before == after:
        raise ValueError("Đề xuất không thay đổi nội dung cấu hình")

    diff_path = out_dir.with_suffix(".diff")
    previous_diff = diff_path.read_bytes() if diff_path.is_file() else None
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir()
    try:
        copytree(base_dir, out_dir, dirs_exist_ok=True)
        atomic_text(out_dir / proposal.target_file, after)
        write_candidate_record(out_dir, proposal, before, after)
    except (OSError, ValueError):
        rmtree(out_dir)
        if diff_path.is_file():
            if previous_diff is None:
                diff_path.unlink()
            elif diff_path.read_bytes() != previous_diff:
                diff_path.write_bytes(previous_diff)
        raise
    return out_dir
