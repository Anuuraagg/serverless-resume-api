"""Shared test doubles for simulating Amazon DynamoDB tables offline."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator


class FakeBatchWriter:
    """Minimal batch_writer context manager compatible with boto3 Table.batch_writer()."""

    def __init__(self, table: FakeDynamoDBTable) -> None:
        self._table = table

    def put_item(self, Item: dict[str, Any]) -> None:  # noqa: N803 - mirrors boto3 signature
        self._table.put_item(Item=Item)


class FakeDynamoDBTable:
    """In-memory DynamoDB Table simulator supporting pk/sk GetItem and prefix Query."""

    def __init__(self, fail_on_read: bool = False, page_size: int | None = None) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}
        self.fail_on_read = fail_on_read
        self.page_size = page_size

    def put_item(self, Item: dict[str, Any]) -> dict[str, Any]:  # noqa: N803 - mirrors boto3 signature
        key = (str(Item["pk"]), str(Item["sk"]))
        self.items[key] = dict(Item)
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    @contextmanager
    def batch_writer(self) -> Iterator[FakeBatchWriter]:
        yield FakeBatchWriter(self)

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803 - mirrors boto3 signature
        if self.fail_on_read:
            raise RuntimeError("Simulated DynamoDB read failure")
        item = self.items.get((str(Key["pk"]), str(Key["sk"])))
        if item is None:
            return {}
        return {"Item": dict(item)}

    def query(
        self,
        KeyConditionExpression: str,  # noqa: N803 - mirrors boto3 signature
        ExpressionAttributeValues: dict[str, Any],  # noqa: N803 - mirrors boto3 signature
        ExclusiveStartKey: dict[str, str] | None = None,  # noqa: N803 - mirrors boto3 signature
    ) -> dict[str, Any]:
        if self.fail_on_read:
            raise RuntimeError("Simulated DynamoDB query failure")

        pk = str(ExpressionAttributeValues[":pk"])
        sk_prefix = ExpressionAttributeValues.get(":sk_prefix")

        matched = [
            dict(item)
            for (item_pk, item_sk), item in sorted(self.items.items())
            if item_pk == pk and (sk_prefix is None or item_sk.startswith(str(sk_prefix)))
        ]

        start_idx = 0
        if ExclusiveStartKey is not None:
            target = (str(ExclusiveStartKey["pk"]), str(ExclusiveStartKey["sk"]))
            for idx, item in enumerate(matched):
                if (str(item["pk"]), str(item["sk"])) == target:
                    start_idx = idx + 1
                    break

        if self.page_size and start_idx + self.page_size < len(matched):
            page = matched[start_idx : start_idx + self.page_size]
            last_item = page[-1]
            return {
                "Items": page,
                "LastEvaluatedKey": {"pk": last_item["pk"], "sk": last_item["sk"]},
            }

        return {"Items": matched[start_idx:]}
