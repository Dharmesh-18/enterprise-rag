# API Authentication and Key Rotation Standard

## Token Lifetimes
Access JWTs expire after 15 minutes. Refresh tokens expire after 7 days and use single-use rotation stored in Redis.

## Secret Rotation
All production database credentials and third-party API keys must be rotated every 90 days via AWS Secrets Manager.
