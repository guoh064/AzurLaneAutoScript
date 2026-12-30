"""Latest observations for the overview, independent of scheduler settings."""
import json
import os
from datetime import datetime
from numbers import Integral

from deploy.atomic import atomic_read_bytes, atomic_write
from module.config.utils import DEFAULT_TIME
from module.logger import logger

RESOURCE_GROUPS = {
    'Port': ('Oil', 'Coin', 'Gem', 'Cube'),
    'Event': ('Pt',),
    'OpSi': ('ActionPoint', 'YellowCoin', 'PurpleCoin'),
    'Shop': ('Merit', 'Medal', 'Core', 'GuildCoin'),
}
RESOURCES = {name for group in RESOURCE_GROUPS.values() for name in group}


def _path(name):
    return os.path.join('config', 'dashboard', f'{name}.json')


def _readings(data):
    readings = {}
    if not isinstance(data, dict):
        return readings
    for key, entry in data.items():
        if key not in RESOURCES or not isinstance(entry, dict):
            continue
        value = entry.get('Value')
        if type(value) is not int or value < 0:
            continue
        try:
            stamp = datetime.fromisoformat(entry.get('Record'))
        except (ValueError, TypeError):
            continue
        if stamp.tzinfo is not None or stamp <= DEFAULT_TIME:
            continue
        reading = {'Value': value, 'Record': str(stamp)}
        if key == 'ActionPoint':
            total = entry.get('Total')
            if value > 600 or type(total) is not int or total < value:
                continue
            reading['Total'] = total
        readings[key] = reading
    return readings


def read_resources(name):
    """Load a configuration's dashboard independently of its task data.

    Args:
        name (str): ALAS configuration name.

    Returns:
        dict: Latest valid readings, or an empty mapping if unavailable.
    """
    try:
        return _load(name)
    except OSError as exc:
        logger.warning(f'Cannot read dashboard for {name}: {exc}')
        return {}


def _load(name):
    try:
        return _readings(json.loads(atomic_read_bytes(_path(name)) or '{}'))
    except ValueError as exc:
        logger.warning(f'Invalid dashboard for {name}: {exc}')
        return {}


def _write(name, readings):
    try:
        atomic_write(_path(name), json.dumps(readings))
    except OSError as exc:
        logger.warning(f'Cannot save dashboard for {name}: {exc}')


def import_resources(name, legacy):
    """Import old Resource entries before the config updater removes them.

    Args:
        name (str): ALAS configuration name.
        legacy (dict): Old resource groups, including unverified limits and colors.
    """
    if name.startswith('template') or os.path.exists(_path(name)):
        return
    readings = _readings(legacy)
    # Older clients wrote retry frames and OCR fallbacks into the config.
    for key, entry in list(readings.items()):
        value = entry['Value']
        if not value or (key == 'Oil' and value <= 100) or (key == 'YellowCoin' and value < 100):
            del readings[key]
    if readings:
        _write(name, readings)


def record_resources(config, **amounts):
    """Save a successful observation without modifying the running task.

    Args:
        config (AzurLaneConfig): Configuration that owns the readings.
        **amounts (int | tuple): Resource counts or a (current, total) pair for ActionPoint.
    """
    name = getattr(config, 'config_name', None)
    if not isinstance(name, str) or not name or name.startswith('template'):
        return
    stamp = str(datetime.now().replace(microsecond=0))
    changes = {}
    for key, value in amounts.items():
        if key not in RESOURCES:
            continue
        if key == 'ActionPoint':
            value, total = value
        if not isinstance(value, Integral) or value < 0:
            continue
        entry = {'Value': int(value), 'Record': stamp}
        if key == 'ActionPoint':
            entry['Total'] = int(total)
        changes[key] = entry
    if not changes:
        return
    try:
        readings = _load(name)
    except OSError as exc:
        # A transient read error must not replace the other observations.
        logger.warning(f'Cannot update dashboard for {name}: {exc}')
        return
    # Coalesce identical observations within the same second.
    if any(readings.get(key) != entry for key, entry in changes.items()):
        readings.update(changes)
        _write(name, readings)
