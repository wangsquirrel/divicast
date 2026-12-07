"""Rebuild the time-cast fixture using two downloaded HKO CSVs, not Divicast."""

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, time
from pathlib import Path

# Independent numeric hexagram table, indexed by [upper][lower], 先天 order.
# Primary crosswalk: 增刪卜易 eight-palace chart and standard six-line shapes.
NAMES = [
    "乾 履 同人 无妄 姤 讼 遁 否",
    "夬 兑 革 随 大过 困 咸 萃",
    "大有 睽 离 噬嗑 鼎 未济 旅 晋",
    "大壮 归妹 丰 震 恒 解 小过 豫",
    "小畜 中孚 家人 益 巽 涣 渐 观",
    "需 节 既济 屯 井 坎 蹇 比",
    "大畜 损 贲 颐 蛊 蒙 艮 剥",
    "泰 临 明夷 复 升 师 谦 坤",
]
NAMES=[line.split() for line in NAMES]
ref=json.loads(Path(__file__).with_name('sixline_crosscheck.json').read_text(encoding='utf-8'))['charts']
bits_for={e['name']:b for b,e in ref.items()}
names_for={b:e['name'] for b,e in ref.items()}
# Confirm the separate upper/lower name matrix for all 64 against fixed external cases.
diag=[bits_for[NAMES[i][i]][:3] for i in range(8)]
for u in range(8):
    for l in range(8):
        assert bits_for[NAMES[u][l]] == diag[l]+diag[u]

dates=['初'+x for x in '一二三四五六七八九十']+['十'+x for x in '一二三四五六七八九']+['二十']+['廿'+x for x in '一二三四五六七八九']+['三十']
months=list('一二三四五六七八九')+['十','十一','十二']
z='子丑寅卯辰巳午未申酉戌亥'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("hko_2025", type=Path)
parser.add_argument("hko_2026", type=Path)
args = parser.parse_args()
inputs={}
source_ids = {
    2025: (args.hko_2025, 'd2c5d752f370d3e583bde4950845fb6b4bfce1e1551da913ad14d655014fb32c'),
    2026: (args.hko_2026, '8b2892b0e04faa632f09ea36ffee29e67b4427b85a18708d907d88d8be452b98'),
}
for year, (source, digest) in source_ids.items():
    if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
        parser.error(f"HKO source content differs for {year}; review before updating the fixture.")
    previous, current = {2025: ('辰', '巳'), 2026: ('巳', '午')}[year]
    cast_year = previous
    for r in list(csv.reader(source.open(encoding='utf-8-sig')))[1:]:
        if not r:continue
        greg,ganzi,_,month,d=r
        dn=dates.index(d)+1
        ml=month.removeprefix('閏').removesuffix('月')
        mn=1 if ml=='正' else months.index(ml)+1
        dt=datetime.strptime(greg,'%d-%b-%y').date()
        if mn == dn == 1 and '閏' not in month:
            cast_year = current
        inputs[dt]=(cast_year,mn,dn,'閏' in month)

def eval_case(when):
    year,month,day,leap=inputs[when.date()]
    hr=1 if when.hour in (23,0) else next(i for i in range(2,13) if 2*i-3<=when.hour<=2*i-2)
    # Integer remainder convention, treating exact multiples separately.
    base=z.index(year)+1+month+day
    full=base+hr
    name=NAMES[(base%8 or 8)-1][(full%8 or 8)-1]
    moving=full%6 or 6
    bits=bits_for[name]
    new=list(bits)
    new[moving-1]='1' if bits[moving-1]=='0' else '0'
    vals=[('9' if b=='1' else '6') if i==moving else ('7' if b=='1' else '8') for i,b in enumerate(bits,1)]
    return (year,month,day,int(leap),hr,name,moving,names_for[''.join(new)],''.join(vals))
picked={}
for dt in inputs:
    for h in range(0,24,2):
        when=datetime.combine(dt,time(h))
        row=eval_case(when)
        picked.setdefault((row[5],row[6]),('full',when.isoformat(),*row))
assert len(picked)==192
assert len({row[7] for row in picked.values()})==64
assert len({row[9] for row in picked.values()}) == 64
extras={}
for cfg in [
    ('古例观梅','辰',12,17,16),('古例牡丹','巳',3,16,6),
]:
    label,y,m,d,h=cfg
    dt=next(k for k,v in inputs.items() if v==(y,m,d,False))
    extras[label]=datetime.combine(dt,time(h))
for s in ['2025-01-28T22:59:59','2025-01-28T23:00:00','2025-01-28T23:59:59','2025-01-29T00:00:00',
          '2025-01-29T00:59:59','2025-01-29T01:00:00','2025-07-24T23:59:59','2025-07-25T00:00:00',
          '2025-06-25T12:00:00','2025-07-25T12:00:00','2026-02-04T03:59:00','2026-02-04T04:30:00']:
    extras['边界'+s]=datetime.fromisoformat(s)
# Two civil dates transcribed from the HKO 2020 conversion table (see sixline_reference.md).
for when, lunar_date in (
    (datetime(2020, 1, 24, 23, 59, 59), ('亥', 12, 30, False)),
    (datetime(2020, 1, 25), ('子', 1, 1, False)),
):
    inputs[when.date()] = lunar_date
    extras['边界' + when.isoformat()] = when
assert eval_case(extras['古例观梅'])[5:8]==('革',1,'咸')
assert eval_case(extras['古例牡丹'])[5:8]==('姤',5,'鼎')
w=csv.writer(sys.stdout,lineterminator='\n')
w.writerow(['case','time_utc8','year_branch','lunar_month','lunar_day','leap','hour_index','origin','moving','variant','line_values'])
w.writerows(v for _,v in sorted(picked.items()))
for tag,t in extras.items():
    w.writerow((tag,t.isoformat(),*eval_case(t)))
