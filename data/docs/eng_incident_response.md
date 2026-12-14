# Production Incident Response Runbook

## Severity Levels
| Severity | Definition | Initial Response SLA |
| --- | --- | --- |
| SEV-1 | Complete production outage or data loss risk | 15 minutes |
| SEV-2 | Major feature degradation affecting >20% users | 30 minutes |
| SEV-3 | Minor bug with documented workaround | 4 business hours |

## Postmortem Policy
Every SEV-1 and SEV-2 incident requires a blameless postmortem published within 48 hours of resolution.
