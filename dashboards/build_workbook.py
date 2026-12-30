"""Writes dashboards/olist_dashboards.twb, the Tableau workbook.

Run from the project folder:  python dashboards/build_workbook.py

A .twb file is XML text. Building it from code keeps all three dashboards
consistent, and means the workbook can be reviewed and rebuilt like any other
code. It holds the server address and user name, but never a password: Tableau
asks for it. Load the file with File > Import Workbook, not Open, then save it
under a new name.
"""

from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.sax.saxutils import escape, quoteattr

OUTPUT = Path(__file__).with_name("olist_dashboards.twb")
BLUE, ORANGE, INK, GREY, PAGE = "#257de0", "#f47230", "#191919", "#666666", "#f5f5f5"
COUNT, DECIMAL, MILLIONS, PERCENT = "n#,##0;-#,##0", "n#,##0.0;-#,##0.0", "n#,##0,,.0M;-#,##0,,.0M", "p0.0%"

# ---------- Data sources: one per reporting view, so different grains never mix.
# column: (type, label)
FIELDS = {
    "orders": {
        "order_id": ("string", "Order ID"), "purchase_month": ("date", "Purchase Month"),
        "is_complete_month": ("boolean", "Is Complete Month"), "status": ("string", "Status"),
        "is_canceled": ("boolean", "Is Canceled"), "state": ("string", "State"), "city": ("string", "City"),
        "item_count": ("integer", "Item Count"), "gmv": ("real", "GMV"),
        "payment_value": ("real", "Payment Value"), "delivery_days": ("real", "Delivery Days"),
        "is_late": ("boolean", "Is Late"), "actual_calendar_days": ("integer", "Actual Days"),
        "estimated_calendar_days": ("integer", "Promised Days"),
    },
    "order_items": {
        "order_id": ("string", "Order ID"), "purchase_month": ("date", "Purchase Month"),
        "product_id": ("string", "Product ID"), "category": ("string", "Category"),
        "seller_id": ("string", "Seller ID"), "seller_state": ("string", "Seller State"),
        "customer_state": ("string", "Customer State"), "price": ("real", "Item Sales"),
    },
}
NUMBERS = {"item_count", "actual_calendar_days", "estimated_calendar_days"}

# name: (label, formula, format). LOOKUP reads the previous month, like LAG in SQL.
CALCULATIONS = {
    "orders": {
        "calc_orders": ("Orders", "COUNT([order_id])", COUNT),
        "calc_aov": ("Average Order Value", "SUM([gmv]) / SUM(IIF([item_count] > 0, 1, 0))", "n#,##0.00;-#,##0.00"),
        "calc_late": ("Late Delivery %", "SUM(IIF([is_late], 1, 0)) / COUNT(IIF([is_late], 1, 0))", PERCENT),
        "calc_cancel": ("Cancellation %", "SUM(IIF([is_canceled], 1, 0)) / COUNT([order_id])", PERCENT),
        "calc_growth": ("Monthly Growth %", "SUM([gmv]) / LOOKUP(SUM([gmv]), -1) - 1", PERCENT),
        "calc_yoy": ("Growth, Jan-Aug 2018 on 2017",
                     "SUM(IIF(YEAR([purchase_month]) = 2018 AND MONTH([purchase_month]) <= 8, [gmv], 0))"
                     " / SUM(IIF(YEAR([purchase_month]) = 2017 AND MONTH([purchase_month]) <= 8, [gmv], 0)) - 1",
                     PERCENT),
        # Tableau allows one filter per field on a chart. The page filter uses [state],
        # so the "top 10" charts need a copy of it.
        "calc_state": ("Delivery State", "[state]", None),
    },
    "order_items": {
        "calc_items": ("Items Sold", "COUNT([order_id])", COUNT),
        "calc_sellers": ("Sellers", "COUNTD([seller_id])", COUNT),
        "calc_running": ("Running Share of Sales", "RUNNING_SUM(SUM([price])) / TOTAL(SUM([price]))", PERCENT),
        "calc_position": ("Position", "INDEX()", COUNT),
        "calc_seller": ("Seller", "LEFT([seller_id], 8) + '  (' + [seller_state] + ')'", None),
        "calc_product": ("Product", "[category] + '  ' + LEFT([product_id], 8)", None),
    },
}
# Table calculations and their direction. Tableau's names are the reverse of what you
# might expect: "Rows" goes across the table, "Columns" goes down it.
TABLE_CALCULATIONS = {"calc_growth": "Rows", "calc_running": "Columns", "calc_position": "Columns"}
TEXT_CALCULATIONS = {"calc_seller", "calc_product", "calc_state"}
STATE = {"orders": "state", "order_items": "customer_state"}
FILTER_GROUP = {"orders": 2, "order_items": 3}   # one shared state filter per source
WHOLE_NUMBERS = {"calc_orders", "calc_items", "calc_sellers", "calc_position"}
FORMATS = {"gmv": MILLIONS, "price": COUNT, "delivery_days": DECIMAL,
           "actual_calendar_days": DECIMAL, "estimated_calendar_days": DECIMAL}


def source(view: str) -> str:
    return f"federated.olist_{view}"


def column_xml(view: str, name: str) -> str:
    if name in CALCULATIONS[view]:
        label, formula, fmt = CALCULATIONS[view][name]
        text = name in TEXT_CALCULATIONS
        table = f"<table-calc ordering-type='{TABLE_CALCULATIONS[name]}'/>" if name in TABLE_CALCULATIONS else ""
        fmt = f" default-format={quoteattr(fmt)}" if fmt else ""
        kind = "string" if text else "integer" if name in WHOLE_NUMBERS else "real"
        return (f"<column caption={quoteattr(label)} datatype='{kind}'{fmt} name='[{name}]' "
                f"role='{'dimension' if text else 'measure'}' type='{'nominal' if text else 'quantitative'}'>"
                f"<calculation class='tableau' formula={quoteattr(formula)}>{table}</calculation></column>")
    kind, label = FIELDS[view][name]
    if kind == "real" or name in NUMBERS:
        role, form = "measure", "quantitative"
    else:
        role, form = "dimension", "ordinal" if kind == "date" else "nominal"
    fmt = f" default-format={quoteattr(FORMATS[name])}" if name in FORMATS else ""
    return f"<column caption={quoteattr(label)} datatype='{kind}'{fmt} name='[{name}]' role='{role}' type='{form}'/>"


# A "pill" is a field used in a chart: (field, how it is summarized).
KINDS = {
    "sum": ("Sum", "qk", "quantitative"),
    "avg": ("Avg", "qk", "quantitative"),
    "usr": ("User", "qk", "quantitative"),
    "none": ("None", "nk", "nominal"),
    "tmn": ("Month-Trunc", "qk", "quantitative"),
}


def pill(field: str, how: str) -> str:
    return f"[{how}:{field}:{KINDS[how][1]}]"


def instance_xml(field: str, how: str) -> str:
    derivation, _, form = KINDS[how]
    table = f"<table-calc ordering-type='{TABLE_CALCULATIONS[field]}'/>" if field in TABLE_CALCULATIONS else ""
    return (f"<column-instance column='[{field}]' derivation='{derivation}' name='{pill(field, how)}' "
            f"pivot='key' type='{form}'>{table}</column-instance>")


def datasource_xml(view: str) -> str:
    codes = {"string": "129", "date": "7", "boolean": "11", "integer": "20", "real": "131"}
    records = "".join(
        f"<metadata-record class='column'><remote-name>{n}</remote-name><remote-type>{codes[k]}</remote-type>"
        f"<local-name>[{n}]</local-name><parent-name>[{view}]</parent-name><remote-alias>{n}</remote-alias>"
        f"<local-type>{k}</local-type><aggregation>{'Sum' if k in ('real', 'integer') else 'Count'}</aggregation>"
        f"<contains-null>true</contains-null></metadata-record>"
        for n, (k, _) in FIELDS[view].items())
    label = {"orders": "Orders (one row per order)", "order_items": "Order Items (one row per item)"}[view]
    columns = "".join(column_xml(view, n) for n in [*FIELDS[view], *CALCULATIONS[view]])
    return f"""<datasource caption='{label}' inline='true' name='{source(view)}' version='18.1'>
<connection class='federated'><named-connections><named-connection caption='localhost' name='postgres.olist'>
<connection authentication='username-password' class='postgres' dbname='olist_analytics' odbc-native-protocol='' one-time-sql='' port='5432' server='localhost' username='olist_app'/>
</named-connection></named-connections>
<relation connection='postgres.olist' name='{view}' table='[reporting].[{view}]' type='table'/>
<metadata-records>{records}</metadata-records></connection>
<aliases enabled='yes'/>{columns}
<layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-structure='true'/></datasource>"""


def title_xml(text: str, note: str = "") -> str:
    extra = f"<run fontcolor='{GREY}' fontsize='9'>\n{escape(note)}</run>" if note else ""
    return (f"<layout-options><title><formatted-text><run bold='true' fontcolor='{INK}' fontsize='11'>"
            f"{escape(text)}</run>{extra}</formatted-text></title></layout-options>")


def worksheet(name, view, title, rows=(), cols=(), mark="Bar", label=(), note="",
              complete=False, top=None, sort=None, kpi=False, two_lines=False, first=None, names_width=60):
    """One chart. rows, cols and label are lists of (field, how).

    complete: only months with full data.  top: (field, measure, how many).
    first: show this many rows, but calculate with all of them.
    """
    ds, state = source(view), STATE[view]

    def full(p):
        return f"[{ds}].{pill(*p)}"

    used = [*rows, *cols, *label, (state, "none")]
    if complete:
        used.append(("is_complete_month", "none"))
    if sort:
        used.append(sort)
    if first:
        used.append(("calc_position", "usr"))
    used = list(dict.fromkeys(used))

    names = {field for field, _ in used}
    if top:
        names.add(top[1])
    for field in list(names):      # calculations need their ingredients declared too
        if field in CALCULATIONS[view]:
            names |= {f for f in FIELDS[view] if f"[{f}]" in CALCULATIONS[view][field][1]}

    # The state filter is shared by every chart of this source, and runs before "top 10".
    filters = (f"<filter class='categorical' column='{full((state, 'none'))}' context='true' filter-group='{FILTER_GROUP[view]}'>"
               f"<groupfilter function='level-members' level='{pill(state, 'none')}' "
               f"user:ui-enumeration='all' user:ui-marker='enumerate'/></filter>")
    slices = [full((state, "none"))]
    if complete:
        month = ("is_complete_month", "none")
        filters += (f"<filter class='categorical' column='{full(month)}'>"
                    f"<groupfilter function='member' level='{pill(*month)}' member='true'/></filter>")
        slices.append(full(month))
    if top:
        field, by, count = top
        filters += (f"<filter class='categorical' column='{full((field, 'none'))}'>"
                    f"<groupfilter count='{count}' end='top' function='end' units='records' user:ui-marker='end' "
                    f"user:ui-top-by-field='true'><groupfilter direction='DESC' expression='SUM([{by}])' "
                    f"function='order' user:ui-marker='order'><groupfilter function='level-members' "
                    f"level='{pill(field, 'none')}' user:ui-enumeration='all' user:ui-marker='enumerate'/>"
                    f"</groupfilter></groupfilter></filter>")
        slices.append(full((field, "none")))
    if first:                      # runs after the running total, so shares stay correct
        position = full(("calc_position", "usr"))
        filters += (f"<filter class='quantitative' column='{position}' included-values='in-range'>"
                    f"<min>1</min><max>{first}</max></filter>")
        slices.append(position)
    order = f"<computed-sort column='{full(rows[0])}' direction='DESC' using='{full(sort)}'/>" if sort else ""

    encodings = "".join(f"<text column='{full(p)}'/>" for p in label)
    encodings = f"<encodings>{encodings}</encodings>" if encodings else ""
    big = (f"<style-rule element='cell'><format attr='font-size' value='22'/>"
           f"<format attr='font-weight' value='bold'/><format attr='color' value='{INK}'/>"
           f"<format attr='text-align' value='center'/></style-rule>") if kpi else ""

    def pane(color, measure=None, number=None):
        extra = f" id='{number}' y-axis-name='{full(measure)}'" if measure else ""
        return (f"<pane{extra} selection-relaxation-option='selection-relaxation-allow'>"
                f"<view><breakdown value='auto'/></view><mark class='{mark}'/>{encodings}"
                f"<style>{big}<style-rule element='mark'><format attr='mark-color' value='{color}'/>"
                f"<format attr='mark-labels-show' value='{'true' if label else 'false'}'/></style-rule></style></pane>")

    panes = pane(BLUE)
    if two_lines:
        panes += pane(BLUE, rows[0], 1) + pane(ORANGE, rows[1], 2)

    style = ("<style-rule element='gridline'><format attr='line-visibility' scope='cols' value='off'/></style-rule>"
             "<style-rule element='zeroline'><format attr='line-visibility' value='off'/></style-rule>")
    axes = ""
    if label and cols:             # values are written on the bars, so the axis is not needed
        axes += f"<format attr='display' class='0' field='{full(cols[0])}' scope='cols' value='false'/>"
    if cols and cols[0][1] == "tmn":
        axes += f"<format attr='title' class='0' field='{full(cols[0])}' scope='cols' value=''/>"
    if two_lines:                  # both measures are days, so they share one axis
        axes = (f"<encoding attr='space' class='0' field='{full(rows[1])}' field-type='quantitative' fold='true' "
                f"scope='rows' synchronized='true' type='space'/>{axes}"
                f"<format attr='title' class='0' field='{full(rows[0])}' scope='rows' value='Average days'/>"
                f"<format attr='display' class='0' field='{full(rows[1])}' scope='rows' value='false'/>")
    if axes:
        style = f"<style-rule element='axis'>{axes}</style-rule>" + style
    if label and rows:
        style = (f"<style-rule element='worksheet'><format attr='display-field-labels' scope='rows' value='false'/>"
                 f"</style-rule><style-rule element='header'><format attr='width' field='{full(rows[0])}' "
                 f"value='{names_width}'/></style-rule>") + style

    rows_text = " + ".join(full(p) for p in rows)
    if two_lines:
        rows_text = f"({rows_text})"
    return f"""<worksheet name={quoteattr(name)}>{title_xml(title, note)}<table><view>
<datasources><datasource caption='{view}' name='{ds}'/></datasources>
<datasource-dependencies datasource='{ds}'>{''.join(column_xml(view, n) for n in sorted(names))}{''.join(instance_xml(*p) for p in used)}</datasource-dependencies>
{filters}{order}<slices>{''.join(f'<column>{s}</column>' for s in slices)}</slices><aggregation value='true'/></view>
<style>{style}</style><panes>{panes}</panes><rows>{rows_text}</rows><cols>{''.join(full(p) for p in cols)}</cols></table>
<simple-id uuid='{{{str(uuid5(NAMESPACE_URL, name)).upper()}}}'/></worksheet>"""


def kpi(view, title, field, how):
    return dict(view=view, title=title, label=[(field, how)], mark="Text", kpi=True)


def bars(view, title, dimension, measure, how, **options):
    return dict(view=view, title=title, rows=[(dimension, "none")], cols=[(measure, how)],
                label=[(measure, how)], **options)


def trend(title, measure, how="usr", mark="Line", note=""):
    return dict(view="orders", title=title, rows=[(measure, how)], cols=[("purchase_month", "tmn")],
                mark=mark, note=note, complete=True)


SALES = ("price", "sum")
CHARTS = {
    # Dashboard 1
    "KPI GMV": kpi("orders", "GMV (BRL)", "gmv", "sum"),
    "KPI Orders": kpi("orders", "Orders", "calc_orders", "usr"),
    "KPI AOV": kpi("orders", "Average order value (BRL)", "calc_aov", "usr"),
    "KPI Growth": kpi("orders", "GMV growth, Jan-Aug 2018 on 2017", "calc_yoy", "usr"),
    "Monthly GMV": trend("GMV by month", "gmv", "sum", note="Complete months only: January 2017 to August 2018"),
    "Monthly Growth": trend("Growth on the previous month", "calc_growth", mark="Bar"),
    "GMV by State": bars("orders", "Top 10 states by GMV", "calc_state", "gmv", "sum", top=("calc_state", "gmv", 10),
                         sort=("gmv", "sum"), note="Click a state to filter the page"),
    # Dashboard 2
    "KPI Sales": kpi("order_items", "Item sales, without freight (BRL)", "price", "sum"),
    "KPI Items": kpi("order_items", "Items sold", "calc_items", "usr"),
    "KPI Sellers": kpi("order_items", "Active sellers", "calc_sellers", "usr"),
    "Top Categories": bars("order_items", "Top 10 categories by item sales", "category", *SALES,
                           top=("category", "price", 10), sort=SALES, names_width=150, note="Click a category to filter the page"),
    "Category Contribution": bars("order_items", "Running share of sales, 10 largest categories",
                                  "category", "calc_running", "usr", sort=SALES, first=10, names_width=150,
                                  note="Each bar adds its category to all larger ones"),
    "Top Sellers": bars("order_items", "Top 10 sellers by item sales", "calc_seller", *SALES,
                        top=("calc_seller", "price", 10), sort=SALES, names_width=150),
    "Top Products": bars("order_items", "Top 10 products by item sales", "calc_product", *SALES,
                         top=("calc_product", "price", 10), sort=SALES, names_width=210),
    # Dashboard 3
    "KPI Late": kpi("orders", "Late deliveries", "calc_late", "usr"),
    "KPI Days": kpi("orders", "Average delivery days", "delivery_days", "avg"),
    "KPI Canceled": kpi("orders", "Canceled orders", "calc_cancel", "usr"),
    "Late by Month": trend("Late deliveries by purchase month", "calc_late",
                           note="Late = a later calendar day than promised"),
    "Promised and Actual": dict(
        view="orders", title="Actual (blue) and promised (orange) delivery days", mark="Line", complete=True,
        rows=[("actual_calendar_days", "avg"), ("estimated_calendar_days", "avg")],
        cols=[("purchase_month", "tmn")], two_lines=True),
    "Late by State": bars("orders", "Late deliveries, 10 largest states by GMV", "calc_state", "calc_late", "usr",
                          top=("calc_state", "gmv", 10), sort=("calc_late", "usr"), note="Click a state to filter the page"),
    "Cancellation Trend": trend("Canceled orders by month", "calc_cancel"),
}

# name: (source, note, chart that filters the page, rows of (height %, charts))
DASHBOARDS = {
    "Executive Sales Overview": (
        "orders", "GMV = item price + freight, all order statuses", "GMV by State",
        [(17, ["KPI GMV", "KPI Orders", "KPI AOV", "KPI Growth"]), (37, ["Monthly GMV"]),
         (37, ["Monthly Growth", "GMV by State"])]),
    "Product and Seller Performance": (
        "order_items", "Item sales = item price without freight. The filter is the customer's state", "Top Categories",
        [(17, ["KPI Sales", "KPI Items", "KPI Sellers"]), (37, ["Top Categories", "Category Contribution"]),
         (37, ["Top Sellers", "Top Products"])]),
    "Delivery and Operations": (
        "orders", "Delivery figures use delivered orders only", "Late by State",
        [(17, ["KPI Late", "KPI Days", "KPI Canceled"]), (37, ["Late by Month", "Promised and Actual"]),
         (37, ["Cancellation Trend", "Late by State"])]),
}


def dashboard_xml(name: str) -> str:
    view, note, _, layout = DASHBOARDS[name]
    numbers = iter(range(3, 100))
    box = ("<zone-style><format attr='border-style' value='none'/><format attr='margin' value='4'/>"
           "<format attr='background-color' value='#ffffff'/></zone-style>")
    zones = (f"<zone h='9000' id='{next(numbers)}' type-v2='text' w='82000' x='0' y='0'><formatted-text>"
             f"<run bold='true' fontcolor='{INK}' fontsize='18'>{escape(name)}</run>"
             f"<run fontcolor='{GREY}' fontsize='10'>\n{escape(note)}</run></formatted-text></zone>"
             f"<zone h='9000' id='{next(numbers)}' mode='checkdropdown' name={quoteattr(layout[0][1][0])} "
             f"param='[{source(view)}].{pill(STATE[view], 'none')}' type-v2='filter' w='18000' x='82000' y='0'/>")
    y = 9000
    for height, charts in layout:
        width = 100000 // len(charts)
        for i, chart in enumerate(charts):
            zones += (f"<zone h='{height * 1000}' id='{next(numbers)}' name={quoteattr(chart)} w='{width}' "
                      f"x='{i * width}' y='{y}'>{box}</zone>")
        y += height * 1000
    return f"""<dashboard name={quoteattr(name)}><style><style-rule element='table'>
<format attr='background-color' value='{PAGE}'/></style-rule></style>
<size maxheight='900' maxwidth='1400' minheight='900' minwidth='1400' sizing-mode='fixed'/>
<zones><zone h='100000' id='2' type-v2='layout-basic' w='100000' x='0' y='0'>{zones}</zone></zones>
<simple-id uuid='{{{str(uuid5(NAMESPACE_URL, name)).upper()}}}'/></dashboard>"""


def action_xml(number: int, name: str) -> str:
    chart = DASHBOARDS[name][2]
    # A running share of one category would always be 100%, so that chart is not filtered.
    skip = "<param name='exclude' value='Category Contribution'/>" if chart == "Top Categories" else ""
    return f"""<action caption={quoteattr('Filter by ' + chart)} name='[Action{number}]'>
<activation auto-clear='true' type='on-select'/>
<source dashboard={quoteattr(name)} type='sheet' worksheet={quoteattr(chart)}/>
<command command='tsc:tsl-filter'>{skip}<param name='special-fields' value='all'/><param name='target' value={quoteattr(name)}/></command></action>"""


def window_xml(name: str, maximized: bool = False) -> str:
    uid = f"<simple-id uuid='{{{str(uuid5(NAMESPACE_URL, 'window ' + name)).upper()}}}'/>"
    if name in CHARTS:
        return f"""<window class='worksheet' hidden='true' name={quoteattr(name)}><cards>
<edge name='left'><strip size='160'><card type='pages'/><card type='filters'/><card type='marks'/></strip></edge>
<edge name='top'><strip size='31'><card type='columns'/></strip><strip size='31'><card type='rows'/></strip>
<strip size='31'><card type='title'/></strip></edge></cards>{uid}</window>"""
    charts = [chart for _, row in DASHBOARDS[name][3] for chart in row]
    views = "".join(f"<viewpoint name={quoteattr(c)}><zoom type='entire-view'/></viewpoint>" for c in charts)
    extra = " maximized='true'" if maximized else ""
    return f"<window class='dashboard'{extra} name={quoteattr(name)}><viewpoints>{views}</viewpoints><active id='-1'/>{uid}</window>"


def main() -> None:
    names = list(DASHBOARDS)
    xml = f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='26.2' source-build='0.0.0 (0000.0.0.0)' source-platform='win' version='26.2' xmlns:user='http://www.tableausoftware.com/xml/user'>
<document-format-change-manifest><ManifestByVersion/></document-format-change-manifest>
<datasources>{''.join(datasource_xml(v) for v in FIELDS)}</datasources>
<actions>{''.join(action_xml(i, n) for i, n in enumerate(names, 1))}</actions>
<worksheets>{''.join(worksheet(n, **options) for n, options in CHARTS.items())}</worksheets>
<dashboards>{''.join(dashboard_xml(n) for n in names)}</dashboards>
<windows>{''.join(window_xml(n, n == names[0]) for n in names)}{''.join(window_xml(n) for n in CHARTS)}</windows>
</workbook>
"""
    OUTPUT.write_text(xml, encoding="utf-8")
    print(f"Wrote {OUTPUT.name}: {len(CHARTS)} charts on {len(names)} dashboards")


if __name__ == "__main__":
    main()
