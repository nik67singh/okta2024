import type {
  HitlApproval,
  HitlForm,
  HitlFormAction,
  HitlFormField,
} from '../../../../types';

export const DISPLAY_ONLY_TYPES = new Set(['info_banner', 'markdown']);

export const HITL_TYPE = {
  toolApproval: 'tool_approval',
  askUser: 'ask_user',
} as const;

export const REVIEW_FORM_TYPES: ReadonlySet<string> = new Set([
  HITL_TYPE.toolApproval,
]);

export const INPUT_FORM_TYPES: ReadonlySet<string> = new Set([
  HITL_TYPE.askUser,
]);

export function actionKind(action: HitlFormAction): string {
  return (
    action.action ??
    action.value ??
    action.id ??
    action.label
  ).toLowerCase();
}

export function isDisplayOnlyField(field: HitlFormField): boolean {
  return DISPLAY_ONLY_TYPES.has(field.component_type);
}

export function hitlCardCaption(
  form: Pick<HitlForm, 'caption'>
): string | undefined {
  const trimmedCaption = form.caption?.trim();
  return trimmedCaption || undefined;
}

export function isReviewForm(
  hitl: Pick<HitlApproval, 'form' | 'type'>
): boolean {
  return Boolean(hitl.form) && REVIEW_FORM_TYPES.has(hitl.type);
}

export function isInputForm(
  hitl: Pick<HitlApproval, 'form' | 'type'>
): boolean {
  return Boolean(hitl.form) && INPUT_FORM_TYPES.has(hitl.type);
}
