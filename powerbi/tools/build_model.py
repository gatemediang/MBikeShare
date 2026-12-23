"""Write the MBike Share semantic model as TMDL.  Run: python powerbi/tools/build_model.py"""
import json, uuid, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; NAME = "MBike_Share"
SM = ROOT / f"{NAME}.SemanticModel"; D = SM / "definition"
tag = lambda s: str(uuid.uuid5(uuid.NAMESPACE_URL, "mbike/" + s))
def w(p, t): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8", newline="\n")
q = lambda n: n if n.replace("_", "").isalnum() else "'" + n + "'"
ind = lambda t, n: "\n".join("\t" * n + l if l else l for l in t.strip("\n").split("\n"))

def column(tbl, name, dtype, desc, hidden=False, fmt=None, sort=None, key=False):
    o = [f"\t/// {desc}", f"\tcolumn {q(name)}", f"\t\tdataType: {dtype}"]
    if key: o.append("\t\tisKey")
    if hidden: o.append("\t\tisHidden")
    if fmt: o.append(f"\t\tformatString: {fmt}")
    o += [f"\t\tlineageTag: {tag(tbl + name)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {name}"]
    if sort: o.append(f"\t\tsortByColumn: {q(sort)}")
    return "\n".join(o + ["", "\t\tannotation SummarizationSetBy = User", ""])
def table(name, desc, cols, m, measures=""):
    w(D / "tables" / f"{name}.tmdl", f"/// {desc}\ntable {q(name)}\n\tlineageTag: {tag(name)}\n\n{measures}" +
      "\n".join(column(name, *c[:3], **(c[3] if len(c) > 3 else {})) for c in cols) +
      f"\n\tpartition {q(name)} = m\n\t\tmode: import\n\t\tsource =\n{ind(m, 4)}\n\n\tannotation PBI_ResultType = Table\n")

H = dict(hidden=True)
table("fact_rides", "One row per hour and rider type, from the two yearly files, with price and unit cost joined by year.", [
    ("month_key", "int64", "Year and month, yyyymm.", H), ("hour_no", "int64", "Hour of day, 0 to 23.", H),
    ("weekday_no", "int64", "Weekday as supplied in the file, 0 = Sunday. It does not match the 2021-22 calendar, so it is used as given.", H),
    ("season_no", "int64", "Season code 1 to 4.", H),
    ("Day Type", "string", "Working day, or weekend and public holiday, as flagged in the file."),
    ("Rider Type", "string", "Casual or registered."),
    ("riders", "int64", "Riders in the hour.", dict(hidden=True, fmt="#,0")),
    ("revenue", "double", "Riders x price.", dict(hidden=True, fmt="#,0.00")),
    ("cost", "double", "Riders x unit cost (COGS).", dict(hidden=True, fmt="#,0.00"))], '''
let
    Types = {{"season", Int64.Type}, {"yr", Int64.Type}, {"mnth", Int64.Type}, {"hr", Int64.Type}, {"weekday", Int64.Type}, {"workingday", Int64.Type}, {"rider_type", type text}, {"riders", Int64.Type}},
    Rides = Table.Combine({fnGetCsv("bike_share_yr_0.csv"), fnGetCsv("bike_share_yr_1.csv")}),
    Typed = Table.TransformColumnTypes(Rides, Types, "en-GB"),
    Prices = Table.TransformColumnTypes(fnGetCsv("cost_table.csv"), {{"yr", Int64.Type}, {"price", type number}, {"COGS", type number}}, "en-GB"),
    Joined = Table.ExpandTableColumn(Table.NestedJoin(Typed, {"yr"}, Prices, {"yr"}, "p", JoinKind.LeftOuter), "p", {"price", "COGS"}),
    Month = Table.AddColumn(Joined, "month_key", each (2021 + [yr]) * 100 + [mnth], Int64.Type),
    DayType = Table.AddColumn(Month, "Day Type", each if [workingday] = 1 then "Working day" else "Weekend or holiday", type text),
    Rider = Table.AddColumn(DayType, "Rider Type", each Text.Proper([rider_type]), type text),
    Revenue = Table.AddColumn(Rider, "revenue", each [riders] * [price], type number),
    Cost = Table.AddColumn(Revenue, "cost", each [riders] * [COGS], type number),
    Renamed = Table.RenameColumns(Cost, {{"hr", "hour_no"}, {"weekday", "weekday_no"}, {"season", "season_no"}}),
    Out = Table.SelectColumns(Renamed, {"month_key", "hour_no", "weekday_no", "season_no", "Day Type", "Rider Type", "riders", "revenue", "cost"})
in
    Out''')
table("dim_month", "The 24 months in the data.", [
    ("month_key", "int64", "Year and month, yyyymm.", dict(hidden=True, key=True)),
    ("Year", "string", "Calendar year."), ("Month", "string", "Month name.", dict(sort="month_no")),
    ("month_no", "int64", "Month number.", H), ("Month Year", "string", "Month and year label.", dict(sort="month_key"))], '''
let
    Names = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"},
    Rows = List.Combine(List.Transform({2021, 2022}, (y) => List.Transform({1..12}, (m) => {y * 100 + m, Text.From(y), Names{m - 1}, m, Names{m - 1} & " " & Text.End(Text.From(y), 2)}))),
    Out = #table(type table [month_key = Int64.Type, Year = text, Month = text, month_no = Int64.Type, #"Month Year" = text], Rows)
in
    Out''')
table("dim_hour", "Hours of the day.", [("hour_no", "int64", "Hour of day, 0 to 23.", dict(hidden=True, key=True)),
    ("Hour", "string", "Hour label, start of the hour.", dict(sort="hour_no"))], '''
let
    Out = #table(type table [hour_no = Int64.Type, Hour = text], List.Transform({0..23}, each {_, Text.PadStart(Text.From(_), 2, "0") & ":00"}))
in
    Out''')
table("dim_weekday", "Days of the week, using the codes supplied in the file.", [("weekday_no", "int64", "0 = Sunday to 6 = Saturday.", dict(hidden=True, key=True)),
    ("Weekday", "string", "Day name.", dict(sort="weekday_sort")), ("weekday_sort", "int64", "Monday first.", H)], '''
let
    Out = #table(type table [weekday_no = Int64.Type, Weekday = text, weekday_sort = Int64.Type],
        {{1, "Mon", 1}, {2, "Tue", 2}, {3, "Wed", 3}, {4, "Thu", 4}, {5, "Fri", 5}, {6, "Sat", 6}, {0, "Sun", 7}})
in
    Out''')
table("dim_season", "Seasons. Codes run from 21 December, so code 1 is winter.", [("season_no", "int64", "Season code.", dict(hidden=True, key=True)),
    ("Season", "string", "Season name.", dict(sort="season_no"))], '''
let
    Out = #table(type table [season_no = Int64.Type, Season = text], {{1, "Winter"}, {2, "Spring"}, {3, "Summer"}, {4, "Autumn"}})
in
    Out''')
table("Price Scenario", "Price rises to test against the 2022 price.", [("price_rise", "double", "Price rise as a fraction.", dict(hidden=True, fmt="0%", key=True)),
    ("Price Rise", "string", "Price rise label.", dict(sort="price_rise"))], '''
let
    Out = #table(type table [price_rise = number, #"Price Rise Label" = text], {{0, "No change"}, {0.05, "+5%"}, {0.1, "+10%"}, {0.15, "+15%"}, {0.2, "+20%"}, {0.25, "+25%"}})
in
    Out''')
# display name must differ from the hidden numeric column in more than case
p = D / "tables" / "Price Scenario.tmdl"
w(p, p.read_text(encoding="utf-8").replace("column 'Price Rise'", "column 'Price Rise Label'").replace("sourceColumn: Price Rise\n", "sourceColumn: Price Rise Label\n"))

yr = lambda m, y: f'CALCULATE ( [{m}], dim_month[Year] = "{y}" )'
growth = lambda m: f"DIVIDE ( {yr(m, 2022)} - {yr(m, 2021)}, {yr(m, 2021)} )"
MS = [
 ("Riders", "SUM ( fact_rides[riders] )", "#,0", "1 Core", "Total riders."),
 ("Revenue", "SUM ( fact_rides[revenue] )", "£#,0", "1 Core", "Riders x price."),
 ("Cost", "SUM ( fact_rides[cost] )", "£#,0", "1 Core", "Riders x unit cost (COGS)."),
 ("Profit", "[Revenue] - [Cost]", "£#,0", "1 Core", "Revenue less cost of goods sold. Other costs are not in the data."),
 ("Profit Margin %", "DIVIDE ( [Profit], [Revenue] )", "0.0%", "1 Core", "Profit divided by revenue."),
 ("Average Price", "DIVIDE ( [Revenue], [Riders] )", "£0.00", "1 Core", "Revenue per rider, weighted by riders."),
 ("Share of Riders %", "DIVIDE ( [Riders], CALCULATE ( [Riders], REMOVEFILTERS ( fact_rides[Rider Type] ) ) )", "0.0%", "2 Demand", "Share of riders by rider type."),
 ("Hours Recorded", "CALCULATE ( COUNTROWS ( fact_rides ), REMOVEFILTERS ( fact_rides[Rider Type] ), fact_rides[Rider Type] = \"Registered\" )", "#,0", "2 Demand", "Hours in the data. Each hour has one row per rider type, so one type is counted."),
 ("Average Revenue per Hour", "DIVIDE ( [Revenue], [Hours Recorded] )", "£#,0", "2 Demand", "Average revenue in one recorded hour."),
 ("Peak Hour", "MAXX ( TOPN ( 1, VALUES ( dim_hour[Hour] ), [Revenue], DESC ), dim_hour[Hour] )", None, "2 Demand", "Hour with the most revenue in the current selection."),
 ("5pm to 7pm Share of Revenue %", "DIVIDE ( CALCULATE ( [Revenue], dim_hour[hour_no] IN { 17, 18 } ), CALCULATE ( [Revenue], REMOVEFILTERS ( dim_hour ) ) )", "0.0%", "2 Demand", "Share of revenue earned in the hours starting 17:00 and 18:00."),
 ("Price Change %", growth("Average Price"), "0.0%", "3 Pricing", "Change in price, 2022 against 2021."),
 ("Rider Growth %", growth("Riders"), "0.0%", "3 Pricing", "Change in riders, 2022 against 2021."),
 ("Revenue Growth %", growth("Revenue"), "0.0%", "3 Pricing", "Change in revenue, 2022 against 2021."),
 ("Profit Growth %", growth("Profit"), "0.0%", "3 Pricing", "Change in profit, 2022 against 2021."),
 ("Scenario Price", f'{yr("Average Price", 2022)} * ( 1 + SELECTEDVALUE ( \'Price Scenario\'[price_rise], 0 ) )', "£0.00", "3 Pricing", "2022 price after the selected rise."),
 ("Scenario Profit if Riders Hold", f'VAR _riders = {yr("Riders", 2022)}\nVAR _unitCost = DIVIDE ( {yr("Cost", 2022)}, _riders )\nRETURN _riders * ( [Scenario Price] - _unitCost )', "£#,0", "3 Pricing", "Profit at the scenario price if 2022 rider numbers do not change."),
 ("Break-even Rider Loss %", f'1 - DIVIDE ( {yr("Profit", 2022)}, [Scenario Profit if Riders Hold] )', "0.0%", "3 Pricing", "Share of 2022 riders that could be lost before profit falls below the 2022 level."),
]
ms = ""
for n, dax, fmt, folder, desc in MS:
    ms += f"\t/// {desc}\n\tmeasure {q(n)} =" + ("\n" + ind(dax, 3) if "\n" in dax else " " + dax) + "\n"
    if fmt: ms += f"\t\tformatString: {fmt}\n"
    ms += f"\t\tdisplayFolder: {folder}\n\t\tlineageTag: {tag('m' + n)}\n\n"
table("_Measures", "All report measures.", [("measure_table", "string", "Placeholder column so the table can hold measures.", H)],
      "let\n    Out = #table(type table [measure_table = text], {})\nin\n    Out", ms)
tables = ["_Measures", "fact_rides", "dim_month", "dim_hour", "dim_weekday", "dim_season", "Price Scenario"]
w(D / "relationships.tmdl", "\n".join(f"relationship {tag('r' + c)}\n\tfromColumn: fact_rides.{c}\n\ttoColumn: {t}.{c}\n" for c, t in
  [("month_key", "dim_month"), ("hour_no", "dim_hour"), ("weekday_no", "dim_weekday"), ("season_no", "dim_season")]))
w(D / "database.tmdl", "database\n\tcompatibilityLevel: 1606\n")
w(D / "model.tmdl", "model Model\n\tculture: en-GB\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n\tsourceQueryCulture: en-GB\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
  "annotation PBI_QueryOrder = " + json.dumps(["GitHubDataPath", "fnGetCsv"] + tables) + "\n\nannotation __PBI_TimeIntelligenceEnabled = 0\n\n" + "\n".join("ref table " + q(t) for t in tables) + "\n")
w(D / "expressions.tmdl", f'''/// Folder on raw.githubusercontent.com that holds the CSV files (owner/repo/branch/).
expression GitHubDataPath = "gatemediang/MBikeShare/main/" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
	lineageTag: {tag("path")}

	annotation PBI_ResultType = Text

/// Reads one CSV from GitHub and promotes headers. The host is fixed so the service can refresh without a gateway.
expression fnGetCsv =
		(fileName as text) as table =>
		let
		    Source = Web.Contents("https://raw.githubusercontent.com", [RelativePath = GitHubDataPath & fileName]),
		    Csv = Csv.Document(Source, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])
		in
		    Table.PromoteHeaders(Csv, [PromoteAllScalars = true])
	lineageTag: {tag("fn")}

	annotation PBI_ResultType = Function
''')
w(SM / "definition.pbism", json.dumps({"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}}, indent=2))
for kind in ("SemanticModel", "Report"):
    w(ROOT / f"{NAME}.{kind}" / ".platform", json.dumps({"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
      "metadata": {"type": kind, "displayName": NAME}, "config": {"version": "2.0", "logicalId": tag(kind)}}, indent=2))
print(len(tables), "tables,", len(MS), "measures")
