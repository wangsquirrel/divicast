from types import SimpleNamespace

from divicast.birth_chart import HeuristicAnalysis, LifeStageMethod, PillarGroup
from divicast.birth_chart.analysis import analyze_chart
from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars


def build_chart(year: str, month: str, day: str, hour: str):
    pillars = FourPillars(*(SixtyJiazi.parse(s) for s in (year, month, day, hour)))
    columns = PillarGroup.describe(pillars, pillars.day.gan, LifeStageMethod.TEN_STEMS)
    analysis = analyze_chart(columns)
    return SimpleNamespace(pillars=pillars, heuristic_analysis=HeuristicAnalysis.from_analysis(analysis))
