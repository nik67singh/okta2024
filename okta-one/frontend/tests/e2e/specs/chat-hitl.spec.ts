import { expect, test } from '../support/fixtures';
import { chooseOption, openApp, sendMessage } from '../support/chat';

async function waitForEditableHitlReady(
  page: Parameters<typeof openApp>[0]
): Promise<void> {
  await expect(
    page.getByRole('heading', { name: 'A few more details' })
  ).toBeVisible();
  await expect(page.getByRole('button', { name: 'Continue' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Continue' })).toBeEnabled();
}

async function waitForApprovalHitlReady(
  page: Parameters<typeof openApp>[0]
): Promise<void> {
  await expect(
    page.getByRole('heading', { name: 'Create Hardware Incident' })
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Submit', exact: true })
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Submit', exact: true })
  ).toBeEnabled();
  await expect(
    page.getByRole('button', { name: 'Cancel', exact: true })
  ).toBeVisible();
}

test.describe.serial('mock chat HITL', () => {
  test('editable HITL query validates, submits summary, and resumes mock response', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'I need to deploy to a new environment');
    await waitForEditableHitlReady(page);

    await page.getByRole('button', { name: 'Continue' }).click();
    await expect(
      page.getByText('This field is required').first()
    ).toBeVisible();

    await page.getByLabel('Which environment?').fill('prod');
    await chooseOption(page, 'Which region?', 'US East');
    await page.getByRole('button', { name: 'Continue' }).click();

    await expect(
      page.getByText('Submitted summary', { exact: true }).first()
    ).toBeVisible();
    await expect(
      page.getByText(/Which environment\?:\*\* prod|prod/).first()
    ).toBeVisible();
    await expect(
      page.getByText(/Thanks .+using|Thanks for connecting!/i)
    ).toBeVisible();
  });

  test('editable HITL cancel path removes the form and resumes chat', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'I need to deploy to a new environment');
    await waitForEditableHitlReady(page);
    await page.getByRole('button', { name: 'Cancel' }).click();

    await expect(
      page.getByText(/Thanks .+using "cancel"|Thanks for connecting!/i)
    ).toBeVisible();
  });

  test('approval HITL supports approve and reject resume flows', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'My laptop screen is broken');
    await waitForApprovalHitlReady(page);

    await page.getByRole('button', { name: 'Submit', exact: true }).click();
    await expect(page.getByText(/Thanks for connecting!/i)).toBeVisible();

    await page.getByText('New Chat', { exact: true }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(
      page.getByRole('button', { name: 'Submit', exact: true })
    ).toHaveCount(0);
    await sendMessage(page, 'My laptop screen is broken');
    await waitForApprovalHitlReady(page);
    await page.getByRole('button', { name: 'Cancel', exact: true }).click();
    await expect(page.getByText(/Thanks for connecting!/i)).toBeVisible();
  });

  test('legacy historical HITL hides submit and cancel buttons', async ({
    sharedPage: page,
  }) => {
    await openApp(page);
    await sendMessage(page, 'My laptop screen is broken');
    await waitForApprovalHitlReady(page);
    await page.getByRole('button', { name: 'Submit', exact: true }).click();
    await expect(page.getByText(/Thanks for connecting!/i)).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Submit', exact: true })
    ).toHaveCount(0);
    await expect(
      page.getByRole('button', { name: 'Cancel', exact: true })
    ).toHaveCount(0);
  });

  test('all supported HITL form field types render from one mock scenario', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'I need to request equipment for a new hire');

    await expect(
      page.getByRole('heading', { name: 'Equipment request' })
    ).toBeVisible();
    await expect(page.getByText('Heads up')).toBeVisible();
    await expect(
      page.getByText('Standard equipment ships within 3 business days.')
    ).toBeVisible();
    await expect(page.getByLabel('Requested for')).toBeVisible();
    await expect(page.getByLabel('Equipment type')).toBeVisible();
    await expect(page.getByLabel('Business justification')).toBeVisible();
    await expect(page.getByLabel('Accessories needed')).toBeVisible();
    await expect(page.getByLabel('Is this urgent?')).toBeVisible();
    await expect(
      page.getByLabel('I confirm this request follows the equipment policy')
    ).toBeVisible();
    await expect(page.getByLabel('Needed by')).toBeVisible();
    await expect(
      page.getByText('Attach manager approval (optional)')
    ).toBeVisible();
    await expect(page.getByLabel('Additional notes')).toBeVisible();
  });

  test('lookup and multi_select submit option values in form_values', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'Please run value mapping check');
    await expect(
      page.getByRole('heading', { name: 'Value mapping check' })
    ).toBeVisible();

    let resumePayload: {
      form_values?: Record<string, string>;
    } | null = null;

    page.on('request', (request) => {
      if (
        request.method() !== 'POST' ||
        !request.url().includes('/api/langgraph/threads/') ||
        !request.url().includes('/runs/stream')
      ) {
        return;
      }
      try {
        const payload = request.postDataJSON() as {
          form_values?: Record<string, string>;
        };
        if (payload.form_values) {
          resumePayload = payload;
        }
      } catch {
        // Ignore non-JSON requests.
      }
    });

    await chooseOption(page, 'Requested for', 'Mock User');
    await chooseOption(page, 'Accessories needed', 'Docking station');

    await page.getByRole('button', { name: 'Continue' }).click();

    await expect
      .poll(() => resumePayload?.form_values?.requested_for ?? null)
      .toBe('mock-user');
    await expect
      .poll(() => resumePayload?.form_values?.accessories ?? null)
      .toBe('dock');
  });
});
