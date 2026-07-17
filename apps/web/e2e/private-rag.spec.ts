import { expect, test } from "@playwright/test";
import path from "node:path";

test("private rag end-to-end flow", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  const password = "correct horse battery staple";

  await page.goto("/register");
  await page.getByPlaceholder("邮箱").fill(email);
  await page.getByPlaceholder("密码").fill(password);
  await page.getByRole("button", { name: "创建账号" }).click();
  await expect(page).toHaveURL(/knowledge-bases/);

  await page.getByPlaceholder("新建知识库名称").fill("E2E 知识库");
  await page.getByRole("button", { name: "创建" }).click();
  await page.getByRole("link", { name: "E2E 知识库" }).click();

  const fixture = path.join(__dirname, "fixtures", "project-code.md");
  await page.setInputFiles('input[type="file"]', fixture);

  await expect(page.getByText("状态：succeeded")).toBeVisible({
    timeout: 120_000,
  });

  await page.getByRole("link", { name: "进入问答" }).click();
  await page.getByPlaceholder("输入你的问题").fill("项目代号是什么？");
  await page.getByRole("button", { name: "发送" }).click();

  await expect(page.getByText("Phoenix")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("project-code.md")).toBeVisible();
});
