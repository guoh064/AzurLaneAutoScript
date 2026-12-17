from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import module.base.timer as timer_module
from module.map.camera import Camera
from module.os.map import OSMap
from module.os_handler.assets import IN_MAP, TB_MESSAGE


def make_map(monkeypatch, *frames):
    frames = iter(frames)
    main = object.__new__(OSMap)
    main.device = SimpleNamespace(image=next(frames))
    now = 100.

    def screenshot():
        nonlocal now
        now += 0.35
        main.device.image = next(frames)

    monkeypatch.setattr(timer_module, 'time', lambda: now)
    main.device.screenshot = Mock(side_effect=screenshot)
    main.appear = lambda button, **kw: button is TB_MESSAGE and main.device.image != 'clear'
    main.match_template_color = lambda button, **kw: button is IN_MAP and main.device.image != 'story'
    return main


@pytest.mark.parametrize('frame', ['clear', 'story'])
def test_no_wait_without_portrait_or_behind_story(monkeypatch, frame):
    main = make_map(monkeypatch, frame)
    assert not main.handle_tb_message()
    main.device.screenshot.assert_not_called()


def test_tb_message_waits_through_gaps_before_scan(monkeypatch):
    main = make_map(monkeypatch, 'tb', 'clear', 'tb', 'clear', 'clear')
    scan = Mock(return_value=True)
    monkeypatch.setattr(Camera, '_update_view', scan)
    assert not main._update_view()
    scan.assert_not_called()
    assert main.device.screenshot.call_count == 4
    assert main.device.image == 'clear'
    assert main._update_view()
    scan.assert_called_once()


def test_tb_message_yields_to_story(monkeypatch):
    main = make_map(monkeypatch, 'tb', 'story')
    assert main.handle_tb_message()
    assert main.device.image == 'story'
