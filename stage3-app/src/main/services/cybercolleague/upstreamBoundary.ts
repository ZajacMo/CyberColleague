/**
 * Explicit boundary between CyberColleague product modules and inherited
 * Cherry Studio upstream services.
 */

export const FORBIDDEN_UPSTREAM_MODULES = [
  'CherryInOauthService',
  '@cherrystudio/analytics-client',
  'services/nutstore',
  'services/lanTransfer',
  'OvmsManager',
  'services/channels/adapters',
  'services/cherryclaw'
] as const

/**
 * Upstream Cherry Studio telemetry stays disabled unless a developer
 * explicitly opts in via environment variable.
 */
export function isUpstreamTelemetryAllowed(): boolean {
  return process.env.CYBERCOLLEAGUE_ENABLE_UPSTREAM_TELEMETRY === '1'
}
