import { render, screen } from '@testing-library/react';
import { MarkdownRenderer } from './MarkdownRenderer';

describe('MarkdownRenderer', () => {
  it('should render content with data-testid', () => {
    render(<MarkdownRenderer>Test content</MarkdownRenderer>);
    expect(screen.getByTestId('markdown')).toBeTruthy();
  });

  it('should render text content', () => {
    const { container } = render(
      <MarkdownRenderer>Hello world</MarkdownRenderer>
    );
    expect(container.textContent).toContain('Hello world');
  });

  it('should render heading syntax', () => {
    const { container } = render(
      <MarkdownRenderer># Main Title</MarkdownRenderer>
    );
    expect(container.textContent).toContain('# Main Title');
  });

  it('should render paragraph text', () => {
    const { container } = render(
      <MarkdownRenderer>This is a paragraph.</MarkdownRenderer>
    );
    expect(container.textContent).toContain('This is a paragraph.');
  });

  it('should render link syntax', () => {
    const { container } = render(
      <MarkdownRenderer>[Click here](https://example.com)</MarkdownRenderer>
    );
    expect(container.textContent).toContain(
      '[Click here](https://example.com)'
    );
  });

  it('should render inline code syntax', () => {
    const { container } = render(
      <MarkdownRenderer>Use the `console.log` function.</MarkdownRenderer>
    );
    expect(container.textContent).toContain('`console.log`');
  });

  it('should render code block syntax', () => {
    const content = `\`\`\`javascript
const x = 1;
\`\`\``;
    const { container } = render(
      <MarkdownRenderer>{content}</MarkdownRenderer>
    );
    expect(container.textContent).toContain('const x = 1;');
  });

  it('should render table syntax', () => {
    const content = `| Name | Age |
|------|-----|
| Alice | 30 |`;
    const { container } = render(
      <MarkdownRenderer>{content}</MarkdownRenderer>
    );
    expect(container.textContent).toContain('| Name | Age |');
    expect(container.textContent).toContain('| Alice | 30 |');
  });

  it('should render list syntax', () => {
    const content = `- Item 1
- Item 2
- Item 3`;
    const { container } = render(
      <MarkdownRenderer>{content}</MarkdownRenderer>
    );
    expect(container.textContent).toContain('- Item 1');
    expect(container.textContent).toContain('- Item 2');
    expect(container.textContent).toContain('- Item 3');
  });

  it('should render blockquote syntax', () => {
    const { container } = render(
      <MarkdownRenderer>{`> This is a quote`}</MarkdownRenderer>
    );
    expect(container.textContent).toContain('> This is a quote');
  });

  it('should render bold syntax', () => {
    const { container } = render(
      <MarkdownRenderer>This is **bold** text.</MarkdownRenderer>
    );
    expect(container.textContent).toContain('**bold**');
  });

  it('should render italic syntax', () => {
    const { container } = render(
      <MarkdownRenderer>This is *italic* text.</MarkdownRenderer>
    );
    expect(container.textContent).toContain('*italic*');
  });

  it('should render horizontal rule syntax', () => {
    const content = `Above

---

Below`;
    const { container } = render(
      <MarkdownRenderer>{content}</MarkdownRenderer>
    );
    expect(container.textContent).toContain('---');
  });

  it('should render complex mixed content', () => {
    const content = `# Title

This is a paragraph with **bold** and *italic* text.

## Code Example

\`\`\`javascript
const greeting = "Hello";
\`\`\`

### Table

| Header 1 | Header 2 |
|----------|----------|
| Cell 1   | Cell 2   |

> A quote

- List item 1
- List item 2`;

    const { container } = render(
      <MarkdownRenderer>{content}</MarkdownRenderer>
    );

    expect(container.textContent).toContain('# Title');
    expect(container.textContent).toContain('**bold**');
    expect(container.textContent).toContain('*italic*');
    expect(container.textContent).toContain('const greeting');
    expect(container.textContent).toContain('| Header 1 | Header 2 |');
    expect(container.textContent).toContain('> A quote');
    expect(container.textContent).toContain('- List item 1');
  });

  describe('link preprocessing', () => {
    it('should convert Slack-style links with labels to markdown links', () => {
      const content =
        'Check out <https://example.com|Example Site> for more info.';
      const { container } = render(
        <MarkdownRenderer>{content}</MarkdownRenderer>
      );
      expect(container.textContent).toContain(
        '[Example Site](https://example.com)'
      );
    });

    it('should convert angle-bracket autolinks to markdown links', () => {
      const content = 'Visit <https://example.com> for details.';
      const { container } = render(
        <MarkdownRenderer>{content}</MarkdownRenderer>
      );
      expect(container.textContent).toContain(
        '[https://example.com](https://example.com)'
      );
    });

    it('should handle multiple links in the same content', () => {
      const content =
        'See <https://a.com|Link A> and <https://b.com> for info.';
      const { container } = render(
        <MarkdownRenderer>{content}</MarkdownRenderer>
      );
      expect(container.textContent).toContain('[Link A](https://a.com)');
      expect(container.textContent).toContain('[https://b.com](https://b.com)');
    });

    it('should handle http links as well as https', () => {
      const content = 'Legacy link: <http://old-site.com|Old Site>';
      const { container } = render(
        <MarkdownRenderer>{content}</MarkdownRenderer>
      );
      expect(container.textContent).toContain(
        '[Old Site](http://old-site.com)'
      );
    });

    it('should handle complex URLs with query params', () => {
      const content =
        'Open a <https://okta.service-now.com/lighthouse?id=sc_cat_item&sys_id=123|Lighthouse> ticket.';
      const { container } = render(
        <MarkdownRenderer>{content}</MarkdownRenderer>
      );
      expect(container.textContent).toContain(
        '[Lighthouse](https://okta.service-now.com/lighthouse?id=sc_cat_item&sys_id=123)'
      );
    });

    it('does not render unsafe javascript links as anchors', () => {
      const content = '[click me](javascript:alert(1))';
      const { container } = render(
        <MarkdownRenderer>{content}</MarkdownRenderer>
      );
      expect(container.querySelector('a[href^="javascript:"]')).toBeNull();
    });
  });
});
