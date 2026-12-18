from unittest.mock import MagicMock, Mock, call

import pytest

from module.exception import MapWalkError
from module.map.map_grids import SelectedGrids
from module.map_detection.os_grid import OSGridInfo
from module.os.assets import MAP_EXIT
from module.os.fleet import BossFleet, OSFleet
from module.os.map import OSMap
from module.os.radar import Radar
from module.os_handler.assets import PORT_ENTER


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


def radar_route(main, *frames):
    """Only a move changes the radar scene. Every scan uses the real target filters."""
    def scan():
        radar = Radar(main.config)
        for kind, location in frames[main.os_goto.call_count]:
            setattr(radar[location], kind, True)
        main.radar = radar

    main.predict_radar = scan
    main.device.screenshot.side_effect = AssertionError('Unexpected extra scan')


def test_port_arrival_uses_entrance_button_or_radar(main):
    main.appear.side_effect = lambda button, **kw: button is PORT_ENTER
    OSFleet.port_goto(main)
    main.radar.port_predict.assert_not_called()
    main.radar.port_predict.side_effect = [(1, 0), (0, 0)]
    OSFleet.port_goto(main, allow_port_arrive=False)
    main.os_goto.assert_called_once_with((1, 0), early_stop=None)


def test_port_rechecks_route_and_signals_reentry(main):
    main.radar.port_predict.side_effect = [(6, -3), (1, 0)]
    main.os_goto.side_effect = ['recheck', 'unreachable']
    with pytest.raises(MapWalkError):
        OSFleet.port_goto(main)
    assert [move.args[0] for move in main.os_goto.call_args_list] == [(3, -2), (1, 0)]
    main.appear.side_effect = lambda button, **kw: button is PORT_ENTER
    assert main.os_goto.call_args.kwargs['early_stop']()


def test_relative_move_uses_nearest_matching_target_and_step_limit(main):
    radar_route(main, [('is_port', (-4, 3)), ('is_port', (-1, 4)), ('is_question', (0, 1))])
    main.relative_goto(is_port=True, near_by=True, relative_position=(3, -2), has_fleet_step=True)
    main.os_goto.assert_called_once_with((1, 2), drop=None)


@pytest.mark.parametrize('normal,marker', [(True, 'is_exclamation'), (False, 'is_question')])
def test_month_room_waits_for_exit_after_entering(main, normal, marker):
    radar_route(main, [('is_port', (-2, 4))],
                [('is_port', (-3, 2)), (marker, (0, -3))], [(marker, (0, -1))])
    exit_checks = []

    def entered(button, **kw):
        if button is MAP_EXIT:
            exit_checks.append(main.os_goto.call_count)
            return exit_checks[-1] == 3

    main.appear.side_effect = entered
    main.go_month_boss_room(is_normal=normal)
    assert exit_checks[-1] == 3
    assert [move.args[0] for move in main.os_goto.call_args_list] == [(1, 2), (0, -2), (0, -1)]


def test_question_refocuses_then_tracks_question_instead_of_enemy(main):
    main.view.select.side_effect = [SelectedGrids([])] + [SelectedGrids([object()])] * 3
    main.fleet_reset_view = Mock(return_value=True)
    main.wait_until_camera_stable = Mock()
    radar_route(main, [('is_enemy', (0, 1)), ('is_question', (-3, -2))],
                [('is_question', (0, -1))], [('is_enemy', (0, -2))])
    main.os_goto.side_effect = ['stopped', 'recheck']
    main.question_goto(has_fleet_step=True)
    main.wait_until_camera_stable.assert_called_once_with()
    assert main.os_goto.call_args_list == [call((-1, -2)), call((0, -1))]
    assert main.predict.call_count == 4


def test_unreachable_question_refreshes_radar_for_boss(main):
    main.view.select.return_value = SelectedGrids([object()])
    radar_route(main, [('is_question', (0, -1))], [('is_enemy', (0, -2))])
    main.os_goto.return_value = 'unreachable'
    main.question_goto()
    assert main.radar.select(is_enemy=True).first_or_none().location == (0, -2)


def test_offscreen_waypoint_requests_new_screenshot(main):
    main.convert_radar_to_local.side_effect = KeyError((6, 2))
    assert main._goto_waypoint((1, -2)) == 'recheck'
    main.device.screenshot.assert_called_once_with()
    main.os_goto.assert_not_called()


@pytest.fixture
def boss(main):
    fleet = BossFleet(1)
    main.stat = MagicMock()
    main.parse_fleet_filter = Mock(return_value=[fleet])
    main.fleet_set = Mock(return_value=True)
    main.handle_os_map_fleet_lock = Mock()
    main.fleet_low_resolve_appear = Mock(return_value=False)
    main.map_exit = Mock()
    main.boss_leave = Mock()
    return fleet


@pytest.mark.parametrize('second,waypoint', [(None, (1, -2)), ((1, 0), (1, 0))])
def test_month_approach_uses_second_question_or_offset(main, second, waypoint):
    first = [('is_question', (0, 5))]
    markers = first + [('is_question', second)] if second else first
    radar_route(main, first, markers, [('is_enemy', (0, -2))])
    main.os_goto.return_value = 'stopped'
    main.month_boss_approach()
    assert main.os_goto.call_args_list == [call((1, -1), drop=None), call(waypoint, drop=None)]


@pytest.mark.parametrize('approach', ['stopped', 'combat'])
def test_monthly_boss_tracks_enemy_after_approach(main, boss, approach):
    question = ('is_question', (0, 5))
    radar_route(main, [question], [question, ('is_enemy', (0, -4))],
                [('is_enemy', (0, -2))], [('is_question', (0, -1))])
    main.os_goto.side_effect = [approach, 'stopped', 'combat']
    assert main.boss_clear(is_month=True)
    drop = main.stat.new.return_value.__enter__.return_value
    assert main.os_goto.call_args_list == [
        call((1, -1), drop=drop), call((0, -2), wait_for='stop', drop=drop),
        call((0, -2), wait_for='combat', drop=drop),
    ]
    main.map_exit.assert_called_once()


def test_monthly_approach_combat_does_not_chase_exit(main, boss):
    radar_route(main, [('is_question', (0, 4))], [('is_question', (0, -2))])
    main.os_goto.side_effect = ['combat']
    assert main.boss_clear(is_month=True)
    main.map_exit.assert_called_once()


@pytest.mark.parametrize('result,remaining', [('unreachable', []), ('combat', [('is_enemy', (0, -2))])])
def test_question_alone_does_not_prove_monthly_victory(main, boss, result, remaining):
    radar_route(main, [('is_enemy', (0, -2))], remaining + [('is_question', (1, 0))])
    main.os_goto.side_effect = [result]
    assert not main.boss_clear(is_month=True)
    main.boss_leave.assert_called_once()
    main.map_exit.assert_not_called()


@pytest.mark.parametrize('monthly', [True, False])
def test_first_fleet_leaves_and_moves_aside_before_second_attacks(main, boss, monthly):
    boss.standby_loca = (-1, -1)
    main.parse_fleet_filter.return_value = [boss, BossFleet(2)]
    actions = Mock()
    main.fleet_set = actions.switch
    main.boss_leave = actions.leave
    main.os_goto = actions.move
    actions.move.side_effect = ['combat', 'stopped', 'combat']
    radar_route(main, [('is_enemy', (0, -2))], [('is_enemy', (0, -1))],
                [('is_enemy', (1, 1))], [('is_question', (0, -1))])
    assert main.boss_clear(is_month=monthly)
    drop = main.stat.new.return_value.__enter__.return_value
    assert actions.mock_calls == [
        call.switch(1), call.move((0, -2), wait_for='combat', drop=drop), call.leave(),
        call.move((-1, -2), wait_for='stop', drop=drop),
        call.switch(2), call.move((1, 1), wait_for='combat', drop=drop),
    ]


@pytest.mark.parametrize('standby, moves', [((0, -1), [(0, -2)]), ((0, 0), [])])
def test_low_resolve_fleet_approaches_only_with_standby_slot(main, boss, standby, moves):
    main.fleet_low_resolve_appear.return_value = True
    boss.standby_loca = standby
    radar_route(main, [('is_question', (-1, 5))], [('is_question', (0, 2))])
    main.os_goto.side_effect = ['stopped']
    assert not main.boss_clear(is_month=True)
    assert [move.args[0] for move in main.os_goto.call_args_list] == moves
    main.boss_leave.assert_not_called()


@pytest.mark.parametrize('side', [-1, 1])
def test_step_limit_does_not_send_standby_fleet_onto_boss(main, side):
    radar_route(main, [('is_enemy', (side, -2))], [('is_enemy', (side, 0))], [('is_enemy', (-side, 1))])
    main.os_goto.return_value = 'stopped'
    assert main.boss_goto(relative_position=(side, -1), has_fleet_step=True) == 'arrived'
    assert main.os_goto.call_args_list == [
        call((0, -2), wait_for='stop', drop=None), call((2 * side, -1), wait_for='stop', drop=None),
    ]


def test_low_resolve_fleet_detours_around_visible_boss(main, boss):
    main.fleet_low_resolve_appear.return_value = True
    boss.standby_loca = (0, -1)
    radar_route(main, [('is_question', (0, 2))], [('is_enemy', (0, -4))],
                [('is_enemy', (0, -2))], [('is_enemy', (-1, 0))], [('is_enemy', (0, 1))])
    main.os_goto.return_value = 'stopped'
    assert not main.boss_clear(is_month=True)
    assert [move.args[0] for move in main.os_goto.call_args_list] == [(1, -2), (0, -2), (1, -2), (-1, -1)]
    main.boss_leave.assert_not_called()
