import { Deployment } from "@/types/deployment";

/**
 * Loads deployments from NEXT_PUBLIC_DEPLOYMENTS JSON, or builds them
 * from individual env vars (NEXT_PUBLIC_OKTA_ONE_DEPLOYMENT_URL, etc.).
 */
export function getDeployments(): Deployment[] {
  const deployments: Deployment[] = JSON.parse(
    process.env.NEXT_PUBLIC_DEPLOYMENTS || "[]",
  );

  if (deployments.length > 0) {
    let defaultExists = false;
    for (const deployment of deployments) {
      if (deployment.isDefault && !defaultExists) {
        if (!deployment.defaultGraphId) {
          throw new Error("Default deployment must have a default graph ID");
        }
        defaultExists = true;
      } else if (deployment.isDefault && defaultExists) {
        throw new Error("Multiple default deployments found");
      }
    }
    if (!defaultExists) {
      throw new Error("No default deployment found");
    }
    return deployments;
  }

  const result: Deployment[] = [];

  const oktaOneUrl = process.env.NEXT_PUBLIC_OKTA_ONE_DEPLOYMENT_URL;
  if (oktaOneUrl) {
    result.push({
      id: "okta-one",
      deploymentUrl: oktaOneUrl,
      tenantId: "936d66dd-2960-4a6f-8ea0-87cc9ad6622f",
      name: "Okta One",
      isDefault: true,
      defaultGraphId: "okta-one-orchestrator",
    });
  }

  const legacyUrl = process.env.NEXT_PUBLIC_LEGACY_DEPLOYMENT_URL;
  if (legacyUrl) {
    result.push({
      id: "legacy-agent",
      deploymentUrl: legacyUrl,
      tenantId: "legacy",
      name: "Legacy Agent",
      isDefault: result.length === 0,
      defaultGraphId: "react_agent",
    });
  }

  if (result.length === 0) {
    result.push({
      id: "okta-one",
      deploymentUrl:
        "http://ad48b0b4dedce433bab0acc792c52384-fe1a880b5b6ae70d.elb.us-west-2.amazonaws.com/lgp/okta-one-orchestrator-650c47645a3051eaa50452e58a61d18f",
      tenantId: "936d66dd-2960-4a6f-8ea0-87cc9ad6622f",
      name: "Okta One (fallback)",
      isDefault: true,
      defaultGraphId: "okta-one-orchestrator",
    });
  }

  return result;
}
