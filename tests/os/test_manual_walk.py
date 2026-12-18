from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import pytest

import module.base.timer as timer
from module.combat.assets import GET_ITEMS_1
from module.combat.combat import Combat as BaseCombat
from module.daemon.os_daemon import AzurLaneDaemon
from module.exception import RequestHumanTakeover
from module.handler.assets import STORY_SKIP_3
from module.os.assets import FLEET_EMP_DEBUFF, MAP_GOTO_GLOBE
from module.os.fleet import OSFleet
from module.os_handler.assets import CLICK_SAFE_AREA
from module.os_shop.assets import PORT_SUPPLY_CHECK

STABLE = ['map'] * 4


@pytest.fixture
def walk(monkeypatch):
    """Feed screenshots to the real loop, timers and map event handler."""
    def build(frames, cls=OSFleet, interval=0.6):
        main = object.__new__(cls)
        main.device = Mock(image='map')
        main.interval_timer = {}
        main.fleet_show_index = 1
        now = 100.
        monkeypatch.setattr(timer, 'time', lambda: now)
        images = iter(frames + STABLE * 2)

        def screenshot():
            nonlocal now
            now += interval
            main.device.image = next(images, None)
            if main.device.image is None:
                pytest.fail('Walk did not settle after the last map frame')
            return main.device.image

        main.device.screenshot.side_effect = screenshot
        for name in ('handle_retirement', 'handle_os_game_tips', 'handle_map_archives',
                     'handle_guild_popup_cancel', 'handle_urgent_commission', 'update_os',
                     'combat', 'os_shop_buy', 'ui_back'):
            setattr(main, name, Mock(return_value=False))
        main.is_in_map = lambda: main.device.image in (
            'map', 'moving', 'tb', 'blocked', 'searching', 'fade', 'options')
        main.match_template_color = lambda *a, **kw: main.device.image != 'fade'
        main.walk_grid_offset = Mock(return_value=(53, 60))
        main.walk_badge_appear = lambda: main.device.image == 'moving'
        main.info_bar_count = lambda: int(main.device.image == 'blocked')
        main.enemy_searching_appear = lambda: main.device.image == 'searching'
        main.combat_appear = lambda: main.device.image == 'battle'
        main.retirement_appear = lambda: main.device.image == 'dock_full'
        main.tb_message_appear = lambda: main.device.image == 'tb'
        main.handle_story_skip = lambda: main.device.image == 'story'
        main.handle_ash_popup = lambda: main.device.image == 'ash'
        main.appear = lambda button, **kw: button is {
            'shop': PORT_SUPPLY_CHECK, 'reward': GET_ITEMS_1, 'options': STORY_SKIP_3,
        }.get(main.device.image)
        return main

    return build


def test_unknown_condition_rejected_before_click(walk):
    main = walk([])
    with pytest.raises(ValueError):
        main.os_goto('target', 'event')
    main.device.click.assert_not_called()


@pytest.mark.parametrize('frames, offsets, result', [
    ([], [(68, 56), (69, 58)], 'recheck'),
    (['map', 'fade'], [(53, 60), (53, 23)], 'recheck'),
    (['map', 'map'], [(53, 60), (53, 23)], 'stopped'),
])
def test_camera_motion_needs_consecutive_map_frames(walk, frames, offsets, result):
    main = walk(frames)
    main.walk_grid_offset.side_effect = offsets + [offsets[-1]] * 4
    assert main.os_goto('target') == result
    main.device.click.assert_called_once_with('target')


def test_wait_for_camera_after_movement_resumes(walk):
    # A short pause must not count toward the final 1.5 seconds.
    main = walk(['moving'] + ['map'] * 5 + ['moving'] + ['map'] * 3 + ['battle'], interval=0.25)
    main.combat_appear = lambda: main.device.image in ('moving', 'battle')
    seen = []
    main.combat.side_effect = lambda **kw: seen.append(main.device.image)
    assert main.os_goto('target') == 'combat'
    assert seen == ['battle']


def test_abyssal_scan_interrupts_stop_confirmation(walk):
    main = walk(['moving', 'map', 'map', 'searching', 'map', 'map', 'battle'])
    main.info_bar_count = lambda: int(main.device.image == 'searching')
    assert main.os_goto('target') == 'combat'


def test_wait_for_existing_bar_but_stop_on_new_obstruction(walk):
    main = walk(['map', 'moving', 'blocked'])
    main.device.image = 'blocked'
    assert main.os_goto('target') == 'unreachable'
    main.device.assert_has_calls([call.screenshot(), call.click('target')])


@pytest.mark.parametrize('wait_for, event', [('get_items', 'reward'), ('akashi', 'shop'), ('combat', 'battle')])
def test_unrelated_events_cannot_complete_walk(walk, wait_for, event):
    # Leave enough time for a false positive to return before the actual interaction.
    main = walk(['moving', 'tb', 'ash', 'story'] + STABLE + [event])
    assert main.os_goto('target', wait_for, early_stop=main.tb_message_appear) == wait_for
    if event == 'reward':
        assert main.device.click.call_args_list == [call('target'), call(CLICK_SAFE_AREA)]
    elif event == 'shop':
        main.os_shop_buy.assert_called_once_with(select_func=main.os_shop_get_item_to_buy_in_akashi)
        main.ui_back.assert_called_once()
    else:
        main.combat.assert_called_once()


@pytest.mark.parametrize('wait_for, event', [('story', 'story'), ('get_items', 'reward')])
def test_reward_notification_does_not_block_arrival(walk, wait_for, event):
    main = walk(['moving', event, 'blocked'])
    assert main.os_goto('target', wait_for) == wait_for


def test_monthly_rewards_after_combat(walk, monkeypatch):
    # The map is visible behind the dialogue options and between each phase.
    phase = ['options', 'options', 'story', 'reward', 'map', 'map']
    main = walk(['moving', 'battle', 'map', 'map'] + phase * 5)
    drop = Mock()
    del main.combat
    combat = Mock()
    monkeypatch.setattr(BaseCombat, 'combat', combat)
    assert main.os_goto('target', 'combat', drop) == 'combat'
    combat.assert_called_once_with(expected_end=main.is_in_map, fleet_index=1, save_get_items=drop)
    assert main.device.click.call_args_list == [call('target')] + [call(CLICK_SAFE_AREA)] * 5
    assert drop.handle_add.call_count == 5
    assert main.device.click_record_clear.call_count == 6  # Combat and five rewards.


def test_retry_dock_interruptions_at_new_engagement_markers(walk):
    dock = ['dock_full', 'dock', 'loading'] + STABLE
    main = walk(['moving'] + dock * 2 + ['battle'])
    main.handle_retirement.side_effect = lambda: main.device.image == 'dock'
    targets = [Mock(predict_caught_by_siren=lambda: True) for _ in range(2)]
    sea = Mock(predict_caught_by_siren=lambda: False)
    views = iter([[sea, target] for target in targets])
    main.update_os.side_effect = lambda: setattr(main, 'view', next(views))
    assert main.os_goto('target', 'combat') == 'combat'
    assert main.device.click.call_args_list == [call('target'), call(targets[0]), call(targets[1])]


@pytest.mark.parametrize('count', [0, 2])
def test_no_blind_retry_after_dock(walk, count):
    main = walk(['dock_full', 'dock'])
    main.view = [Mock(predict_caught_by_siren=lambda: True) for _ in range(count)]
    assert main.os_goto('target', 'combat') == 'recheck'
    main.device.click.assert_called_once_with('target')


def test_retirement_failure_stops_retry(walk):
    main = walk(['dock_full', 'ash', 'dock'])
    main.handle_retirement.side_effect = [False, False, RequestHumanTakeover]
    with pytest.raises(RequestHumanTakeover):
        main.os_goto('target', 'combat')
    main.device.click.assert_called_once_with('target')


@pytest.mark.parametrize('event, result', [('battle', 'combat'), ('reward', 'get_items')])
def test_interaction_after_dock_precedes_retry(walk, event, result):
    main = walk(['dock_full', 'dock', 'map', event])
    assert main.os_goto('target', 'get_items') == result
    main.update_os.assert_not_called()


@pytest.mark.parametrize('frames, result', [
    (['tb'], 'recheck'),
    (['moving', 'tb', 'blocked'], 'stopped'),
    (['moving', 'battle', 'tb'], 'combat'),
])
def test_early_stop_only_after_movement(walk, frames, result):
    main = walk(frames)
    assert main.os_goto('target', early_stop=main.tb_message_appear) == result


def daemon(walk, frames, emp=False):
    main = walk(frames, cls=AzurLaneDaemon)
    main.config = MagicMock()
    main._nearest_object_click_timer = Mock()
    main.view = Mock()
    main.radar = Mock()
    main.convert_radar_to_local = Mock(side_effect=lambda point: point)
    main.radar.nearest_object.return_value = SimpleNamespace(location=(0, -1))
    appear = main.appear
    main.appear = lambda button, **kw: (button is MAP_GOTO_GLOBE or
                                        (emp and button is FLEET_EMP_DEBUFF) or appear(button, **kw))
    return main


@pytest.mark.parametrize('emp, first', [(False, (-2, -2)), (True, (0, -1))])
def test_daemon_rescans_before_each_move(walk, emp, first):
    main = daemon(walk, (['moving'] + STABLE) * 2, emp)
    main.radar.nearest_object.return_value = None
    targets = iter([(-2, -3), (0, 1)])

    def scan():
        main.radar.nearest_object.return_value = SimpleNamespace(location=next(targets))

    main.predict_radar = scan
    assert main.click_nearest_object()
    assert main.click_nearest_object()
    assert main.device.click.call_args_list == [call(first), call((0, 1))]


@pytest.mark.parametrize('event', ['battle', 'shop'])
def test_daemon_handles_encounter_during_move(walk, event):
    main = daemon(walk, ['moving', 'story', event])
    assert main.click_nearest_object()
    main.config.temporary.assert_called_once_with(STORY_ALLOW_SKIP=False)
    main.device.click.assert_called_once_with((0, -1))
    if event == 'battle':
        main.combat.assert_called_once()
    else:
        main.os_shop_buy.assert_called_once_with(select_func=main.os_shop_get_item_to_buy_in_akashi)


@pytest.mark.parametrize('frames', [['blocked'], []])
def test_daemon_delays_next_attempt_after_failed_move(walk, frames):
    main = daemon(walk, frames)
    assert main.click_nearest_object()
    main._nearest_object_click_timer.reset.assert_called_once()


def test_daemon_skips_offscreen_target(walk):
    main = daemon(walk, [])
    main.convert_radar_to_local.side_effect = KeyError
    assert not main.click_nearest_object()
    main.device.click.assert_not_called()
