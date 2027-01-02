// Every system made from a form pack, from the dictated line to the printed page. The lines are those of
// SAMPLES in backend/tests/contract/test_rads_contract.py, which the server's LLM answers.
import { expect, finish, openCase, test } from "./app.js";

const CASES = {
  "pirads-2-1": {
    line: "vùng ngoại vi bên phải có ổ 9 x 7 mm, T2 4 điểm, khuếch tán 3 điểm",
    template: "pirads-lesion", pick: "4", printed: "PI-RADS 4", lesion: "9 x 7 mm",
  },
  "orads-us-2022": {
    line: "buồng trứng phải có nang một thùy thành nhẵn 40 x 30 x 30 mm",
    template: "orads-lesion", pick: "3", printed: "O-RADS 3", lesion: "40 x 30 x 30 mm",
  },
  // no category of the exam: nothing to click, each observation has its own once it is said to be untreated
  "lirads-ctmr-2018": {
    line: "xơ gan, hạ phân thùy 7 có khối 28 mm ngấm thuốc mạnh thì động mạch, thải thuốc",
    template: "lirads-lesion", set: ["nodules.1.status", "untreated"], printed: "LR-5", lesion: "28 mm",
  },
  "birads-us-2025": {
    line: "vú phải 10 giờ có khối giảm âm bờ tua gai 14 x 12 mm, BI-RADS 4",
    template: "birads-us-lesion", pick: "4C", printed: "BI-RADS 4C", lesion: "14 x 12 mm",
  },
  "birads-mg-2025": {
    line: "mật độ C, vú phải có khối bờ tua gai 22 mm, BI-RADS 4",
    template: "birads-mg-lesion", pick: "4C", printed: "BI-RADS 4C", lesion: "22 mm",
  },
};
const MINE = "Kết luận của tôi";

for (const [form, { line, template, pick, set, printed, lesion }] of Object.entries(CASES)) {
  test(`${form}: dictated, graded, rewritten, put back and printed`, async ({ signedIn: page }) => {
    const api = await openCase(page, { form, template });
    await api.type(line);
    expect((await api.read()).nodules).toHaveLength(1);
    if (set) await api.set(...set);
    await page.reload();
    const conclusion = page.locator(".sec-conclusion");
    const scale = page.locator(".lung-scale");
    if (pick) await scale.getByRole("button", { name: new RegExp(`^${pick}[ :]`) }).click();
    else await expect(scale).toHaveCount(0);
    await expect(conclusion).toContainText(printed);
    await expect(page.locator(".sec-description")).toContainText(lesion);

    await api.section("conclusion", MINE);
    await page.reload();
    await expect(conclusion).toContainText(MINE);
    await conclusion.getByRole("button", { name: "Về nội dung tự động" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Bỏ bản sửa tay" }).click();
    await expect(conclusion).toContainText(printed);

    await finish(page);
    await expect(page.locator(".sheet")).toContainText(printed);
  });
}
