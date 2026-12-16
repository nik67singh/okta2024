import {
  hitlCardCaption,
  HITL_TYPE,
  isInputForm,
  isReviewForm,
} from './HitlFormCard.utils';

describe('HitlFormCard.utils', () => {
  it('returns true for review form type with form', () => {
    const hitl = {
      type: HITL_TYPE.toolApproval,
      form: {
        title: 'Approval',
        fields: [],
      },
    };

    expect(isReviewForm(hitl)).toBe(true);
    expect(isInputForm(hitl)).toBe(false);
  });

  it('returns true for input form type with form', () => {
    const hitl = {
      type: HITL_TYPE.askUser,
      form: {
        title: 'Input',
        fields: [],
      },
    };

    expect(isInputForm(hitl)).toBe(true);
    expect(isReviewForm(hitl)).toBe(false);
  });

  it('returns false when form is missing', () => {
    const hitl = {
      type: HITL_TYPE.toolApproval,
      form: null,
    };

    expect(isReviewForm(hitl)).toBe(false);
    expect(isInputForm(hitl)).toBe(false);
  });

  it('returns caption from form.caption', () => {
    expect(
      hitlCardCaption({
        caption: 'Review the details above, then Continue or Cancel.',
      })
    ).toBe('Review the details above, then Continue or Cancel.');
  });

  it('returns trimmed caption from form.caption', () => {
    expect(
      hitlCardCaption({
        caption: '  Review the details above, then Continue or Cancel.  ',
      })
    ).toBe('Review the details above, then Continue or Cancel.');
  });

  it('returns undefined when caption is missing', () => {
    expect(hitlCardCaption({})).toBeUndefined();
  });
});
