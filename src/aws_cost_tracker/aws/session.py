"""boto3 session helpers with optional cross-account assume-role."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import boto3
from botocore.config import Config as BotoConfig

from ..config import AccountConfig

log = logging.getLogger(__name__)

_BOTO_CONFIG = BotoConfig(
    retries={"max_attempts": 8, "mode": "standard"},
    user_agent_extra="aws-cost-tracker/0.1",
)


@dataclass
class AccountSession:
    """A boto3 session bound to a single account, plus its discovered id/name."""

    name: str
    session: boto3.session.Session
    account_id: str

    def client(self, service: str, region_name: str | None = None):
        return self.session.client(
            service, region_name=region_name, config=_BOTO_CONFIG
        )


def _base_session(profile: str | None) -> boto3.session.Session:
    return boto3.session.Session(profile_name=profile) if profile else boto3.session.Session()


def build_account_session(account: AccountConfig) -> AccountSession:
    """Resolve credentials for an account, assuming a role when configured."""
    session = _base_session(account.profile)

    if account.role_arn:
        sts = session.client("sts", config=_BOTO_CONFIG)
        params = {
            "RoleArn": account.role_arn,
            "RoleSessionName": f"aws-cost-tracker-{account.name}",
        }
        if account.external_id:
            params["ExternalId"] = account.external_id
        creds = sts.assume_role(**params)["Credentials"]
        session = boto3.session.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
            region_name=session.region_name,
        )

    sts = session.client("sts", config=_BOTO_CONFIG)
    account_id = sts.get_caller_identity()["Account"]
    log.debug("Resolved account %s -> %s", account.name, account_id)
    return AccountSession(name=account.name, session=session, account_id=account_id)
