// Odyssey's Field renders the label, Optional marker, hint, and error exactly as
// its own inputs do, but it is only exported from the package's `__internal`
// entry. Shared controls that need a custom input (a text box beside buttons, or
// an autocomplete with checkbox rows) import it from here, so an Odyssey upgrade
// that moves it has one place to change.
// TODO: switch to a public export if Odyssey publishes Field.
export { Field as OdysseyField } from "@okta/odyssey-react-mui/__internal";
