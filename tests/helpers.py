import csv
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from divicast.birth_chart.analysis import analyze_chart
from divicast.birth_chart.birth import ZhuInfo
from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars


def audited_cutovers(filename: str) -> dict[datetime, datetime]:
    """Map each Tyme snapshot to the first whole UTC+08 second on or after the independent root."""
    cutovers = {}
    with (Path(__file__).with_name("fixtures") / filename).open(encoding="utf-8") as source:
        for row in csv.DictReader(source):
            old = datetime.fromisoformat(row["tyme_utc08"]).replace(tzinfo=None)
            root = datetime.fromisoformat(row["de421_utc08"]).replace(tzinfo=None)
            cutovers[old] = root.replace(microsecond=0) + timedelta(seconds=bool(root.microsecond))
    return cutovers


def build_chart(year: str, month: str, day: str, hour: str):
    chart = SimpleNamespace(
        pillars=FourPillars(
            year=SixtyJiazi.parse(year),
            month=SixtyJiazi.parse(month),
            day=SixtyJiazi.parse(day),
            hour=SixtyJiazi.parse(hour),
        )
    )
    day_master = chart.pillars.day.gan
    chart.yearzhu = ZhuInfo(chart.pillars.year, day_master=day_master, shensha=())
    chart.monthzhu = ZhuInfo(chart.pillars.month, day_master=day_master, shensha=())
    chart.dayzhu = ZhuInfo(chart.pillars.day, day_master=day_master, shensha=())
    chart.bihourzhu = ZhuInfo(chart.pillars.hour, day_master=day_master, shensha=())

    chart.chart_analysis = analyze_chart(chart)
    return chart
