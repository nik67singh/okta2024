import { randomUUID } from 'node:crypto';
import { expect, request, test, type Page } from '@playwright/test';
import { testResourceName } from '../src/test-names';

let createdSkillName: string | undefined;
let createdSkillId: string | undefined;
let originalSkillTotal: number | undefined;
let createAttempted = false;

// A test timeout can dispose page.request while the body is still in finally.
// The hook has its own timeout and uses the original authenticated login state.
test.afterEach(async () => {
  if (!createdSkillName) return;
  test.setTimeout(120_000);
  const { baseURL, storageState } = test.info().project.use;
  const api = await request.newContext({ baseURL, storageState });
  try {
    let skillId = createdSkillId;
    if (!skillId && createAttempted) {
      await expect.poll(async () => {
        const lookup = await api.get(`/api/studio/skills?search=${encodeURIComponent(createdSkillName!)}`);
        if (!lookup.ok()) return undefined;
        const matches = await lookup.json() as Array<{ skill_id: string; skill_name: string }>;
        skillId = matches.find(skill => skill.skill_name === createdSkillName)?.skill_id;
        return skillId;
      }, { message: `Could not find ${createdSkillName} for cleanup`, timeout: 30_000 }).toBeTruthy();
    }
    if (skillId) {
      const removed = await api.delete(`/api/studio/skills/${skillId}`);
      expect(removed.ok(), `Cleanup failed for ${createdSkillName}: HTTP ${removed.status()}`).toBe(true);
      if (originalSkillTotal !== undefined) {
        await expect.poll(async () => {
          const response = await api.get('/api/studio/dashboard/overview');
          if (!response.ok()) return -1;
          const current = await response.json() as { coworkerSkills: { total: number } };
          return current.coworkerSkills.total;
        }).toBe(originalSkillTotal);
      }
    }
  } finally {
    createdSkillName = undefined;
    createdSkillId = undefined;
    originalSkillTotal = undefined;
    createAttempted = false;
    await api.dispose();
  }
});

async function fillProfile(page: Page, skillName: string): Promise<void> {
  await page.getByRole('textbox', { name: 'Coworker skill name' }).fill(skillName);
  await page.getByRole('textbox', { name: 'Description' }).fill('A temporary E2E skill for checking the Studio authoring flow.');
  await page.getByRole('combobox', { name: /Coworker/ }).click();
  await page.getByRole('option', { name: 'Dex' }).click();
  await page.getByRole('textbox', { name: 'System instruction' }).fill('Answer only questions about this temporary E2E test skill.');
}

test('SKC-002 and SKC-003 profile shows required fields and blocks an empty step @regression @p1', async ({ page }) => {
  await page.goto('/coworker-skills/create');
  await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Coworker skill name' })).toBeEmpty();
  await expect(page.getByRole('textbox', { name: 'Description' })).toBeEmpty();
  await expect(page.getByRole('textbox', { name: 'System instruction' })).toBeEmpty();
  await expect(page.getByRole('button', { name: 'Set utterances' })).toBeDisabled();

  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Add coworker skill profile' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Coworker skill name' })).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByRole('textbox', { name: 'Description' })).toHaveAttribute('aria-invalid', 'true');
});

test('SKC-010 and SKC-011 profile navigation keeps data and requires ten utterances @regression @p0', async ({ page }) => {
  await page.goto('/coworker-skills/create');
  const name = testResourceName('unsaved-skill');
  await fillProfile(page, name);
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Set utterances' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeDisabled();

  const utterances = Array.from({ length: 9 }, (_, index) => `How can test skill answer question ${index + 1}?`);
  await page.getByRole('textbox', { name: 'Add utterances' }).fill(utterances.join('\n'));
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Utterances (9)' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeDisabled();

  await page.getByRole('textbox', { name: 'Add utterances' }).fill('Can this be the tenth test utterance?');
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Utterances (10)' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: 'Previous', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Coworker skill name' })).toHaveValue(name);
});

test('SKC-015 deleting selected unsaved utterances leaves other rows intact @regression @p1', async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto('/coworker-skills/create');
  await fillProfile(page, testResourceName('unsaved-skill'));
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Set utterances' })).toBeVisible();

  const utterances = Array.from({ length: 10 }, (_, index) =>
    `How does this selected row test handle item ${index + 1}?`);
  await page.getByRole('textbox', { name: 'Add utterances' }).fill(utterances.join('\n'));
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Utterances (10)' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeEnabled();

  const deleteSelected = page.getByRole('button', { name: 'Delete selected utterances' });
  await expect(deleteSelected).toBeDisabled();
  for (const utterance of utterances.slice(0, 2)) {
    const row = page.getByRole('row').filter({
      has: page.getByRole('cell', { name: utterance, exact: true }),
    });
    await row.getByRole('checkbox', { name: 'Toggle select row' }).check();
  }
  await expect(deleteSelected).toBeEnabled();
  await deleteSelected.click();
  await expect(page.getByRole('heading', { name: 'Utterances (8)' })).toBeVisible();
  await expect(page.getByText(utterances[0], { exact: true })).toHaveCount(0);
  await expect(page.getByText(utterances[1], { exact: true })).toHaveCount(0);
  await expect(page.getByText(utterances[2], { exact: true })).toBeVisible();
  await expect(deleteSelected).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeDisabled();
});

test('SKC-012 through SKC-014 normalize, deduplicate and edit unsaved utterances @regression @p1', async ({ page }) => {
  page.setDefaultTimeout(15_000);
  const name = testResourceName('unsaved-skill');
  const utterances = Array.from({ length: 10 }, (_, index) =>
    `How does this temporary skill handle case ${index + 1}?`);
  await page.goto('/coworker-skills/create');
  await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toBeVisible();
  await fillProfile(page, name);
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Set utterances' })).toBeVisible();

  const input = page.getByRole('textbox', { name: 'Add utterances' });
  await input.fill(`  ${utterances[0]}  \r\n\r\n${utterances[0].toUpperCase()}\n${utterances.slice(1).join('\n')}`);
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Utterances (10)' })).toBeVisible();
  await expect(input).toBeEmpty();

  await input.fill(`${utterances[0].toUpperCase()}\nHow does this temporary skill handle case 11?`);
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Utterances (11)' })).toBeVisible();

  await page.getByRole('button', { name: `Edit utterance: ${utterances[0]}` }).click();
  const editor = page.getByRole('textbox', { name: `Edit utterance: ${utterances[0]}` });
  await editor.fill(utterances[1].toUpperCase());
  await expect(page.getByRole('alert', { name: '' }).filter({ hasText: 'This utterance already exists.' })).toBeVisible();
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(editor).toHaveValue(utterances[1].toUpperCase());
  await expect(page.getByRole('heading', { name: 'Utterances (11)' })).toBeVisible();
  await page.getByRole('button', { name: 'Cancel edit' }).click();
  await expect(page.getByRole('button', { name: `Edit utterance: ${utterances[0]}` })).toBeVisible();

  await page.getByRole('button', { name: `Edit utterance: ${utterances[0]}` }).click();
  const revised = 'How does this temporary skill handle the edited case?';
  await page.getByRole('textbox', { name: `Edit utterance: ${utterances[0]}` }).fill(revised);
  await page.getByRole('button', { name: 'Save edit' }).click();
  await expect(page.getByText(revised, { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Utterances (11)' })).toBeVisible();
});

test('SKC-008 profile retains Unicode, punctuation and newlines across steps @regression @p2', async ({ page }) => {
  const name = testResourceName('unsaved-skill');
  const description = '  Café policy: travel, meals & expenses!\nSecond line with <literal text>.  ';
  const instruction = '  Answer in English and हिंदी.\nKeep punctuation: #, %, & and “quotes”.  ';
  await page.goto('/coworker-skills/create');
  await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toBeVisible();
  await fillProfile(page, name);
  await page.getByRole('textbox', { name: 'Description' }).fill(description);
  await page.getByRole('textbox', { name: 'System instruction' }).fill(instruction);

  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Set utterances' })).toBeVisible();
  await page.getByRole('button', { name: 'Previous', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Coworker skill name' })).toHaveValue(name);
  await expect(page.getByRole('textbox', { name: 'Description' })).toHaveValue(description);
  await expect(page.getByRole('textbox', { name: 'System instruction' })).toHaveValue(instruction);
});

test('SKC-030, SKE-007 and DASH-014 create, edit and refresh an isolated skill @regression @p0', async ({ page }) => {
  test.setTimeout(300_000);
  page.setDefaultTimeout(15_000);
  const skillName = testResourceName('draft-skill');
  createdSkillName = skillName;
  const uniquePhrase = randomUUID().slice(0, 8);
  const coOwnerEmail = process.env.STUDIO_TEST_CO_OWNER_EMAIL?.trim().toLowerCase();
  const beforeResponse = await page.request.get('/api/studio/dashboard/overview');
  expect(beforeResponse.ok()).toBe(true);
  const before = await beforeResponse.json() as {
    coworkerSkills: { total: number; statuses: Record<string, number> };
  };
  originalSkillTotal = before.coworkerSkills.total;

  {
    await page.goto('/coworker-skills/create');
    await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toBeVisible({ timeout: 45_000 });
    await fillProfile(page, skillName);
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Set utterances' })).toBeVisible();

    const utterances = Array.from({ length: 10 }, (_, index) => `What is the temporary E2E skill question number ${index + 1}?`);
    await page.getByRole('textbox', { name: 'Add utterances' }).fill(utterances.join('\n'));
    await page.getByRole('button', { name: 'Add', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Utterances (10)' })).toBeVisible();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Choose MCP tool (optional)' })).toBeVisible();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Choose data collections (optional)' })).toBeVisible();
    await page.getByRole('button', { name: 'Next', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Define ownership' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Owners (1)' })).toBeVisible();

    const createResponsePromise = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/studio/skills' && response.request().method() === 'POST');
    createAttempted = true;
    await page.getByRole('button', { name: 'Save coworker skill' }).click();
    const createResponse = await createResponsePromise;
    expect(createResponse.status()).toBe(201);
    const created = await createResponse.json() as { skill_id: string; skill_name: string; status: string };
    const skillId = created.skill_id;
    createdSkillId = skillId;
    expect(created).toMatchObject({ skill_name: skillName, status: 'draft' });
    await expect(page.getByRole('dialog')).toBeVisible();

    const persistedResponse = await page.request.get(`/api/studio/skills/${skillId}`);
    expect(persistedResponse.ok()).toBe(true);
    const persisted = await persistedResponse.json() as {
      skill_name: string;
      status: string;
      utterances: Array<{ utterance_text: string }>;
    };
    expect(persisted.skill_name).toBe(skillName);
    expect(persisted.status).toBe('draft');
    for (const utterance of utterances) {
      expect(persisted.utterances.some(saved => saved.utterance_text === utterance)).toBe(true);
    }
    expect(persisted.utterances.length).toBeGreaterThanOrEqual(10);

    // The completion dialog returns to the list; open this exact draft by ID so
    // a listing cache or owner filter cannot select a different skill.
    await page.getByRole('dialog', { name: 'Draft saved' }).getByRole('button', { name: 'Do it later' }).click();
    await expect(page).toHaveURL(/\/coworker-skills\?/);
    await expect.poll(async () => {
      const response = await page.request.get('/api/studio/dashboard/overview');
      if (!response.ok()) return -1;
      const current = await response.json() as typeof before;
      return current.coworkerSkills.total;
    }).toBe(before.coworkerSkills.total + 1);
    await page.goto('/');
    const myStatus = page.getByRole('region', { name: 'My status' });
    await expect(myStatus.getByRole('link', { name: 'View all coworker skills' })
      .getByRole('img', { name: `${before.coworkerSkills.total + 1} total` })).toBeVisible();
    await expect(myStatus.getByRole('link', {
      name: `View draft coworker skills: ${(before.coworkerSkills.statuses.Draft ?? 0) + 1}`,
    })).toBeVisible();
    await page.goto(`/coworker-skills/${skillId}?owner=all`);
    const details = page.getByRole('dialog', { name: skillName });
    await expect(details).toBeVisible();
    await expect(details.getByText('Status', { exact: true })).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/coworker-skills/${skillId}(?:\\?|$)`));
    await details.getByRole('button', { name: 'More' }).click();
    await page.getByRole('menuitem', { name: 'Edit', exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/coworker-skills/${skillId}/edit`));
    await expect(page.getByRole('textbox', { name: 'Coworker skill name' })).toHaveValue(skillName);
    const editedDescription = 'This temporary E2E skill was edited through Studio.';
    await page.getByRole('textbox', { name: 'Description' }).fill(editedDescription);

    await page.getByRole('button', { name: 'Set utterances' }).click();
    await expect(page.getByRole('heading', { name: /^Utterances \(\d+\)$/ })).toBeVisible();
    const collisionResponsePromise = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/studio/skills/check-collisions' &&
      response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Check collisions' }).click();
    const collisionResponse = await collisionResponsePromise;
    expect(collisionResponse.ok()).toBe(true);
    const collisionResult = await collisionResponse.json() as { utterances_checked: boolean };
    expect(collisionResult.utterances_checked).toBe(true);

    // Update a persisted utterance after the check, then rerun the check on the revised text.
    const revisedUtterance = `What does temporary E2E skill ${uniquePhrase} answer for question number 1?`;
    const utteranceSearch = page.getByRole('searchbox', { name: /Search utterances/ });
    await utteranceSearch.fill(utterances[0]);
    const utteranceRow = page.getByTestId('edit-utterances-table').getByRole('row').filter({ hasText: utterances[0] });
    await expect(utteranceRow).toBeVisible();
    await utteranceRow.getByRole('button', { name: 'Edit' }).click();
    await page.getByRole('dialog', { name: 'Updating the utterance' }).getByRole('button', { name: 'Update utterance' }).click();
    await page.getByRole('textbox', { name: `Edit ${utterances[0]}` }).fill(revisedUtterance);
    const utteranceUpdatePromise = page.waitForResponse(response =>
      new URL(response.url()).pathname.startsWith(`/api/studio/skills/${skillId}/utterances/`) &&
      response.request().method() === 'PATCH');
    await page.getByTestId('edit-utterances-table').getByRole('button', { name: 'Save', exact: true }).click();
    expect((await utteranceUpdatePromise).ok()).toBe(true);
    await utteranceSearch.fill(revisedUtterance);
    await expect(page.getByTestId('edit-utterances-table').getByText(revisedUtterance)).toBeVisible();
    await utteranceSearch.fill('');

    const recheckResponsePromise = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/studio/skills/check-collisions' &&
      response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Check collisions' }).click();
    const recheckResponse = await recheckResponsePromise;
    expect(recheckResponse.ok()).toBe(true);
    const recheckResult = await recheckResponse.json() as {
      utterances_checked: boolean;
      utterance_collisions: Array<{ utterance_text: string; similarity: number }>;
    };
    expect(recheckResult.utterances_checked).toBe(true);
    expect(recheckResult.utterance_collisions.filter(match =>
      match.utterance_text === revisedUtterance && match.similarity > 0.7)).toHaveLength(0);

    if (coOwnerEmail) {
      expect(coOwnerEmail).toMatch(/^[^\s@]+@okta\.com$/);
      expect(coOwnerEmail).not.toBe(process.env.TEST_USER_EMAIL?.trim().toLowerCase());
      await page.getByRole('button', { name: 'Define ownership' }).click();
      await page.getByTestId('define-ownership-step').getByRole('button', { name: 'Add', exact: true }).click();
      const addOwners = page.getByRole('dialog', { name: 'Add co-owners' });
      await addOwners.getByRole('combobox', { name: 'Search users' }).fill(coOwnerEmail);
      await page.getByRole('option').filter({ hasText: coOwnerEmail }).click();
      await addOwners.getByRole('button', { name: 'Add co-owners' }).click();
      await expect(page.getByRole('heading', { name: 'Owners (2)' })).toBeVisible();
      await expect(page.getByTestId('define-ownership-step').getByText(coOwnerEmail, { exact: true })).toBeVisible();
    }

    const updateResponsePromise = page.waitForResponse(response =>
      new URL(response.url()).pathname === `/api/studio/skills/${skillId}` &&
      response.request().method() === 'PUT');
    await page.getByRole('button', { name: 'Save as draft' }).click();
    const updateResponse = await updateResponsePromise;
    expect(updateResponse.ok()).toBe(true);
    await page.goto(`/coworker-skills/${skillId}/edit`);
    await expect(page.getByRole('textbox', { name: 'Description' })).toHaveValue(editedDescription);
    const editedResponse = await page.request.get(`/api/studio/skills/${skillId}`);
    expect(editedResponse.ok()).toBe(true);
    const edited = await editedResponse.json() as {
      skill_id: string;
      skill_description: string;
      owners?: Array<{ email: string }>;
      utterances: Array<{ utterance_text: string }>;
    };
    expect(edited.skill_id).toBe(skillId);
    expect(edited.skill_description).toBe(editedDescription);
    expect(edited.utterances.some(saved => saved.utterance_text === revisedUtterance)).toBe(true);
    expect(edited.utterances.some(saved => saved.utterance_text === utterances[0])).toBe(false);
    if (coOwnerEmail) {
      expect(edited.owners?.some(owner => owner.email.toLowerCase() === coOwnerEmail)).toBe(true);
    }

    const staged = await page.request.put(`/api/studio/skills/${skillId}`, { data: { status: 'staging' } });
    expect(staged.ok(), `Could not stage ${skillName}: HTTP ${staged.status()}`).toBe(true);
    try {
      await page.goto('/');
      const myStatus = page.getByRole('region', { name: 'My status' });
      await expect(myStatus.getByRole('link', {
        name: `View staging coworker skills: ${(before.coworkerSkills.statuses.Staging ?? 0) + 1}`,
      })).toBeVisible();
      await expect(myStatus.getByRole('link', {
        name: `View draft coworker skills: ${before.coworkerSkills.statuses.Draft ?? 0}`,
      })).toBeVisible();
      await myStatus.getByRole('link', {
        name: `View staging coworker skills: ${(before.coworkerSkills.statuses.Staging ?? 0) + 1}`,
      }).click();
      await expect(page).toHaveURL(/dashboardStatus=staging$/);
      await expect(page.getByRole('link', { name: skillName })).toBeVisible();
    } finally {
      const restored = await page.request.put(`/api/studio/skills/${skillId}`, { data: { status: 'draft' } });
      expect(restored.ok(), `Could not restore ${skillName} to draft: HTTP ${restored.status()}`).toBe(true);
    }
    await page.goto('/');
    await expect(page.getByRole('region', { name: 'My status' }).getByRole('link', {
      name: `View draft coworker skills: ${(before.coworkerSkills.statuses.Draft ?? 0) + 1}`,
    })).toBeVisible();
  }
});
