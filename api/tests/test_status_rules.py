import pytest

from shared.status_rules import TransitionError, allowed_targets, check_transition


def base(**overrides):
    args = dict(
        from_status="reported",
        to_status="verified",
        actor_role="officer",
        actor_id="officer-1",
        module="complaint",
        assigned_to=None,
        note=None,
        after_photo_url=None,
    )
    args.update(overrides)
    return args


def code_of(**overrides):
    with pytest.raises(TransitionError) as exc:
        check_transition(**base(**overrides))
    return exc.value


ALLOWED = [
    dict(from_status="reported", to_status="verified", actor_role="officer"),
    dict(from_status="reported", to_status="verified", actor_role="admin"),
    dict(from_status="reported", to_status="rejected", actor_role="officer", note="Not a civic issue"),
    dict(from_status="rejected", to_status="reported", actor_role="admin", note="Rejected by mistake"),
    dict(from_status="verified", to_status="assigned", actor_role="officer", assigned_to="officer-2"),
    dict(from_status="assigned", to_status="in_progress", actor_role="officer", assigned_to="officer-2"),
    dict(from_status="assigned", to_status="in_progress", actor_role="volunteer",
         actor_id="vol-1", assigned_to="vol-1", module="emergency"),
    dict(from_status="in_progress", to_status="resolved", actor_role="officer",
         after_photo_url="https://example.com/after.png"),
    dict(from_status="resolved", to_status="in_progress", actor_role="admin", note="Problem came back"),
]


@pytest.mark.parametrize("overrides", ALLOWED)
def test_allowed_moves(overrides):
    check_transition(**base(**overrides))  # must not raise


ROLE_DENIED = [
    dict(from_status="reported", to_status="verified", actor_role="citizen"),
    dict(from_status="reported", to_status="verified", actor_role="volunteer"),
    dict(from_status="rejected", to_status="reported", actor_role="officer", note="x"),
    dict(from_status="in_progress", to_status="resolved", actor_role="volunteer", actor_id="vol-1",
         assigned_to="vol-1", module="emergency", after_photo_url="u"),
    dict(from_status="assigned", to_status="in_progress", actor_role="volunteer", actor_id="vol-1",
         assigned_to="vol-1", module="complaint"),
    dict(from_status="assigned", to_status="in_progress", actor_role="volunteer", actor_id="vol-2",
         assigned_to="vol-1", module="emergency"),
    dict(from_status="assigned", to_status="in_progress", actor_role="citizen", assigned_to="officer-2"),
]


@pytest.mark.parametrize("overrides", ROLE_DENIED)
def test_role_denials(overrides):
    err = code_of(**overrides)
    assert err.code == "forbidden_role"
    assert err.status_code == 403


MISSING_NOTE = [
    dict(from_status="reported", to_status="rejected", note=None),
    dict(from_status="reported", to_status="rejected", note="   "),
    dict(from_status="resolved", to_status="in_progress", note=None),
    dict(from_status="rejected", to_status="reported", actor_role="admin", note=None),
]


@pytest.mark.parametrize("overrides", MISSING_NOTE)
def test_missing_note(overrides):
    assert code_of(**overrides).code == "note_required"


def test_assigned_requires_assignee():
    err = code_of(from_status="verified", to_status="assigned", assigned_to=None)
    assert err.code == "assigned_to_required"


def test_resolved_requires_after_photo():
    err = code_of(from_status="in_progress", to_status="resolved", after_photo_url=None)
    assert err.code == "after_photo_required"


INVALID_MOVES = [
    ("reported", "resolved"),
    ("reported", "in_progress"),
    ("verified", "resolved"),
    ("resolved", "verified"),
    ("rejected", "verified"),
    ("assigned", "assigned"),
    ("resolved", "rejected"),
    ("reported", "done"),  # a status that does not exist
]


@pytest.mark.parametrize("from_status,to_status", INVALID_MOVES)
def test_invalid_moves(from_status, to_status):
    err = code_of(from_status=from_status, to_status=to_status)
    assert err.code == "invalid_status_transition"
    assert err.status_code == 409


@pytest.mark.parametrize(
    "from_status,role,module,expected",
    [
        ("reported", "officer", "complaint", ["rejected", "verified"]),
        ("reported", "citizen", "complaint", []),
        ("rejected", "admin", "complaint", ["reported"]),
        ("assigned", "volunteer", "emergency", ["in_progress"]),
        ("assigned", "volunteer", "complaint", []),
    ],
)
def test_allowed_targets(from_status, role, module, expected):
    assert allowed_targets(from_status, role, module) == expected
