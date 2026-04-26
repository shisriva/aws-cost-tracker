"""Resource inventory clients (EC2, S3, Resource Groups Tagging API)."""

from __future__ import annotations

import logging
from collections.abc import Iterator

from botocore.exceptions import ClientError

from .session import AccountSession

log = logging.getLogger(__name__)


def list_ec2_instances(account: AccountSession, region: str) -> Iterator[dict]:
    client = account.client("ec2", region_name=region)
    paginator = client.get_paginator("describe_instances")
    for page in paginator.paginate():
        for reservation in page.get("Reservations", []):
            for instance in reservation.get("Instances", []):
                tags = {t["Key"]: t["Value"] for t in instance.get("Tags", [])}
                arn = (
                    f"arn:aws:ec2:{region}:{account.account_id}:instance/"
                    f"{instance['InstanceId']}"
                )
                yield {
                    "provider": "aws",
                    "account_id": account.account_id,
                    "region": region,
                    "resource_type": "ec2.instance",
                    "resource_id": instance["InstanceId"],
                    "resource_arn": arn,
                    "name": tags.get("Name"),
                    "state": instance.get("State", {}).get("Name"),
                    "tags": tags,
                    "attributes": {
                        "instance_type": instance.get("InstanceType"),
                        "launch_time": str(instance.get("LaunchTime")),
                        "vpc_id": instance.get("VpcId"),
                    },
                }


def list_s3_buckets(account: AccountSession) -> Iterator[dict]:
    client = account.client("s3")
    resp = client.list_buckets()
    for b in resp.get("Buckets", []):
        name = b["Name"]
        region = _bucket_region(client, name)
        tags = _bucket_tags(account, name, region)
        arn = f"arn:aws:s3:::{name}"
        yield {
            "provider": "aws",
            "account_id": account.account_id,
            "region": region,
            "resource_type": "s3.bucket",
            "resource_id": name,
            "resource_arn": arn,
            "name": name,
            "state": None,
            "tags": tags,
            "attributes": {"creation_date": str(b.get("CreationDate"))},
        }


def _bucket_region(client, bucket: str) -> str | None:
    try:
        resp = client.get_bucket_location(Bucket=bucket)
        # us-east-1 returns None historically.
        return resp.get("LocationConstraint") or "us-east-1"
    except ClientError as e:
        log.debug("get_bucket_location failed for %s: %s", bucket, e)
        return None


def _bucket_tags(account: AccountSession, bucket: str, region: str | None) -> dict:
    region = region or "us-east-1"
    client = account.client("s3", region_name=region)
    try:
        resp = client.get_bucket_tagging(Bucket=bucket)
        return {t["Key"]: t["Value"] for t in resp.get("TagSet", [])}
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "NoSuchTagSet":
            return {}
        log.debug("get_bucket_tagging failed for %s: %s", bucket, e)
        return {}


def list_tagged_resources(account: AccountSession, region: str) -> Iterator[dict]:
    """Pull tagged resources from Resource Groups Tagging API."""
    client = account.client("resourcegroupstaggingapi", region_name=region)
    paginator = client.get_paginator("get_resources")
    for page in paginator.paginate():
        for r in page.get("ResourceTagMappingList", []):
            arn = r.get("ResourceARN", "")
            tags = {t["Key"]: t["Value"] for t in r.get("Tags", [])}
            yield {
                "provider": "aws",
                "account_id": account.account_id,
                "region": region,
                "resource_type": _arn_to_type(arn),
                "resource_id": arn.rsplit(":", 1)[-1].split("/")[-1] or arn,
                "resource_arn": arn,
                "name": tags.get("Name"),
                "state": None,
                "tags": tags,
                "attributes": {},
            }


def _arn_to_type(arn: str) -> str:
    parts = arn.split(":")
    if len(parts) < 6:
        return "unknown"
    service = parts[2]
    tail = parts[5].split("/", 1)[0]
    return f"{service}.{tail}" if tail else service
