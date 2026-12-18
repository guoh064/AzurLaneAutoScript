from unittest.mock import Mock, call

import module.base.timer as timer
from module.combat.assets import GET_ITEMS_1
from module.os_combat.combat import Combat
from module.os_handler.assets import CLICK_SAFE_AREA


def test_combat_and_map_share_reward_click_interval(monkeypatch):
    now = 100.
    monkeypatch.setattr(timer, 'time', lambda: now)
    main = object.__new__(Combat)
    main.device = Mock()
    main.interval_timer = {}
    main.is_in_map = lambda: False
    main.appear = lambda button, **kw: button is GET_ITEMS_1
    drop = Mock()

    def record(main, before):
        nonlocal now
        now += before  # Recording takes as long as the click interval.

    drop.handle_add.side_effect = record
    assert main.handle_get_items(drop=drop)
    assert not main.handle_map_get_items(drop=drop)
    now += 2.1
    assert main.handle_map_get_items(drop=drop)
    assert drop.handle_add.call_args_list == [call(main=main, before=2)] * 2
    assert main.device.click.call_args_list == [call(CLICK_SAFE_AREA)] * 2
