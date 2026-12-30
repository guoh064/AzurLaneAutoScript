import re
from datetime import datetime
from html import escape
from time import time

from module.config.resource import RESOURCE_GROUPS, RESOURCES
from module.webui.lang import t


def dashboard_html():
    def cards(keys):
        return ''.join(
            f'<span class="resource" data-resource="{key}">'
            f'<span class="resource-name">{escape(t("Gui.Dashboard." + key))}</span>'
            '<span><strong></strong> <small></small></span><time></time></span>'
            for key in keys
        )

    groups = ''.join(
        f'<section aria-label="{escape(t("Gui.Dashboard." + group))}">{cards(keys)}</section>'
        for group, keys in RESOURCE_GROUPS.items()
    )
    return (
        '<details class="resource-dashboard"><summary>'
        f'<span class="resource-title">{escape(t("Gui.Dashboard.Title"))}'
        f'<span class="expand">{escape(t("Gui.Dashboard.Expand"))}</span>'
        f'<span class="collapse-label">{escape(t("Gui.Dashboard.Collapse"))}</span></span>'
        f'<span class="resource-grid">{cards(("Oil", "Coin", "Gem", "Pt"))}</span>'
        f'</summary><div class="resource-grid">{groups}</div></details>'
    )


def _relative_time(seconds):
    if seconds < -1:
        return t('Gui.Dashboard.TimeError')
    if seconds < 60:
        return t('Gui.Dashboard.JustNow')
    if seconds < 90 * 60:
        return t('Gui.Dashboard.MinutesAgo', int(seconds // 60))
    if seconds < 36 * 3600:
        return t('Gui.Dashboard.HoursAgo', int(seconds // 3600))
    if seconds < 90 * 86400:
        return t('Gui.Dashboard.DaysAgo', int(seconds // 86400))
    return t('Gui.Dashboard.LongTimeAgo')


def dashboard_values(readings, pt_limit):
    """Format the latest observations for the compact and expanded views.

    Args:
        readings (dict): Validated observations for one configuration.
        pt_limit (int | str): Cumulative event PT target from EventGeneral.

    Returns:
        dict: Value, qualifier and relative time per resource.
    """
    limit = re.sub(r"""[,.'"，。]""", '', str(pt_limit))
    # Record uses the ALAS host's local time, which may differ from the browser's.
    now = time()
    values = {}
    for key in RESOURCES:
        entry = readings.get(key)
        extra = ''
        if key == 'Pt' and limit.isdecimal() and int(limit) > 0:
            extra = f'/ {int(limit):,}'
        if not entry:
            values[key] = (None, extra, t('Gui.Dashboard.NoData'))
            continue
        if key == 'ActionPoint':
            extra = f"({entry['Total']:,})"
        stamp = datetime.fromisoformat(entry['Record']).timestamp()
        values[key] = (f"{entry['Value']:,}", extra, _relative_time(now - stamp))
    return values


# Keep the native disclosure open and the log intact across updates.
UPDATE_DASHBOARD = """
document.querySelectorAll('#pywebio-scope-dashboard [data-resource]').forEach(card => {
    const reading = changes[card.dataset.resource];
    if (!reading) return;
    const [value, extra, time] = reading;
    const update = (selector, text) => {
        const el = card.querySelector(selector);
        if (el.textContent !== text) el.textContent = text;
    };
    update('strong', value ?? '—');
    update('small', extra);
    update('time', time);
    card.classList.toggle('empty', value === null);
});
"""
