// Resolves the shared conversation library the way Studio's production build does.
//
// The library lives at <repo>/npm_libs/conversation, so Node finds its bare imports (react, Odyssey,
// MUI) in the repository root's node_modules: React 18 and an older Odyssey. Studio's build instead
// vendors the library under Studio/ (cicd/ci.yaml `stageLibs`), where those imports resolve to
// Studio's own React 19 and Odyssey. A test that renders the real library next to Studio's React
// needs the second behaviour, or two copies of React meet and hooks fail.
//
// Only bare imports made from library files are redirected. Relative imports, and every import made
// from Studio's own files, resolve exactly as before.
const path = require("path");

const LIBRARY_DIR = `${path.sep}npm_libs${path.sep}`;
const STUDIO_WEB_DIR = __dirname;

module.exports = (request, options) => {
  const isBare = !request.startsWith(".") && !path.isAbsolute(request);
  if (isBare && options.basedir.includes(LIBRARY_DIR)) {
    return options.defaultResolver(request, {
      ...options,
      basedir: STUDIO_WEB_DIR,
    });
  }
  return options.defaultResolver(request, options);
};
