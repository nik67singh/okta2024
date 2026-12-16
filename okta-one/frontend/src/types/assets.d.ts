// Ambient declarations for static asset imports.
//
// These mirror what `next/image-types/global` provides via the auto-generated
// `next-env.d.ts`. We declare them explicitly because `next-env.d.ts` is
// gitignored and only created by `next dev`/`next build`, which does not run
// before `tsc --noEmit` in CI.

declare module '*.svg' {
  // Use `any` to mirror `next/image-types/global` and avoid conflicts with
  // `@svgr/webpack` or `babel-plugin-inline-react-svg`.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const content: any;
  export default content;
}

declare module '*.png' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.jpg' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.jpeg' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.gif' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.webp' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.avif' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.ico' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}

declare module '*.bmp' {
  const content: import('next/dist/shared/lib/get-img-props').StaticImageData;
  export default content;
}
