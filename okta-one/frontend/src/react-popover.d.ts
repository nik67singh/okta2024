// Module augmentation — adds the Popover API `popover` attribute to React's
// HTML element types. Requires an import to be treated as augmentation rather
// than a new ambient module declaration.
import 'react';

declare module 'react' {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface HTMLAttributes<T> {
    popover?: 'auto' | 'manual' | 'hint' | '' | undefined;
  }
}
