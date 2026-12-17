"""地支的基本组合。术数各自决定哪些位置能参与组合。"""

from types import MappingProxyType

from .ganzhi import Dizhi
from .wuxing import Wuxing

DIZHI_LIUHE = MappingProxyType(
    {
        frozenset((Dizhi.Zi, Dizhi.Chou)): Wuxing.Earth,
        frozenset((Dizhi.Yin, Dizhi.Hai)): Wuxing.Wood,
        frozenset((Dizhi.Mou, Dizhi.Xu)): Wuxing.Fire,
        frozenset((Dizhi.Chen, Dizhi.You)): Wuxing.Metal,
        frozenset((Dizhi.Si, Dizhi.Shen)): Wuxing.Water,
        frozenset((Dizhi.Wu, Dizhi.Wei)): Wuxing.Earth,
    }
)

DIZHI_HAI = frozenset(
    {
        frozenset((Dizhi.Zi, Dizhi.Wei)),
        frozenset((Dizhi.Chou, Dizhi.Wu)),
        frozenset((Dizhi.Yin, Dizhi.Si)),
        frozenset((Dizhi.Mou, Dizhi.Chen)),
        frozenset((Dizhi.Shen, Dizhi.Hai)),
        frozenset((Dizhi.You, Dizhi.Xu)),
    }
)

DIZHI_PO = frozenset(
    {
        frozenset((Dizhi.Zi, Dizhi.You)),
        frozenset((Dizhi.Mou, Dizhi.Wu)),
        frozenset((Dizhi.Chen, Dizhi.Chou)),
        frozenset((Dizhi.Wei, Dizhi.Xu)),
        frozenset((Dizhi.Yin, Dizhi.Hai)),
        frozenset((Dizhi.Si, Dizhi.Shen)),
    }
)

DIZHI_SANHE = MappingProxyType(
    {
        frozenset((Dizhi.Shen, Dizhi.Zi, Dizhi.Chen)): Wuxing.Water,
        frozenset((Dizhi.Hai, Dizhi.Mou, Dizhi.Wei)): Wuxing.Wood,
        frozenset((Dizhi.Yin, Dizhi.Wu, Dizhi.Xu)): Wuxing.Fire,
        frozenset((Dizhi.Si, Dizhi.You, Dizhi.Chou)): Wuxing.Metal,
    }
)

DIZHI_SELF_XING = frozenset(
    {
        Dizhi.Chen,
        Dizhi.Wu,
        Dizhi.You,
        Dizhi.Hai,
    }
)

PARTIAL_SANHE = MappingProxyType(
    {group - {missing}: (missing, element) for group, element in DIZHI_SANHE.items() for missing in group}
)
