from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from aws_cost_tracker.aws.inventory import list_ec2_instances, list_s3_buckets
from aws_cost_tracker.aws.session import AccountSession
from aws_cost_tracker.collectors.inventory import collect_inventory
from aws_cost_tracker.config import AppConfig, InventoryConfig, InventoryServiceConfig
from aws_cost_tracker.storage import session_scope


def _account_session() -> AccountSession:
    session = boto3.session.Session(region_name="us-east-1")
    return AccountSession(name="default", session=session, account_id="123456789012")


@mock_aws
def test_list_ec2_returns_tagged_instance():
    ec2 = boto3.client("ec2", region_name="us-east-1")
    image_id = ec2.describe_images(Owners=["amazon"])["Images"][0]["ImageId"]
    ec2.run_instances(
        ImageId=image_id,
        MinCount=1,
        MaxCount=1,
        InstanceType="t3.micro",
        TagSpecifications=[
            {
                "ResourceType": "instance",
                "Tags": [
                    {"Key": "Name", "Value": "smoke"},
                    {"Key": "CostCenter", "Value": "CC-1"},
                ],
            }
        ],
    )
    rows = list(list_ec2_instances(_account_session(), "us-east-1"))
    assert len(rows) == 1
    assert rows[0]["resource_type"] == "ec2.instance"
    assert rows[0]["tags"]["CostCenter"] == "CC-1"


@mock_aws
def test_list_s3_returns_buckets_with_tags():
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="example-bucket")
    s3.put_bucket_tagging(
        Bucket="example-bucket",
        Tagging={"TagSet": [{"Key": "ProductionLine", "Value": "line-a"}]},
    )
    rows = list(list_s3_buckets(_account_session()))
    assert any(r["resource_id"] == "example-bucket" for r in rows)
    bucket = next(r for r in rows if r["resource_id"] == "example-bucket")
    assert bucket["tags"] == {"ProductionLine": "line-a"}


@mock_aws
def test_collect_inventory_writes_rows(tmp_db):
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="example-b1")
    cfg = AppConfig(
        database_url="sqlite:///:memory:",
        inventory=InventoryConfig(
            ec2=InventoryServiceConfig(enabled=False),
            s3=InventoryServiceConfig(enabled=True),
            tagging_api=InventoryServiceConfig(enabled=False),
        ),
    )
    with session_scope(tmp_db) as s:
        n = collect_inventory(s, _account_session(), cfg)
    assert n == 1
