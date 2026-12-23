"""Write the MBike Share report as PBIR.  Run: python powerbi/tools/build_report.py

Rebuilds the .Report folder from scratch, so any edits made in Desktop are lost.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "MBike_Share"
RPT = ROOT / f"{NAME}.Report"
DEF = RPT / "definition"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
V_VISUAL, V_PAGE, V_REPORT = "2.10.0", "2.1.0", "3.1.0"

BLUE, DARK_BLUE, ORANGE = "#1F5FA8", "#123A66", "#D9730D"
DARK_GREY, PALE_GREY, WHITE, TEXT = "#4A5560", "#E6EBF0", "#FFFFFF", "#1E252B"
W, H = 1280, 720


# ----------------------------------------------------------------------------
# Expression helpers
# ----------------------------------------------------------------------------
def lit(v):
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, int):
        s = f"{v}L"
    elif isinstance(v, float):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def num(v):
    return {"expr": {"Literal": {"Value": f"{v}D"}}}


def color(hex_):
    return {"solid": {"color": lit(hex_)}}


def M(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def C(table, col):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}}


def ref(field):
    k = "Measure" if "Measure" in field else "Column"
    return f'{field[k]["Expression"]["SourceRef"]["Entity"]}.{field[k]["Property"]}'


def proj(field, display=None):
    p = {"field": field, "queryRef": ref(field), "nativeQueryRef": field[next(iter(field))]["Property"]}
    if display:
        p["displayName"] = display
    return p


def measure_color(name):
    return {"solid": {"color": {"expr": M(name)}}}


_filter_counter = [0]


def cat_filter(table, col, values, negate=False, hidden=True):
    _filter_counter[0] += 1
    vals = [[{"Literal": {"Value": (("true" if v else "false") if isinstance(v, bool) else "'" + str(v).replace("'", "''") + "'")}}] for v in values]
    cond = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}}], "Values": vals}}
    if negate:
        cond = {"Not": {"Expression": cond}}
    return {
        "name": f"f{_filter_counter[0]:03d}",
        "field": C(table, col),
        "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}], "Where": [{"Condition": cond}]},
        "howCreated": "User",
        "isHiddenInViewMode": hidden,
    }


# ----------------------------------------------------------------------------
# Visual builders
# ----------------------------------------------------------------------------
class Page:
    def __init__(self, name, display, title, subtitle, hidden=False):
        self.name, self.display, self.title, self.subtitle, self.hidden = name, display, title, subtitle, hidden
        self.visuals, self.filters, self.binding = [], [], None
        self.n = 0

    def add(self, visual: dict, x, y, w, h, filters=None, title=None, alt=None, container=None):
        self.n += 1
        v = {
            "$schema": f"{SCHEMA}/visualContainer/{V_VISUAL}/schema.json",
            "name": f"{self.name}_v{self.n:02d}",
            "position": {"x": x, "y": y, "z": self.n * 100, "width": w, "height": h, "tabOrder": self.n * 100},
            "visual": visual,
        }
        vco = visual.setdefault("visualContainerObjects", {})
        if title is not None:
            vco["title"] = [{"properties": {"show": lit(True), "text": lit(title), "fontSize": num(11), "bold": lit(True), "fontColor": color(TEXT)}}]
        elif "title" not in vco:
            vco["title"] = [{"properties": {"show": lit(False)}}]
        auto = visual.pop("_alt", None)
        alt = alt or auto
        if alt:
            vco["general"] = [{"properties": {"altText": lit(alt)}}]
        if container:
            for k, val in container.items():
                vco[k] = val
        if filters:
            v["filterConfig"] = {"filters": [f() if callable(f) else f for f in filters]}
        self.visuals.append(v)
        return v


def query(roles: dict, sort=None):
    q = {"queryState": {r: {"projections": [proj(f) if not isinstance(f, tuple) else proj(*f) for f in fs]} for r, fs in roles.items()}}
    if sort:
        field, direction = sort
        q["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": False}
    return q


def textbox(paragraphs):
    """paragraphs: list of list of (text, style dict)."""
    paras = []
    for runs in paragraphs:
        tr = []
        for text, style in runs:
            st = {"fontFamily": "Segoe UI", "fontSize": "11pt", "color": TEXT}
            st.update(style)
            tr.append({"value": text, "textStyle": st})
        paras.append({"textRuns": tr})
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paras}}]},
            "visualContainerObjects": {"background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}]}}


def card(measure, label=None, size=24, colour=DARK_BLUE):
    vis = {"_alt": f"Card showing {label or measure}", "visualType": "card", "query": query({"Values": [(M(measure), label) if label else M(measure)]}),
           "objects": {"labels": [{"properties": {"fontSize": num(size), "color": color(colour), "fontFamily": lit("Segoe UI Semibold"), "labelPrecision": lit(2)}}],
                       "categoryLabels": [{"properties": {"show": lit(True), "fontSize": num(9), "color": color(DARK_GREY)}}]}}
    return vis


def chart(vtype, category=None, values=(), series=None, sort=None, labels=True, colour=None, legend=None, measure_colour=None, extra=None):
    roles = {}
    if category is not None:
        roles["Category"] = category if isinstance(category, list) else [category]
    roles["Y"] = list(values)
    if series is not None:
        roles["Series"] = [series]
    vis = {"visualType": vtype, "query": query(roles, sort)}
    objs = {"labels": [{"properties": {"show": lit(labels), "fontSize": num(8), "color": color(DARK_GREY)}}]}
    if legend is not None:
        objs["legend"] = [{"properties": {"show": lit(legend), "position": lit("Top")}}]
    if colour:
        objs["dataPoint"] = [{"properties": {"fill": color(colour)}}]
    if measure_colour:
        objs["dataPoint"] = [{"properties": {"fill": measure_colour}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
    if extra:
        objs.update(extra)
    vis["objects"] = objs
    return vis


def table(columns, sort=None, extra=None):
    vis = {"visualType": "tableEx", "query": query({"Values": columns}, sort),
           "objects": {"columnHeaders": [{"properties": {"fontColor": color(WHITE), "backColor": color(BLUE), "fontSize": num(12)}}],
                       "values": [{"properties": {"fontSize": num(12)}}],
                       "grid": [{"properties": {"rowPadding": num(2)}}]}}
    if extra:
        for k, v in extra.items():
            vis["objects"].setdefault(k, []).extend(v)
    return vis


def field_label(field):
    """Readable name of a column reference, for default alt text."""
    try:
        return field["Column"]["Property"].replace("_", " ")
    except (KeyError, TypeError):
        return "selection"


def slicer(field, mode="Dropdown", single=False, header=None):
    vis = {"_alt": f"Slicer: {header or field_label(field)}", "visualType": "slicer", "query": query({"Values": [field]}),
           "objects": {"data": [{"properties": {"mode": lit(mode)}}],
                       "selection": [{"properties": {"singleSelect": lit(single), "strictSingleSelect": lit(single)}}],
                       "header": [{"properties": {"show": lit(True), "fontColor": color(TEXT), "textSize": num(9)} | ({"text": lit(header)} if header else {})}]}}
    return vis


def nav_button(label, target_page, fill=BLUE, font=WHITE, size=12):
    return {
        "visualType": "actionButton",
        "objects": {
            "icon": [{"properties": {"shapeType": lit("blank")}, "selector": {"id": "default"}}],
            "text": [{"properties": {"show": lit(True)}}, {"properties": {"text": lit(label), "fontColor": color(font), "fontSize": num(size),
                                     "fontFamily": lit("Segoe UI Semibold"), "horizontalAlignment": lit("left"),
                                     "verticalAlignment": lit("middle"), "leftMargin": num(12)}, "selector": {"id": "default"}}],
            "fill": [{"properties": {"show": lit(True)}}, {"properties": {"fillColor": color(fill), "transparency": num(0)}, "selector": {"id": "default"}}],
            "outline": [{"properties": {"show": lit(False)}}],
        },
        "visualContainerObjects": {
            "visualLink": [{"properties": {"show": lit(True), "type": lit("PageNavigation"), "navigationSection": lit(target_page),
                                           "tooltip": lit(f"Go to {label}")}}],
            "background": [{"properties": {"show": lit(False)}}],
            "border": [{"properties": {"show": lit(False)}}],
        },
    }


def header(page: Page):
    page.add(textbox([[(page.title, {"fontSize": "18pt", "fontWeight": "bold", "color": WHITE, "fontFamily": "Segoe UI Semibold"})],
                      [(page.subtitle, {"fontSize": "10pt", "color": WHITE})]]),
             0, 0, W, 64, container={"background": [{"properties": {"show": lit(True), "color": color(DARK_BLUE), "transparency": num(0)}}]})


def footer(page: Page, text):
    page.add(textbox([[(text, {"fontSize": "8pt", "color": DARK_GREY})]]), 16, H - 34, W - 32, 30)


SOURCE = "Source: bike_share_yr_0.csv, bike_share_yr_1.csv and cost_table.csv in github.com/gatemediang/MBikeShare. January 2021 to December 2022."
PAGES: list[Page] = []
NAV = [("overview", "Overview"), ("demand", "When people ride"), ("pricing", "Pricing"), ("insights", "Insights and method")]
HOUR, MONTHYEAR, YEAR = C("dim_hour", "Hour"), C("dim_month", "Month Year"), C("dim_month", "Year")
DAYTYPE, RIDER, SEASON = C("fact_rides", "Day Type"), C("fact_rides", "Rider Type"), C("dim_season", "Season")


def series_colours(field, pairs):
    """Fix one colour per series value, so filters never repaint a series."""
    return {"dataPoint": [{"properties": {"fill": color(hex_)}, "selector": {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": field, "Right": {"Literal": {"Value": f"'{value}'"}}}}}]}} for value, hex_ in pairs]}


DAY_COLOURS = series_colours(DAYTYPE, [("Working day", BLUE), ("Weekend or holiday", ORANGE)])
RIDER_COLOURS = series_colours(RIDER, [("Registered", BLUE), ("Casual", ORANGE)])


ALL_HOURS = {"categoryAxis": [{"properties": {"preferredCategoryWidth": num(20), "fontSize": num(8)}}]}


def new_page(name, display, title, subtitle):
    pg = Page(name, display, title, subtitle)
    header(pg)
    for i, (target, label) in enumerate(NAV):
        here = target == name
        pg.add(nav_button(label, target, fill=WHITE if here else BLUE, font=DARK_BLUE if here else WHITE, size=10), 612 + i * 164, 16, 156, 32)
    footer(pg, SOURCE)
    PAGES.append(pg)
    return pg


def text_block(heading, lines, size="12pt"):
    return textbox([[(heading, {"fontSize": "14pt", "fontWeight": "bold", "color": DARK_BLUE})]]
                   + [[(t, {"fontSize": size})] for line in lines for t in (line, "")][:-1])


PANEL = {"background": [{"properties": {"show": lit(True), "color": color(WHITE), "transparency": num(0)}}]}

# ---- Overview ----
p = new_page("overview", "Overview", "MBike Share performance", "Riders, revenue and profit, 2021 to 2022")
p.add(slicer(YEAR, header="Year"), 16, 76, 180, 84)
p.add(slicer(SEASON, header="Season"), 16, 168, 180, 84)
p.add(slicer(RIDER, header="Rider type"), 16, 260, 180, 84)
for i, (m, label) in enumerate([("Riders", None), ("Revenue", None), ("Profit", None), ("Profit Margin %", "Profit margin (profit / revenue)"), ("Average Revenue per Hour", "Average revenue per hour")]):
    p.add(card(m, label, 22), 208 + i * 212, 76, 204, 92)
p.add(chart("lineChart", category=MONTHYEAR, values=[M("Revenue"), M("Profit")], labels=False, legend=True),
      208, 180, 1052, 246, title="Revenue and profit by month", alt="Line chart of monthly revenue and profit. Both are higher in 2022 than in 2021 and peak in summer.")
p.add(chart("columnChart", category=SEASON, values=[M("Revenue")], colour=BLUE),
      16, 438, 300, 240, title="Revenue by season", alt="Column chart of revenue by season. Summer is highest at 4.9 million pounds.")
p.add(chart("lineChart", category=HOUR, values=[M("Revenue")], labels=False, colour=BLUE, extra=ALL_HOURS),
      328, 438, 596, 240, title="Revenue by hour of day", alt="Line chart of revenue by hour. Peaks at 8am and 5pm.")
p.add(chart("barChart", category=RIDER, values=[M("Share of Riders %")], sort=(M("Share of Riders %"), "Descending"), colour=BLUE),
      936, 438, 324, 240, title="Share of riders by type", alt="Bar chart of rider types. 81 percent registered, 19 percent casual.")

# ---- Demand ----
p = new_page("demand", "When people ride", "When people ride", "Working days follow the commute. Weekends and holidays peak in the afternoon")
p.add(chart("lineChart", category=HOUR, values=[M("Revenue")], series=DAYTYPE, labels=False, legend=True, extra=DAY_COLOURS | ALL_HOURS),
      16, 76, 836, 330, title="Total revenue by hour and type of day", alt="Line chart of revenue by hour. Working days peak at 8am and 5pm to 7pm. Weekends and holidays peak from midday to 4pm.")
p.add(slicer(YEAR, header="Year"), 864, 76, 192, 84)
p.add(slicer(SEASON, header="Season"), 1068, 76, 192, 84)
p.add(card("Peak Hour", "Hour with the most revenue (start time)", 24), 864, 172, 396, 92)
p.add(card("5pm to 7pm Share of Revenue %", "Share of revenue earned from 5pm to 7pm", 24), 864, 276, 396, 130)
p.add(chart("columnChart", category=C("dim_weekday", "Weekday"), values=[M("Revenue")], colour=BLUE),
      16, 418, 408, 260, title="Revenue by day of the week", alt="Column chart of revenue by weekday. Thursday and Friday are highest, but all days are close.")
p.add(chart("columnChart", category=DAYTYPE, values=[M("Average Revenue per Hour")], colour=BLUE),
      436, 418, 416, 260, title="Average revenue per hour by type of day", alt="Column chart of average revenue per hour for working days and for weekends and holidays.")
p.add(chart("clusteredColumnChart", category=SEASON, values=[M("Riders")], series=RIDER, legend=True, extra=RIDER_COLOURS),
      864, 418, 396, 260, title="Riders by season and rider type", alt="Column chart of riders by season, split by registered and casual riders.")

# ---- Pricing ----
p = new_page("pricing", "Pricing", "Can the price rise again?", "The price went from £3.99 to £4.99 and riders still grew")
for i, (m, label) in enumerate([("Price Change %", "Price increase, 2022 vs 2021"), ("Rider Growth %", "Riders increase, 2022 vs 2021"), ("Revenue Growth %", "Revenue increase, 2022 vs 2021"), ("Profit Growth %", "Profit increase, 2022 vs 2021")]):
    p.add(card(m, label, 26), 16 + i * 313, 76, 305, 96)
p.add(table([YEAR, M("Average Price"), M("Riders"), M("Revenue"), M("Profit"), M("Profit Margin %")]),
      16, 184, 616, 170, title="Year on year", alt="Table of price, riders, revenue, profit and margin for 2021 and 2022.")
p.add(table([(C("Price Scenario", "Price Rise Label"), "Price rise"), (M("Scenario Price"), "New price"), (M("Scenario Profit if Riders Hold"), "Profit if riders hold"), (M("Break-even Rider Loss %"), "Riders that could be lost")],
            extra={"total": [{"properties": {"totals": lit(False)}}]}),
      16, 366, 616, 312, title="What a further rise would do, based on 2022", alt="Table of price rises from 0 to 25 percent with the new price, profit if riders hold, and the rider loss that would cancel the gain.")
p.add(text_block("Recommendation", [
    "Raise the price by 10% to 15%, to between £5.49 and £5.74, and track riders weekly.",
    "At +10%, profit stays above the 2022 level unless more than 12.7% of riders leave. At +15%, the limit is 17.9%.",
    "Start at the lower end. If riders fall by less than the break-even figure, move to the higher price."]),
      644, 184, 616, 224, container=PANEL)
p.add(text_block("What this does not prove", [
    "Riders grew 65% in the same year as the price rise, but the service was also growing. Two years of data cannot separate the two, so the 2022 growth does not show that riders ignore price.",
    "The scenarios assume the 2022 unit cost of £1.56. They show what is at stake, not a forecast.",
    "Profit is revenue less cost of goods sold. Staff, maintenance and other costs are not in the data."]),
      644, 420, 616, 258, container=PANEL)

# ---- Insights ----
p = new_page("insights", "Insights and method", "Insights and method", "What the data shows and how the figures were made")
p.add(text_block("What the data shows", [
    "Revenue was £15.19M and profit £10.45M, a margin of 68.8%.",
    "Working days peak at 8am and from 5pm to 7pm, which fits commuting. Those two evening hours earn 22% of working-day revenue.",
    "Weekends and holidays peak from midday to 4pm, which earns 34% of their revenue.",
    "Day of the week matters little: Thursday and Friday are highest at £2.25M each, and Sunday is lowest at £2.04M.",
    "Summer is the strongest season at £4.88M and winter the weakest at £2.20M.",
    "Registered riders are 81% of the total. They grew 68% in 2022, and casual riders grew 51%."]),
      16, 76, 616, 602, container=PANEL)
p.add(text_block("What to do with it", [
    "Have the most bikes ready before 8am and 5pm on working days, and from late morning at weekends.",
    "Do maintenance overnight and in winter, when demand is lowest.",
    "Offer casual riders a reason to register, since registered riders bring in most of the revenue."]),
      644, 76, 616, 250, container=PANEL)
p.add(text_block("How the figures were made", [
    "Two yearly files are combined and joined to price and cost by year. Each row is one hour and one rider type.",
    "Revenue = riders x price. Profit = revenue less riders x unit cost. Margin = profit / revenue.",
    "The weekday and holiday flags are used as supplied. They do not match the 2021 and 2022 calendar, so the dates appear to have been relabelled from earlier years. Day names assume 0 is Sunday.",
    "Hours are start times: 17:00 covers 5pm to 6pm. About 1% of hours are missing from the files."],
    size="11pt"),
      644, 338, 616, 340, container=PANEL)

THEME = {
    "name": "MBike Share",
    "dataColors": [BLUE, ORANGE, DARK_BLUE, "#6B7F93", "#2B8A7E", "#A34E78"],
    "background": WHITE, "foreground": TEXT, "tableAccent": BLUE,
    "textClasses": {
        "callout": {"fontSize": 24, "fontFace": "Segoe UI Semibold", "color": DARK_BLUE},
        "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
        "header": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": DARK_GREY}},
    "visualStyles": {
        "*": {"*": {"background": [{"show": True, "color": {"solid": {"color": WHITE}}, "transparency": 0}],
                    "border": [{"show": True, "color": {"solid": {"color": "#D5DBE1"}}, "radius": 4}]}},
        "page": {"*": {"background": [{"color": {"solid": {"color": "#F3F6F9"}}, "transparency": 0}],
                       "outspace": [{"color": {"solid": {"color": "#F3F6F9"}}, "transparency": 0}]}}},
}


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main():
    if DEF.exists():
        shutil.rmtree(DEF)
    dump(RPT / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    dump(DEF / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    dump(DEF / "report.json", {
        "$schema": f"{SCHEMA}/report/{V_REPORT}/schema.json",
        "themeCollection": {"customTheme": {"name": "mbike-theme.json", "reportVersionAtImport": {"visual": V_VISUAL, "page": V_PAGE, "report": V_REPORT}, "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "mbike-theme.json", "path": "mbike-theme.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "useEnhancedTooltips": True}})
    dump(RPT / "StaticResources" / "RegisteredResources" / "mbike-theme.json", THEME)
    dump(DEF / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json", "pageOrder": [pg.name for pg in PAGES], "activePageName": "overview"})
    for pg in PAGES:
        dump(DEF / "pages" / pg.name / "page.json", {"$schema": f"{SCHEMA}/page/{V_PAGE}/schema.json", "name": pg.name, "displayName": pg.display,
                                                     "displayOption": "FitToPage", "height": H, "width": W})
        for v in pg.visuals:
            dump(DEF / "pages" / pg.name / "visuals" / v["name"] / "visual.json", v)
    dump(ROOT / f"{NAME}.pbip", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                                 "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    print(f"pages {len(PAGES)}, visuals {sum(len(pg.visuals) for pg in PAGES)}")


if __name__ == "__main__":
    main()
