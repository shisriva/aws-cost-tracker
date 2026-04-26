# IAM setup

Two layouts are supported. Pick one based on how AWS is organised in your
production line.

## Single account

1. Create an IAM role (or user) with the policy in
   [policy-readonly.json](policy-readonly.json).
2. Configure local credentials (SSO profile, env vars, or an EC2 instance
   profile) that can assume / use that identity.
3. In `config.yaml`, leave the default account entry as-is:

   ```yaml
   accounts:
     - name: default
       profile: null
       role_arn: null
   ```

## AWS Organizations (multi-account)

1. In each member account, create the role
   `AwsCostTrackerReadOnly` with:
   - Permissions: [policy-readonly.json](policy-readonly.json).
   - Trust policy: [trust-policy.json](trust-policy.json) (replace
     `TOOLING_ACCOUNT_ID` and `REPLACE_WITH_RANDOM_EXTERNAL_ID`).
2. In your tooling account, give the runtime identity (CI role, your user)
   permission to call `sts:AssumeRole` on every member role ARN.
3. List the accounts in `config.yaml`:

   ```yaml
   accounts:
     - name: payer
       role_arn: arn:aws:iam::111122223333:role/AwsCostTrackerReadOnly
       external_id: REPLACE_WITH_RANDOM_EXTERNAL_ID
     - name: prod
       role_arn: arn:aws:iam::444455556666:role/AwsCostTrackerReadOnly
       external_id: REPLACE_WITH_RANDOM_EXTERNAL_ID
   ```

### CUR aggregation location

Enable a Cost and Usage Report on the **management (payer) account** so all
member account line items roll up to a single S3 bucket. The tool's `cur`
section then points at that bucket once Phase 2 ingest is wired:

```yaml
cur:
  enabled: true
  s3_bucket: my-org-cur-bucket
  s3_prefix: cur/daily-parquet
  report_name: org-daily
  athena_database: cur_db
  athena_workgroup: primary
```

For Cost Explorer on the management account, `LINKED_ACCOUNT` grouping
already returns per-member-account spend without listing each account in
`accounts`; per-account `accounts:` entries are only needed for **resource
inventory** (EC2/S3/tags).
