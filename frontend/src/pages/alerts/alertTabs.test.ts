import { CATEGORY_ORDER } from "../../components/alertLabels";
import { ALERT_TABS, filterFromView, searchFromView, viewFromSearch } from "./alertTabs";

describe("вкладки алертов", () => {
  it("каждая группа открытых алертов лежит ровно в одной вкладке", () => {
    const listed = ALERT_TABS.flatMap((tab) => tab.categories);
    expect([...listed].sort()).toEqual([...CATEGORY_ORDER].sort());
  });

  it("вкладка и фильтры переживают адрес страницы", () => {
    const view = viewFromSearch(
      "?tab=service&status=notified&type_code=TECH-TRIP-UNIT&unit_id=TRK-1&severity=high&sort=severity.desc",
    );
    expect(filterFromView(view)).toEqual({
      statuses: ["notified"],
      categories: ["service"],
      type_code: "TECH-TRIP-UNIT",
      severity: "high",
      tms_trip_id: "",
      tms_order_id: "",
      unit_id: "TRK-1",
      triggered_from: "",
      triggered_to: "",
      sort: { field: "severity", desc: true },
    });
    expect(viewFromSearch(searchFromView(view))).toEqual(view);
  });

  it("без параметров и с чужими значениями открывается «Горят сейчас»", () => {
    expect(viewFromSearch("").tab.id).toBe("hot");
    expect(viewFromSearch("?tab=lost&status=lost")).toMatchObject({ tab: { id: "hot" }, status: "" });
    expect(searchFromView(viewFromSearch(""))).toBe("");
  });

  it("период включает последний день целиком, а чужая сортировка не действует", () => {
    const view = viewFromSearch("?from=2027-01-10&to=2027-01-10&sort=password.desc");
    expect(filterFromView(view)).toMatchObject({
      triggered_from: new Date(2027, 0, 10).toISOString(),
      triggered_to: new Date(2027, 0, 11).toISOString(),
      sort: null,
    });
    expect(filterFromView(viewFromSearch("?from=вчера"))).toMatchObject({ triggered_from: "" });
  });
});
