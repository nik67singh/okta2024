import { render } from '@testing-library/react';
import { Response } from './Response';

describe('Response', () => {
  it('should match snapshot', () => {
    const { asFragment } = render(
      <Response>It is sunny and 72°F today.</Response>
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('should render markdown table as single block', () => {
    const tableContent = `| Name | Age |
|------|-----|
| Alice | 30 |
| Bob | 25 |`;

    const { asFragment, container } = render(
      <Response>{tableContent}</Response>
    );
    expect(asFragment()).toMatchSnapshot();

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(1);
    expect(blocks[0].textContent).toContain('Name');
    expect(blocks[0].textContent).toContain('Bob');
  });

  it('should render table with adjacent text as separate blocks', () => {
    const content = `Here is the data:

| Field | Value |
|-------|-------|
| **Name** | John |
| **Email** | john@example.com |

Let me know if you need more info.`;

    const { asFragment, container } = render(<Response>{content}</Response>);
    expect(asFragment()).toMatchSnapshot();

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(3);
    expect(blocks[0].textContent).toContain('Here is the data:');
    expect(blocks[2].textContent).toContain('Let me know');
  });

  it('should keep table rows together when splitting blocks', () => {
    const content = `Summary:

| A | B |
|---|---|
| 1 | 2 |
| 3 | 4 |

Done.`;

    const { container } = render(<Response>{content}</Response>);

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(3);

    const tableBlock = blocks[1].textContent;
    expect(tableBlock).toContain('A');
    expect(tableBlock).toContain('1');
    expect(tableBlock).toContain('3');
  });

  it('should render code blocks as single block', () => {
    const content = `Here is some code:

\`\`\`javascript
function hello() {
  console.log('Hello');
}
\`\`\`

That's it.`;

    const { container } = render(<Response>{content}</Response>);

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(3);
    expect(blocks[0].textContent).toContain('Here is some code:');
    expect(blocks[1].textContent).toContain('function hello()');
    expect(blocks[2].textContent).toContain("That's it.");
  });

  it('should render content with headings', () => {
    const content = `# Main Title

Some content here.`;

    const { container } = render(<Response>{content}</Response>);

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks.length).toBeGreaterThanOrEqual(1);
    expect(container.textContent).toContain('Main Title');
    expect(container.textContent).toContain('Some content here.');
  });

  it('should render content with inline formatting', () => {
    const content = 'This is **bold** and *italic* text with `code`.';

    const { container } = render(<Response>{content}</Response>);

    expect(container.textContent).toContain('bold');
    expect(container.textContent).toContain('italic');
    expect(container.textContent).toContain('code');
  });

  it('should render content with links', () => {
    const content = 'Check out [example](https://example.com) for info.';

    const { container } = render(<Response>{content}</Response>);

    expect(container.textContent).toContain('example');
  });

  it('should render content with lists', () => {
    const content = `Items:

- First
- Second
- Third`;

    const { container } = render(<Response>{content}</Response>);

    expect(container.textContent).toContain('First');
    expect(container.textContent).toContain('Second');
    expect(container.textContent).toContain('Third');
  });

  // Mirrors the reported FastPass response, including nested bullets.
  it('keeps ordered list items together across blank lines', () => {
    const content = `To get started:

1. Install Okta Verify:
   - iOS/Android: Download from the App Store or Google Play
   - Windows: Install via Software Center

2. Add your Okta account in Okta Verify

3. Enable FastPass during account setup

Platform-specific notes:`;

    const { container } = render(<Response>{content}</Response>);

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(3);
    expect(blocks[1].textContent).toContain('1. Install Okta Verify:');
    expect(blocks[1].textContent).toContain('2. Add your Okta account');
    expect(blocks[1].textContent).toContain('3. Enable FastPass');
  });

  // Keep this list aligned with the markers accepted by listItemPattern.
  it.each([
    ['unordered dash lists', '- First item', '- Second item'],
    ['unordered asterisk lists', '* First item', '* Second item'],
    ['unordered plus lists', '+ First item', '+ Second item'],
    ['parenthesized ordered lists', '1) First item', '2) Second item'],
  ])('keeps %s together across blank lines', (_, firstItem, secondItem) => {
    const content = `Before the list:

${firstItem}

${secondItem}

After the list.`;

    const { container } = render(<Response>{content}</Response>);

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(3);
    expect(blocks[1].textContent).toContain(firstItem);
    expect(blocks[1].textContent).toContain(secondItem);
  });

  // Blank lines between regular paragraphs must continue to create blocks.
  it('keeps non-list content in separate blocks', () => {
    const content = `First paragraph.

Second paragraph.

Third paragraph.`;

    const { container } = render(<Response>{content}</Response>);

    const blocks = container.querySelectorAll('[data-testid="markdown"]');
    expect(blocks).toHaveLength(3);
    expect(blocks[0]).toHaveTextContent('First paragraph.');
    expect(blocks[1]).toHaveTextContent('Second paragraph.');
    expect(blocks[2]).toHaveTextContent('Third paragraph.');
  });

  it('should render content with blockquotes', () => {
    const content = `> This is a quote`;

    const { container } = render(<Response>{content}</Response>);

    expect(container.textContent).toContain('This is a quote');
  });
});
