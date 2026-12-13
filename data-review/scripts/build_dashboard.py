#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_dashboard.py — 把算好的数据渲染成一份复盘看板 HTML。

用法：
    python build_dashboard.py my-data.json out.html

设计原则（请先读，否则会误用）：
    1. 本脚本【不做任何计算】。它只渲染 + 做结构校验。
       指标怎么算、结论对不对，是你的工作，也是这套方法论的工作。
    2. 结构校验会拦住四类硬伤：没写数据截止日 / KPI 合计对不上 /
       结论里没有数字 / 表格行列数不匹配。校验不过直接报错，不静默通过。
    3. JSON 结构见同目录 sample-data.json，字段说明见 README。

依赖：仅标准库。
"""

import json
import re
import sys
from html import escape

# ---------------------------------------------------------------- 样式（与 templates/dashboard.html 一致）
CSS = """
*{margin:0;padding:0;box-sizing:border-box;}
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f4f5f7;color:#1a1d23;line-height:1.72;padding:28px 18px 90px;-webkit-font-smoothing:antialiased;}
.wrap{max-width:1180px;margin:0 auto;}
h1{font-size:26px;font-weight:800;letter-spacing:-.6px;}
h1 small{display:block;font-size:13px;font-weight:400;color:#8a919e;margin-top:6px;}
.top{background:#fff;border-radius:14px;padding:26px 30px;border:1px solid #e8eaee;margin-bottom:16px;}
.top .meta{display:flex;gap:22px;flex-wrap:wrap;margin-top:14px;font-size:12.5px;color:#6b7280;}
.top .meta b{color:#ff6b1a;}
.summary{margin-top:16px;padding-top:14px;border-top:1px dashed #eef0f3;font-size:13.5px;color:#4b5563;}
.summary b{color:#1a1d23;}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:16px;}
.kpi{background:#fff;border:1px solid #e8eaee;border-radius:12px;padding:17px 18px;}
.kpi .lab{font-size:11.5px;color:#8a919e;font-weight:700;letter-spacing:.3px;}
.kpi .val{font-size:25px;font-weight:800;letter-spacing:-1px;margin-top:5px;}
.kpi .dim{font-size:11.5px;color:#9aa1ad;margin-top:5px;line-height:1.55;}
.kpi .dim b{color:#4b5563;}
.orange{color:#ff6b1a;} .red{color:#dc2626;} .green{color:#059669;} .gray{color:#6b7280;}
.card{background:#fff;border:1px solid #e8eaee;border-radius:14px;padding:24px 28px;margin-bottom:16px;}
.card>h2{font-size:17.5px;font-weight:800;margin-bottom:6px;display:flex;align-items:center;gap:9px;}
.card>h2 .bar{width:4px;height:18px;background:#ff6b1a;border-radius:2px;flex:none;}
.card>.desc{font-size:13px;color:#6b7280;margin-bottom:18px;}
.concl{display:flex;gap:14px;padding:16px 0;border-bottom:1px dashed #eef0f3;}
.concl:last-child{border-bottom:none;}
.concl .no{flex:none;width:26px;height:26px;border-radius:50%;background:#fff4ec;color:#ff6b1a;font-size:13px;font-weight:800;display:flex;align-items:center;justify-content:center;margin-top:2px;}
.concl h3{font-size:14.5px;font-weight:800;margin-bottom:7px;line-height:1.5;}
.concl p{font-size:13px;color:#5b6270;margin-bottom:7px;}
.concl p:last-child{margin-bottom:0;}
.concl p b{color:#1a1d23;}
.concl .act{background:#fafbfc;border-left:3px solid #ff6b1a;padding:9px 12px;border-radius:0 7px 7px 0;font-size:12.7px;color:#3f4653;}
table{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:4px;}
thead th{background:#fafbfc;color:#7a8290;font-weight:700;font-size:11px;letter-spacing:.3px;padding:9px 8px;text-align:right;border-bottom:2px solid #eef0f3;white-space:nowrap;}
thead th:first-child{text-align:left;}
tbody td{padding:10px 8px;text-align:right;border-bottom:1px solid #f4f5f7;font-variant-numeric:tabular-nums;vertical-align:middle;}
tbody td:first-child{text-align:left;font-weight:600;white-space:nowrap;}
tbody tr:hover{background:#fafbfc;}
tbody tr:last-child td{border-bottom:none;}
.tag{display:inline-block;font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:5px;letter-spacing:.2px;}
.tag.ad{background:#fff1e8;color:#d95300;}
.tag.org{background:#eef6ff;color:#1f6feb;}
.tag.bad{background:#fdecec;color:#c02626;}
.tag.ok{background:#e9f7f0;color:#04794a;}
.risk li{font-size:13px;color:#4b5563;margin:9px 0 9px 18px;}
.risk li b{color:#1a1d23;}
.note{font-size:12.7px;color:#5b6270;margin-top:14px;padding:11px 14px;background:#fafbfc;border-left:3px solid #ff6b1a;border-radius:0 7px 7px 0;}
.foot{text-align:center;font-size:11.5px;color:#9aa1ad;padding:18px 0 0;line-height:1.9;}
@media (max-width:820px){.kpis{grid-template-columns:repeat(2,1fr);}table{font-size:11.5px;}.card{padding:18px 16px;}}
"""

NUM_RE = re.compile(r"\d")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


# ---------------------------------------------------------------- 校验
def validate(d):
    """结构校验。返回错误列表，空表示通过。"""
    errs = []

    # 1) 数据截止日
    if not d.get("data_asof"):
        errs.append("缺 data_asof：看板必须写'数据截至 YYYY-MM-DD HH:MM'，不能用'本周/最近'")
    elif not DATE_RE.search(str(d["data_asof"])):
        errs.append("data_asof 里没有 YYYY-MM-DD 格式的日期")

    # 2) KPI 与合计
    kpis = d.get("kpis") or []
    total = d.get("total")
    if not kpis:
        errs.append("缺 kpis：至少要有各平台核心量")
    if not total:
        errs.append("缺 total：必须有四平台/多平台合计")
    if kpis and total:
        s = sum(k["value"] for k in kpis if isinstance(k.get("value"), (int, float)))
        if isinstance(total.get("value"), (int, float)) and s > 0:
            diff = abs(s - total["value"])
            if diff > max(1, abs(s) * 0.005):
                errs.append("KPI 合计对不上：各平台加总 %s，total 写 %s（差 %s）"
                            % (int(s), int(total["value"]), int(diff)))

    # 3) 结论：数量上限 + 必须带数字
    cons = d.get("conclusions") or []
    if not cons:
        errs.append("缺 conclusions：没有结论的看板只是数据表")
    if len(cons) > 6:
        errs.append("结论 %d 条，超过 6 条上限 —— 说明没排优先级" % len(cons))
    for i, c in enumerate(cons, 1):
        for f in ("title", "evidence", "action"):
            if not c.get(f):
                errs.append("结论 %d 缺 %s" % (i, f))
        if c.get("evidence") and not NUM_RE.search(str(c["evidence"])):
            errs.append("结论 %d 的 evidence 里没有数字 —— 没有数字的结论不可验证" % i)
        if c.get("title") and len(str(c["title"])) > 40:
            errs.append("结论 %d 标题 %d 字，超过 40 字（当标题读不了）"
                        % (i, len(str(c["title"]))))

    # 4) 表格行列匹配
    for s in d.get("sections") or []:
        cols = s.get("columns") or []
        if not cols:
            errs.append("表格「%s」缺 columns" % s.get("title", "?"))
        for r, row in enumerate(s.get("rows") or [], 1):
            if len(row) != len(cols):
                errs.append("表格「%s」第 %d 行有 %d 格，表头 %d 列"
                            % (s.get("title", "?"), r, len(row), len(cols)))

    # 5) 风险块
    if not d.get("risks"):
        errs.append("缺 risks：缺口不可怕，藏缺口才可怕（没有就写'无'并说明依据）")

    return errs


# ---------------------------------------------------------------- 渲染
def cell(v):
    """单元格：字符串直出（允许内联 HTML 标签），
    或 {"v": 值, "c": "red|green|gray|orange"} 带颜色。"""
    if isinstance(v, dict):
        cls = v.get("c")
        val = v.get("v", "")
        val = val if ("<" in str(val)) else escape(str(val))
        return '<td class="%s">%s</td>' % (cls, val) if cls else "<td>%s</td>" % val
    s = str(v)
    s = s if "<" in s else escape(s)
    return "<td>%s</td>" % s


def render(d):
    title = escape(str(d.get("title", "内容复盘")))
    small = escape(str(d.get("subtitle", "")))
    meta = d.get("meta") or []
    meta_html = "".join("<div>%s</div>" % (m if "<" in str(m) else escape(str(m))) for m in meta)

    kpis = d.get("kpis") or []
    total = d.get("total") or {}
    kpi_html = "".join(
        '<div class="kpi"><div class="lab">%s</div><div class="val">%s</div>'
        '<div class="dim">%s</div></div>'
        % (escape(str(k.get("label", ""))), escape(fmt(k.get("value"))), k.get("dim", ""))
        for k in kpis
    )
    kpi_html += (
        '<div class="kpi"><div class="lab">%s</div><div class="val orange">%s</div>'
        '<div class="dim">%s</div></div>'
        % (escape(str(total.get("label", "合计"))), escape(fmt(total.get("value"))), total.get("dim", ""))
    )

    cons_html = []
    for i, c in enumerate(d.get("conclusions") or [], 1):
        lvl = c.get("level", "")
        t = c.get("title", "")
        h3 = ("%s %s" % (lvl, t)).strip()
        body = ""
        if c.get("evidence"):
            body += "<p><b>【证据】</b>%s</p>" % c["evidence"]
        if c.get("cause"):
            body += "<p><b>【归因】</b>%s</p>" % c["cause"]
        if c.get("action"):
            body += '<p class="act"><b>【动作】</b>%s</p>' % c["action"]
        cons_html.append(
            '<div class="concl"><div class="no">%d</div><div><h3>%s</h3>%s</div></div>'
            % (i, h3, body)
        )

    sec_html = []
    for s in d.get("sections") or []:
        t = escape(str(s.get("title", "")))
        desc = s.get("desc", "")
        cols = s.get("columns") or []
        head = "".join("<th>%s</th>" % escape(str(c)) for c in cols)
        rows = []
        for row in s.get("rows") or []:
            rows.append("<tr>%s</tr>" % "".join(cell(v) for v in row))
        note = ('<p class="note">%s</p>' % s["note"]) if s.get("note") else ""
        sec_html.append(
            '<div class="card"><h2><span class="bar"></span>%s</h2>'
            '%s<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>%s</div>'
            % (t, ('<div class="desc">%s</div>' % desc) if desc else "", head, "".join(rows), note)
        )

    risk_items = "".join("<li>%s</li>" % r for r in (d.get("risks") or ["无"]))
    risk_html = ('<div class="card risk"><h2><span class="bar"></span>风险与待确认</h2>'
                 '<div class="desc">缺口不可怕，藏缺口才可怕。每条写明影响哪条结论。</div>'
                 '<ul>%s</ul></div>' % risk_items)

    foot = d.get("footer") or "由 content-data-review 生成 ｜ 数据为本人导出，未含第三方数据"

    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(title)s</title>
<style>%(css)s</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <h1>%(title)s<small>%(small)s</small></h1>
    <div class="meta">%(meta)s</div>
    %(summary)s
  </div>
  <div class="kpis">%(kpis)s</div>
  <div class="card">
    <h2><span class="bar"></span>结论（每条都能回查到下面明细表某一行）</h2>
    <div class="desc">按重要性排。数字全部来自本轮导出，账龄已标注，跨账龄不做直接横比。</div>
    %(cons)s
  </div>
  %(secs)s
  %(risk)s
  <div class="foot">%(foot)s</div>
</div>
</body>
</html>""" % {
        "title": title,
        "css": CSS,
        "small": small,
        "meta": meta_html,
        "summary": ('<div class="summary"><b>一句话总评：</b>%s</div>' % d["summary"]) if d.get("summary") else "",
        "kpis": kpi_html,
        "cons": "".join(cons_html),
        "secs": "".join(sec_html),
        "risk": risk_html,
        "foot": foot,
    }


def fmt(v):
    if isinstance(v, (int, float)):
        return "{:,}".format(int(v)) if float(v).is_integer() else "{:,}".format(v)
    return str(v) if v is not None else "—"


def main():
    if len(sys.argv) < 3:
        print("用法: python build_dashboard.py <data.json> <out.html>")
        return 2
    src, out = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        d = json.load(f)

    errs = validate(d)
    if errs:
        print("❌ 结构校验未通过（%d 项）：" % len(errs))
        for e in errs:
            print("   · " + e)
        print("\n修完再跑。这些不是格式洁癖，每一条都对应一次'发出去被人看出问题'。")
        return 1

    html = render(d)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)

    n_concl = len(d.get("conclusions") or [])
    n_sec = len(d.get("sections") or [])
    print("✅ 已生成 %s" % out)
    print("   结论 %d 条 · 专题 %d 块 · %d 字节"
          % (n_concl, n_sec, len(html.encode("utf-8"))))
    print("   别忘了发出去之前过一遍 references/03 的自检清单。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
