import pytest
from run import parse_args


def test_single_episode_mode():
    assert parse_args(["model", "search", "task", "root"]).mode == "ptc"
    assert parse_args(["model", "workflow", "task", "root", "--mode", "direct"]).mode == "direct"
    assert parse_args(["model", "direct", "skills", "task", "root"]).mode == "direct"
    with pytest.raises(SystemExit):
        parse_args(["model", "direct", "skills", "task", "root", "--mode", "ptc"])
