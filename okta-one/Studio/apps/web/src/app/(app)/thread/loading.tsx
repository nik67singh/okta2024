export default function Loading() {
  // PlayWithAgents owns the reviewer loading UI. Rendering another shimmer at
  // the route boundary causes a visible animation restart during hydration.
  return null;
}
