"""모호한 대상에 대한 지시문의 우선순위를 고정한다(실제 모델 행동은 별도 평가)."""

from app.agent import SYSTEM
from app.memory import EXTRACT_INSTRUCTIONS


def test_irreversible_writes_are_excluded_before_the_guess_rule():
    policy = SYSTEM.split("- 묻기와 짐작하기.", 1)[1].split("- 캘린더에서 알 수 있는 것", 1)[0]
    first = next(line for line in policy.splitlines() if line.lstrip().startswith("·"))
    for phrase in ("되돌릴 수 없는 일", "memory_forget", "추측하지 않고", "대상을 한 번 확인"):
        assert phrase in first
    assert "되돌릴 수 있거나 확인 카드에서 고칠 수 있는" in policy


def test_recent_story_guess_cannot_override_confirmation():
    story = SYSTEM.split("# 이 채팅의 지난 이야기", 1)[1]
    assert story.index("되돌릴 수 없는 일의 대상이 모호하면 '묻기와 짐작하기'의 확인 규칙이 먼저다") < story.index("대상을 되묻지 않고")


def test_extractor_does_not_modify_existing_memories_to_fulfill_forget_requests():
    privacy = EXTRACT_INSTRUCTIONS.split("# 작업", 1)[0]
    assert "대상이 확인되지 않은 삭제 요청은 기존 기억을 바꾸는 근거가 아니다" in privacy
    assert "삭제나 일부 지우기는 대상이 확정된 뒤 memory_forget 에서만 한다" in privacy
    assert "그 요청을 근거로 invalidate 하거나 일부를 뺀 새 기억을 add 하지 않는다" in privacy


def test_extractor_separates_confirmed_forget_ledger_from_ordinary_corrections():
    policy, ops = EXTRACT_INSTRUCTIONS.split("# 작업", 1)
    assert "'잊기로 한 것' 목록에 기록된 내용은 다시 add 하지 않는다" in policy
    assert "새 말이 기존 기억과 모순되면 target_id 에 그 기억의 id" in ops
