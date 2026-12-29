import { CATEGORY_ORDER } from "../../components/alertLabels";
import { ALERT_TABS, filterFromView, searchFromView, viewFromSearch } from "./alertTabs";

describe("вкладки алертов", () => {
  it("каждая группа открытых алертов лежит ровно в одной вкладке", () => {
    const listed = ALERT_TABS.flatMap((tab) => tab.categories);
    expect([...listed].sort()).toEqual([...CATEGORY_ORDER].sort());
  });

  it("вкладка и фильтры переживают адрес страницы", () => {
    const view = viewFromSearch("?tab=service&status=notified&type_code=TECH-TRIP-UNIT&unit_id=TRK-1");
    expect(filterFromView(view)).toEqual({
      statuses: ["notified"],
      categories: ["service"],
      type_code: "TECH-TRIP-UNIT",
      tms_trip_id: "",
      unit_id: "TRK-1",
    });
    expect(viewFromSearch(searchFromView(view))).toEqual(view);
  });

  it("без параметров и с чужими значениями открывается «Горят сейчас»", () => {
    expect(viewFromSearch("").tab.id).toBe("hot");
    expect(viewFromSearch("?tab=lost&status=lost")).toMatchObject({ tab: { id: "hot" }, status: "" });
    expect(searchFromView(viewFromSearch(""))).toBe("");
  });
});
