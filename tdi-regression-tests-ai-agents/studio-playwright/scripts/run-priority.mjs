import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const args = process.argv.slice(2);
const hasPriority = Boolean(args[0] && !args[0].startsWith('-'));
const priority = hasPriority ? args[0].toLowerCase() : 'all';
const forwardedArgs = hasPriority ? args.slice(1) : args;

if (!['all', 'p0', 'p1', 'p2'].includes(priority)) {
  console.error('Usage: npm run test:priority -- [all|p0|p1|p2] [Playwright options]');
  process.exit(2);
}
if (priority !== 'all' && forwardedArgs.some(arg => arg === '--grep' || arg.startsWith('--grep='))) {
  console.error('Priority already sets --grep; remove the additional --grep option.');
  process.exit(2);
}

const projectDir = fileURLToPath(new URL('..', import.meta.url));
const playwrightCli = require.resolve('@playwright/test/cli');
const filter = priority === 'all' ? [] : ['--grep', `@${priority}\\b`];
const result = spawnSync(process.execPath, [playwrightCli, 'test', ...filter, ...forwardedArgs], {
  cwd: projectDir,
  stdio: 'inherit',
});

if (result.error) {
  console.error(result.error.message);
  process.exit(1);
}
process.exit(result.status ?? 1);
