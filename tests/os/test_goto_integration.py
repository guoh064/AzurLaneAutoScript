from unittest.mock import MagicMock, Mock, call

import pytest

from module.map.map_grids import SelectedGrids
from module.map_detection.os_grid import OSGridInfo
from module.os.map import OSMap


@pytest.fixture
def main():
    obj = object.__new__(OSMap)
    obj.device = Mock()
    obj.config = MagicMock()
    obj.config.task.command = 'OpsiExplore'
    obj.zone = Mock(is_port=False)
    obj.radar = Mock()
    obj.view = Mock()
    obj._solved_map_event = set()
    for name in ('os_goto', 'os_auto_search_run', 'handle_info_bar', 'handle_tb_message',
                 'update_os', 'predict', 'appear', 'appear_then_click'):
        setattr(obj, name, Mock(return_value=False))
    obj.convert_radar_to_local = Mock(side_effect=lambda location: location)
    return obj


def grid_at(location):
    grid = OSGridInfo()
    grid.location = location
    return grid


def show_event(main, event):
    grid = grid_at((8, 4))
    if event:
        setattr(grid, event, True)
    main.view.select.side_effect = SelectedGrids([grid]).select
    main.radar.predict_question.return_value = (0, -1)
    main.convert_radar_to_local = Mock(return_value=grid)
    return grid


@pytest.mark.parametrize('entry,event,condition', [
    ('clear_question', 'is_akashi', 'akashi'),
    ('clear_question', 'is_logging_tower', 'story'),
    ('clear_question', 'is_scanning_device', 'story'),
    ('map_rescan_current', 'is_exploration_container', 'get_items'),
    ('map_rescan_current', 'is_exploration_reward', 'get_items'),
    ('map_rescan_current', 'is_akashi', 'akashi'),
    ('map_rescan_current', 'is_logging_tower', 'story'),
    ('map_rescan_current', 'is_scanning_device', 'story'),
])
def test_map_event_waits_for_its_interaction(main, entry, event, condition):
    grid = show_event(main, event)
    if entry == 'map_rescan_current' and event == 'is_akashi':
        main.convert_radar_to_local.return_value = grid_at((5, 4))
    main.os_goto.return_value = condition
    drop = Mock()
    assert getattr(main, entry)(drop=drop)
    main.os_goto.assert_called_once_with(grid, wait_for=condition, drop=drop)
    assert main._solved_map_event == {event}
    if event == 'is_exploration_container':
        main.config.temporary.assert_called_once_with(STORY_ALLOW_SKIP=False, STORY_OPTION=1)
    if event == 'is_scanning_device':
        main.os_auto_search_run.assert_called_once_with(drop=drop)


@pytest.mark.parametrize('event', ['is_scanning_device', 'is_fleet_mechanism', 'is_exploration_reward'])
def test_combat_does_not_solve_map_event(main, event):
    show_event(main, event)
    main.os_goto.return_value = 'combat'
    assert not main.map_rescan_current()
    assert not main._solved_map_event and not main._solved_fleet_mechanism
    main.os_auto_search_run.assert_not_called()


def test_unknown_question_rescans_and_accepts_shop(main):
    grid = show_event(main, None)
    main.os_goto.side_effect = ['stopped', 'akashi']
    assert main.clear_question()
    assert main.os_goto.call_args_list == [call(grid, wait_for='stop', drop=None)] * 2
    assert main._solved_map_event == {'is_akashi'}


def test_blocked_question_is_not_retried(main):
    show_event(main, 'is_logging_tower')
    main.os_goto.return_value = 'unreachable'
    assert not main.clear_question()
    main.os_goto.assert_called_once()


def test_adjacent_akashi_needs_no_move(main):
    grid = show_event(main, 'is_akashi')
    main.convert_radar_to_local.return_value = grid_at((7, 4))
    main.handle_akashi_supply_buy = Mock()
    assert main.map_rescan_current()
    main.handle_akashi_supply_buy.assert_called_once_with(grid)
    main.os_goto.assert_not_called()


def test_mechanism_needs_two_stops(main):
    grid = show_event(main, 'is_fleet_mechanism')
    main.os_goto.side_effect = ['stopped', 'recheck', 'stopped']
    assert main.map_rescan_current()
    main.os_goto.assert_called_once_with(grid, drop=None, early_stop=main.tb_message_appear)
    assert not main.map_rescan_current()
    main.os_auto_search_run.assert_not_called()
    assert main.map_rescan_current(drop='record')
    assert main._solved_map_event == {'is_fleet_mechanism'}
    main.os_auto_search_run.assert_called_once_with(drop='record')
