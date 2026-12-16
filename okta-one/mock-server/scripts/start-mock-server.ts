import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { SCENARIOS, type MockScenario } from '../frontend-mock-lib/chat/scenarios.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, '..');

function toRuntimeScenario(scenario: MockScenario) {
  return {
    triggers: scenario.triggers,
    type: scenario.interrupt.type,
    title: scenario.interrupt.title ?? scenario.interrupt.form?.title ?? '',
    description: scenario.interrupt.summary ?? scenario.interrupt.prompt,
    form: scenario.interrupt.form
      ? {
          title: scenario.interrupt.form.title,
          description: scenario.interrupt.form.description,
          fields: scenario.interrupt.form.fields,
          actions: scenario.interrupt.form.actions?.map(
            (action) => ({
              label: action.label,
              action: action.action,
              variant: action.variant,
            })
          ),
        }
      : null,
  };
}

async function syncScenariosToDist(): Promise<void> {
  const distDataDir = path.join(rootDir, "dist", "data");
  const distScenariosFile = path.join(distDataDir, "scenarios.js");
  const runtimeScenarios = SCENARIOS.map(toRuntimeScenario);

  const content = `"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.hitlScenarios = void 0;
exports.findHitlScenario = findHitlScenario;
exports.hitlScenarios = ${JSON.stringify(runtimeScenarios, null, 2)};
function findHitlScenario(message) {
  const lowerMessage = message.toLowerCase();
  return exports.hitlScenarios.find((scenario) =>
    scenario.triggers.some((trigger) => lowerMessage.includes(trigger))
  );
}
//# sourceMappingURL=scenarios.js.map
`;

  await mkdir(distDataDir, { recursive: true });
  await writeFile(distScenariosFile, content, "utf8");
  console.log(
    "[mock-server] synced dist/data/scenarios.js from frontend-mock-lib source",
  );
}

async function main(): Promise<void> {
  await syncScenariosToDist();
  await import(pathToFileURL(path.join(rootDir, "dist", "main.js")).href);
}

main().catch((error) => {
  console.error("[mock-server] failed to start from source:", error);
  process.exit(1);
});
