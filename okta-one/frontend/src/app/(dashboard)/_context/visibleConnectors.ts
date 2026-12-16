export type ListedConnector = Extract<Connector, 'servicenow' | 'workday'>;

export const LISTED_CONNECTOR_IDS: ListedConnector[] = [
  'servicenow',
  'workday',
];

/**
 * Listed connectors worth showing: ones the backend returned an
 * interaction_uri for (so they can be linked), plus any already connected.
 * A connector not yet onboarded in an environment is hidden entirely.
 */
export function getVisibleConnectorIds(
  connectors: Partial<ConnectorMap>,
  interactionUris: Partial<MeResponse['interaction_uris']>
): ListedConnector[] {
  return LISTED_CONNECTOR_IDS.filter(
    (id) => !!interactionUris[id] || !!connectors[id]?.connected
  );
}
