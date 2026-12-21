# Security Policy

## Local-First Privacy Guarantees

CyberColleague observes shared displays, microphone audio, and workspace files **only when explicitly started by the user**:

1. **No Camera Access**: Camera permissions are never requested or used.
2. **Local Runtime Storage**: Screen captures, voice chunks, task state, and API credentials (`runtime.env`) are stored locally on your machine with owner-only file permissions (`0600` / `0700` where supported) and are excluded from Git.
3. **Upstream Telemetry Disabled**: Inherited upstream analytics/telemetry is disabled by default (`upstreamBoundary.ts`).
4. **Hard Tool Execution Boundary**: Consequential tool calls—including recursive deletions, `git push`, deployments, outbound HTTP mutations, global package installs, and writes outside the isolated task workspace or targeting credential files—are intercepted prior to execution by `executionBoundaryGuard.ts` and require explicit user approval.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.2.x` | Yes |
| `< 0.2.0` | No |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities (such as execution boundary bypasses, IPC privilege escalation, or credential leaks) in public GitHub Issues.

Instead, report them privately via [GitHub Private Vulnerability Reporting](https://github.com/ZajacMo/CyberColleague/security/advisories/new) on this repository, including:
- Affected OS and CyberColleague version/commit
- Minimal reproduction steps or proof-of-concept
- Expected vs. actual security boundary behavior

We aim to acknowledge reports within 72 hours and coordinate a fix before public disclosure.
